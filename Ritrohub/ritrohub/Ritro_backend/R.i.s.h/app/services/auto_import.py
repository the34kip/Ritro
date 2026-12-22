"""Automatic game import from Par30Games' compact pages (release 109).

The admin panel section «کراول خودکار بازی‌ها» runs two steps:

1. **match** — walk Par30Games' compact listing pages (``/pc/compact/`` plus ``page/N/``
   for the chosen page range), pull each post's game title and match it to a Steam App
   ID with the same rules as ``scripts/match_par30_steam.py`` (title clean-up, token +
   difflib score, 85 threshold, optional appdetails check). A post that already has a
   row in the saved map is reused instead of searching Steam again; the map merges with
   ``data/par30_steam_map.json`` when that file exists.
2. **draft** — turn the matched rows into pending draft listings with the existing Steam
   crawler pipeline (``app.api.steam_crawler._create_draft_from_steam``): Steam lookup,
   Par30Games page info, external Steam art, genre tags, dedupe by App ID / title / site
   URL against every listing already on the site.

This module holds only the pure pieces — option validation, page collection, title
matching, map merging, state / run shapes — so everything here can be tested without a
database or the network. The background worker, the app_settings storage and the HTTP
routes live in ``app.api.auto_import``.
"""
from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path
from urllib.parse import unquote, urlsplit

DEFAULT_SOURCE_KEY = "par30games_compact"
DEFAULT_SOURCE_URL = "https://par30games.net/pc/compact/"
SOURCES: list[dict] = [
    {
        "key": DEFAULT_SOURCE_KEY,
        "name": "Par30Games - صفحه فشرده",
        "url": DEFAULT_SOURCE_URL,
    }
]
PAR30_HOSTS = {"par30games.net", "www.par30games.net"}

DEFAULT_THRESHOLD = 85
RUN_HISTORY_LIMIT = 10

LIMITS = {
    "page_min": 1,
    "page_max": 200,
    "pages_span_max": 20,
    "limit_min": 1,
    "limit_max": 300,
    "max_games_min": 1,
    "max_games_max": 100,
    "threshold_min": 50,
    "threshold_max": 100,
    "delay_min": 0.0,
    "delay_max": 10.0,
}

DEFAULT_OPTIONS = {
    "source": DEFAULT_SOURCE_KEY,
    "page_from": 1,
    "page_to": 1,
    "limit": 60,
    "max_games": 20,
    "threshold": DEFAULT_THRESHOLD,
    "delay": 1.0,
    "details": True,
    "build_cover": False,
    "rematch": False,
}

MESSAGE_BAD_SOURCE = "فقط صفحه‌های Par30Games (par30games.net) پشتیبانی می‌شود."
MESSAGE_BAD_PAGES = "شماره صفحه شروع و پایان باید عدد ۱ یا بیشتر باشد."
MESSAGE_BAD_RANGE = (
    f"صفحه پایان نباید کمتر از شروع باشد و فاصله دو سر بازه حداکثر "
    f"{LIMITS['pages_span_max']} صفحه است."
)
MESSAGE_BAD_LIMIT = f"سقف تعداد پست‌ها باید بین {LIMITS['limit_min']} تا {LIMITS['limit_max']} باشد."
MESSAGE_BAD_MAX_GAMES = (
    f"سقف بازی‌های این اجرا باید بین {LIMITS['max_games_min']} تا {LIMITS['max_games_max']} باشد."
)
MESSAGE_BAD_THRESHOLD = (
    f"حداقل امتیاز تطبیق باید بین {LIMITS['threshold_min']} تا {LIMITS['threshold_max']} باشد."
)
MESSAGE_BAD_DELAY = (
    f"فاصله بین درخواست‌ها باید بین {LIMITS['delay_min']} تا {LIMITS['delay_max']} ثانیه باشد."
)
MESSAGE_NO_MATCHER = "فایل مچر scripts/match_par30_steam.py پیدا نشد؛ بدون آن مچ با استیم انجام نمی‌شود."

COUNT_KEYS = ("posts", "matched", "unmatched", "total", "processed", "created", "skipped", "failed")

_WS_RE = re.compile(r"\s+")


def _message(exc) -> str:
    return str(getattr(exc, "message", "") or exc or type(exc).__name__)


# --- options ---------------------------------------------------------------------------

def is_par30_listing_url(url: str) -> bool:
    """True for an http(s) Par30Games page URL (host check only; fetch_page guards SSRF)."""
    text = str(url or "").strip()
    if not text:
        return False
    try:
        parts = urlsplit(text)
    except ValueError:
        return False
    if parts.scheme not in {"http", "https"}:
        return False
    host = (parts.hostname or "").lower().rstrip(".")
    return host in PAR30_HOSTS and bool(parts.path and parts.path != "/")


def source_url(value) -> str:
    """Resolve a source key or a Par30Games listing URL to the URL the crawler walks."""
    raw = str(value or "").strip()
    if not raw:
        raw = DEFAULT_SOURCE_KEY
    for row in SOURCES:
        if raw == row["key"] or raw.rstrip("/") == row["url"].rstrip("/"):
            return row["url"]
    if is_par30_listing_url(raw):
        return raw if raw.endswith("/") else raw + "/"
    raise ValueError(MESSAGE_BAD_SOURCE)


def _as_int(value, message: str) -> int:
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError):
        raise ValueError(message) from None
    return number


def _as_bool(value, default: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return default
    return str(value).strip().lower() in {"1", "true", "on", "yes"}


def normalize_options(data, current: dict | None = None) -> dict:
    """Validate an options patch and return the full options (Persian errors)."""
    if hasattr(data, "model_dump"):
        data = data.model_dump(exclude_unset=True)
    if data is None:
        data = {}
    if not isinstance(data, dict):
        raise ValueError("تنظیمات کراول خودکار باید یک شیء باشد.")
    merged = dict(DEFAULT_OPTIONS)
    if isinstance(current, dict):
        for key in DEFAULT_OPTIONS:
            if key in current and current[key] is not None:
                merged[key] = current[key]
    for key in DEFAULT_OPTIONS:
        if key in data and data[key] is not None:
            merged[key] = data[key]

    source = merged.get("source")
    try:
        resolved = source_url(source)
    except ValueError:
        raise
    source_value = resolved
    for row in SOURCES:
        if resolved == row["url"]:
            source_value = row["key"]
            break

    page_from = _as_int(merged.get("page_from"), MESSAGE_BAD_PAGES)
    page_to = _as_int(merged.get("page_to"), MESSAGE_BAD_PAGES)
    if page_from < LIMITS["page_min"] or page_to < LIMITS["page_min"]:
        raise ValueError(MESSAGE_BAD_PAGES)
    if page_from > LIMITS["page_max"] or page_to > LIMITS["page_max"]:
        raise ValueError(MESSAGE_BAD_RANGE)
    if page_to < page_from or (page_to - page_from) >= LIMITS["pages_span_max"]:
        raise ValueError(MESSAGE_BAD_RANGE)

    limit = _as_int(merged.get("limit"), MESSAGE_BAD_LIMIT)
    if limit < LIMITS["limit_min"] or limit > LIMITS["limit_max"]:
        raise ValueError(MESSAGE_BAD_LIMIT)
    max_games = _as_int(merged.get("max_games"), MESSAGE_BAD_MAX_GAMES)
    if max_games < LIMITS["max_games_min"] or max_games > LIMITS["max_games_max"]:
        raise ValueError(MESSAGE_BAD_MAX_GAMES)
    threshold = _as_int(merged.get("threshold"), MESSAGE_BAD_THRESHOLD)
    if threshold < LIMITS["threshold_min"] or threshold > LIMITS["threshold_max"]:
        raise ValueError(MESSAGE_BAD_THRESHOLD)
    try:
        delay = float(merged.get("delay"))
    except (TypeError, ValueError):
        raise ValueError(MESSAGE_BAD_DELAY) from None
    if delay < LIMITS["delay_min"] or delay > LIMITS["delay_max"]:
        raise ValueError(MESSAGE_BAD_DELAY)

    return {
        "source": source_value,
        "page_from": page_from,
        "page_to": page_to,
        "limit": limit,
        "max_games": max_games,
        "threshold": threshold,
        "delay": round(delay, 2),
        "details": _as_bool(merged.get("details"), True),
        "build_cover": _as_bool(merged.get("build_cover"), False),
        "rematch": _as_bool(merged.get("rematch"), False),
    }


# --- urls / titles ---------------------------------------------------------------------

def page_url(base_url: str, page: int) -> str:
    """Par30Games listing page N: page 1 is the base, later pages are ``page/N/``."""
    base = str(base_url or DEFAULT_SOURCE_URL).rstrip("/") + "/"
    if page <= 1:
        return base
    return f"{base}page/{page}/"


def normalize_url(value) -> str:
    """Comparison form of a post URL: lowercase host, no www, no query, no trailing slash."""
    text = str(value or "").strip()
    if not text:
        return ""
    try:
        parts = urlsplit(text)
    except ValueError:
        return text.rstrip("/").lower()
    host = (parts.hostname or "").lower().rstrip(".")
    if host.startswith("www."):
        host = host[4:]
    if not host:
        return text.rstrip("/").lower()
    path = unquote(parts.path or "").rstrip("/")
    scheme = (parts.scheme or "https").lower()
    return f"{scheme}://{host}{path}".lower()


# --- matcher script --------------------------------------------------------------------

_MATCHER = None
_MATCHER_PATH: str = ""


def matcher_script_path() -> Path:
    return Path(__file__).resolve().parents[2] / "scripts" / "match_par30_steam.py"


def load_matcher(script_path: Path | str | None = None):
    """Load scripts/match_par30_steam.py as a module (cached; no network, stdlib only)."""
    global _MATCHER, _MATCHER_PATH
    target = Path(script_path) if script_path is not None else matcher_script_path()
    key = str(target)
    if _MATCHER is not None and _MATCHER_PATH == key:
        return _MATCHER
    if not target.exists():
        raise ValueError(MESSAGE_NO_MATCHER)
    spec = importlib.util.spec_from_file_location("ritro_match_par30_steam", target)
    if spec is None or spec.loader is None:
        raise ValueError(MESSAGE_NO_MATCHER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    for name in ("extract_game_title", "pick_best", "score_match", "parse_post_links",
                 "steam_search", "steam_details"):
        if not callable(getattr(module, name, None)):
            raise ValueError(MESSAGE_NO_MATCHER)
    _MATCHER = module
    _MATCHER_PATH = key
    return module


# --- page collection -------------------------------------------------------------------

def collect_posts(base_url: str, page_from: int, page_to: int, *, limit: int,
                  get_page, parse_posts, on_page=None) -> dict:
    """Walk listing pages ``page_from..page_to`` and return unique posts capped by ``limit``.

    ``get_page(url) -> (raw, content_type, final_url)`` and
    ``parse_posts(raw, base_url) -> [{title, url}]`` are injected so the walk is testable.
    ``on_page(info)`` may return True to stop early (the worker uses it for the stop button
    and progress saves). Never raises: page failures land in ``errors``.
    """
    posts: list[dict] = []
    seen: set[str] = set()
    sources: list[str] = []
    errors: list[str] = []
    truncated = False
    stopped = False
    pages_read = 0
    safe_from = max(1, int(page_from or 1))
    safe_to = max(safe_from, int(page_to or safe_from))
    safe_limit = max(0, int(limit or 0))
    for page in range(safe_from, safe_to + 1):
        url = page_url(base_url, page)
        try:
            result = get_page(url)
            if isinstance(result, tuple):
                raw = result[0] if len(result) > 0 else b""
                content_type = result[1] if len(result) > 1 else ""
                final_url = result[2] if len(result) > 2 and result[2] else url
            else:
                raw, content_type, final_url = result, "", url
            found = parse_posts(raw, final_url or url)
        except Exception as exc:
            errors.append(f"{url}: {_message(exc)}")
            break
        pages_read += 1
        sources.append(url)
        found = list(found or [])
        if not found:
            break
        for post in found:
            if not isinstance(post, dict):
                continue
            post_url = str(post.get("url") or "").strip()
            post_title = " ".join(str(post.get("title") or "").split())[:160]
            if not post_url or post_url in seen:
                continue
            if safe_limit and len(posts) >= safe_limit:
                truncated = True
                break
            seen.add(post_url)
            posts.append({"title": post_title, "url": post_url})
        if on_page is not None:
            try:
                stop = on_page({
                    "page": page, "page_from": safe_from, "page_to": safe_to,
                    "found": len(found), "collected": len(posts),
                })
            except Exception:
                stop = False
            if stop is True:
                stopped = True
                break
        if truncated or (safe_limit and len(posts) >= safe_limit):
            truncated = True
            break
    return {
        "posts": posts,
        "sources": sources,
        "errors": errors,
        "truncated": truncated,
        "stopped": stopped,
        "pages_read": pages_read,
    }


# --- matching --------------------------------------------------------------------------

def known_map(matches) -> dict[str, dict]:
    """Index saved map rows by normalised post URL so a known post skips the Steam search."""
    out: dict[str, dict] = {}
    for row in matches or []:
        if not isinstance(row, dict):
            continue
        try:
            appid = int(row.get("appid"))
        except (TypeError, ValueError):
            continue
        key = normalize_url(row.get("url") or "")
        if not key or appid <= 0:
            continue
        out[key] = {
            "title": str(row.get("title") or row.get("steam_name") or "").strip(),
            "url": str(row.get("url") or "").strip(),
            "appid": appid,
            "steam_name": str(row.get("steam_name") or row.get("title") or "").strip(),
            "score": row.get("score"),
            "shots": row.get("shots"),
        }
    return out


def match_posts(posts, *, threshold: int = DEFAULT_THRESHOLD, details: bool = True,
                matcher=None, search=None, fetch_details=None, known: dict | None = None,
                on_progress=None) -> dict:
    """Match Par30Games post titles to Steam App IDs.

    ``matcher`` is the loaded scripts/match_par30_steam.py module; ``search(term)`` returns
    Steam storesearch candidates and ``fetch_details(appid)`` returns ``{name, shots}`` or
    None to reject an unconfirmed App ID. ``known`` maps normalised post URLs to rows from
    the saved map and is reused without any Steam call. ``on_progress(info)`` runs after
    each post and returning True stops the loop (the worker uses it for delay and stop).
    """
    matcher = matcher or load_matcher()
    if isinstance(known, dict):
        known_rows = list(known.values())
    elif isinstance(known, (list, tuple)):
        known_rows = list(known)
    else:
        known_rows = []
    known_index = known_map(known_rows)
    if isinstance(known, dict):
        # Accept an index already keyed by URL as well.
        for key, row in known.items():
            if isinstance(row, dict) and row.get("appid"):
                norm = normalize_url(key)
                if norm and norm not in known_index:
                    known_index[norm] = row
    matches: list[dict] = []
    unmatched: list[dict] = []
    errors: list[str] = []
    processed = 0
    stopped = False
    post_list = [row for row in (posts or []) if isinstance(row, dict)]
    total = len(post_list)
    for index, post in enumerate(post_list, 1):
        url = str(post.get("url") or "").strip()
        post_title = str(post.get("title") or "").strip()
        processed = index
        known_row = known_index.get(normalize_url(url)) if url else None
        if known_row and known_row.get("appid"):
            matches.append({
                "title": known_row.get("title") or post_title,
                "url": url,
                "appid": int(known_row["appid"]),
                "steam_name": known_row.get("steam_name") or known_row.get("title") or post_title,
                "score": known_row.get("score"),
                "shots": known_row.get("shots"),
                "source": "map",
            })
            row_for_progress = matches[-1]
        else:
            row_for_progress = None
            try:
                clean_title = str(matcher.extract_game_title(post_title) or "").strip()
            except Exception:
                clean_title = post_title
            if not clean_title or len(clean_title) < 2:
                unmatched.append({"title": clean_title or post_title, "url": url, "best_score": 0})
            else:
                candidates = []
                try:
                    candidates = list(search(clean_title) or []) if search is not None else []
                except Exception as exc:
                    errors.append(f"{clean_title}: {_message(exc)}")
                best = matcher.pick_best(clean_title, candidates, threshold)
                if not best:
                    best_score = 0
                    for item in candidates:
                        if isinstance(item, dict) and item.get("name"):
                            try:
                                best_score = max(best_score, int(matcher.score_match(clean_title, item["name"])))
                            except Exception:
                                continue
                    unmatched.append({"title": clean_title, "url": url, "best_score": best_score})
                else:
                    steam_name = str(best.get("steam_name") or "").strip()
                    shots = None
                    keep = True
                    if details and fetch_details is not None:
                        info = None
                        try:
                            info = fetch_details(int(best["appid"]))
                        except Exception as exc:
                            errors.append(f"Steam {best.get('appid')}: {_message(exc)}")
                        if not isinstance(info, dict):
                            keep = False
                            unmatched.append({"title": clean_title, "url": url,
                                              "best_score": int(best.get("score") or 0)})
                        else:
                            steam_name = str(info.get("name") or steam_name).strip()
                            shots = info.get("shots")
                    if keep:
                        row_for_progress = {
                            "title": clean_title, "url": url, "appid": int(best["appid"]),
                            "steam_name": steam_name or clean_title,
                            "score": best.get("score"), "shots": shots, "source": "steam",
                        }
                        matches.append(row_for_progress)
        if on_progress is not None:
            try:
                stop = on_progress({
                    "index": index, "total": total,
                    "title": (row_for_progress or {}).get("title") or post_title,
                    "url": url,
                    "matched": row_for_progress is not None,
                    "appid": (row_for_progress or {}).get("appid") or 0,
                    "source": (row_for_progress or {}).get("source") or "",
                    "matched_total": len(matches),
                    "unmatched_total": len(unmatched),
                })
            except Exception:
                stop = False
            if stop is True:
                stopped = True
                break
    return {
        "matches": matches,
        "unmatched": unmatched,
        "errors": errors,
        "processed": processed,
        "stopped": stopped,
    }


# --- map payload -----------------------------------------------------------------------

def _as_score(value) -> int:
    try:
        return max(0, min(100, int(round(float(value)))))
    except (TypeError, ValueError):
        return 0


def normalize_match_row(row) -> dict | None:
    """One map row in the canonical shape; None when it has no App ID or URL."""
    if not isinstance(row, dict):
        return None
    try:
        appid = int(row.get("appid"))
    except (TypeError, ValueError):
        return None
    url = str(row.get("url") or "").strip()
    if appid <= 0 or not url:
        return None
    title = " ".join(str(row.get("title") or row.get("steam_name") or "").split())[:160]
    steam_name = " ".join(str(row.get("steam_name") or title).split())[:160]
    out = {
        "title": title,
        "url": url,
        "appid": appid,
        "steam_name": steam_name,
        "score": _as_score(row.get("score")),
        "shots": row.get("shots"),
    }
    if row.get("source"):
        out["source"] = str(row.get("source"))
    return out


def parse_map_payload(value) -> dict:
    """Tolerant read of a stored map JSON string / dict; always returns a dict shape."""
    data = value
    if isinstance(data, str):
        text = data.strip()
        if not text:
            data = {}
        else:
            try:
                data = json.loads(text)
            except ValueError:
                data = {}
    if not isinstance(data, dict):
        data = {}
    matches = []
    for row in data.get("matches") or []:
        norm = normalize_match_row(row)
        if norm:
            matches.append(norm)
    unmatched = []
    for row in data.get("unmatched") or []:
        if not isinstance(row, dict):
            continue
        url = str(row.get("url") or "").strip()
        if not url:
            continue
        unmatched.append({
            "title": str(row.get("title") or "")[:160],
            "url": url,
            "best_score": _as_score(row.get("best_score")),
        })
    return {
        "generated_at": str(data.get("generated_at") or ""),
        "sources": [str(s) for s in (data.get("sources") or []) if str(s or "").strip()][:20],
        "threshold": _as_score(data.get("threshold")) or DEFAULT_THRESHOLD,
        "count": len(matches),
        "matches": matches,
        "unmatched": unmatched,
    }


def merge_map(existing, fresh_matches, *, fresh_unmatched=None, generated_at: str = "",
              sources=None, threshold=None) -> dict:
    """Merge freshly matched rows into the saved map (fresh rows first, deduped by URL)."""
    old = parse_map_payload(existing)
    fresh: list[dict] = []
    fresh_urls: set[str] = set()
    for row in fresh_matches or []:
        norm = normalize_match_row(row)
        if not norm:
            continue
        key = normalize_url(norm["url"])
        if key in fresh_urls:
            continue
        fresh_urls.add(key)
        fresh.append(norm)

    merged: list[dict] = []
    seen: set[str] = set()
    for row in fresh:
        key = normalize_url(row["url"])
        if key in seen:
            continue
        seen.add(key)
        merged.append(row)
    for row in old["matches"]:
        key = normalize_url(row["url"])
        if key in seen:
            continue
        seen.add(key)
        merged.append(row)

    fresh_unm: list[dict] = []
    fresh_unm_keys: set[str] = set()
    for row in fresh_unmatched or []:
        if not isinstance(row, dict):
            continue
        url = str(row.get("url") or "").strip()
        key = normalize_url(url)
        if not url or key in fresh_urls or key in fresh_unm_keys:
            continue
        fresh_unm_keys.add(key)
        fresh_unm.append({
            "title": str(row.get("title") or "")[:160],
            "url": url,
            "best_score": _as_score(row.get("best_score")),
        })
    old_unm: list[dict] = []
    for row in old["unmatched"]:
        key = normalize_url(row["url"])
        if key in fresh_urls or key in fresh_unm_keys:
            continue
        old_unm.append(row)

    merged_sources: list[str] = []
    for item in list(old.get("sources") or []) + list(sources or []):
        text = str(item or "").strip()
        if text and text not in merged_sources:
            merged_sources.append(text)

    return {
        "generated_at": str(generated_at or old.get("generated_at") or ""),
        "sources": merged_sources[-20:],
        "threshold": _as_score(threshold) or old.get("threshold") or DEFAULT_THRESHOLD,
        "count": len(merged),
        "matches": merged,
        "unmatched": (fresh_unm + old_unm)[:500],
    }


def map_summary(value) -> dict:
    data = parse_map_payload(value)
    return {
        "count": len(data["matches"]),
        "generated_at": data["generated_at"],
        "threshold": data["threshold"],
        "unmatched": len(data["unmatched"]),
        "sources": list(data["sources"]),
    }


def map_sample(value, limit: int = 20) -> list[dict]:
    data = parse_map_payload(value)
    out = []
    for row in data["matches"][:max(0, int(limit or 0))]:
        out.append({
            "title": row["title"], "url": row["url"], "appid": row["appid"],
            "steam_name": row["steam_name"], "score": row["score"],
        })
    return out


# --- run state / history ---------------------------------------------------------------

def new_counts() -> dict:
    return {key: 0 for key in COUNT_KEYS}


def new_state(run_id: str, mode: str, options: dict, *, started_at: str = "") -> dict:
    return {
        "id": str(run_id),
        "mode": "match" if mode == "match" else "full",
        "status": "running",
        "stage": "",
        "running": True,
        "started_at": str(started_at or ""),
        "finished_at": "",
        "options": dict(options or DEFAULT_OPTIONS),
        "counts": new_counts(),
        "current": "",
        "items": [],
        "errors": [],
        "error": "",
        "map": {},
    }


def parse_state(value) -> dict:
    """Tolerant read of the state JSON from app_settings; always a full shape."""
    data = value
    if isinstance(data, str):
        try:
            data = json.loads(data) if data.strip() else {}
        except ValueError:
            data = {}
    if not isinstance(data, dict):
        data = {}
    state = new_state(str(data.get("id") or ""), str(data.get("mode") or "full"),
                      data.get("options") if isinstance(data.get("options"), dict) else {},
                      started_at=str(data.get("started_at") or ""))
    counts = data.get("counts") if isinstance(data.get("counts"), dict) else {}
    for key in COUNT_KEYS:
        try:
            state["counts"][key] = int(counts.get(key) or 0)
        except (TypeError, ValueError):
            state["counts"][key] = 0
    state["status"] = str(data.get("status") or "idle")
    state["stage"] = str(data.get("stage") or "")
    state["running"] = bool(data.get("running"))
    state["finished_at"] = str(data.get("finished_at") or "")
    state["current"] = str(data.get("current") or "")
    state["items"] = [row for row in (data.get("items") or []) if isinstance(row, dict)][-200:]
    state["errors"] = [str(line) for line in (data.get("errors") or [])][-20:]
    state["error"] = str(data.get("error") or "")
    state["map"] = data.get("map") if isinstance(data.get("map"), dict) else {}
    if state["started_at"] == "" and not state["id"]:
        state["status"] = "idle"
    return state


def parse_runs(value) -> list[dict]:
    data = value
    if isinstance(data, str):
        try:
            data = json.loads(data) if data.strip() else []
        except ValueError:
            data = []
    if not isinstance(data, list):
        data = []
    return [row for row in data if isinstance(row, dict)][:RUN_HISTORY_LIMIT]


def run_summary(state: dict) -> dict:
    """Trimmed copy of a finished run for the history list."""
    row = dict(state)
    row["running"] = False
    row["items"] = list(state.get("items") or [])[-40:]
    row["errors"] = list(state.get("errors") or [])[-10:]
    row["current"] = ""
    return row


def append_run(runs, run: dict, limit: int = RUN_HISTORY_LIMIT) -> list[dict]:
    run_id = str((run or {}).get("id") or "")
    out = [run]
    for row in runs or []:
        if not isinstance(row, dict):
            continue
        if run_id and str(row.get("id") or "") == run_id:
            continue
        out.append(row)
    return out[:max(1, int(limit or RUN_HISTORY_LIMIT))]


__all__ = [
    "COUNT_KEYS", "DEFAULT_OPTIONS", "DEFAULT_SOURCE_KEY", "DEFAULT_SOURCE_URL",
    "DEFAULT_THRESHOLD", "LIMITS", "MESSAGE_BAD_DELAY", "MESSAGE_BAD_LIMIT",
    "MESSAGE_BAD_MAX_GAMES", "MESSAGE_BAD_PAGES", "MESSAGE_BAD_RANGE", "MESSAGE_BAD_SOURCE",
    "MESSAGE_BAD_THRESHOLD", "MESSAGE_NO_MATCHER", "PAR30_HOSTS", "RUN_HISTORY_LIMIT",
    "SOURCES", "append_run", "collect_posts", "is_par30_listing_url", "known_map",
    "load_matcher", "map_sample", "map_summary", "match_posts", "matcher_script_path",
    "merge_map", "new_counts", "new_state", "normalize_match_row", "normalize_options",
    "normalize_url", "page_url", "parse_map_payload", "parse_runs", "parse_state",
    "run_summary", "source_url",
]
