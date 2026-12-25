from __future__ import annotations
from PySide6.QtWidgets import QApplication, QFrame, QHBoxLayout, QVBoxLayout, QWidget

from .. import i18n, store as local_store
from ..downloader import STATE_RUNNING, human_size
from .main_window import MainWindow as _BaseWindow
from .steam_chrome import Dock as SteamDock, TopBar as _SteamTopBar, extra_qss
from . import theme
from .widgets import button, label
from .pages import steam_library as _sl

DOCK_KEYS = ("store", "library", "friends", "shop", "minecraft", "account", "settings")


class SteamTopBar(_SteamTopBar):
    """TopBar + Steam's username tab at the end of the big tab row (STORE LIBRARY ... USER)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._user_name = ""
        self.user_tab = None
        nav = self.findChild(QFrame, "steamNavBar")
        lay = nav.layout() if nav is not None else None
        try:
            self.user_tab = _sl.SteamsTabButton(i18n.t("nav.account")) if hasattr(_sl, "SteamsTabButton") else None
        except Exception:
            self.user_tab = None
        if self.user_tab is None:
            from .steam_ui import SteamTabButton
            self.user_tab = SteamTabButton(i18n.t("nav.account"))
        self.user_tab.clicked.connect(self.account_clicked.emit)
        if lay is not None:
            lay.insertWidget(max(0, lay.count() - 1), self.user_tab)
        self._refresh_user_tab()

    def _refresh_user_tab(self) -> None:
        if getattr(self, "user_tab", None) is None:
            return
        text = (getattr(self, "_user_name", "") or "").strip() or i18n.t("nav.account")
        if len(text) > 18:
            text = text[:17] + "…"
        self.user_tab.setText(text)

    def set_user(self, name: str) -> None:
        super().set_user(name)
        self._user_name = (name or "").strip()
        self._refresh_user_tab()

    def retranslate(self) -> None:
        super().retranslate()
        self._refresh_user_tab()

    def set_active(self, key: str) -> None:
        super().set_active(key)
        if getattr(self, "user_tab", None) is not None:
            self.user_tab.setActive(key == "account")


class SteamLibraryPage(_sl.LibraryPage):
    """LibraryPage + Steam's grid toolbar (All Games (N) / SORT BY) and Downloads stats strip."""

    TEXT = {
        "fa": {"sort": "مرتب سازی", "alpha": "الفیا", "recent": "آخرین بازی", "net": "شبکه", "total": "حجم", "queue": "در صف دانلود"},
        "en": {"sort": "SORT BY", "alpha": "Alphabetical", "recent": "Recent", "net": "NETWORK", "total": "TOTAL SIZE", "queue": "Up Next"},
        "ru": {"sort": "СОРТИРОВКА", "alpha": "По алфавиту", "recent": "Последние", "net": "СЕТЬ", "total": "РАЗМЕР", "queue": "В ОЧЕРЕДИ"},
    }

    def __init__(self, ctx, parent=None):
        self._sort = "alpha"
        super().__init__(ctx, parent)

    def _t(self) -> dict:
        lang = i18n.get_language()
        return self.TEXT.get(lang, self.TEXT["fa"])

    def _sorted(self, items: list) -> list:
        if self._sort != "alpha":
            return list(items)
        return sorted(items, key=lambda it: str(it.get("title") or it.get("slug") or "").lower())

    def _toolbar(self, count: int) -> QWidget:
        t = self._t()
        row = QWidget()
        hl = QHBoxLayout(row)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(10)
        hl.addWidget(label(f"{_sl.tr('library.all_games')} ({count})", "h2", wrap=False))
        hl.addStretch(1)
        hl.addWidget(label(t["sort"], "faint", wrap=False))
        sort_btn = button(t["alpha"] if self._sort == "alpha" else t["recent"])
        sort_btn.setObjectName("librarySort")
        sort_btn.clicked.connect(lambda _=False: self._toggle_sort())
        hl.addWidget(sort_btn)
        return row

    def _toggle_sort(self) -> None:
        self._sort = "recent" if self._sort == "alpha" else "alpha"
        self._render()

    def _render_home(self) -> None:
        if not self.installed:
            self._empty(i18n.t("library.empty_installed"), i18n.t("library.scan_short"), lambda: self.scan_system(), i18n.t("nav.store"), lambda: self.ctx.navigate("store"))
            return
        records = local_store.load_playtime()
        ordered = sorted(self.installed, key=lambda it: self._last_played(it, records), reverse=True)
        shelf: list[dict] = []
        for it in ordered[:8]:
            title = str(it.get("title") or it.get("slug") or "Game")
            appid = int(it.get("steam_appid") or 0)
            cover = self._cover_for(it)
            urls: list[str] = []
            if appid:
                urls.extend(_sl.steam_hero_urls(appid))
            if cover:
                urls.append(self.ctx.api.abs(cover))
            urls.extend(_sl.steam_art_urls(appid))
            pt = self._playtime(it)
            sub_bits = [b for b in [str(it.get("version") or ""), pt] if b]
            shelf.append({"item": it, "urls": urls, "key": f"home:{appid}:{it.get('slug') or title}", "title": title, "subtitle": " · ".join(sub_bits)})
        sh = _sl.SteamShelf(_sl.tr("library.recent"), _sl.tr("library.recent_sub"), shelf, self.ctx.covers)
        sh.card_clicked.connect(lambda item: self.ctx.open_game(_sl.installed_key(item)))
        self.body.addWidget(sh)
        self.body.addSpacing(8)
        cards = []
        for it in self._sorted(ordered):
            title = str(it.get("title") or it.get("slug") or "Game")
            if self._filter_text and self._filter_text not in title.lower():
                continue
            cards.append(self._card_for(it))
        if cards:
            self.body.addWidget(self._toolbar(len(cards)))
            grid = _sl.SteamCardGrid(self.ctx.covers, self.ctx.api.base)
            grid.card_clicked.connect(self._open_card)
            grid.set_cards(cards, self._cols())
            self.body.addWidget(grid)

    def _render_installed(self) -> None:
        if not self.installed:
            self._empty(i18n.t("library.empty_installed"), i18n.t("library.scan_short"), lambda: self.scan_system(), i18n.t("nav.store"), lambda: self.ctx.navigate("store"))
            return
        cards = []
        for it in self._sorted(self.installed):
            title = str(it.get("title") or it.get("slug") or "Game")
            if self._filter_text and self._filter_text not in title.lower():
                continue
            cards.append(self._card_for(it))
        if not cards:
            self._empty(i18n.t("store.empty"))
            return
        self.body.addWidget(self._toolbar(len(cards)))
        grid = _sl.SteamCardGrid(self.ctx.covers, self.ctx.api.base)
        grid.card_clicked.connect(self._open_card)
        grid.set_cards(cards, self._cols())
        self.body.addWidget(grid)

    def _render_downloads(self) -> None:
        tasks = list(self.ctx.downloads.tasks)
        if tasks:
            t = self._t()
            speed = sum(float(getattr(task.status, "speed", 0) or 0) for task in tasks if task.status.state == STATE_RUNNING)
            done = sum(int(getattr(task.status, "done", 0) or 0) for task in tasks)
            total = sum(int(getattr(task.status, "total", 0) or 0) for task in tasks)
            box = QFrame()
            box.setObjectName("panel")
            bl = QVBoxLayout(box)
            bl.setContentsMargins(16, 12, 16, 12)
            bl.setSpacing(10)
            row = QWidget()
            hl = QHBoxLayout(row)
            hl.setContentsMargins(0, 0, 0, 0)
            hl.setSpacing(28)
            size_text = f"{human_size(done)} / {human_size(total)}" if total else human_size(done)
            for cap, val in ((t["net"], f"{human_size(speed)}/s"), (t["total"], size_text)):
                col = QVBoxLayout()
                col.setSpacing(2)
                col.addWidget(label(cap, "faint", wrap=False))
                col.addWidget(label(val, "title", wrap=False))
                hl.addLayout(col)
            hl.addStretch(1)
            bl.addWidget(row)
            bl.addWidget(label(f"{t['queue']} ({len(tasks)})", "h2", wrap=False))
            self.body.addWidget(box)
        super()._render_downloads()


class MainWindow(_BaseWindow):
    TOPBAR_CLS = SteamTopBar
    DOCK_CLS = SteamDock

    def __init__(self, cfg, login_url: str = ""):
        super().__init__(cfg, login_url)
        self.topbar.navigate.connect(lambda key: self.navigate(key))
        outer = self.centralWidget().layout()
        body_item = outer.takeAt(1)
        body = body_item.layout() if body_item is not None else None
        if body is not None:
            rest = []
            while body.count():
                item = body.takeAt(0)
                w = item.widget()
                if w is not None:
                    rest.append(w)
            if self.stack in rest:
                outer.addWidget(self.stack, 1)
            if self.dock in rest:
                outer.addWidget(self.dock, 0)
            for w in rest:
                if w is not self.stack and w is not self.dock:
                    outer.addWidget(w, 0)
        self._apply_theme()
        self.topbar.set_active("store")

    def _build_pages(self) -> None:
        super()._build_pages()
        from .pages import steam_game
        for key, cls in (("library", SteamLibraryPage), ("game", steam_game.GamePage)):
            old = self._pages.get(key)
            if old is not None:
                sd = getattr(old, "shutdown", None)
                if callable(sd):
                    try:
                        sd()
                    except Exception:
                        pass
                self.stack.removeWidget(old)
                old.deleteLater()
            new = cls(self.context)
            self._pages[key] = new
            self.stack.addWidget(new)

    def _set_page(self, key: str) -> None:
        super()._set_page(key)
        self.topbar.set_active(key if key in DOCK_KEYS or key == "account" else "")

    def _apply_theme(self) -> None:
        super()._apply_theme()
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(theme.build_qss(self._pal, self._family) + extra_qss(self._pal))

    def reload_language(self) -> None:
        super().reload_language()
        self.topbar.retranslate()
        cur = self._current_key
        self.topbar.set_active(cur if cur in DOCK_KEYS or cur == "account" else "")

    def open_detail(self, listing_id: int) -> None:
        super().open_detail(listing_id)
        self.topbar.set_active("")

    def open_game(self, key: str) -> None:
        super().open_game(key)
        self.topbar.set_active("library")
