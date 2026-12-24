"""Per-game config: Goldberg identity, crack detection/apply, GitHub saves backup."""
from __future__ import annotations

import base64
import io
import json
import os
import shutil
import zipfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Optional

import requests

from . import paths
from .api import ApiError, USER_AGENT

CRACK_MARKERS = [
    ("Goldberg", "steam_api.dll"),
    ("Goldberg", "steam_settings"),
    ("Goldberg", "steam_emu.ini"),
    ("OnlineFix", "onlinefix.ini"),
    ("OnlineFix", "onlinefix64.dll"),
    ("RUNE", "rune.ini"),
    ("CODEX", "codex.ini"),
    ("CODEX", "steam_emu.ini"),
    ("ElAmigos", "elamigos"),
    ("FitGirl", "fitgirl"),
    ("DODI", "dodi"),
    ("TENOKE", "tenoke.ini"),
    ("Empress", "empress"),
    ("Goldberg", "configs.user.ini"),
]


@dataclass
class GameConfig:
    appid: int = 0
    slug: str = ""
    title: str = ""
    exe: str = ""
    args: str = ""
    emulator: str = ""
    emulator_account: str = ""
    save_dir: str = ""
    saves_repo: str = ""
    saves_path: str = ""
    patch_note: str = ""
    patch_applied: bool = False
    last_sync: int = 0

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "GameConfig":
        known = set(cls.__dataclass_fields__)
        return cls(**{k: v for k, v in (d or {}).items() if k in known})

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def key_for(slug: str, appid: int) -> str:
    base = f"appid-{appid}" if appid > 0 else (slug or "").strip().lower()
    cleaned = "".join(c if (c.isalnum() or c in "-_") else "_" for c in base)
    return cleaned or "game"


def _cfg_path(key: str) -> Path:
    return paths.games_dir() / f"{key}.json"


def load(key: str) -> GameConfig:
    try:
        return GameConfig.from_dict(json.loads(_cfg_path(key).read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return GameConfig()


def save(key: str, cfg: GameConfig) -> None:
    p = _cfg_path(key)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(cfg.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")


def detect_crack(directory: Path) -> dict[str, Any]:
    names: list[str] = []
    files = 0
    base = Path(directory)
    if not base.is_dir():
        return {"names": names, "files": 0}
    for depth_root, dirs, filenames in _walk_limited(base, 2):
        dirs[:] = [d for d in dirs if d.lower() not in ("steamapps", "__pycache__")]
        for fn in filenames:
            low = fn.lower()
            for crack, marker in CRACK_MARKERS:
                if low == marker or (marker in low and low.endswith(".ini") and "." in marker):
                    if crack not in names:
                        names.append(crack)
                    files += 1
    return {"names": names, "files": files}


def _walk_limited(base: Path, max_depth: int):
    for root, dirs, files in os.walk(base):
        rel = Path(root).relative_to(base)
        depth = len(rel.parts)
        if depth >= max_depth:
            dirs[:] = []
        yield root, dirs, files


def apply_emulator_account(game_dir: Path, account: str) -> str:
    name = (account or "").strip()
    if not name:
        raise ApiError("نام حساب خالی است.")
    if not game_dir.is_dir():
        raise ApiError("پوشه بازی پیدا نشد.")
    settings = game_dir / "steam_settings"
    settings.mkdir(parents=True, exist_ok=True)
    (settings / "account_name.txt").write_text(name, encoding="utf-8")
    ini = settings / "configs.user.ini"
    if ini.is_file():
        lines = ini.read_text(encoding="utf-8", errors="ignore").splitlines()
        out, found = [], False
        for line in lines:
            if line.lstrip().startswith("AccountName"):
                out.append(f"AccountName={name}")
                found = True
            else:
                out.append(line)
        if not found:
            out.append(f"AccountName={name}")
        ini.write_text("\n".join(out), encoding="utf-8")
    return f"نام حساب «{name}» برای شبیه‌ساز استیم نوشته شد."


def apply_goldberg_identity(
    game_dir: Path,
    name: str,
    public_id: str = "",
    steam_id: str = "",
    avatar_bytes: Optional[bytes] = None,
) -> str:
    """Write the signed-in Ritro profile into Goldberg's steam_settings."""
    display = (name or "").strip() or "RitroUser"
    if not game_dir.is_dir():
        raise ApiError("پوشه بازی پیدا نشد.")
    settings = game_dir / "steam_settings"
    settings.mkdir(parents=True, exist_ok=True)
    (settings / "account_name.txt").write_text(display, encoding="utf-8")
    (settings / "account_id.txt").write_text((public_id or "1").strip(), encoding="utf-8")
    (settings / "user_steam_id.txt").write_text((steam_id or "76561197960265729").strip(), encoding="utf-8")
    wrote_avatar = False
    if avatar_bytes and len(avatar_bytes) > 100:
        try:
            (settings / "avatar.png").write_bytes(avatar_bytes)
            wrote_avatar = True
        except OSError:
            pass
    apply_emulator_account(game_dir, display)
    return f"نام «{display}»{' و آواتار' if wrote_avatar else ''} برای شبیه‌ساز بازی نوشته شد."


def auto_apply_crack(game_dir: Path) -> int:
    """If the game root has no crack but a crack folder sits inside, copy it over."""
    root = Path(game_dir)
    if not root.is_dir():
        return 0
    root_markers = {m for _, m in CRACK_MARKERS if "." in m}
    try:
        root_names = {p.name.lower() for p in root.iterdir() if p.is_file()}
    except OSError:
        root_names = set()
    if (root / "steam_settings").is_dir():
        root_names.add("steam_settings")
    if root_names & root_markers or any(m in root_names for m in ("steam_settings", "onlinefix.ini", "steam_emu.ini")):
        return 0
    names = ("crack", "codex", "rune", "online-fix", "onlinefix", "goldberg", "elamigos", "fitgirl", "tenoke", "empress", "nodvd", "cracked")
    try:
        entries = list(root.iterdir())
    except OSError:
        return 0
    for ent in entries:
        if not ent.is_dir():
            continue
        low = ent.name.lower()
        looks = any(n == low or n in low for n in names) or bool(detect_crack(ent)["names"])
        if not looks:
            continue
        copied = 0
        for sub in ent.rglob("*"):
            if sub.is_file():
                out = root / sub.relative_to(ent)
                out.parent.mkdir(parents=True, exist_ok=True)
                try:
                    shutil.copy2(sub, out)
                    copied += 1
                except OSError:
                    pass
        if copied:
            return copied
    return 0


def zip_dir(directory: Path) -> bytes:
    directory = Path(directory)
    if not directory.is_dir():
        raise ApiError("پوشه سیو پیدا نشد.")
    buf = io.BytesIO()
    count = 0
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in directory.rglob("*"):
            if p.is_file():
                try:
                    size = p.stat().st_size
                except OSError:
                    continue
                if size > 4 * 1024 * 1024 or count > 400:
                    continue
                zf.write(p, p.relative_to(directory).as_posix())
                count += 1
    if count == 0:
        raise ApiError("پوشه سیو خالی است.")
    return buf.getvalue()


def _parse_repo(repo: str) -> str:
    r = (repo or "").strip().removeprefix("https://github.com/").strip("/")
    if not r or "/" not in r:
        raise ApiError("مخزن گیت‌هاب را به شکل owner/repo بنویس.")
    return r


def github_upload_saves(directory: Path, repo: str, token: str, path_in_repo: str = "") -> str:
    repo = _parse_repo(repo)
    token = (token or "").strip()
    if not token:
        raise ApiError("توکن گیت‌هاب در تنظیمات ثبت نشده.")
    data = zip_dir(directory)
    b64 = base64.b64encode(data).decode("ascii")
    path = (path_in_repo or "").strip().strip("/") or "saves"
    file_path = f"{path}/saves.zip"
    url = f"https://api.github.com/repos/{repo}/contents/{file_path}"
    headers = {"Authorization": f"Bearer {token}", "User-Agent": USER_AGENT}
    sha = ""
    try:
        r = requests.get(url, headers=headers, timeout=20)
        if r.ok:
            sha = str(r.json().get("sha") or "")
    except requests.RequestException:
        pass
    body: dict[str, Any] = {"message": "Ritro Launcher saves backup", "content": b64}
    if sha:
        body["sha"] = sha
    try:
        r = requests.put(url, headers=headers, json=body, timeout=30)
    except requests.RequestException as exc:
        raise ApiError(f"اتصال به گیت‌هاب برقرار نشد: {exc}") from exc
    if not r.ok:
        raise ApiError(f"گیت‌هاب قبول نکرد ({r.status_code}): {r.text[:120]}")
    return f"سیوها به {repo}/{file_path} فرستاده شد."


def github_restore_saves(directory: Path, repo: str, token: str, path_in_repo: str = "") -> str:
    repo = _parse_repo(repo)
    token = (token or "").strip()
    if not token:
        raise ApiError("توکن گیت‌هاب در تنظیمات ثبت نشده.")
    path = (path_in_repo or "").strip().strip("/") or "saves"
    url = f"https://api.github.com/repos/{repo}/contents/{path}/saves.zip"
    headers = {"Authorization": f"Bearer {token}", "User-Agent": USER_AGENT}
    try:
        r = requests.get(url, headers=headers, timeout=30)
    except requests.RequestException as exc:
        raise ApiError(f"اتصال به گیت‌هاب برقرار نشد: {exc}") from exc
    if not r.ok:
        raise ApiError(f"فایل سیو روی گیت‌هاب پیدا نشد ({r.status_code})")
    content = str(r.json().get("content") or "")
    try:
        data = base64.b64decode("".join(content.split()))
        zf = zipfile.ZipFile(io.BytesIO(data))
    except Exception as exc:
        raise ApiError(f"زیپ سیو خوانده نشد: {exc}") from exc
    dest = Path(directory)
    dest.mkdir(parents=True, exist_ok=True)
    count = 0
    for info in zf.infolist():
        name = info.filename.replace("\\", "/")
        if name.startswith("/") or ".." in name.split("/"):
            continue
        out = dest / name
        if info.is_dir():
            out.mkdir(parents=True, exist_ok=True)
            continue
        out.parent.mkdir(parents=True, exist_ok=True)
        with zf.open(info) as src, open(out, "wb") as dst:
            shutil.copyfileobj(src, dst)
        count += 1
    return f"{count} فایل سیو از گیت‌هاب برگردانده شد."
