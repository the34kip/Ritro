from __future__ import annotations
from PySide6.QtWidgets import QApplication, QFrame
from .. import i18n
from .main_window import MainWindow as _BaseWindow
from .steam_chrome import Dock as SteamDock, TopBar as _SteamTopBar, extra_qss
from .steam_ui import SteamTabButton
from . import theme

DOCK_KEYS = ("store", "library", "friends", "shop", "minecraft", "account", "settings")


_STEAM_PAGES_QSS = """
QFrame#storeSubNav {{ background: {p['surface']}; border-bottom: 1px solid {p['line']}; }}
QPushButton#storeNavBtn {{ background: transparent; color: {p['muted']}; border: none; border-bottom: 2px solid transparent; padding: 6px 10px; font-size: 13px; font-weight: 600; }}
QPushButton#storeNavBtn:hover {{ background: {p['hover']}; color: {p['title']}; }}
QPushButton#storeNavBtn[active="true"] {{ color: {p['title']}; border-bottom: 2px solid {p['accent']}; }}
QPushButton#libraryHomeBtn {{ background: {p['surface2']}; color: {p['title']}; border: none; text-align: left; padding: 10px 12px; font-size: 14px; font-weight: 700; }}
QPushButton#libraryHomeBtn:hover {{ background: {p['hover']}; }}
QPushButton#libraryHomeBtn[active="true"] {{ background: {p['accent']}; color: {p['accent_ink']}; }}
QPushButton#libraryFilterBtn {{ background: {p['surface2']}; color: {p['text']}; border: 1px solid {p['line2']}; text-align: left; padding: 7px 10px; font-size: 12px; font-weight: 600; }}
QPushButton#libraryFilterBtn:hover {{ background: {p['hover']}; color: {p['title']}; }}
QFrame#downloadDeviceBar {{ background: {p['surface2']}; border: 1px solid {p['line2']}; }}
QFrame#downloadStatBox {{ background: transparent; }}
QFrame#skeleton {{ background: {p['surface']}; border: 1px solid {p['line']}; }}
QFrame#skeletonCard {{ background: {p['surface2']}; border: 1px solid {p['line']}; }}
"""


class SteamTopBar(_SteamTopBar):
    """TopBar + Steam's username tab at the end of the big tab row (STORE LIBRARY ... USER)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._user_name = ""
        self.user_tab = SteamTabButton(i18n.t("nav.account"))
        self.user_tab.clicked.connect(self.account_clicked.emit)
        nav = self.findChild(QFrame, "steamNavBar")
        lay = nav.layout() if nav is not None else None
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

    def _page_factories(self) -> dict:
        factories = super()._page_factories()
        from .pages import steam_game, steam_library

        ctx = self.context
        factories["library"] = lambda: steam_library.LibraryPage(ctx)
        factories["game"] = lambda: steam_game.GamePage(ctx)
        return factories

    def _set_page(self, key: str) -> None:
        super()._set_page(key)
        self.topbar.set_active(key if key in DOCK_KEYS or key == "account" else "")

    def _apply_theme(self) -> None:
        super()._apply_theme()
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(theme.build_qss(self._pal, self._family) + extra_qss(self._pal) + _steam_pages_qss(self._pal))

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


# Backwards-compatible name for code/tests written against the pass-3 subclass.
from .pages.steam_library import LibraryPage as SteamLibraryPage  # noqa: E402


def _steam_pages_qss(pal) -> str:
    qss = _STEAM_PAGES_QSS.replace("{{", "{").replace("}}", "}")
    for key, val in pal.items():
        qss = qss.replace("{p[" + repr(key) + "]}", str(val))
    qss = qss.replace("{p[" + repr("line2") + "]}", pal.get("line2", pal.get("line", "#1e1e1e")))
    return qss
