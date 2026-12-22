"""Translate English listing text into Persian (release 54).

Standard library only: ``urllib`` and ``json``. Two engines, in order:

1. **The free Google endpoint** — ``translate.googleapis.com/translate_a/single`` with
   ``client=gtx`` (no key). Long text is cut into chunks of at most ``CHUNK_LIMIT``
   characters on sentence boundaries, each chunk is translated and the answers are joined
   with a newline.
2. **Gemini as fallback** — only when Google fails. Keys come from ``GEMINI_API_KEY_1`` …
   ``GEMINI_API_KEY_N`` plus ``GEMINI_API_KEY``. A key that answers 429/quota is written
   into a small per-day exhausted set on disk and skipped for the rest of the day; the next
   key is tried. When every key is spent a ``TranslateTextError`` with a Persian message is
   raised so the caller can show it as it is.

Two rules hold on every path:

* **Technical words stay English.** The words in ``KEEP_TERMS`` (Mod, Mods, Skin, Fix,
  Patch, Patch Notes, Update, HUD, Map, Model, Script, Config, Gameplay, FPS, UI, DLC,
  Beta, Alpha, OST, NPC) are swapped for letter-only placeholder tokens before the text
  goes to an engine and restored afterwards. Tokens are only A–Z so a translation service
  never turns their digits into Persian digits.
* **The changelog is never translated.** ``split_changelog`` cuts a description at a
  ``Changelog`` / ``Changes`` / ``Version history`` / ``What's new`` heading; only the part
  before it is translated and the rest is appended exactly as it was.

Translations are cached in a small JSON file (``RITRO_TRANSLATE_CACHE`` or
``storage/translate-cache.json`` next to the backend) keyed by the sha256 of the source
text and target language, so the same description is never paid for twice.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import threading
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

GOOGLE_ENDPOINT = "https://translate.googleapis.com/translate_a/single"
GEMINI_ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
DEFAULT_GEMINI_MODEL = "gemini-1.5-flash"
CHUNK_LIMIT = 4500
HTTP_TIMEOUT = 10
CACHE_LIMIT = 1000
MAX_GEMINI_KEYS = 32

# The owner's keep-English list (release 54). Longest first when matching so «Patch Notes»
# wins over «Patch».
KEEP_TERMS = (
    "Patch Notes", "Mods", "Skins", "Fixes", "Patches", "Updates", "Mod", "Skin", "Fix",
    "Patch", "Update", "HUD", "Map", "Model", "Script", "Config", "Gameplay", "FPS", "UI",
    "DLC", "Beta", "Alpha", "OST", "NPC",
)

# Changelog headings that must stay in the original English. The heading line itself is
# kept too (it is a section title, not prose).
_CHANGELOG_HEADING = re.compile(
    r"^[ \t]*(?:#{1,6}[ \t]*)?(?:\*\*)?(?:changelog|change\s*log|changes|version\s+history|"
    r"update\s+history|update\s+notes|what'?s\s+new)(?:\*\*)?[ \t]*:?[ \t]*$",
    re.IGNORECASE | re.MULTILINE,
)

_SENTENCE_SPLIT = re.compile(r"(?<=[.!?…。！？])\s+|\n+")

_TOKEN_PREFIX = "ZRITROX"
_TOKEN_RE = re.compile(r"ZRITROX([A-Za-z]{3})")
_TERM_RES = tuple(
    (term, re.compile(r"(?<![A-Za-z0-9_])" + re.escape(term) + r"(?![A-Za-z0-9_])", re.IGNORECASE))
    for term in sorted(set(KEEP_TERMS), key=len, reverse=True)
)

_LOCK = threading.Lock()


class TranslateTextError(RuntimeError):
    """Raised when neither engine could translate; the message is Persian and user-safe."""

    def __init__(self, message: str = ""):
        super().__init__(message or "ترجمهٔ توضیح ممکن نشد؛ هر دو سرویس ترجمه جواب ندادن.")


# --- technical-word protection -----------------------------------------------------------

def _token(index: int) -> str:
    """A letter-only placeholder: ZRITROX + three A-Z letters (base 26)."""
    letters = ""
    value = index
    for _ in range(3):
        letters = chr(65 + (value % 26)) + letters
        value //= 26
    return f"{_TOKEN_PREFIX}{letters}"


def _index_from_token(letters: str) -> int:
    value = 0
    for ch in letters.upper():
        value = value * 26 + (ord(ch) - 65)
    return value


def protect_terms(text: str) -> tuple[str, list[str]]:
    """Replace every technical word with a placeholder; return (protected text, originals).

    ``originals[i]`` is what ``_token(i)`` stands for, with the exact case the author used.
    Matching is whole-word and case-insensitive, so «mod», «Mod» and «MODS» are all kept.
    """
    if not text:
        return "", []
    mapping: list[str] = []

    def swap(match: re.Match) -> str:
        mapping.append(match.group(0))
        return _token(len(mapping) - 1)

    result = text
    for _term, pattern in _TERM_RES:
        result = pattern.sub(lambda m: swap(m), result)
    return result, mapping


def restore_terms(text: str, originals: list[str]) -> str:
    """Put the original technical words back wherever a placeholder survived."""
    if not text:
        return text

    def swap(match: re.Match) -> str:
        index = _index_from_token(match.group(1))
        if 0 <= index < len(originals):
            return originals[index]
        return match.group(0)

    return _TOKEN_RE.sub(swap, text)


# --- changelog guard ---------------------------------------------------------------------

def split_changelog(text: str) -> tuple[str, str]:
    """Split a description into (main text, changelog tail).

    The tail starts at the first line that is only a changelog-style heading and keeps the
    heading itself. No heading means ``(text, "")``.
    """
    value = str(text or "")
    match = _CHANGELOG_HEADING.search(value)
    if not match:
        return value, ""
    return value[: match.start()].rstrip(), value[match.start():]


# --- chunking ----------------------------------------------------------------------------

def _hard_split(piece: str, limit: int) -> list[str]:
    """Split one over-long piece on whitespace, and as a last resort mid-word."""
    out: list[str] = []
    rest = piece.strip()
    while len(rest) > limit:
        cut = rest.rfind(" ", 0, limit + 1)
        if cut <= 0:
            cut = rest.rfind("\n", 0, limit + 1)
        if cut <= 0:
            cut = limit
        chunk = rest[:cut].strip()
        if chunk:
            out.append(chunk)
        rest = rest[cut:].strip()
    if rest:
        out.append(rest)
    return out


def split_chunks(text: str, limit: int = CHUNK_LIMIT) -> list[str]:
    """Cut text into chunks of at most ``limit`` characters on sentence boundaries.

    Sentences are never split mid-sentence unless a single sentence is longer than the
    limit, in which case it is split on whitespace (or hard at the limit as a last resort).
    """
    value = str(text or "").strip()
    if not value:
        return []
    if len(value) <= limit:
        return [value]
    pieces = [part.strip() for part in _SENTENCE_SPLIT.split(value) if part and part.strip()]
    chunks: list[str] = []
    current = ""
    for piece in pieces:
        if len(piece) > limit:
            if current:
                chunks.append(current)
                current = ""
            chunks.extend(_hard_split(piece, limit))
            continue
        candidate = f"{current} {piece}".strip() if current else piece
        if len(candidate) <= limit:
            current = candidate
        else:
            if current:
                chunks.append(current)
            current = piece
    if current:
        chunks.append(current)
    return chunks


# --- files: cache and exhausted keys -----------------------------------------------------

def _backend_root() -> Path:
    return Path(__file__).resolve().parents[2]


def cache_path() -> Path:
    override = os.getenv("RITRO_TRANSLATE_CACHE", "").strip()
    if override:
        return Path(override)
    return _backend_root() / "storage" / "translate-cache.json"


def state_path() -> Path:
    override = os.getenv("RITRO_TRANSLATE_STATE", "").strip()
    if override:
        return Path(override)
    return _backend_root() / "storage" / "translate-state.json"


def _read_json(path: Path, fallback):
    try:
        with path.open("r", encoding="utf-8") as handle:
            return json.load(handle)
    except Exception:
        return fallback


def _write_json(path: Path, data) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        with tmp.open("w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False)
        os.replace(tmp, path)
    except Exception:
        # A cache that cannot be written must never break a translation.
        return


def _cache_key(text: str, target: str) -> str:
    return hashlib.sha256(f"{target}\n{text}".encode("utf-8")).hexdigest()


def _cache_get(text: str, target: str) -> str | None:
    with _LOCK:
        data = _read_json(cache_path(), {})
    if not isinstance(data, dict):
        return None
    value = data.get(_cache_key(text, target))
    return value if isinstance(value, str) else None


def _cache_put(text: str, target: str, translated: str) -> None:
    with _LOCK:
        data = _read_json(cache_path(), {})
        if not isinstance(data, dict):
            data = {}
        key = _cache_key(text, target)
        data.pop(key, None)
        data[key] = translated
        if len(data) > CACHE_LIMIT:
            for old in list(data.keys())[: len(data) - CACHE_LIMIT]:
                data.pop(old, None)
        _write_json(cache_path(), data)


# --- engines -----------------------------------------------------------------------------

def _http_get_json(url: str, timeout: int = HTTP_TIMEOUT):
    request = Request(url, headers={
        "User-Agent": "Mozilla/5.0 (RitroHub translator; +https://ritrohub.ir)",
        "Accept": "application/json",
    })
    with urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8", "replace"))


def google_translate_chunk(chunk: str, *, target: str = "fa") -> str:
    """One chunk through the free Google endpoint. Raises on any error or empty answer."""
    url = (f"{GOOGLE_ENDPOINT}?client=gtx&sl=en&tl={quote(target)}&dt=t&q="
           f"{quote(chunk, safe='')}")
    data = _http_get_json(url)
    try:
        parts = data[0]
        pieces = [str(part[0]) for part in parts if part and part[0]]
    except Exception:
        raise TranslateTextError("جواب سرویس ترجمهٔ گوگل خوانده نشد.") from None
    text = "".join(pieces).strip()
    if not text:
        raise TranslateTextError("سرویس ترجمهٔ گوگل متن خالی برگرداند.")
    return text


def _gemini_keys() -> list[str]:
    keys: list[str] = []
    single = os.getenv("GEMINI_API_KEY", "").strip()
    if single:
        keys.append(single)
    for index in range(1, MAX_GEMINI_KEYS + 1):
        value = os.getenv(f"GEMINI_API_KEY_{index}", "").strip()
        if value and value not in keys:
            keys.append(value)
    return keys


def _key_id(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]


def _today() -> str:
    return datetime.now(timezone.utc).date().isoformat()


def exhausted_keys() -> set[str]:
    """Key ids that already answered 429 today (reset automatically on a new UTC day)."""
    data = _read_json(state_path(), {})
    if not isinstance(data, dict) or data.get("date") != _today():
        return set()
    return {str(item) for item in (data.get("exhausted") or [])}


def mark_key_exhausted(key: str) -> None:
    with _LOCK:
        data = _read_json(state_path(), {})
        if not isinstance(data, dict) or data.get("date") != _today():
            data = {"date": _today(), "exhausted": []}
        items = {str(item) for item in (data.get("exhausted") or [])}
        items.add(_key_id(key))
        data["exhausted"] = sorted(items)
        _write_json(state_path(), data)


def _is_quota_error(error: HTTPError) -> bool:
    if int(getattr(error, "code", 0) or 0) == 429:
        return True
    try:
        body = error.read().decode("utf-8", "replace").lower()
    except Exception:
        body = ""
    return any(word in body for word in ("quota", "rate limit", "resource_exhausted", "429"))


def _gemini_prompt(text: str) -> str:
    return (
        "Translate the following English game-mod description into natural Persian (Farsi). "
        "Keep placeholder tokens like ZRITROXAAA exactly as written, do not translate them. "
        "Return only the translation, with no notes or quotes.\n\n" + text
    )


def gemini_translate_text(text: str, key: str, *, model: str | None = None) -> str:
    """Translate protected text with one Gemini key. Raises HTTPError on quota/error."""
    chosen = model or os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL).strip() or DEFAULT_GEMINI_MODEL
    url = f"{GEMINI_ENDPOINT.format(model=chosen)}?key={quote(key, safe='')}"
    payload = json.dumps({
        "contents": [{"parts": [{"text": _gemini_prompt(text)}]}],
        "generationConfig": {"temperature": 0.2},
    }).encode("utf-8")
    request = Request(url, data=payload, method="POST", headers={
        "Content-Type": "application/json", "Accept": "application/json",
    })
    with urlopen(request, timeout=HTTP_TIMEOUT) as response:
        data = json.loads(response.read().decode("utf-8", "replace"))
    try:
        parts = data["candidates"][0]["content"]["parts"]
        out = "".join(str(part.get("text") or "") for part in parts).strip()
    except Exception:
        raise TranslateTextError("جواب جیمینی خوانده نشد.") from None
    if not out:
        raise TranslateTextError("جیمینی متن خالی برگرداند.")
    return out


def gemini_translate_with_pool(text: str) -> str:
    """Try the key pool in order, skipping today's exhausted keys; rotate on 429/quota."""
    keys = _gemini_keys()
    if not keys:
        raise TranslateTextError("ترجمهٔ گوگل جواب نداد و کلید جیمینی هم تنظیم نشده.")
    spent = exhausted_keys()
    last_message = "همهٔ کلیدهای جیمینی امروز تمام شده‌اند؛ فردا دوباره امتحان کن یا کلید تازه بگذار."
    tried = 0
    for key in keys:
        if _key_id(key) in spent:
            continue
        tried += 1
        try:
            return gemini_translate_text(text, key)
        except HTTPError as error:
            if _is_quota_error(error):
                mark_key_exhausted(key)
                last_message = ("سهمیهٔ کلیدهای جیمینی امروز تمام شد؛ فردا دوباره امتحان کن "
                                "یا کلید تازه بگذار.")
                continue
            last_message = "جیمینی جواب درست نداد؛ کمی بعد دوباره امتحان کن."
            continue
        except TranslateTextError:
            continue
        except Exception:
            last_message = "به جیمینی وصل نشدیم؛ اینترنت یا پروکسی را چک کن."
            continue
    if tried == 0:
        raise TranslateTextError(last_message)
    raise TranslateTextError(last_message)


# --- public API --------------------------------------------------------------------------

def translate_to_persian(text: str, *, target: str = "fa") -> str:
    """Translate one text (English → Persian) with protection, changelog guard and cache.

    The changelog section is never sent to an engine. Technical words keep their English
    spelling via placeholders. Raises ``TranslateTextError`` when both engines fail.
    """
    raw = str(text or "").strip()
    if not raw:
        return ""
    main, changelog = split_changelog(raw)
    if not main.strip():
        return raw
    cached = _cache_get(main, target)
    if cached is not None:
        return f"{cached}\n\n{changelog}" if changelog else cached

    protected, originals = protect_terms(main)
    chunks = split_chunks(protected, CHUNK_LIMIT)
    translated_chunks: list[str] | None = None
    google_error: Exception | None = None
    try:
        translated_chunks = [google_translate_chunk(chunk, target=target) for chunk in chunks]
    except Exception as error:  # HTTPError, URLError, timeout, empty answer
        google_error = error
        translated_chunks = None

    if translated_chunks is None:
        # Fallback: one Gemini call for the whole protected text, key pool with rotation.
        try:
            gemini_text = gemini_translate_with_pool(protected)
        except TranslateTextError:
            # The pool's message already says which engine/key problem happened (Persian).
            raise
        restored = restore_terms(gemini_text, originals).strip()
        result = restored
    else:
        translated = "\n".join(chunk.strip() for chunk in translated_chunks if chunk.strip())
        result = restore_terms(translated, originals).strip()

    _cache_put(main, target, result)
    if changelog:
        return f"{result}\n\n{changelog}"
    return result


def translate_description(text: str) -> str:
    """Translate a mod description; the changelog part is kept exactly as written."""
    return translate_to_persian(text)


def clear_cache() -> None:
    """Drop the translation cache file (used by tools and tests)."""
    try:
        cache_path().unlink()
    except OSError:
        pass
