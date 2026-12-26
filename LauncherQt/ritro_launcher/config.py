"""Launcher settings stored in config.json (compatible with the Rust launcher)."""
from __future__ import annotations

import copy
import json
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Any

from . import paths

DEFAULT_BASE_URL = "https://ritrohub.ir"
DEFAULT_ACCENT = "#EAEAEA"
ACCENT_VERSION = 3

# Site accent palette (same choices the site shows; resolveAccent maps #abad7c/#ffffff/#d64545 to #EAEAEA).
ACCENT_SWATCHES = ["#EAEAEA", "#E0E0E0", "#C9A227", "#8FA3AD", "#A85D5D", "#8E7CC3"]
SITE_REJECTED_ACCENTS = ("#abad7c", "#ffffff", "#d64545")


def parse_hex(hex_color: str) -> tuple[int, int, int]:
    h = (hex_color or "").strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if len(h) < 6:
        return 234, 234, 234
    try:
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    except ValueError:
        return 234, 234, 234


def normalize_accent(hex_color: str) -> str:
    r, g, b = parse_hex(hex_color)
    return f"#{r:02X}{g:02X}{b:02X}"


@dataclass
class Config:
    base_url: str = DEFAULT_BASE_URL
    accent: str = DEFAULT_ACCENT
    download_dir: str = ""
    library_dir: str = ""
    auto_extract: bool = True
    cookie: str = ""
    token: str = ""
    username: str = ""
    accent_version: int = ACCENT_VERSION
    parallel_downloads: int = 3
    download_connections: int = 4
    github_saves_token: str = ""
    lan_network: str = ""
    lan_auto_install: bool = True
    lan_auto_connect: bool = True
    language: str = "fa"
    steamgriddb_key: str = ""
    saves_repo_default: str = ""
    ritro_layer_enabled: bool = True
    auto_farsi_saz: bool = True

    def __post_init__(self) -> None:
        if not self.download_dir:
            self.download_dir = paths.default_download_dir()
        if not self.library_dir:
            self.library_dir = str(paths.games_dir())

    @property
    def base(self) -> str:
        b = (self.base_url or "").strip().rstrip("/")
        if not b:
            return DEFAULT_BASE_URL
        if not b.startswith("http://") and not b.startswith("https://"):
            b = "https://" + b
        return b

    def to_dict(self) -> dict[str, Any]:
        return {f.name: getattr(self, f.name) for f in fields(self)}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Config":
        known = {f.name for f in fields(cls)}
        clean = {k: v for k, v in (data or {}).items() if k in known}
        cfg = cls(**clean)
        if cfg.accent_version < ACCENT_VERSION:
            if (cfg.accent or "").strip().lower() in SITE_REJECTED_ACCENTS:
                cfg.accent = DEFAULT_ACCENT
            cfg.accent_version = ACCENT_VERSION
        if (cfg.accent or "").strip().lower() in SITE_REJECTED_ACCENTS:
            cfg.accent = DEFAULT_ACCENT
        if cfg.language not in ("fa", "en", "ru"):
            cfg.language = "fa"
        cfg.parallel_downloads = max(1, min(int(cfg.parallel_downloads or 3), 8))
        cfg.download_connections = max(1, min(int(cfg.download_connections or 4), 8))
        return cfg

    def clone(self) -> "Config":
        return copy.deepcopy(self)


def config_file() -> Path:
    return paths.app_data_dir() / "config.json"


def load_config() -> Config:
    path = config_file()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    cfg = Config.from_dict(data)
    if not path.exists():
        save_config(cfg)
    return cfg


def save_config(cfg: Config) -> None:
    path = config_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cfg.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
