"""Filesystem locations: app data, caches and bundled assets."""
from __future__ import annotations

import os
import sys
from pathlib import Path


def app_data_dir() -> Path:
    """Same folder the Rust launcher used, so config/library/queue carry over.

    Windows: %APPDATA%\\RitroLauncher
    Other:   $XDG_CONFIG_HOME/ritro-launcher or ~/.config/ritro-launcher
    """
    override = os.environ.get("RITRO_LAUNCHER_HOME", "").strip()
    if override:
        return Path(override)
    if sys.platform == "win32":
        appdata = os.environ.get("APPDATA", "").strip()
        if appdata:
            return Path(appdata) / "RitroLauncher"
        profile = os.environ.get("USERPROFILE", "").strip()
        if profile:
            return Path(profile) / ".ritro-launcher"
    xdg = os.environ.get("XDG_CONFIG_HOME", "").strip()
    if xdg:
        return Path(xdg) / "ritro-launcher"
    home = os.environ.get("HOME", "").strip()
    if home:
        return Path(home) / ".config" / "ritro-launcher"
    return Path(".ritro-launcher")


def default_download_dir() -> str:
    if sys.platform == "win32":
        profile = os.environ.get("USERPROFILE", "").strip()
        if profile:
            return str(Path(profile) / "Downloads" / "RitroHub")
    home = os.environ.get("HOME", "").strip()
    if home:
        return str(Path(home) / "Downloads" / "RitroHub")
    return "RitroHub"


def cache_dir() -> Path:
    return app_data_dir() / "cache"


def image_cache_dir() -> Path:
    return app_data_dir() / "images"


def games_dir() -> Path:
    return app_data_dir() / "games"


def _package_root() -> Path:
    return Path(__file__).resolve().parent


def asset_roots() -> list[Path]:
    """Where to look for brand/font/icon assets, best match first."""
    roots: list[Path] = []
    env = os.environ.get("RITRO_ASSETS", "").strip()
    if env:
        roots.append(Path(env))
    frozen = getattr(sys, "_MEIPASS", "")
    if frozen:
        roots.append(Path(frozen) / "assets")
    roots.append(_package_root().parent / "assets")
    roots.append(_package_root().parent.parent / "Launcher" / "assets")
    return roots


def asset_dir() -> Path:
    for root in asset_roots():
        if root.is_dir() and (root / "brand").is_dir():
            return root
    return asset_roots()[0]


def asset(*parts: str) -> Path:
    """Resolve one asset; falls back to the package assets if missing."""
    base = asset_dir()
    return base.joinpath(*parts)
