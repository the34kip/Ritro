"""Find games already on disk: download folder scan, Steam libraries, folder games."""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path
from typing import Any, Optional

from . import steam_lib

MAX_DEPTH = 3
MAX_DIRS = 3000

ARCHIVE_EXT = {"zip", "rar", "7z", "tar", "gz"}
BIN_DIRS = {"bin", "bin64", "binaries", "x64", "x86", "win64", "win32", "system", "system32", "game", "build", "retail"}
SKIP_DIRS = {
    "$recycle.bin",
    "system volume information",
    "node_modules",
    ".git",
    "windows",
    "program files",
    "program files (x86)",
    "appdata",
}
HELPER_EXE = (
    "setup", "install", "unins", "uninstall", "vcredist", "redist", "dxsetup", "dxwebsetup",
    "dotnet", "crashhandler", "crashreport", "steamsetup", "update", "easyanticheat", "battleye",
)
MARKERS = ("steam_appid.txt", "onlinefix.ini", "steam_emu.ini")

CRACKS = [
    ("r.g. mechanics", "R.G. Mechanics"), ("r.g.mechanics", "R.G. Mechanics"), ("rg mechanics", "R.G. Mechanics"),
    ("codex", "CODEX"), ("rune", "RUNE"), ("plaza", "PLAZA"), ("skidrow", "SKIDROW"),
    ("reloaded", "RELOADED"), ("cpy", "CPY"), ("hoodlum", "HOODLUM"), ("empress", "EMPRESS"),
    ("flt", "FLT"), ("razor1911", "Razor1911"), ("tinyiso", "TiNYiSO"), ("goldberg", "Goldberg"),
    ("online-fix", "OnlineFix"), ("onlinefix", "OnlineFix"), ("elamigos", "ElAmigos"),
    ("fitgirl", "FitGirl"), ("dodi", "DODI"), ("xatab", "xatab"), ("darksiders", "DARKSiDERS"),
    ("tenoke", "TENOKE"), ("venom", "VENOM"), ("prophet", "PROPHET"), ("steampunks", "STEAMPUNKS"),
    ("z10yded", "Z10YDED"), ("masquerade", "MASQUERADE"), ("gog", "GOG"), ("kaoskrew", "KaOsKrew"),
    ("corepack", "CorePack"), ("mrdj", "MrDJ"), ("p2p", "P2P"),
]

STEPS = {
    "steamapps", "redistributable", "steamworks", "proton", "runtime", "steam sdk", "steamvr",
    "steam linux", "wallpaper engine", "soundpad", "__pycache__",
}


def norm_text(s: str) -> str:
    out: list[str] = []
    for ch in s or "":
        if ch in "\u200c\u200d\u200f\u200e":
            continue
        ch = {"ي": "ی", "ك": "ک", "ة": "ه"}.get(ch, ch)
        if ch.isalnum():
            out.append(ch.lower())
    return "".join(out)


def norm_path(p: str) -> str:
    s = (p or "").strip().replace("\\", "/")
    while "//" in s:
        s = s.replace("//", "/")
    s = s.lower()
    while s.endswith("/") and len(s) > 1:
        s = s[:-1]
    return s


def is_helper_exe(stem: str) -> bool:
    low = (stem or "").lower()
    return any(low == h or low.startswith(h) or h in low for h in HELPER_EXE)


def slugify(title: str, path: str = "") -> str:
    s = ""
    for ch in title or "":
        if ch.isascii() and ch.isalnum():
            s += ch.lower()
        elif (ch.isspace() or ch in "-_ .") and s and not s.endswith("-"):
            s += "-"
    s = s.strip("-")
    if s:
        return s
    h = 1469598103934665603
    for b in (path or "").encode("utf-8"):
        h ^= b
        h = (h * 1099511628211) & ((1 << 64) - 1)
    return f"local-{h & 0xFFFFFF:x}"


def _is_digit(c: str) -> bool:
    return c.isdigit() or "\u06f0" <= c <= "\u06f9" or "\u0660" <= c <= "\u0669"


def _take_version_number(s: str, start: int) -> Optional[int]:
    i = start
    last_end = None
    prev_digit = False
    while i < len(s):
        c = s[i]
        if _is_digit(c):
            i += 1
            last_end = i
            prev_digit = True
        elif c in ".\u066b," and prev_digit:
            nxt = s[i + 1] if i + 1 < len(s) else ""
            if nxt and _is_digit(nxt):
                i += 1
                prev_digit = False
            else:
                break
        else:
            break
    return last_end if prev_digit else None


def _find_version(low: str) -> Optional[tuple[int, int]]:
    for kw in ("نسخه", "آپدیت", "update", "version", "build", "ver"):
        idx = low.find(kw)
        while idx != -1:
            end_kw = idx + len(kw)
            if kw.isascii():
                before = low[idx - 1] if idx > 0 else ""
                after = low[end_kw] if end_kw < len(low) else ""
                if (before and before.isalnum()) or (after and after.isalnum()):
                    idx = low.find(kw, end_kw)
                    continue
            j = end_kw
            while j < len(low) and low[j].isspace():
                j += 1
            if j < len(low) and low[j] in ":-_=.,\u060c":
                j += 1
                while j < len(low) and low[j].isspace():
                    j += 1
            end = _take_version_number(low, j)
            if end is not None:
                return idx, end
            idx = low.find(kw, end_kw)
    for m in re.finditer(r"(?<![a-z0-9])v[.\s]?(\d[\d.]*)", low):
        end = _take_version_number(low, m.start(1))
        if end:
            return m.start(), end
    for m in re.finditer(r"(?<![a-z0-9])(\d+\.\d[\d.]*)", low):
        return m.start(1), m.end(1)
    return None


def _find_crack(low: str) -> Optional[tuple[int, int, str]]:
    best: Optional[tuple[int, int, str, int]] = None
    for key, label in CRACKS:
        start = 0
        while True:
            pos = low.find(key, start)
            if pos == -1:
                break
            end = pos + len(key)
            if pos == 0 and end == len(low):
                start = end
                continue
            before = low[pos - 1] if pos > 0 else ""
            after = low[end] if end < len(low) else ""
            if not (before and before.isalnum()) and not (after and after.isalnum()):
                if best is None or len(key) > best[3]:
                    best = (pos, end, label, len(key))
                break
            start = end
    if best:
        return best[0], best[1], best[2]
    return None


def parse_release(name: str) -> tuple[str, str, str]:
    """'Game v1.2.3-RUNE' -> ('Game', 'v1.2.3', 'RUNE')."""
    name = (name or "").strip()
    if not name:
        return "", "", ""
    low = name.lower()
    ranges: list[tuple[int, int]] = []
    version = ""
    v = _find_version(low)
    if v and v[0] < v[1]:
        version = name[v[0] : v[1]].strip()
        ranges.append(v)
    crack = ""
    c = _find_crack(low)
    if c and c[0] < c[1]:
        crack = c[2]
        ranges.append((c[0], c[1]))
    ranges.sort()
    buf: list[str] = []
    last = 0
    for s, e in ranges:
        if s < last or e > len(name):
            continue
        buf.append(name[last:s])
        buf.append(" ")
        last = e
    buf.append(name[last:])
    raw = "".join(buf)
    noisy = {"repack", "ریپک", "complete", "unlocked", "preinstalled", "x64", "x86"}
    parts = [p.strip("-_ .()[]{}|,+~!&#؛،") for p in raw.split()]
    parts = [p for p in parts if p]
    while parts and parts[-1].lower() in noisy:
        parts.pop()
    return " ".join(parts), version, crack


def group_key(title: str) -> str:
    k = norm_text(title)
    return k or (title or "").strip().lower()


def _add(out, seen, title, path, file, favs, kind_hint=""):
    title = (title or "").strip()
    if not title or not (path or "").strip():
        return
    key = norm_path(path)
    if not key or key in seen:
        return
    seen.add(key)
    base, version, crack = parse_release(title)
    file_stem = Path(file).stem if file else ""
    b2, v2, c2 = parse_release(file_stem)
    base = base or b2
    version = version or v2
    crack = crack or c2
    if not base:
        base = title
    fav = _find_fav(favs, base, path)
    if fav:
        item_id = int(fav.get("id") or 0)
        slug = str(fav.get("slug") or slugify(base, path))
        final_title = str(fav.get("title") or base)
        kind_label = str(fav.get("kind_label") or "بازی")
    else:
        item_id, slug, final_title, kind_label = 0, slugify(base, path), base, "بازی"
    out.append(
        {
            "id": item_id,
            "slug": slug,
            "title": final_title,
            "kind_label": kind_label,
            "path": path,
            "file": file or "",
            "version": version,
            "crack": crack,
            "kind": kind_hint or "game",
            "backup": "",
            "steam_appid": 0,
            "source": "launcher",
        }
    )


def _find_fav(favs: list[dict[str, Any]], title: str, path: str) -> Optional[dict[str, Any]]:
    nt = norm_text(title)
    for f in favs:
        ft = norm_text(str(f.get("title") or ""))
        if not ft or not nt:
            continue
        if ft == nt or (len(ft) >= 4 and (ft in nt or nt in ft)):
            return f
    parts = [norm_text(part) for part in re.split(r"[\\/]", path or "") if part]
    for f in favs:
        ft = norm_text(str(f.get("title") or ""))
        if ft and ft in parts:
            return f
    return None


def already_installed(existing: list[dict[str, Any]], found: dict[str, Any]) -> bool:
    f = norm_path(str(found.get("path") or ""))
    for e in existing:
        ep = norm_path(str(e.get("path") or ""))
        if not ep:
            continue
        if f == ep or f.startswith(ep + "/") or ep.startswith(f + "/"):
            return True
    return False


def _first_exe(directory: Path, depth: int) -> Optional[Path]:
    try:
        entries = list(directory.iterdir())
    except OSError:
        return None
    exes = [e for e in entries if e.is_file() and e.suffix.lower() == ".exe" and not e.name.startswith(".") and not is_helper_exe(e.stem)]
    if exes:
        want = norm_text(directory.name)
        exes.sort(key=lambda p: (0 if norm_text(p.stem) == want else 1, len(p.stem)))
        return exes[0]
    if depth <= 0:
        return None
    for ent in entries:
        if ent.is_dir() and not ent.name.startswith("."):
            found = _first_exe(ent, depth - 1)
            if found:
                return found
    return None


def _walk(dir_path: Path, root: Path, depth: int, favs, budget: list[int], seen: set[str], out: list[dict], kind_hint: str) -> bool:
    if budget[0] <= 0:
        return False
    budget[0] -= 1
    try:
        entries = list(dir_path.iterdir())
    except OSError:
        return False
    files: list[Path] = []
    subdirs: list[Path] = []
    for ent in entries:
        name = ent.name
        if name.startswith(".") or name.endswith(".ritro-part"):
            continue
        if ent.is_dir():
            if name.lower() in SKIP_DIRS:
                continue
            subdirs.append(ent)
        elif ent.is_file():
            files.append(ent)
    dir_name = " ".join((dir_path.name or "").replace("_", " ").split())
    has_marker = any(f.name.lower() in MARKERS for f in files)
    game_exes = [f for f in files if f.suffix.lower() == ".exe" and not is_helper_exe(f.stem)]
    archives = [f for f in files if f.suffix.lower().lstrip(".") in ARCHIVE_EXT]
    want = norm_text(dir_path.name)
    game_exes.sort(key=lambda p: (0 if norm_text(p.stem) == want else 1, len(p.stem)))

    added_loose = False
    if dir_path == root:
        if has_marker:
            exe_name = game_exes[0].name if game_exes else "steam_appid.txt"
            stem = game_exes[0].stem if game_exes else ""
            title = " ".join(stem.replace("_", " ").split()) or dir_name
            _add(out, seen, title, str(dir_path), exe_name, favs, kind_hint)
            return True
        for exe in game_exes:
            stem = " ".join(exe.stem.replace("_", " ").split())
            _add(out, seen, stem or dir_name, str(exe), exe.name, favs, kind_hint)
            added_loose = True
    elif game_exes or has_marker:
        exe_name = game_exes[0].name if game_exes else ""
        _add(out, seen, dir_name or (game_exes[0].stem if game_exes else ""), str(dir_path), exe_name, favs, kind_hint)
        return True

    bin_hits: list[tuple[Path, Path]] = []
    for sd in subdirs:
        low = sd.name.lower()
        if low in BIN_DIRS or (low.startswith("bin") and len(low) <= 6):
            exe = _first_exe(sd, 2)
            if exe:
                bin_hits.append((sd, exe))
    if len(bin_hits) == 1:
        sd, exe = bin_hits[0]
        if dir_path == root:
            exe_n, root_n = norm_text(exe.stem), norm_text(dir_name)
            if not (exe_n and root_n and (exe_n == root_n or exe_n in root_n or root_n in exe_n)):
                bin_hits = []
    if len(bin_hits) == 1:
        sd, exe = bin_hits[0]
        rel = f"{sd.name}/{exe.relative_to(sd).as_posix()}"
        _add(out, seen, dir_name or exe.stem, str(dir_path), rel, favs, kind_hint)
        return True

    added_child = False
    if depth < MAX_DEPTH:
        for sd in subdirs:
            if _walk(sd, root, depth + 1, favs, budget, seen, out, kind_hint):
                added_child = True
            if budget[0] <= 0:
                break
    if added_child or added_loose:
        return True

    if depth <= 1 and archives:
        want_n = want
        pick = next(
            (a for a in archives if want_n and (norm_text(a.stem) == want_n or want_n in norm_text(a.stem))),
            archives[0],
        )
        title = dir_name if dir_path != root else (" ".join(pick.stem.replace("_", " ").split()) or dir_name)
        _add(out, seen, title or pick.stem, str(pick), pick.name, favs, kind_hint)
        return True
    return False


def scan_folder(root: str, favs: list[dict[str, Any]] | None = None, kind_hint: str = "game") -> dict[str, Any]:
    favs = favs or []
    out: list[dict[str, Any]] = []
    rp = Path(root).expanduser()
    if not root or not rp.is_dir():
        return {"items": out, "missing": True, "dirs": 0}
    budget = [MAX_DIRS]
    _walk(rp, rp, 0, favs, budget, set(), out, kind_hint)
    return {"items": out, "missing": False, "dirs": MAX_DIRS - budget[0]}


def parse_appmanifest(text: str) -> Optional[tuple[int, str, str]]:
    appid, name, installdir = 0, "", ""
    for line in text.splitlines():
        toks = steam_lib._quoted_tokens(line)
        if len(toks) < 2:
            continue
        k, v = toks[0].lower(), toks[1]
        if k == "appid" and not appid:
            try:
                appid = int(v)
            except ValueError:
                pass
        elif k == "name" and not name:
            name = v
        elif k == "installdir" and not installdir:
            installdir = v
    if not installdir:
        return None
    return appid, name, installdir


def scan_steam_libraries() -> list[dict[str, Any]]:
    from .library import find_launch_exe

    out: list[dict[str, Any]] = []
    steam_dir = steam_lib.find_steam()
    if not steam_dir:
        return out
    seen: set[str] = set()
    for lib in steam_lib.read_library_folders(steam_dir):
        apps = lib / "steamapps"
        if not apps.is_dir():
            continue
        for manifest in apps.glob("appmanifest_*.acf"):
            try:
                text = manifest.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            parsed = parse_appmanifest(text)
            if not parsed:
                continue
            appid, name, installdir = parsed
            if appid <= 0:
                try:
                    appid = int(manifest.stem.split("_", 1)[1])
                except (IndexError, ValueError):
                    appid = 0
            low = name.lower()
            if any(s in low for s in STEPS):
                continue
            game_dir = apps / "common" / installdir
            if not game_dir.is_dir():
                continue
            key = norm_path(str(game_dir))
            if key in seen:
                continue
            exe = find_launch_exe(str(game_dir), "", name)
            if not exe:
                continue
            seen.add(key)
            out.append(
                {
                    "title": name or installdir,
                    "appid": appid,
                    "path": str(game_dir),
                    "exe": exe.relative_to(game_dir).as_posix(),
                    "source": "steam",
                }
            )
    return out


def scan_folder_games(root: str) -> list[dict[str, Any]]:
    from .library import find_launch_exe

    out: list[dict[str, Any]] = []
    rp = Path(root).expanduser()
    if not root or not rp.is_dir():
        return out
    for ent in rp.iterdir():
        if not ent.is_dir():
            continue
        low = ent.name.lower()
        if low.startswith("_staging") or low == "backups":
            continue
        title = " ".join(ent.name.replace("_", " ").replace("-", " ").split())
        if not title:
            continue
        exe = find_launch_exe(str(ent), "", title)
        if exe:
            out.append(
                {
                    "title": title,
                    "appid": 0,
                    "path": str(ent),
                    "exe": exe.relative_to(ent).as_posix(),
                    "source": "folder",
                }
            )
    return out


def scan_system_games(download_dir: str) -> list[dict[str, Any]]:
    out = scan_steam_libraries()
    seen = {norm_path(g["path"]) for g in out}
    for g in scan_folder_games(download_dir):
        if norm_path(g["path"]) not in seen:
            out.append(g)
            seen.add(norm_path(g["path"]))
    return out
