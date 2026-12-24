"""Main window: top bar, vertical dock, stacked pages, toast, timers."""
from __future__ import annotations

import json
from typing import Optional

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication, QHBoxLayout, QMainWindow, QStackedWidget, QVBoxLayout

from .. import APP_NAME, APP_VERSION, i18n, store as local_store, updater
from ..api import ApiClient
from ..config import Config
from ..downloader import DownloadManager
from ..models import UserInfo
from . import theme
from .async_util import run_async
from .context import AppContext
from .cover_loader import CoverLoader
from .pages.account import AccountPage
from .pages.detail import DetailPage
from .pages.friends import FriendsPage
from .pages.library import LibraryPage
from .pages.minecraft import MinecraftPage
from .pages.settings import SettingsPage
from .pages.shop import ShopPage
from .pages.store import StorePage
from .widgets import BackdropWidget, Dock, Toast, TopBar, button


class MainWindow(QMainWindow):
    def __init__(self, cfg: Config, login_url: str = ""):
        super().__init__()
        self.cfg = cfg
        i18n.set_language(cfg.language)
        self.setWindowTitle(f"{i18n.t('app.title')} {APP_VERSION}")
        self.resize(1280, 840)
        self.setMinimumSize(1000, 660)
        self._family = theme.load_fonts()
        self._pal = theme.palette(cfg.accent)
        self._backdrop = theme.Backdrop()
        self._apply_direction()

        self.covers = CoverLoader(sgdb_key=cfg.steamgriddb_key)
        self.downloads = DownloadManager()
        self.api = ApiClient(cfg.base, cfg.cookie, cfg.token)
        self.lan_status = None

        root = BackdropWidget(self._backdrop)
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.topbar = TopBar()
        self.topbar.search_submitted.connect(self._search)
        self.topbar.account_clicked.connect(lambda: self.navigate("account"))
        outer.addWidget(self.topbar)
        outer.addWidget(self._hline())

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        self.stack = QStackedWidget()
        body.addWidget(self.stack, 1)
        self.dock = Dock()
        self.dock.navigate.connect(self.navigate)
        body.addWidget(self.dock)
        outer.addLayout(body, 1)

        self.context = AppContext(
            cfg,
            self.api,
            self.downloads,
            self.covers,
            self.toast,
            self.navigate,
            self.open_detail,
        )
        self._pages: dict[str, object] = {}
        self._build_pages()
        self.toast_label = Toast(root)
        self._apply_theme()

        self.downloads._on_change = lambda: None
        self.downloads.restore_from_queue(local_store.load_queue())

        self._offline_timer = QTimer(self)
        self._offline_timer.setInterval(30000)
        self._offline_timer.timeout.connect(self._check_online)
        self._offline_timer.start()

        self._load_cached_user()
        if login_url:
            self._handle_login_url(login_url)
        if self.context.logged_in:
            self._fetch_me()
        self._check_online()
        self._check_update()
        self.navigate("library" if not self.context.logged_in else "store")

    def _apply_direction(self) -> None:
        app = QApplication.instance()
        if app is not None:
            app.setLayoutDirection(Qt.RightToLeft if i18n.is_rtl() else Qt.LeftToRight)

    def _apply_theme(self) -> None:
        self._pal = theme.palette(self.cfg.accent)
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(theme.build_qss(self._pal, self._family))
            app.setFont(theme.app_font(self._family, 10))
        self.update()

    def palette(self) -> dict:
        return self._pal

    def _hline(self):
        from .widgets import hline

        return hline()

    def _build_pages(self) -> None:
        while self.stack.count():
            w = self.stack.widget(0)
            self.stack.removeWidget(w)
            w.deleteLater()
        self._pages = {
            "store": StorePage(self.context),
            "detail": DetailPage(self.context),
            "library": LibraryPage(self.context),
            "friends": FriendsPage(self.context),
            "shop": ShopPage(self.context),
            "minecraft": MinecraftPage(self.context),
            "account": AccountPage(self.context),
            "settings": SettingsPage(self.context),
        }
        for key, page in self._pages.items():
            self.stack.addWidget(page)

    def reload_language(self) -> None:
        i18n.set_language(self.cfg.language)
        self._apply_direction()
        self.topbar.set_placeholder()
        self._build_pages()
        self.navigate(self._current_key)
        self.toast(i18n.t("settings.saved"))

    @property
    def _current_key(self) -> str:
        w = self.stack.currentWidget()
        for k, p in self._pages.items():
            if p is w:
                return k
        return "store"

    def navigate(self, key: str) -> None:
        if key not in self._pages:
            key = "store"
        page = self._pages[key]
        self.stack.setCurrentWidget(page)
        self.dock.set_active(key)
        if hasattr(page, "refresh"):
            try:
                page.refresh()
            except Exception as exc:
                self.toast(i18n.t("common.error", err=str(exc)))

    def open_detail(self, listing_id: int) -> None:
        page = self._pages["detail"]
        self.stack.setCurrentWidget(page)
        self.dock.set_active("")
        page.open(int(listing_id))

    def _search(self, query: str) -> None:
        page = self._pages["store"]
        self.stack.setCurrentWidget(page)
        self.dock.set_active("store")
        page.search(query, reset=True)

    def toast(self, text: str) -> None:
        if not text:
            return
        self.toast_label.show_message(text)

    def _load_cached_user(self) -> None:
        cached = local_store.cache_read("user.json")
        if cached:
            try:
                self.context.user = UserInfo.from_json(json.loads(cached))
            except ValueError:
                pass

    def _fetch_me(self) -> None:
        api = self.context.api

        def done(user: Optional[UserInfo]) -> None:
            if user is None:
                return
            self.context.user = user
            self.topbar.account_btn.setText(user.name)
            local_store.cache_write("user.json", json.dumps({"id": user.id, "username": user.username, "display_name": user.display_name, "email": user.email, "level": user.level, "is_pro": user.is_pro, "public_id": user.public_id}, ensure_ascii=False))

        run_async(lambda: api.me(), done, lambda e: None)

    def _check_online(self) -> None:
        api = self.context.api

        def done(ok: bool) -> None:
            self.context.offline = not ok
            if ok:
                self.topbar.search.setEnabled(True)
            else:
                self.toast(i18n.t("top.offline"))

        run_async(api.ping, done, lambda e: None)

    def _handle_login_url(self, url: str) -> None:
        rest = url.strip().removeprefix("ritro://")
        path, _, query = rest.partition("?")
        token, cookie = "", ""
        for pair in query.split("&"):
            if "=" in pair:
                k, v = pair.split("=", 1)
                if k in ("token", "t"):
                    token = v
                elif k in ("cookie", "c"):
                    cookie = v
        if path.startswith("login") or path.startswith("auth"):
            if token or cookie:
                self.cfg.token = token
                self.cfg.cookie = cookie
                self.cfg.username = ""
                self.context.save()
                self.toast("ورود از طریق ritro:// انجام شد.")

    def _check_update(self) -> None:
        def done(rel) -> None:
            if not rel:
                return
            self.toast(i18n.t("common.update_available", v=rel.get("version") or rel.get("tag")))
            btn = button(i18n.t("common.update_install"), primary=True)
            btn.clicked.connect(lambda: self._install_update(rel.get("asset_url") or ""))
            self.topbar.layout().insertWidget(2, btn)
            self._update_btn = btn

        run_async(lambda: updater.check_latest(APP_VERSION), done, lambda e: None)

    def _install_update(self, asset_url: str) -> None:
        run_async(lambda: updater.download_and_run(asset_url), lambda msg: self.toast(str(msg)), lambda e: self.toast(i18n.t("common.error", err=e)))

    def closeEvent(self, event) -> None:
        self.downloads.persist(local_store.save_queue)
        try:
            page = self._pages.get("friends")
            if page is not None:
                page.lan.stop()
                if page.voice is not None:
                    page.voice.stop()
        except Exception:
            pass
        super().closeEvent(event)
