"""Shared application context passed to pages."""
from __future__ import annotations

from typing import Callable, Optional

from ..api import ApiClient
from ..config import Config, save_config
from ..downloader import DownloadManager
from ..models import UserInfo
from .. import store as local_store
from .cover_loader import CoverLoader


class AppContext:
    def __init__(
        self,
        cfg: Config,
        api: ApiClient,
        downloads: DownloadManager,
        covers: CoverLoader,
        toast: Callable[[str], None],
        navigate: Callable[[str], None],
        open_detail: Callable[[int], None],
        open_game: Optional[Callable[[str], None]] = None,
        open_downloads: Optional[Callable[[], None]] = None,
    ):
        self.cfg = cfg
        self.api = api
        self.downloads = downloads
        self.covers = covers
        self.toast = toast
        self.navigate = navigate
        self.open_detail = open_detail
        self.open_game: Callable[[str], None] = open_game or (lambda _key: None)
        self.open_downloads: Callable[[], None] = open_downloads or (lambda: self.navigate("library"))
        self.user: Optional[UserInfo] = None
        self.offline = False
        self.running: list[dict] = []
        self.on_auth_change: Optional[Callable[[], None]] = None

    def reload_api(self) -> None:
        self.api = ApiClient(self.cfg.base, self.cfg.cookie, self.cfg.token)

    def save(self) -> None:
        save_config(self.cfg)
        self.reload_api()

    def notify_auth_change(self) -> None:
        if self.on_auth_change is not None:
            self.on_auth_change()

    @property
    def logged_in(self) -> bool:
        return bool(self.cfg.cookie or self.cfg.token)

    def sync_launcher_library(self) -> int:
        if not self.logged_in:
            return 0
        installed = local_store.load_installed()
        items = local_store.installed_library_items(installed)
        if not items:
            return 0
        res = self.api.sync_launcher_library(items)
        return int(res.get("total") or len(items))
