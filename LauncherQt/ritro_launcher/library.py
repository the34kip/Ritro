"""Launch installed games, find executables, track playtime."""
from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Optional

from .detect import BIN_DIRS, is_helper_exe


def _collect_exes(directory: Path, depth: int, out: list[Path]) -> None:
    try:
        entries = list(directory.iterdir())
    except OSError:
        return
    for ent in entries:
        if ent.is_file() and ent.suffix.lower() == ".exe":
            out.append(ent)
        elif ent.is_dir() and depth > 1:
            low = ent.name.lower()
            if low in BIN_DIRS or (low.startswith("bin") and len(low) <= 6):
                _collect_exes(ent, depth - 1, out)


def _score_exe(path: Path, title: str) -> int:
    stem = path.stem.lower()
    t = (title or "").lower()
    score = 0
    if stem and t and (stem in t or t in stem):
        score += 500
    try:
        score += min(path.stat().st_size, 400_000_000) // 1_000_000
    except OSError:
        pass
    if is_helper_exe(stem):
        score -= 1000
    return score


def find_launch_exe(path: str, file: str = "", title: str = "") -> Optional[Path]:
    raw = (path or "").strip()
    if not raw:
        return None
    base = Path(raw)
    if base.is_file():
        return base if base.suffix.lower() == ".exe" else None
    if not base.is_dir():
        return None
    rel = (file or "").strip().replace("\\", "/")
    if rel:
        direct = base / rel
        if direct.is_file() and direct.suffix.lower() == ".exe":
            return direct
    exes: list[Path] = []
    _collect_exes(base, 2, exes)
    if not exes:
        return None
    exes.sort(key=lambda p: _score_exe(p, title), reverse=True)
    return exes[0]


class RunningGame:
    def __init__(self, exe: str, title: str, proc: subprocess.Popen):
        self.exe = exe
        self.title = title
        self.started = time.monotonic()
        self.proc = proc
        self.appid = 0

    def running(self) -> bool:
        return self.proc.poll() is None

    def elapsed(self) -> int:
        return int(time.monotonic() - self.started)


def launch(exe: Path, title: str, appid: int = 0, cwd: Optional[Path] = None) -> RunningGame:
    if not exe.is_file():
        raise FileNotFoundError("فایل اجرایی بازی پیدا نشد.")
    env = os.environ.copy()
    if appid > 0:
        env["SteamAppId"] = str(appid)
        env["SteamGameId"] = str(appid)
    kwargs: dict[str, Any] = {"cwd": str(cwd or exe.parent), "env": env}
    if sys.platform == "win32":
        kwargs["creationflags"] = 0x00000200
    proc = subprocess.Popen([str(exe)], **kwargs)
    game = RunningGame(str(exe), title, proc)
    game.appid = appid
    return game


def open_path(path: str) -> None:
    if not path:
        return
    p = Path(path)
    target = p if p.exists() else (p.parent if p.parent.exists() else Path.home())
    try:
        if sys.platform == "win32":
            if p.is_file():
                subprocess.Popen(["explorer", f"/select,{str(p)}"])
            else:
                os.startfile(str(target))
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(target)])
        else:
            subprocess.Popen(["xdg-open", str(target)])
    except OSError:
        pass


def open_url(url: str) -> None:
    if not (url or "").strip():
        return
    try:
        if sys.platform == "win32":
            os.startfile(url)
        elif sys.platform == "darwin":
            subprocess.Popen(["open", url])
        else:
            subprocess.Popen(["xdg-open", url])
    except OSError:
        pass
