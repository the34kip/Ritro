"""Steam integration: locate Steam, read libraries, restore Steam backups, launch."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Optional

from .api import ApiError
from . import installer


def _reg_query(key: str, value: str) -> Optional[str]:
    if sys.platform != "win32":
        return None
    try:
        out = subprocess.run(
            ["reg", "query", key, "/v", value],
            capture_output=True,
            text=True,
            timeout=10,
            creationflags=0x08000000,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if out.returncode != 0:
        return None
    for line in out.stdout.splitlines():
        if value in line and "REG_SZ" in line:
            val = line.split("REG_SZ", 1)[1].strip()
            if val:
                return val
    return None


def is_steam_dir(p: Path) -> bool:
    if not p.is_dir():
        return False
    return any((p / n).exists() for n in ("steamapps", "SteamApps", "steam.exe", "libraryfolders.vdf"))


def find_steam() -> Optional[Path]:
    env_dir = os.environ.get("STEAM_DIR", "").strip().strip('"')
    if env_dir:
        p = Path(env_dir)
        if is_steam_dir(p):
            return p
    if sys.platform == "win32":
        queries = [
            ("HKCU\\Software\\Valve\\Steam", "SteamPath"),
            ("HKLM\\SOFTWARE\\WOW6432Node\\Valve\\Steam", "InstallPath"),
            ("HKLM\\SOFTWARE\\Valve\\Steam", "InstallPath"),
        ]
        for key, value in queries:
            raw = _reg_query(key, value)
            if raw:
                p = Path(raw.replace("/", "\\"))
                if is_steam_dir(p):
                    return p
    candidates: list[Path] = []
    for var in ("ProgramFiles(x86)", "ProgramFiles"):
        base = os.environ.get(var, "").strip()
        if base:
            candidates.append(Path(base) / "Steam")
    if sys.platform == "win32":
        drive = os.environ.get("SystemDrive", "C:").strip() or "C:"
        candidates.append(Path(drive + "\\Steam"))
        for letter in ("C", "D", "E", "F"):
            candidates.extend(
                [
                    Path(f"{letter}:\\Steam"),
                    Path(f"{letter}:\\Program Files (x86)\\Steam"),
                    Path(f"{letter}:\\Program Files\\Steam"),
                    Path(f"{letter}:\\SteamLibrary"),
                ]
            )
    else:
        home = Path.home()
        candidates.extend([home / ".steam" / "steam", home / ".local" / "share" / "Steam"])
    for c in candidates:
        if is_steam_dir(c):
            return c
    return None


def _quoted_tokens(line: str) -> list[str]:
    out: list[str] = []
    cur: list[str] = []
    in_q = False
    i = 0
    while i < len(line):
        ch = line[i]
        if not in_q:
            if ch == '"':
                in_q = True
                cur = []
        elif ch == "\\":
            cur.append(ch)
            if i + 1 < len(line):
                cur.append(line[i + 1])
                i += 1
        elif ch == '"':
            in_q = False
            out.append("".join(cur).replace("\\\\", "\\").replace('\\"', '"'))
        else:
            cur.append(ch)
        i += 1
    return out


def vdf_pairs(text: str) -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    for line in text.splitlines():
        toks = _quoted_tokens(line)
        if len(toks) >= 2:
            pairs.append((toks[0], toks[1]))
    return pairs


def _same_path(a: Path, b: Path) -> bool:
    na = str(a).strip().rstrip("\\/").replace("\\", "/").lower()
    nb = str(b).strip().rstrip("\\/").replace("\\", "/").lower()
    return na == nb


def parse_library_folders(text: str, steam_dir: Path) -> list[Path]:
    out: list[Path] = []
    for key, value in vdf_pairs(text):
        k = key.strip().lower()
        if k != "path" and not k.isdigit():
            continue
        raw = value.strip()
        if not raw:
            continue
        p = Path(raw)
        if _same_path(p, steam_dir) or not p.is_dir():
            continue
        if not any(_same_path(x, p) for x in out):
            out.append(p)
    return out


def read_library_folders(steam_dir: Path) -> list[Path]:
    out: list[Path] = []
    if is_steam_dir(steam_dir):
        out.append(steam_dir)
    for rel in (
        steam_dir / "steamapps" / "libraryfolders.vdf",
        steam_dir / "SteamApps" / "libraryfolders.vdf",
        steam_dir / "libraryfolders.vdf",
        steam_dir / "config" / "libraryfolders.vdf",
    ):
        try:
            text = rel.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for lib in parse_library_folders(text, steam_dir):
            if not any(_same_path(x, lib) for x in out):
                out.append(lib)
    if not out and steam_dir.is_dir():
        out.append(steam_dir)
    return out


def free_space(directory: Path) -> Optional[int]:
    try:
        return int(shutil.disk_usage(str(directory)).free)
    except OSError:
        return None


def pick_library(steam_dir: Path, needed_bytes: int) -> Path:
    libs = read_library_folders(steam_dir)
    if not libs:
        raise ApiError("کتابخانه استیم پیدا نشد.")
    need = int(needed_bytes or 0) + 512 * 1024 * 1024
    fitting: list[tuple[Path, int]] = []
    biggest: tuple[Path, int] | None = None
    known = False
    for lib in libs:
        free = free_space(lib)
        if free is not None:
            known = True
        f = free or 0
        if free is not None and free >= need:
            fitting.append((lib, f))
        if biggest is None or f > biggest[1]:
            biggest = (lib, f)
    if fitting:
        fitting.sort(key=lambda x: x[1], reverse=True)
        return fitting[0][0]
    if known and biggest is not None:
        if biggest[1] >= max(needed_bytes, 1):
            return biggest[0]
        raise ApiError("فضای کافی در کتابخانه استیم برای این بکاپ نیست.")
    return libs[0]


def safe_installdir(name: str, fallback: str) -> str:
    out: list[str] = []
    for ch in name or "":
        if ch in '\\/:*?"<>|' or ord(ch) < 32:
            if out and out[-1] != " ":
                out.append(" ")
        else:
            out.append(ch)
    trimmed = " ".join("".join(out).split()).strip().rstrip(".").strip()
    if trimmed:
        return trimmed
    fb = "".join(c for c in (fallback or "") if c.isalnum() or c in "-_")
    return fb or "Game"


def _vdf_escape(s: str) -> str:
    return (s or "").replace("\\", "\\\\").replace('"', '\\"')


def appmanifest_text(appid: int, name: str, installdir: str, size: int, now: int) -> str:
    return (
        '"AppState"\n{\n'
        f'\t"appid"\t\t"{int(appid)}"\n'
        '\t"Universe"\t\t"1"\n'
        f'\t"name"\t\t"{_vdf_escape(name)}"\n'
        '\t"StateFlags"\t\t"4"\n'
        f'\t"installdir"\t\t"{_vdf_escape(installdir)}"\n'
        f'\t"LastUpdated"\t\t"{now}"\n'
        f'\t"LastPlayed"\t\t"{now}"\n'
        f'\t"SizeOnDisk"\t\t"{int(size)}"\n'
        '\t"StagingSize"\t\t"0"\n'
        '\t"buildid"\t\t"0"\n'
        '\t"LastOwner"\t\t"0"\n'
        '\t"UpdateResult"\t\t"0"\n'
        f'\t"BytesToDownload"\t\t"{int(size)}"\n'
        f'\t"BytesDownloaded"\t\t"{int(size)}"\n'
        f'\t"BytesToStage"\t\t"{int(size)}"\n'
        f'\t"BytesStaged"\t\t"{int(size)}"\n'
        '\t"AutoUpdateBehavior"\t\t"0"\n'
        '\t"AllowOtherDownloadsWhileRunning"\t\t"0"\n'
        '\t"ScheduledAutoUpdate"\t\t"0"\n'
        "}\n"
    )


def write_appmanifest(library: Path, appid: int, name: str, installdir: str, size: int) -> Path:
    steamapps = library / "steamapps"
    steamapps.mkdir(parents=True, exist_ok=True)
    path = steamapps / f"appmanifest_{int(appid)}.acf"
    path.write_text(appmanifest_text(appid, name, installdir, size, int(time.time())), encoding="utf-8")
    return path


def _dir_size(directory: Path) -> int:
    total = 0
    for root, _dirs, files in os.walk(directory):
        for f in files:
            try:
                total += (Path(root) / f).stat().st_size
            except OSError:
                pass
    return total


def _single_top_dir(directory: Path) -> Optional[Path]:
    entries = list(directory.iterdir())
    if len(entries) == 1 and entries[0].is_dir():
        return entries[0]
    return None


def _move_dir_contents(src: Path, dst: Path) -> None:
    dst.mkdir(parents=True, exist_ok=True)
    for ent in src.iterdir():
        to = dst / ent.name
        if to.exists():
            if to.is_dir() and ent.is_dir():
                _move_dir_contents(ent, to)
                shutil.rmtree(ent, ignore_errors=True)
                continue
            if to.is_dir():
                shutil.rmtree(to, ignore_errors=True)
            else:
                to.unlink(missing_ok=True)
        shutil.move(str(ent), str(to))


def restore_backup_to_steam(
    staging: Path, password: str, appid: int, title: str, slug: str, needed_hint: int = 0
) -> dict:
    """Extract a downloaded Steam backup into steamapps/common/<title> and write appmanifest."""
    if appid <= 0:
        raise ApiError("این بازی Steam App ID ندارد.")
    steam_dir = find_steam()
    if not steam_dir:
        raise ApiError("استیم روی این سیستم پیدا نشد.")
    installdir = safe_installdir(title, slug)
    needed = needed_hint if needed_hint > 0 else _dir_size(staging)
    library = pick_library(steam_dir, needed)
    common = library / "steamapps" / "common"
    common.mkdir(parents=True, exist_ok=True)
    game_dir = common / installdir
    game_dir.mkdir(parents=True, exist_ok=True)
    archives = installer.extract_staging(staging, game_dir, password)
    inner = _single_top_dir(game_dir)
    if inner is not None:
        tmp = common / f"_ritro_{appid}_tmp"
        shutil.rmtree(tmp, ignore_errors=True)
        try:
            inner.rename(tmp)
            _move_dir_contents(tmp, game_dir)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    crack_files = installer.apply_crack(game_dir)
    shutil.rmtree(staging, ignore_errors=True)
    size = _dir_size(game_dir)
    manifest = write_appmanifest(library, appid, title, installdir, size)
    return {
        "game_dir": str(game_dir),
        "library": str(library),
        "appmanifest": str(manifest),
        "archives": archives,
        "crack_files": crack_files,
        "size": size,
    }


def launch_via_steam(appid: int) -> bool:
    """Open steam://rungameid/<appid> (Steam-backed online games launch through Steam)."""
    if appid <= 0:
        return False
    url = f"steam://rungameid/{int(appid)}"
    try:
        if sys.platform == "win32":
            os.startfile(url)
            return True
        if sys.platform == "darwin":
            subprocess.Popen(["open", url])
            return True
        subprocess.Popen(["xdg-open", url])
        return True
    except OSError:
        return False
