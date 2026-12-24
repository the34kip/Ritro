"""Local achievement scanner (Goldberg, Achievement Watcher, RUNE/CODEX, OnlineFix).

Only identifiers travel to the site (POST /api/account/achievements/sync); no image.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Optional

META_NAMES = {
    "appid", "app_id", "gameid", "game_id", "game", "game_title", "title", "name",
    "achieved", "count", "total", "total_count", "unlocked_count", "checkedat",
    "checked_at", "fetchedat", "fetched_at", "updatedat", "updated_at", "createdat",
    "created_at", "lastupdate", "last_update", "version", "schema", "stats", "stat",
    "achievement", "achievements", "achievement_list", "list", "items", "data", "rows",
    "entries", "index", "language", "steamid", "username", "accountid", "comment",
    "comments", "source", "path", "file", "type", "status", "current", "max",
    "progress", "unlocked", "earned", "earned_time", "unlock_time", "unlocked_at",
    "icon", "icon_hash", "timestamp",
}


def is_meta_name(name: str) -> bool:
    low = (name or "").strip().lower()
    return not low or low.startswith("_") or low in META_NAMES


def _parse_bool(v: Any) -> Optional[bool]:
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return v != 0
    if isinstance(v, str):
        low = v.strip().lower()
        if low in ("1", "true", "yes", "unlocked", "earned"):
            return True
        if low in ("0", "false", "no", "locked"):
            return False
    return None


def _parse_time(v: Any) -> int:
    try:
        return max(0, int(v))
    except (TypeError, ValueError):
        return 0


def _clean_hash(v: str) -> str:
    t = (v or "").strip()
    if not t or len(t) > 80:
        return ""
    return t if all(c in "0123456789abcdefABCDEF" for c in t) else ""


def _push(map_: dict[tuple[int, str], dict[str, Any]], appid: int, name: str, unlocked: bool, at: int, title: str, icon: str) -> None:
    name = (name or "").strip()
    if appid <= 0 or not name or len(name) > 191:
        return
    key = (appid, name)
    row = map_.setdefault(key, {"appid": appid, "api_name": name, "unlocked": False, "unlocked_at": 0, "game_title": "", "icon_hash": ""})
    row["unlocked"] = row["unlocked"] or unlocked
    if unlocked and at > 0:
        row["unlocked_at"] = min(row["unlocked_at"], at) if row["unlocked_at"] > 0 else at
    if title.strip() and not row["game_title"]:
        row["game_title"] = title.strip()[:200]
    h = _clean_hash(icon)
    if h and not row["icon_hash"]:
        row["icon_hash"] = h


def _looks_like_entry(entry: dict[str, Any]) -> bool:
    return any(k in entry for k in ("earned", "unlocked", "achieved", "earned_time", "unlocked_at", "unlock_time", "icon_hash"))


def parse_achievements_json(appid: int, text: str, out: dict[tuple[int, str], dict[str, Any]]) -> None:
    try:
        value = json.loads(text)
    except ValueError:
        return
    if not isinstance(value, dict):
        return
    title = str(value.get("game_title") or "")
    root_appid = value.get("appid") or value.get("app_id") or appid
    try:
        root_appid = int(root_appid)
    except (TypeError, ValueError):
        root_appid = appid
    if root_appid <= 0:
        root_appid = appid
    for key, item in value.items():
        if is_meta_name(key) or len(key) > 191 or " " in key.strip():
            continue
        if isinstance(item, dict):
            if not _looks_like_entry(item):
                continue
            unlocked = _parse_bool(item.get("earned", item.get("unlocked", item.get("achieved")))) or False
            stamp = _parse_time(item.get("earned_time") or item.get("unlocked_at") or item.get("unlock_time") or item.get("timestamp") or 0)
            icon = str(item.get("icon_hash") or item.get("icon") or "")
            _push(out, appid=root_appid, name=key, unlocked=unlocked, at=stamp, title=title, icon=icon)
        elif isinstance(item, bool):
            _push(out, appid=root_appid, name=key, unlocked=item, at=0, title=title, icon="")
    inner = value.get("achievements")
    if isinstance(inner, (dict, list)):
        _parse_achievements_value(root_appid, inner, title, out)


def _parse_achievements_value(appid: int, value: Any, title: str, out: dict[tuple[int, str], dict[str, Any]]) -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            if is_meta_name(key) or len(key) > 191 or " " in key.strip():
                continue
            if isinstance(item, dict):
                if not _looks_like_entry(item):
                    continue
                unlocked = _parse_bool(item.get("earned", item.get("unlocked", item.get("achieved")))) or False
                stamp = _parse_time(item.get("earned_time") or item.get("unlocked_at") or 0)
                icon = str(item.get("icon_hash") or item.get("icon") or "")
                _push(out, appid, key, unlocked, stamp, title, icon)
            elif isinstance(item, bool):
                _push(out, appid, key, item, 0, title, "")
    elif isinstance(value, list):
        for item in value:
            if not isinstance(item, dict):
                continue
            name = str(item.get("api_name") or item.get("name") or item.get("id") or "")
            if not name or is_meta_name(name):
                continue
            unlocked = _parse_bool(item.get("earned", item.get("unlocked", item.get("achieved")))) or False
            stamp = _parse_time(item.get("earned_time") or item.get("unlocked_at") or 0)
            icon = str(item.get("icon_hash") or item.get("icon") or "")
            _push(out, appid, name, unlocked, stamp, title, icon)


def parse_ini_achievements(appid: int, text: str, out: dict[tuple[int, str], dict[str, Any]]) -> None:
    in_section = True
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith((";", "#")):
            continue
        if line.startswith("[") and line.endswith("]"):
            in_section = "achiev" in line.strip("[]").lower()
            continue
        if not in_section or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if not key or len(key) > 191 or " " in key or is_meta_name(key):
            continue
        flag = _parse_bool(value.strip())
        if flag is not None:
            _push(out, appid, key, flag, 0, "", "")


def _appid_from_path(path: Path) -> Optional[int]:
    for part in reversed(path.parts):
        stem = part.split(".", 1)[0]
        if stem.isdigit():
            val = int(stem)
            if 0 < val < 10_000_000:
                return val
    return None


def _scan_json_file(appid: int, path: Path, out) -> None:
    try:
        if path.stat().st_size > 8 * 1024 * 1024:
            return
        text = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return
    parse_achievements_json(appid, text, out)


def _scan_goldberg_root(root: Path, out) -> None:
    if not root.is_dir():
        return
    for ent in root.iterdir():
        if not ent.is_dir() or not ent.name.isdigit():
            continue
        appid = int(ent.name)
        for rel in ("achievements.json", "steam_settings/achievements.json"):
            f = ent / rel
            if f.is_file():
                _scan_json_file(appid, f, out)


def _scan_ini_tree(root: Path, out) -> None:
    if not root.is_dir():
        return
    for ent in root.iterdir():
        if ent.is_dir() and ent.name.isdigit():
            f = ent / "achievements.ini"
            if f.is_file():
                try:
                    parse_ini_achievements(int(ent.name), f.read_text(encoding="utf-8", errors="ignore"), out)
                except OSError:
                    pass


def _walk_json(directory: Path, depth: int, out) -> None:
    if depth > 4 or not directory.is_dir():
        return
    try:
        entries = list(directory.iterdir())
    except OSError:
        return
    for ent in entries:
        if ent.is_dir():
            _walk_json(ent, depth + 1, out)
        elif ent.suffix.lower() == ".json":
            appid = _appid_from_path(ent)
            if appid:
                _scan_json_file(appid, ent, out)
            else:
                try:
                    parsed = json.loads(ent.read_text(encoding="utf-8", errors="ignore"))
                except (OSError, ValueError):
                    continue
                if isinstance(parsed, dict):
                    try:
                        appid = int(parsed.get("appid") or parsed.get("app_id") or 0)
                    except (TypeError, ValueError):
                        appid = 0
                    if appid > 0:
                        _scan_json_file(appid, ent, out)


def _appid_from_folder(directory: Path) -> int:
    for name in ("steam_appid.txt", "OnlineFix.ini", "onlinefix.ini", "steam_emu.ini"):
        f = directory / name
        if not f.is_file():
            continue
        try:
            text = f.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        if name.endswith(".txt"):
            try:
                v = int(text.strip())
                if v > 0:
                    return v
            except ValueError:
                pass
        for line in text.splitlines():
            low = line.strip().lower()
            for key in ("realappid", "appid", "app_id"):
                if low.startswith(key + "="):
                    try:
                        v = int(line.split("=", 1)[1].strip())
                        if v > 0:
                            return v
                    except (IndexError, ValueError):
                        pass
    return 0


def _scan_game_folder(directory: Path, out) -> None:
    if not directory.is_dir():
        return
    appid = _appid_from_folder(directory)
    if appid <= 0:
        return
    for rel in (
        "steam_settings/achievements.json",
        "SteamData/achievements.json",
        "steam_settings/achievements.ini",
        "achievements.ini",
        "achievements.json",
    ):
        f = directory / rel
        if not f.is_file():
            continue
        if f.suffix.lower() == ".json":
            _scan_json_file(appid, f, out)
        else:
            try:
                parse_ini_achievements(appid, f.read_text(encoding="utf-8", errors="ignore"), out)
            except OSError:
                pass


def scan(installed_dirs: list[str] | None = None) -> list[dict[str, Any]]:
    out: dict[tuple[int, str], dict[str, Any]] = {}
    installed_dirs = installed_dirs or []
    appdata = os.environ.get("APPDATA", "").strip()
    local = os.environ.get("LOCALAPPDATA", "").strip()
    public = os.environ.get("PUBLIC", "").strip()
    programdata = os.environ.get("PROGRAMDATA", "").strip()
    if appdata:
        base = Path(appdata)
        _scan_goldberg_root(base / "Goldberg SteamEmu Saves", out)
        _scan_goldberg_root(base / "OnlineFix", out)
        _walk_json(base / "Achievement Watcher Next", 0, out)
        _walk_json(base / "Achievement Watcher", 0, out)
        _scan_ini_tree(base / "Steam" / "CODEX", out)
        _scan_ini_tree(base / "Steam" / "RUNE", out)
    if local:
        base = Path(local)
        _scan_goldberg_root(base / "Goldberg SteamEmu Saves", out)
        _scan_goldberg_root(base / "OnlineFix", out)
        _walk_json(base / "Achievement Watcher Next", 0, out)
        _walk_json(base / "Achievement Watcher", 0, out)
    if public:
        docs = Path(public) / "Documents" / "Steam"
        _scan_ini_tree(docs / "CODEX", out)
        _scan_ini_tree(docs / "RUNE", out)
    if programdata:
        base = Path(programdata) / "Steam"
        _scan_ini_tree(base / "CODEX", out)
        _scan_ini_tree(base / "RUNE", out)
    for d in installed_dirs:
        p = Path(d)
        _scan_game_folder(p, out)
        if p.parent != p:
            _scan_game_folder(p.parent, out)
    rows = [r for r in out.values() if not is_meta_name(r["api_name"])]
    rows.sort(key=lambda r: (r["appid"], r["api_name"]))
    return rows


def to_json(rows: list[dict[str, Any]]) -> dict[str, Any]:
    items = []
    for r in rows:
        item: dict[str, Any] = {
            "appid": int(r["appid"]),
            "api_name": r["api_name"],
            "unlocked": bool(r["unlocked"]),
            "game_title": r.get("game_title") or "",
            "icon_hash": r.get("icon_hash") or "",
        }
        if r.get("unlocked") and int(r.get("unlocked_at") or 0) > 0:
            item["unlocked_at"] = str(int(r["unlocked_at"]))
        items.append(item)
    return {"achievements": items}


def summary_line(rows: list[dict[str, Any]], uploaded: bool = False) -> str:
    if not rows:
        return "اچیومنتی روی این سیستم پیدا نشد."
    games = len({r["appid"] for r in rows})
    unlocked = sum(1 for r in rows if r["unlocked"])
    verb = "برای حساب فرستاده شد" if uploaded else "پیدا شد"
    return f"{len(rows)} اچیومنت از {games} بازی ({unlocked} باز شده) {verb}."
