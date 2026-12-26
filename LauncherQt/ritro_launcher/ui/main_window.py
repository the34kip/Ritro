"""Main window: top bar, dock, stacked pages, toast, history, timers, auto-detect and last-page memory."""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication, QHBoxLayout, QMainWindow, QStackedWidget, QVBoxLayout

from .. import APP_NAME, APP_VERSION, i18n, installer, library, ritro_layer, store as local_store, updater
from ..api import ApiClient, friendly_error
from ..config import Config
from ..downloader import (
    STATE_CANCELLED,
    STATE_DONE,
    STATE_EXTRACTING,
    STATE_INSTALLING,
    STATE_PAUSED,
    STATE_QUEUED,
    STATE_RUNNING,
    DownloadManager,
)
from ..models import UserInfo
from . import theme
from .async_util import run_async
from .context import AppContext
from .cover_loader import CoverLoader
from .widgets import BackdropWidget, Dock, Toast, TopBar, fade_in

log = logging.getLogger(__name__)
DOCK_KEYS = ("store", "library", "friends", "shop", "minecraft", "account", "settings")
STATE_FILE = "ui_state.json"
# Pages we are happy to restore on the next start (detail/game need arguments).
RESTORABLE = ("store", "library", "friends", "shop", "minecraft", "account", "settings")


class MainWindow(QMainWindow):
    TOPBAR_CLS = TopBar
    DOCK_CLS = Dock

    def __init__(self, cfg: Config, login_url: str = ""):
        super().__init__()
        self.cfg = cfg
        i18n.set_language(cfg.language)
        self.setWindowTitle(f"{i18n.t('app.title')} {APP_VERSION}")
        self.resize(1360, 880)
        self.setMinimumSize(1100, 720)
        self._family = theme.load_fonts()
        theme.set_family(self._family)
        app = QApplication.instance()
        if app is not None:
            app.setFont(theme.app_font(self._family, 10))
        self._pal = theme.palette(cfg.accent)
        self._backdrop = theme.Backdrop()
        self._apply_direction()

        self.covers = CoverLoader(sgdb_key=cfg.steamgriddb_key)
        self.downloads = DownloadManager(default_connections=getattr(cfg, "download_connections", 4))
        self.api = ApiClient(cfg.base, cfg.cookie, cfg.token)
        self.lan_status = None
        self._pages: dict[str, object] = {}
        self._history: list[str] = ["store"]
        self._hist_idx = 0
        self._auto_scanned = False

        root = BackdropWidget(self._backdrop)
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.topbar = self.TOPBAR_CLS()
        self.topbar.search_submitted.connect(self._search)
        self.topbar.account_clicked.connect(lambda: self.navigate("account"))
        self.topbar.back_clicked.connect(self._go_back)
        self.topbar.forward_clicked.connect(self._go_forward)
        outer.addWidget(self.topbar)

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        self.dock = self.DOCK_CLS()
        self.dock.navigate.connect(lambda key: self.navigate(key))
        self.stack = QStackedWidget()
        body.addWidget(self.dock)
        body.addWidget(self.stack, 1)
        outer.addLayout(body, 1)

        self.context = AppContext(
            cfg,
            self.api,
            self.downloads,
            self.covers,
            self.toast,
            self.navigate,
            self.open_detail,
            self.open_game,
            self._open_downloads,
        )
        self.context.on_auth_change = self._on_auth_change

        self.toast_label = Toast(root)
        self._factories = self._page_factories()
        self._apply_theme()

        self.downloads._on_change = lambda: None
        self.downloads.configure_persistence(local_store.save_queue, local_store.save_jobs)
        self.downloads.finalizer = self._finalize_install_job
        self.downloads.restore_from_queue(local_store.load_queue(), local_store.load_jobs())
        QTimer.singleShot(400, self._resume_downloads)

        self._offline_timer = QTimer(self)
        self._offline_timer.setInterval(30000)
        self._offline_timer.timeout.connect(self._check_online)
        self._offline_timer.start()

        self._running_timer = QTimer(self)
        self._running_timer.setInterval(1500)
        self._running_timer.timeout.connect(self._tick_running)
        self._running_timer.start()

        self._load_cached_user()
        if login_url:
            self._handle_login_url(login_url)
        if self.context.logged_in:
            self._fetch_me()
            self.topbar.set_user(self.cfg.username or i18n.t("nav.account"))
        # Build + show the first page first so the window paints immediately; network work follows.
        self.navigate(self._restore_page(), push=False)
        QTimer.singleShot(50, self._check_online)
        QTimer.singleShot(900, self._check_update)
        # Auto-detect installed Steam + games in the background without forcing the library page open.
        QTimer.singleShot(400, self._auto_detect)

    # ------------------------------------------------------------ state

    def _restore_page(self) -> str:
        try:
            raw = local_store.cache_read(STATE_FILE)
            if raw:
                page = str(json.loads(raw).get("last_page") or "")
                if page in RESTORABLE and page in self._pages:
                    return page
        except Exception:
            log.debug("ui state read failed", exc_info=True)
        return "store"

    def _save_page(self, key: str) -> None:
        if key not in RESTORABLE:
            return
        try:
            local_store.cache_write(STATE_FILE, json.dumps({"last_page": key}))
        except Exception:
            log.debug("ui state write failed", exc_info=True)

    def _auto_detect(self) -> None:
        if self._auto_scanned:
            return
        self._auto_scanned = True
        try:
            from .pages.steam_library import scan_into_installed
        except Exception:
            return
        download_dir = self.cfg.download_dir

        def done(added: int) -> None:
            page = self._pages.get("library")
            if page is not None and hasattr(page, "refresh"):
                try:
                    page.refresh()
                except Exception:
                    log.debug("library refresh after scan failed", exc_info=True)
            if added:
                self.toast(i18n.t("library.scan_done", n=int(added)))

        run_async(lambda: scan_into_installed(download_dir), done, lambda e: log.debug("auto scan failed: %s", e))

    # ------------------------------------------------------------ downloads pipeline

    def _open_downloads(self) -> None:
        self.navigate("library")
        page = self._pages.get("library")
        set_tab = getattr(page, "set_tab", None)
        if callable(set_tab):
            try:
                set_tab("downloading")
            except Exception:
                pass

    def _resume_downloads(self) -> None:
        try:
            self.downloads.resume_interrupted(self.cfg.parallel_downloads)
        except Exception:
            log.debug("resume downloads failed", exc_info=True)

    def _finalize_install_job(self, job, tasks) -> dict:
        """Runs on the download worker thread: unpack, Ritro layer, register, launch."""
        cfg = self.cfg
        result = installer.finish_install_job(job)
        mode = str(job.mode or "game")
        path = str(result.get("path") or "")
        exe = str(result.get("exe") or "")
        item = {
            "id": int(job.listing_id or 0),
            "slug": job.slug,
            "title": job.title,
            "kind_label": job.kind_label,
            "path": path,
            "file": "",
            "version": job.version,
            "crack": "",
            "kind": job.kind or "game",
            "backup": str(result.get("backup") or ""),
            "steam_appid": int(job.steam_appid or 0),
            "source": "steam" if mode == "steam" else "launcher",
        }
        if exe and path:
            try:
                item["file"] = os.path.relpath(exe, path).replace("\\", "/")
            except ValueError:
                item["file"] = exe
        if mode in ("game", "steam") and path:
            if getattr(cfg, "ritro_layer_enabled", True):
                try:
                    layer = ritro_layer.apply_after_install(
                        item,
                        api=self.context.api,
                        cfg=cfg,
                        user=self.context.user,
                        auto_farsi_saz=bool(getattr(cfg, "auto_farsi_saz", True)),
                        download_dir=cfg.download_dir,
                    )
                    result["layer"] = layer.to_dict()
                    if layer.message:
                        result["message"] = (str(result.get("message") or "") + " " + layer.message).strip()
                except Exception as exc:
                    result["layer_warning"] = str(exc)
            try:
                installed = local_store.load_installed()
                key = "path:" + path.replace("\\", "/").lower()
                installed = [
                    it for it in installed
                    if ("path:" + str(it.get("path") or "").replace("\\", "/").lower()) != key
                ]
                installed.append(item)
                local_store.save_installed(installed)
            except Exception as exc:
                result["install_record_error"] = str(exc)
        if mode == "game" and job.auto_launch and path:
            launch_exe = exe or str(library.find_launch_exe(path, str(item.get("file") or ""), job.title) or "")
            if launch_exe:
                try:
                    if getattr(cfg, "ritro_layer_enabled", True):
                        try:
                            ritro_layer.prepare_for_launch(
                                item, profile=ritro_layer.profile_for(self.context.user, cfg.username)
                            )
                        except Exception:
                            pass
                    game = library.launch(Path(launch_exe), job.title, int(job.steam_appid or 0))
                    result["_launched"] = game
                    result["_item"] = item
                except OSError as exc:
                    result["launch_error"] = str(exc)
        return result

    def _drain_job_events(self) -> None:
        try:
            events = self.downloads.pop_events()
        except Exception:
            events = []
        for ev in events:
            kind = ev.get("kind")
            res = ev.get("result") or {}
            if kind == "done":
                msg = str(res.get("message") or "")
                if msg:
                    self.toast(msg)
                launched = res.get("_launched")
                if launched is not None:
                    item = res.get("_item") or {}
                    self.context.running.append({"game": launched, "item": item})
                    if self.context.logged_in:
                        api = self.context.api
                        title = str(item.get("title") or ev.get("title") or "")
                        appid = int(item.get("steam_appid") or 0)
                        slug = str(item.get("slug") or "")
                        run_async(
                            lambda a=api, t=title, ap=appid, sl=slug: a.set_presence("playing", t, ap, sl),
                            lambda _r: None,
                            lambda _e: None,
                        )
                try:
                    self.context.sync_launcher_library()
                except Exception:
                    pass
                page = self._pages.get("library")
                refresh = getattr(page, "refresh", None)
                if callable(refresh):
                    try:
                        refresh()
                    except Exception:
                        pass
            elif kind == "failed":
                self.toast(i18n.t("common.error", err=str(ev.get("error") or "")))

    # ------------------------------------------------------------ theme / direction

    def _apply_direction(self) -> None:
        app = QApplication.instance()
        if app is not None:
            app.setLayoutDirection(Qt.RightToLeft if i18n.is_rtl() else Qt.LeftToRight)

    def _apply_theme(self) -> None:
        self._pal = theme.palette(self.cfg.accent)
        theme.set_accent(self.cfg.accent)
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(theme.build_qss(self._pal, self._family))
            app.setFont(theme.app_font(self._family, 10))
        self.topbar.set_accent(self._pal["accent"], self._pal["accent_ink"])
        self.update()

    def palette(self) -> dict:
        return self._pal

    # ------------------------------------------------------------ pages / navigation

    def _page_factories(self) -> dict[str, object]:
        """Create page widgets lazily on first visit: only the start page is built at launch."""
        from .pages.account import AccountPage
        from .pages.detail import DetailPage
        from .pages.friends import FriendsPage
        from .pages.game import GamePage
        from .pages.library import LibraryPage
        from .pages.minecraft import MinecraftPage
        from .pages.settings import SettingsPage
        from .pages.shop import ShopPage
        from .pages.store import StorePage

        ctx = self.context
        return {
            "store": lambda: StorePage(ctx),
            "detail": lambda: DetailPage(ctx),
            "library": lambda: LibraryPage(ctx),
            "game": lambda: GamePage(ctx),
            "friends": lambda: FriendsPage(ctx),
            "shop": lambda: ShopPage(ctx),
            "minecraft": lambda: MinecraftPage(ctx),
            "account": lambda: AccountPage(ctx),
            "settings": lambda: SettingsPage(ctx),
        }

    def _ensure_page(self, key: str):
        page = self._pages.get(key)
        if page is not None:
            return page
        if key not in self._factories:
            key = "store"
        page = self._factories[key]()
        self._pages[key] = page
        self.stack.addWidget(page)
        return page

    def _build_pages(self) -> None:
        # Rebuild only the pages that were actually built (used after a language/theme change).
        for page in list(self._pages.values()):
            shutdown = getattr(page, "shutdown", None)
            if callable(shutdown):
                try:
                    shutdown()
                except Exception:
                    pass
        while self.stack.count():
            w = self.stack.widget(0)
            self.stack.removeWidget(w)
            w.deleteLater()
        self._pages = {}

    def reload_language(self) -> None:
        i18n.set_language(self.cfg.language)
        self._apply_direction()
        self._apply_theme()
        self.topbar.set_placeholder()
        self.dock.retranslate()
        current = self._current_key
        self._build_pages()
        self._show(current)
        self.toast(i18n.t("settings.saved"))

    @property
    def _current_key(self) -> str:
        w = self.stack.currentWidget()
        for k, p in self._pages.items():
            if p is w:
                return k
        return "store"

    def _set_page(self, key: str) -> None:
        if key not in self._factories:
            key = "store"
        page = self._ensure_page(key)
        changed = self.stack.currentWidget() is not page
        self.stack.setCurrentWidget(page)
        self.dock.set_active(key if key in DOCK_KEYS else "")
        self._update_nav_buttons()
        if changed:
            try:
                fade_in(page, theme.DUR_REVEAL)
            except Exception:
                pass

    def _show(self, key: str) -> None:
        self._set_page(key)
        page = self._ensure_page(key)
        if page is not None and hasattr(page, "refresh"):
            try:
                page.refresh()
            except Exception as exc:
                log.warning("refresh %s failed: %s", key, exc)
                self.toast(friendly_error(exc))

    def _push_history(self, key: str) -> None:
        if self._history and self._history[self._hist_idx] == key:
            return
        self._history = self._history[: self._hist_idx + 1]
        self._history.append(key)
        self._hist_idx = len(self._history) - 1
        if len(self._history) > 50:
            self._history = self._history[-50:]
            self._hist_idx = len(self._history) - 1
        self._update_nav_buttons()

    def navigate(self, key: str, push: bool = True) -> None:
        if key not in self._factories:
            key = "store"
        self._show(key)
        if push:
            self._push_history(key)
        self._save_page(key)

    def _go_back(self) -> None:
        if self._hist_idx > 0:
            self._hist_idx -= 1
            self._show(self._history[self._hist_idx])

    def _go_forward(self) -> None:
        if self._hist_idx < len(self._history) - 1:
            self._hist_idx += 1
            self._show(self._history[self._hist_idx])

    def _update_nav_buttons(self) -> None:
        self.topbar.set_nav_state(self._hist_idx > 0, self._hist_idx < len(self._history) - 1)

    def open_detail(self, listing_id: int) -> None:
        page = self._ensure_page("detail")
        self.stack.setCurrentWidget(page)
        self.dock.set_active("")
        page.open(int(listing_id))
        self._push_history("detail")
        self._update_nav_buttons()

    def open_game(self, key: str) -> None:
        page = self._ensure_page("game")
        self.stack.setCurrentWidget(page)
        self.dock.set_active("library")
        page.open(key)
        self._push_history("game")
        self._update_nav_buttons()

    def _search(self, query: str) -> None:
        self._set_page("store")
        self._push_history("store")
        self._pages["store"].submit_search(query)

    # ------------------------------------------------------------ toast / user

    def toast(self, text: str) -> None:
        if text and hasattr(self, "toast_label"):
            self.toast_label.show_message(text)

    def _load_cached_user(self) -> None:
        cached = local_store.cache_read("user.json")
        if cached:
            try:
                self.context.user = UserInfo.from_json(json.loads(cached))
                self.topbar.set_user(self.context.user.name)
            except ValueError:
                pass

    def _fetch_me(self) -> None:
        api = self.context.api

        def done(user: Optional[UserInfo]) -> None:
            if user is None:
                return
            self.context.user = user
            self.topbar.set_user(user.name)
            local_store.cache_write(
                "user.json",
                json.dumps(
                    {
                        "id": user.id, "username": user.username, "display_name": user.display_name,
                        "email": user.email, "level": user.level, "is_pro": user.is_pro, "public_id": user.public_id,
                    },
                    ensure_ascii=False,
                ),
            )
            self._on_auth_change()

        run_async(lambda: api.me(), done, lambda e: None)

    def _on_auth_change(self) -> None:
        if self.context.logged_in:
            if self.context.user is not None:
                self.topbar.set_user(self.context.user.name)
            elif self.cfg.username:
                self.topbar.set_user(self.cfg.username)
            if self.context.user is None:
                self._fetch_me()
        else:
            self.topbar.set_user("")

    # ------------------------------------------------------------ timers

    def _check_online(self) -> None:
        api = self.context.api

        def done(ok: bool) -> None:
            was_offline = self.context.offline
            self.context.offline = not ok
            if ok:
                self.topbar.search.setEnabled(True)
            else:
                if not was_offline:
                    self.toast(i18n.t("top.offline"))
                self.topbar.search.setEnabled(False)

        run_async(api.ping, done, lambda e: None)

    def _tick_running(self) -> None:
        self._drain_job_events()
        changed = False
        still: list[dict] = []
        for r in list(self.context.running):
            game = r.get("game")
            if game is not None and game.running():
                still.append(r)
                continue
            changed = True
            try:
                records = local_store.load_playtime()
                local_store.add_playtime(records, game.exe, game.title, game.elapsed())
                local_store.save_playtime(records)
            except Exception:
                pass
            if self.context.logged_in:
                api = self.context.api
                run_async(lambda a=api: a.set_presence("online"), lambda _r: None, lambda _e: None)
                try:
                    item = r.get("item") or {}
                    appid = int(getattr(game, "appid", 0) or item.get("steam_appid") or 0)
                    gpath = str(item.get("path") or getattr(game, "exe", "") or "")
                    gtitle = str(item.get("title") or getattr(game, "title", "") or "")
                    if gpath and str(item.get("source") or "") != "steam":
                        run_async(
                            lambda a=api, gp=gpath, ap=appid, t=gtitle: ritro_layer.sync_achievements_for(a, gp, ap, t),
                            lambda _r: None,
                            lambda _e: None,
                        )
                except Exception:
                    pass
        if changed:
            self.context.running = still
            for key in ("game", "library"):
                page = self._pages.get(key)
                tick = getattr(page, "on_running_tick", None)
                if callable(tick):
                    try:
                        tick()
                    except Exception:
                        pass
        # Dock download pill
        active = [t for t in self.downloads.tasks if getattr(t.status, "state", "") in (STATE_QUEUED, STATE_RUNNING, STATE_EXTRACTING, STATE_INSTALLING)]
        pct = 0
        if active:
            t0 = active[0]
            st = t0.status
            pct = int(100 * st.done / st.total) if getattr(st, "total", 0) else 0
        self.dock.set_download_status(len(active), max(0, min(100, pct)))

    # ------------------------------------------------------------ deep link / updates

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
            self.topbar.add_update_button(
                i18n.t("common.update_install"),
                lambda: self._install_update(rel.get("asset_url") or ""),
            )

        run_async(lambda: updater.check_latest(APP_VERSION), done, lambda e: None)

    def _install_update(self, asset_url: str) -> None:
        run_async(
            lambda: updater.download_and_run(asset_url),
            lambda msg: self.toast(str(msg)),
            lambda e: self.toast(friendly_error(e)),
        )

    def closeEvent(self, event) -> None:
        self._save_page(self._current_key)
        self.downloads.persist_now()
        for page in self._pages.values():
            shutdown = getattr(page, "shutdown", None)
            if callable(shutdown):
                try:
                    shutdown()
                except Exception:
                    pass
        super().closeEvent(event)
