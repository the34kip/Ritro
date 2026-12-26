"""Ritro layer: one reusable layer written into an installed game folder.

When a game is installed or added, the layer:
  1. writes Goldberg Steam emulator settings (steam_settings) bound to the
     signed-in Ritro account: appid, account name, account id and steam id;
  2. sets the game language to russian, the slot that the Persian
     localization (فارسیساز) replaces, labelled "پارسی" in the launcher;
  3. installs a Persian localization package into the game folder with a
     per-file backup and a manifest in .ritro-layer/manifest.json;
  4. can sync the achievements Goldberg records for that game to the
     Ritro account.

The module is pure Python (no Qt) and safe to call repeatedly. Every file
the layer creates or overwrites is tracked so revert_ritro_layer() can put
the game folder back the way it was. Steam (online) games are never touched.

Goldberg emulator binaries (steam_api*.dll) are copied only when a Goldberg
bundle is available (RITRO_GOLDBERG_DIR, app_data/goldberg or an assets
goldberg folder). If the game already ships Goldberg files, or no bundle is
present, only the settings folder is configured and that is reported in
LayerResult.emulator.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import time
import zipfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Optional

from . import achievements, gamecfg, installer, paths
from .api import ApiError

LAYER_DIR_NAME = ".ritro-layer"
MANIFEST_NAME = "manifest.json"
BACKUP_DIR_NAME = "backup"
FORCE_LANGUAGE = "russian"
PERSIAN_SLOT_LABEL = "پارسی"
DEFAULT_STEAM_ID = "76561197960265729"
GOLDBERG_BINARIES = (
    "steam_api.dll",
    "steam_api64.dll",
    "steam_api_o.dll",
    "steam_api64_o.dll",
    "steamclient.dll",
    "steamclient64.dll",
)
GOLDBERG_MARKERS = ("steam_settings", "steam_api.dll", "steam_api64.dll")

# Words that turn a listing title into a localization listing title.
PERSIAN_TITLE_WORDS = {
    "فارسی", "ساز", "فارسیساز", "فارسیسازی", "فارسیسازی", "ترجمه", "دوبله",
    "زیرنویس", "زیرنویسفارسی", "persian", "farsi", "farsi", "saz", "localization",
    "localisation", "subtitle", "subtitles", "sub", "patch", "translation",
}


@dataclass
class LayerProfile:
    name: str = ""
    account_id: str = ""
    steam_id: str = ""
    avatar_bytes: Optional[bytes] = None

    def to_dict(self) -> dict[str, Any]:
        out = asdict(self)
        out["avatar_bytes"] = bool(self.avatar_bytes)
        return out


@dataclass
class LayerResult:
    ok: bool = True
    game_dir: str = ""
    key: str = ""
    appid: int = 0
    emulator: str = ""
    language_slot: str = ""
    language_label: str = PERSIAN_SLOT_LABEL
    goldberg_files: list[str] = field(default_factory=list)
    farsi_saz: str = ""
    farsi_saz_slug: str = ""
    farsi_saz_files: int = 0
    achievements_synced: int = 0
    message: str = ""
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def profile_for(user: Any = None, username: str = "") -> LayerProfile:
    """Build a Goldberg identity from a UserInfo-like object or username."""
    name = ""
    public_id = ""
    if user is not None:
        name = str(getattr(user, "display_name", "") or getattr(user, "username", "") or "").strip()
        public_id = str(getattr(user, "public_id", "") or getattr(user, "id", "") or "").strip()
    if not name:
        name = (username or "").strip() or "RitroUser"
    if not public_id:
        public_id = "1"
    return LayerProfile(name=name, account_id=public_id, steam_id=DEFAULT_STEAM_ID, avatar_bytes=None)


def normalize_title(text: str) -> str:
    s = (text or "").strip().lower()
    s = s.replace("\u200c", " ").replace("\u200f", " ").replace("\u200e", " ")
    s = s.replace("ي", "ی").replace("ك", "ک")
    s = s.replace("۰", "0").replace("۱", "1").replace("۲", "2").replace("۳", "3").replace("۴", "4")
    s = s.replace("۵", "5").replace("۶", "6").replace("۷", "7").replace("۸", "8").replace("۹", "9")
    s = re.sub(r"[^\w\u0600-\u06ff]+", " ", s, flags=re.UNICODE)
    return " ".join(s.split())


def strip_persian_words(normalized: str) -> str:
    tokens = []
    for tok in normalized.split():
        if tok in PERSIAN_TITLE_WORDS:
            continue
        if re.fullmatch(r"v\d+(?:\.\d+)*", tok):
            continue
        tokens.append(tok)
    return " ".join(tokens)


def match_score(game_title: str, listing_title: str) -> int:
    """How well a localization listing title matches a game title (0-100)."""
    g = normalize_title(game_title)
    raw = normalize_title(listing_title)
    l = strip_persian_words(raw)
    if not g or not l:
        return 0
    if l == g:
        return 100
    gt, lt = g.split(), l.split()
    gset, lset = set(gt), set(lt)
    if all(t in lset for t in gt) and len(lt) <= len(gt) + 4:
        return 85
    if all(t in gset for t in lt) and len(gt) <= len(lt) + 4:
        return 80
    return 0


def pick_farsi_saz_listing(game_title: str, cards: Any) -> Any:
    """Pick the localization card matching game_title, or None."""
    best = None
    best_score = 0
    for card in cards or []:
        title = card.get("title") if isinstance(card, dict) else getattr(card, "title", "")
        kind = str(card.get("kind") if isinstance(card, dict) else getattr(card, "kind", "") or "").lower()
        if kind and kind not in ("localization", "mod"):
            continue
        score = match_score(game_title, str(title or ""))
        if score > best_score:
            best, best_score = card, score
    return best if best_score >= 80 else None


def _card_field(card: Any, key: str, default: Any = "") -> Any:
    if isinstance(card, dict):
        return card.get(key, default)
    return getattr(card, key, default)


def layer_dir(game_dir: Path) -> Path:
    return Path(game_dir) / LAYER_DIR_NAME


def manifest_path(game_dir: Path) -> Path:
    return layer_dir(game_dir) / MANIFEST_NAME


def load_manifest(game_dir: Path) -> dict[str, Any]:
    try:
        data = json.loads(manifest_path(game_dir).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_manifest(game_dir: Path, manifest: dict[str, Any]) -> None:
    p = manifest_path(game_dir)
    p.parent.mkdir(parents=True, exist_ok=True)
    manifest["updated_at"] = int(time.time())
    p.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")


def _ensure_manifest(game_dir: Path) -> dict[str, Any]:
    m = load_manifest(game_dir)
    m.setdefault("version", 1)
    m.setdefault("added", [])
    m.setdefault("overwritten", [])
    m.setdefault("dirs", [])
    m.setdefault("goldberg_files", [])
    return m


def _backup_path(game_dir: Path, rel: str) -> Path:
    return layer_dir(game_dir) / BACKUP_DIR_NAME / Path(rel.replace("\\", "/"))


def _track_and_backup(game_dir: Path, manifest: dict[str, Any], rel: str) -> None:
    rel = rel.replace("\\", "/").lstrip("/")
    added = manifest.setdefault("added", [])
    overwritten = manifest.setdefault("overwritten", [])
    target = Path(game_dir) / rel
    if rel in added or rel in overwritten:
        return
    if target.is_file():
        bak = _backup_path(game_dir, rel)
        bak.parent.mkdir(parents=True, exist_ok=True)
        try:
            shutil.copy2(target, bak)
            overwritten.append(rel)
        except OSError:
            pass
    else:
        added.append(rel)


def _write_bytes(game_dir: Path, manifest: dict[str, Any], rel: str, data: bytes) -> None:
    rel = rel.replace("\\", "/").lstrip("/")
    _track_and_backup(game_dir, manifest, rel)
    target = Path(game_dir) / rel
    created_dirs = manifest.setdefault("dirs", [])
    if not target.parent.exists():
        missing: list[Path] = []
        cur = target.parent
        while cur != Path(game_dir) and not cur.exists():
            missing.append(cur)
            cur = cur.parent
        for d in missing:
            rel_dir = d.relative_to(Path(game_dir)).as_posix()
            if rel_dir not in created_dirs:
                created_dirs.append(rel_dir)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)


def _write_text(game_dir: Path, manifest: dict[str, Any], rel: str, text: str) -> None:
    _write_bytes(game_dir, manifest, rel, text.encode("utf-8"))


def _set_ini_option(path: Path, section: str, key: str, value: str) -> str:
    text = ""
    try:
        text = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        text = ""
    lines = text.splitlines()
    want_sec = f"[{section}]".lower()
    sec_start = -1
    for i, line in enumerate(lines):
        if line.strip().lower() == want_sec:
            sec_start = i
            break
    key_prefix = key.strip().lower()
    key_line = f"{key}={value}"
    if sec_start < 0:
        if lines and lines[-1].strip():
            lines.append("")
        lines.append(f"[{section}]")
        lines.append(key_line)
        return "\n".join(lines) + "\n"
    sec_end = len(lines)
    for i in range(sec_start + 1, len(lines)):
        s = lines[i].strip()
        if s.startswith("[") and s.endswith("]"):
            sec_end = i
            break
    replaced = False
    for i in range(sec_start + 1, sec_end):
        s = lines[i].strip()
        if "=" in s and s.split("=", 1)[0].strip().lower() == key_prefix:
            lines[i] = key_line
            replaced = True
            break
    if not replaced:
        lines.insert(sec_end, key_line)
    return "\n".join(lines) + "\n"


def detect_appid(game_dir: Path) -> int:
    root = Path(game_dir)
    candidates = (
        root / "steam_settings" / "steam_appid.txt",
        root / "steam_appid.txt",
    )
    for p in candidates:
        if not p.is_file():
            continue
        try:
            val = int(p.read_text(encoding="utf-8", errors="ignore").strip())
            if val > 0:
                return val
        except (OSError, ValueError):
            pass
    for name in ("steam_emu.ini", "onlinefix.ini", "OnlineFix.ini"):
        p = root / name
        if not p.is_file():
            continue
        try:
            for line in p.read_text(encoding="utf-8", errors="ignore").splitlines():
                low = line.strip().lower()
                for key in ("steamappid", "appid", "realappid", "app_id"):
                    if low.startswith(key + "="):
                        val = int(line.split("=", 1)[1].strip())
                        if val > 0:
                            return val
        except (OSError, ValueError, IndexError):
            continue
    return 0


def goldberg_bundle_dir(explicit: Optional[Path | str] = None) -> Optional[Path]:
    """Folder holding Goldberg steam_api dlls, if the user or a build put one there."""
    candidates: list[Path] = []
    if explicit:
        candidates.append(Path(explicit))
    env = os.environ.get("RITRO_GOLDBERG_DIR", "").strip()
    if env:
        candidates.append(Path(env))
    candidates.append(paths.app_data_dir() / "goldberg")
    for root in paths.asset_roots():
        candidates.append(Path(root) / "goldberg")
    for cand in candidates:
        try:
            if not cand.is_dir():
                continue
            if any((cand / name).is_file() for name in GOLDBERG_BINARIES):
                return cand
        except OSError:
            continue
    return None


def is_goldberg_game(game_dir: Path) -> bool:
    root = Path(game_dir)
    if (root / "steam_settings").is_dir():
        return True
    try:
        names = gamecfg.detect_crack(root).get("names") or []
    except Exception:
        names = []
    return "Goldberg" in names


def _copy_goldberg_binaries(game_dir: Path, manifest: dict[str, Any], bundle: Path) -> list[str]:
    copied: list[str] = []
    for name in GOLDBERG_BINARIES:
        src = bundle / name
        if not src.is_file():
            continue
        try:
            data = src.read_bytes()
        except OSError:
            continue
        _write_bytes(game_dir, manifest, name, data)
        copied.append(name)
    return copied


def _write_goldberg_language(game_dir: Path, manifest: dict[str, Any], language: str) -> list[str]:
    written: list[str] = []
    lang = (language or FORCE_LANGUAGE).strip() or FORCE_LANGUAGE
    for rel in ("steam_settings/force_language.txt", "steam_settings/language.txt"):
        _write_text(game_dir, manifest, rel, lang + "\n")
        written.append(rel)
    return written


def write_goldberg_config(
    game_dir: Path,
    manifest: dict[str, Any],
    appid: int = 0,
    profile: Optional[LayerProfile] = None,
    language: str = FORCE_LANGUAGE,
) -> list[str]:
    """Write steam_settings: appid, Ritro identity and the russian language slot."""
    root = Path(game_dir)
    settings = root / "steam_settings"
    prof = profile or LayerProfile()
    display = (prof.name or "").strip() or "RitroUser"
    account_id = (prof.account_id or "").strip() or "1"
    steam_id = (prof.steam_id or "").strip() or DEFAULT_STEAM_ID
    written: list[str] = []
    if appid > 0:
        for rel in ("steam_settings/steam_appid.txt", "steam_appid.txt"):
            _write_text(root, manifest, rel, str(int(appid)) + "\n")
            written.append(rel)
    identity = {
        "steam_settings/account_name.txt": display,
        "steam_settings/force_account_name.txt": display,
        "steam_settings/account_id.txt": account_id,
        "steam_settings/user_steam_id.txt": steam_id,
        "steam_settings/force_steamid.txt": steam_id,
    }
    for rel, text in identity.items():
        _write_text(root, manifest, rel, text + "\n")
        written.append(rel)
    if prof.avatar_bytes and len(prof.avatar_bytes) > 100:
        _write_bytes(root, manifest, "steam_settings/avatar.png", prof.avatar_bytes)
        written.append("steam_settings/avatar.png")
    written.extend(_write_goldberg_language(root, manifest, language))

    # configs.user.ini: legacy AccountName line kept by gamecfg plus the newer
    # [user::general] keys Goldberg forks read.
    cfg_user = settings / "configs.user.ini"
    try:
        if cfg_user.is_file():
            lines = cfg_user.read_text(encoding="utf-8", errors="ignore").splitlines()
        else:
            lines = []
        out, found = [], False
        for line in lines:
            if line.lstrip().lower().startswith("accountname="):
                out.append(f"AccountName={display}")
                found = True
            else:
                out.append(line)
        if not found:
            out.append(f"AccountName={display}")
        _write_text(root, manifest, "steam_settings/configs.user.ini", "\n".join(out) + "\n")
        written.append("steam_settings/configs.user.ini")
    except OSError:
        pass
    text = _set_ini_option(cfg_user, "user::general", "account_name", display)
    text = _set_ini_option_path_text(text, "user::general", "account_steamid", steam_id)
    text = _set_ini_option_path_text(text, "user::general", "language", (language or FORCE_LANGUAGE))
    _write_text(root, manifest, "steam_settings/configs.user.ini", text)
    result_files = sorted(set(written + ["steam_settings/configs.user.ini"]))
    return result_files


def _set_ini_option_path_text(text: str, section: str, key: str, value: str) -> str:
    lines = text.splitlines()
    want_sec = f"[{section}]".lower()
    sec_start = -1
    for i, line in enumerate(lines):
        if line.strip().lower() == want_sec:
            sec_start = i
            break
    key_line = f"{key}={value}"
    if sec_start < 0:
        if lines and lines[-1].strip():
            lines.append("")
        lines.append(f"[{section}]")
        lines.append(key_line)
        return "\n".join(lines) + "\n"
    sec_end = len(lines)
    for i in range(sec_start + 1, len(lines)):
        s = lines[i].strip()
        if s.startswith("[") and s.endswith("]"):
            sec_end = i
            break
    for i in range(sec_start + 1, sec_end):
        s = lines[i].strip()
        if "=" in s and s.split("=", 1)[0].strip().lower() == key.lower():
            lines[i] = key_line
            return "\n".join(lines) + "\n"
    lines.insert(sec_end, key_line)
    return "\n".join(lines) + "\n"


def _extract_zip_to(source: Path, dest: Path, password: str = "") -> None:
    dest.mkdir(parents=True, exist_ok=True)
    pwd = (password or "").encode("utf-8") or None
    try:
        zf = zipfile.ZipFile(source)
    except (OSError, zipfile.BadZipFile) as exc:
        raise ApiError(f"فایل فارسیساز باز نشد: {exc}") from exc
    with zf:
        for info in zf.infolist():
            name = info.filename.replace("\\", "/")
            if name.startswith("/") or ".." in name.split("/"):
                continue
            out = dest / name
            if info.is_dir():
                out.mkdir(parents=True, exist_ok=True)
                continue
            out.parent.mkdir(parents=True, exist_ok=True)
            try:
                with zf.open(info, pwd=pwd) as src, open(out, "wb") as dst:
                    shutil.copyfileobj(src, dst)
            except (RuntimeError, OSError) as exc:
                raise ApiError(f"استخراج فارسیساز ممکن نشد: {exc}") from exc


def _flatten_root(folder: Path) -> Path:
    try:
        files = [p for p in folder.rglob("*") if p.is_file()]
    except OSError:
        return folder
    if not files:
        return folder
    first = files[0].relative_to(folder).parts[0]
    if all(p.relative_to(folder).parts[0] == first for p in files):
        cand = folder / first
        if cand.is_dir():
            return cand
    return folder


def install_farsi_saz(
    game_dir: Path,
    source: Path | str,
    *,
    password: str = "",
    manifest: Optional[dict[str, Any]] = None,
    title: str = "",
    slug: str = "",
) -> int:
    """Copy a فارسیساز package (folder or zip) into game_dir with backup."""
    root = Path(game_dir)
    if not root.is_dir():
        raise ApiError("پوشه بازی پیدا نشد.")
    m = manifest if manifest is not None else _ensure_manifest(root)
    src = Path(source)
    temp_dir: Optional[Path] = None
    if src.is_file() and src.suffix.lower() == ".zip":
        temp_dir = layer_dir(root) / f"extract-{int(time.time() * 1000)}"
        try:
            _extract_zip_to(src, temp_dir, password)
            src_dir = _flatten_root(temp_dir)
            count = _copy_tree_into_layer(root, src_dir, m)
        finally:
            if temp_dir is not None and temp_dir.exists():
                shutil.rmtree(temp_dir, ignore_errors=True)
    elif src.is_dir():
        src_dir = _flatten_root(src)
        count = _copy_tree_into_layer(root, src_dir, m)
    else:
        raise ApiError("بسته فارسیساز پیدا نشد.")
    if count <= 0:
        raise ApiError("فایل فارسیسازی داخل بسته پیدا نشد.")
    record = m.get("farsi_saz") if isinstance(m.get("farsi_saz"), dict) else {}
    record.update(
        {
            "title": title or record.get("title") or "",
            "slug": slug or record.get("slug") or "",
            "source": str(source),
            "installed_at": int(time.time()),
            "files": int(record.get("files") or 0) + count,
            "language_slot": FORCE_LANGUAGE,
            "language_label": PERSIAN_SLOT_LABEL,
        }
    )
    m["farsi_saz"] = record
    _write_goldberg_language(root, m, FORCE_LANGUAGE)
    m["language_slot"] = FORCE_LANGUAGE
    m["language_label"] = PERSIAN_SLOT_LABEL
    if manifest is None:
        save_manifest(root, m)
    return count


def _copy_tree_into_layer(game_dir: Path, src_dir: Path, manifest: dict[str, Any]) -> int:
    count = 0
    for p in src_dir.rglob("*"):
        if not p.is_file():
            continue
        rel = p.relative_to(src_dir).as_posix()
        if not rel or rel.startswith(".."):
            continue
        try:
            data = p.read_bytes()
        except OSError:
            continue
        _write_bytes(game_dir, manifest, rel, data)
        count += 1
    return count


def record_farsi_saz_install(
    game_dir: Path,
    *,
    title: str,
    slug: str = "",
    appid: int = 0,
    files: int = 0,
) -> dict[str, Any]:
    """Record a mod-installed فارسیساز (installer already copied files)."""
    root = Path(game_dir)
    if not root.is_dir():
        return {}
    m = _ensure_manifest(root)
    m["appid"] = int(appid or m.get("appid") or detect_appid(root) or 0)
    record = m.get("farsi_saz") if isinstance(m.get("farsi_saz"), dict) else {}
    record.update(
        {
            "title": title or record.get("title") or "",
            "slug": slug or record.get("slug") or "",
            "installed_at": int(time.time()),
            "files": int(files or record.get("files") or 0),
            "language_slot": FORCE_LANGUAGE,
            "language_label": PERSIAN_SLOT_LABEL,
        }
    )
    m["farsi_saz"] = record
    m["language_slot"] = FORCE_LANGUAGE
    m["language_label"] = PERSIAN_SLOT_LABEL
    _write_goldberg_language(root, m, FORCE_LANGUAGE)
    save_manifest(root, m)
    return record


def apply_ritro_layer(
    game_dir: Path,
    *,
    appid: int = 0,
    slug: str = "",
    title: str = "",
    profile: Optional[LayerProfile] = None,
    source: str = "",
    farsi_saz: Optional[Path | str] = None,
    farsi_saz_password: str = "",
    farsi_saz_title: str = "",
    farsi_saz_slug: str = "",
    goldberg_dir: Optional[Path | str] = None,
    language: str = FORCE_LANGUAGE,
) -> LayerResult:
    """Apply the Ritro layer to one game folder. Safe to call repeatedly."""
    root = Path(game_dir)
    if not root.is_dir():
        raise ApiError("پوشه بازی پیدا نشد.")
    result = LayerResult(game_dir=str(root), language_label=PERSIAN_SLOT_LABEL)
    source_low = (source or "").strip().lower()
    if source_low == "steam":
        result.emulator = "skipped-steam"
        result.message = "بازی ریترو دست نخورد؛ لایه ریترو روی بازی ریترو اعمال نمیشود."
        return result

    manifest = _ensure_manifest(root)
    detected = int(appid or manifest.get("appid") or detect_appid(root) or 0)
    key = gamecfg.key_for(str(slug or manifest.get("slug") or ""), detected)
    result.key = key
    result.appid = detected
    manifest.update({"key": key, "appid": detected, "slug": slug or manifest.get("slug") or "", "title": title or manifest.get("title") or ""})

    bundle = goldberg_bundle_dir(goldberg_dir)
    existing_goldberg = is_goldberg_game(root)
    copied: list[str] = []
    if bundle is not None:
        copied = _copy_goldberg_binaries(root, manifest, bundle)
    if copied:
        result.emulator = "goldberg-installed"
    elif existing_goldberg:
        result.emulator = "goldberg-configured"
    else:
        result.emulator = "settings-written"
    result.goldberg_files = copied
    manifest["goldberg_files"] = sorted(set(list(manifest.get("goldberg_files") or []) + copied))
    if bundle is not None:
        manifest["goldberg_bundle"] = str(bundle)

    write_goldberg_config(root, manifest, appid=detected, profile=profile, language=language)
    manifest["emulator"] = result.emulator
    manifest["language_slot"] = (language or FORCE_LANGUAGE)
    manifest["language_label"] = PERSIAN_SLOT_LABEL
    result.language_slot = manifest["language_slot"]
    result.language_label = PERSIAN_SLOT_LABEL

    if farsi_saz:
        count = install_farsi_saz(
            root,
            farsi_saz,
            password=farsi_saz_password,
            manifest=manifest,
            title=farsi_saz_title or title,
            slug=farsi_saz_slug or slug,
        )
        result.farsi_saz = str(farsi_saz)
        result.farsi_saz_slug = farsi_saz_slug or slug
        result.farsi_saz_files = count
    else:
        rec = manifest.get("farsi_saz") if isinstance(manifest.get("farsi_saz"), dict) else {}
        if rec:
            result.farsi_saz = str(rec.get("title") or rec.get("slug") or "")
            result.farsi_saz_slug = str(rec.get("slug") or "")
            result.farsi_saz_files = int(rec.get("files") or 0)

    save_manifest(root, manifest)
    bits = []
    if result.emulator == "goldberg-installed":
        bits.append("فایلهای گلدبرگ نصب شد")
    elif result.emulator == "goldberg-configured":
        bits.append("تنظیمات گلدبرگ نوشته شد")
    else:
        bits.append("تنظیمات steam_settings نوشته شد")
    bits.append(f"زبان: {PERSIAN_SLOT_LABEL} (جای روسی)")
    if result.farsi_saz_files:
        bits.append(f"{result.farsi_saz_files} فایل فارسیساز")
    result.message = "لایه ریترو اعمال شد: " + "، ".join(bits)
    if detected <= 0:
        result.warnings.append("appid بازی پیدا نشد؛ تنظیمات بدون steam_appid نوشته شد.")
    return result


def revert_ritro_layer(game_dir: Path) -> dict[str, Any]:
    """Undo everything the layer wrote: restore backups and remove added files."""
    root = Path(game_dir)
    m = load_manifest(root)
    restored = removed = 0
    for rel in m.get("overwritten") or []:
        bak = _backup_path(root, str(rel))
        dst = root / str(rel)
        if bak.is_file():
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(bak, dst)
            restored += 1
    for rel in m.get("added") or []:
        dst = root / str(rel)
        try:
            if dst.is_file():
                dst.unlink()
                removed += 1
        except OSError:
            pass
    for rel_dir in sorted(m.get("dirs") or [], key=lambda x: len(str(x)), reverse=True):
        try:
            (root / str(rel_dir)).rmdir()
        except OSError:
            pass
    if layer_dir(root).exists():
        shutil.rmtree(layer_dir(root), ignore_errors=True)
    return {"restored": restored, "removed": removed}


def prepare_for_launch(item: dict[str, Any], profile: Optional[LayerProfile] = None) -> LayerResult:
    """Make sure the layer settings are in place right before Play (no network)."""
    path = str(item.get("path") or "").strip()
    if not path:
        return LayerResult(ok=False, message="مسیر بازی خالی است.")
    entry = dict(item)
    game_dir = None
    try:
        from . import license as ritro_license

        game_dir = ritro_license.game_dir(entry)
    except Exception:
        game_dir = None
    if game_dir is None:
        p = Path(path)
        game_dir = p if p.is_dir() else p.parent
    if not Path(game_dir).is_dir():
        return LayerResult(ok=False, message="پوشه بازی پیدا نشد.")
    appid = int(entry.get("steam_appid") or 0) or detect_appid(Path(game_dir))
    return apply_ritro_layer(
        Path(game_dir),
        appid=appid,
        slug=str(entry.get("slug") or ""),
        title=str(entry.get("title") or ""),
        profile=profile,
        source=str(entry.get("source") or ""),
    )


def goldberg_saves_dir(appid: int) -> Path:
    appdata = os.environ.get("APPDATA", "").strip()
    base = Path(appdata) if appdata else paths.app_data_dir()
    return base / "Goldberg SteamEmu Saves" / str(int(appid or 0))


def sync_achievements_for(
    api: Any,
    game_dir: Path | str,
    appid: int = 0,
    title: str = "",
) -> tuple[int, str]:
    """Scan Goldberg (and other local) achievements for this game and upload ids."""
    rows = achievements.scan([str(game_dir)]) if game_dir else []
    if appid > 0:
        rows = [r for r in rows if int(r.get("appid") or 0) == int(appid)]
    if not rows:
        return 0, achievements.summary_line(rows, uploaded=False)
    if api is None:
        return 0, achievements.summary_line(rows, uploaded=False)
    api.sync_achievements(achievements.to_json(rows))
    return len(rows), achievements.summary_line(rows, uploaded=True)


def _download_and_extract_detail(
    detail: Any,
    choice: Any,
    *,
    base_url: str,
    token: str = "",
    cookie: str = "",
    download_dir: str = "",
    password: str = "",
) -> Path:
    from .downloader import DownloadSpec

    staging = Path(download_dir or ".") / "_ritro_layer_staging" / f"{detail.slug or detail.id}-{int(time.time())}"
    staging.mkdir(parents=True, exist_ok=True)
    for part_no, part in choice.parts:
        direct = None
        if not part.hosted and part.url.strip():
            direct = part.url.strip() if part.url.startswith("http") else base_url.rstrip("/") + "/" + part.url.lstrip("/")
        spec = DownloadSpec(
            base=base_url,
            slug=detail.slug,
            part=part_no,
            edition_id=choice.edition_id,
            cookie=cookie,
            token=token,
            direct_url=direct,
            file_name="",
            dest_dir=str(staging),
            title=detail.title,
            kind_label=detail.kind_label,
            listing_id=detail.id,
            cover=detail.cover,
            extract=False,
        )
        installer._download_part(spec, staging, None)
    extract_dir = staging / "_extracted"
    installer.extract_staging(staging, extract_dir, password)
    return extract_dir


def find_and_install_farsi_saz(
    api: Any,
    game_dir: Path,
    game_title: str,
    *,
    slug: str = "",
    appid: int = 0,
    token: str = "",
    cookie: str = "",
    download_dir: str = "",
) -> Optional[dict[str, Any]]:
    """Search the site for a فارسیساز listing matching the game and install it."""
    if api is None or not (game_title or "").strip():
        return None
    cards = []
    for kind in ("localization", "mod"):
        try:
            found, _ = api.downloads(q=game_title, kind=kind, limit=12)
        except Exception:
            found = []
        if found:
            cards.extend(found)
            break
    card = pick_farsi_saz_listing(game_title, cards)
    if card is None:
        return None
    listing_id = int(_card_field(card, "id", 0) or 0)
    if listing_id <= 0:
        return None
    detail = api.listing(listing_id)
    if str(getattr(detail, "kind", "") or "").lower() not in ("localization", "mod", ""):
        return None
    choice = installer.least_size(detail)
    if choice is None or not choice.parts:
        return None
    password = detail.archive_password
    if choice.edition_id is not None:
        for ed in detail.editions:
            if ed.id == choice.edition_id and ed.archive_password:
                password = ed.archive_password
    staging_root = Path(download_dir or ".") / "_ritro_layer_staging"
    root = Path(game_dir)
    try:
        extract_dir = _download_and_extract_detail(
            detail,
            choice,
            base_url=api.base,
            token=token,
            cookie=cookie,
            download_dir=download_dir,
            password=password,
        )
        manifest = _ensure_manifest(root)
        count = install_farsi_saz(
            root,
            extract_dir,
            manifest=manifest,
            title=str(detail.title or game_title),
            slug=str(detail.slug or slug),
        )
        manifest.update(
            {
                "appid": int(appid or manifest.get("appid") or detect_appid(root) or 0),
                "slug": slug or manifest.get("slug") or "",
                "title": game_title,
                "language_slot": FORCE_LANGUAGE,
                "language_label": PERSIAN_SLOT_LABEL,
            }
        )
        save_manifest(root, manifest)
        return {"installed": True, "title": str(detail.title or ""), "slug": str(detail.slug or ""), "files": count, "listing_id": listing_id}
    finally:
        try:
            shutil.rmtree(staging_root, ignore_errors=True)
        except OSError:
            pass


def apply_after_install(
    item: dict[str, Any],
    *,
    api: Any = None,
    cfg: Any = None,
    user: Any = None,
    profile: Optional[LayerProfile] = None,
    auto_farsi_saz: bool = True,
    download_dir: str = "",
) -> LayerResult:
    """Apply the full layer after a game is installed or added."""
    path = str(item.get("path") or "").strip()
    if not path:
        return LayerResult(ok=False, message="مسیر بازی خالی است.")
    root = Path(path)
    if root.is_file():
        root = root.parent
    source = str(item.get("source") or "launcher")
    appid = int(item.get("steam_appid") or 0)
    title = str(item.get("title") or "")
    slug = str(item.get("slug") or "")
    prof = profile or profile_for(user, getattr(cfg, "username", "") if cfg is not None else "")
    result = apply_ritro_layer(
        root,
        appid=appid,
        slug=slug,
        title=title,
        profile=prof,
        source=source,
    )
    if result.emulator == "skipped-steam" or api is None or not auto_farsi_saz:
        return result
    try:
        found = find_and_install_farsi_saz(
            api,
            root,
            title,
            slug=slug,
            appid=result.appid,
            token=getattr(cfg, "token", "") if cfg is not None else "",
            cookie=getattr(cfg, "cookie", "") if cfg is not None else "",
            download_dir=download_dir or (getattr(cfg, "download_dir", "") if cfg is not None else ""),
        )
        if found:
            result.farsi_saz = found["title"]
            result.farsi_saz_slug = found["slug"]
            result.farsi_saz_files = int(found.get("files") or 0)
            result.message = (result.message + " | " if result.message else "") + f"فارسیساز نصب شد ({found['files']} فایل)"
    except Exception as exc:
        result.warnings.append(f"نصب خودکار فارسیساز انجام نشد: {exc}")
    return result
