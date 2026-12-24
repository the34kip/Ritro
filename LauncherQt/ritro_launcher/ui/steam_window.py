from __future__ import annotations
from PySide6.QtWidgets import QApplication
from .main_window import MainWindow as _BaseWindow
from .steam_chrome import Dock as SteamDock, TopBar as SteamTopBar, extra_qss
from . import theme
DOCK_KEYS = ("store", "library", "friends", "shop", "minecraft", "account", "settings")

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
        from .pages import steam_game, steam_library
        for key, cls in (("library", steam_library.LibraryPage), ("game", steam_game.GamePage)):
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
