"""Steam desktop shell on Ritro theme. Metrics from SteamTracking steamui/css/ui.css."""
from __future__ import annotations
from typing import Callable, Optional
from PySide6.QtCore import QPoint, QSize, Qt, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLineEdit, QMenu, QPushButton, QVBoxLayout, QWidget
from .. import APP_VERSION, i18n, paths
from . import theme
from .widgets import avatar_pixmap, button, icon_button, label

STEAM_TOP_MENU_H = 32
STEAM_NAV_TAB_H = 64
STEAM_LIBRARY_SIDEBAR_W = 320
STEAM_LIBRARY_GAP = 12
STEAM_LIBRARY_MIN = 168
STEAM_BOTTOM_BAR_H = 40
STEAM_FRIENDS_W = 308
STEAM_CHAT_W = 324

def extra_qss(p: dict) -> str:
    return f"""
    QFrame#steamTopMenu {{ background: #0e0e0e; }}
    QFrame#steamNavBar {{ background: #0e0e0e; border-bottom: 1px solid {p['line']}; }}
    QPushButton#steamMenuBtn {{ background: transparent; color: {p['muted']}; padding: 2px 8px; font-size: 12px; font-weight: 500; }}
    QPushButton#steamMenuBtn:hover {{ background: {p['surface2']}; color: {p['title']}; }}
    QPushButton#navTab {{ background: transparent; color: {p['muted']}; font-size: 20px; font-weight: 700; letter-spacing: 3px; padding: 0 16px; border: none; border-bottom: 4px solid transparent; }}
    QPushButton#navTab:hover {{ color: {p['title']}; background: {p['surface']}; }}
    QPushButton#navTab[active="true"] {{ color: {p['title']}; border-bottom: 4px solid {p['accent']}; }}
    QFrame#steamBottomBar {{ background: #0e0e0e; border-top: 1px solid {p['line']}; }}
    QPushButton#steamBottomBtn {{ background: transparent; color: {p['muted']}; padding: 4px 14px; font-size: 12px; font-weight: 500; text-align: left; }}
    QPushButton#steamBottomBtn:hover {{ background: {p['surface2']}; color: {p['title']}; }}
    QPushButton#steamBottomBtn[active="true"] {{ color: {p['title']}; }}
    QFrame#librarySidebar {{ background: #101010; border: none; border-right: 1px solid {p['line']}; }}
    QLineEdit#librarySearch {{ background: {p['surface2']}; padding: 8px 10px; border-bottom: 1px solid transparent; }}
    QLineEdit#librarySearch:focus {{ border-bottom: 1px solid {p['accent']}; }}
    QPushButton#libraryCollection {{ background: transparent; color: {p['text']}; text-align: left; padding: 8px 10px; font-size: 13px; }}
    QPushButton#libraryCollection:hover {{ background: {p['surface2']}; color: {p['title']}; }}
    QPushButton#libraryCollection[active="true"] {{ background: {p['surface3']}; color: {p['title']}; font-weight: 700; }}
    QPushButton#libraryGame {{ background: transparent; color: {p['text']}; text-align: left; padding: 6px 10px; font-size: 13px; }}
    QPushButton#libraryGame:hover {{ background: {p['surface2']}; color: {p['title']}; }}
    QFrame#apphubPlayBar {{ background: {p['surface']}; }}
    QPushButton#playButton {{ background: {p['accent']}; color: {p['accent_ink']}; font-size: 17px; font-weight: 700; padding: 0 44px; min-height: 52px; }}
    QPushButton#playButton:hover {{ background: #ffffff; color: #000000; }}
    QPushButton#playButton:disabled {{ background: {p['surface2']}; color: {p['faint']}; }}
    """

class TopBar(QFrame):
    search_submitted = Signal(str)
    account_clicked = Signal()
    back_clicked = Signal()
    forward_clicked = Signal()
    navigate = Signal(str)
    TABS = (("store", "nav.store"), ("library", "nav.library"), ("friends", "nav.friends"), ("shop", "nav.shop"))

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setObjectName("topbar")
        self.setAttribute(Qt.WA_StyledBackground, True)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        self._accent = theme.ACCENT_FALLBACK
        self._ink = "#000000"
        menu = QFrame()
        menu.setObjectName("steamTopMenu")
        menu.setAttribute(Qt.WA_StyledBackground, True)
        menu.setFixedHeight(STEAM_TOP_MENU_H)
        m = QHBoxLayout(menu)
        m.setContentsMargins(11, 0, 11, 0)
        m.setSpacing(2)
        self._menu_row = m
        self.brand_btn = QPushButton("RITRO")
        self.brand_btn.setObjectName("steamMenuBtn")
        self.brand_btn.setCursor(Qt.PointingHandCursor)
        self.brand_btn.clicked.connect(self._open_main_menu)
        m.addWidget(self.brand_btn)
        self.view_btn = QPushButton("⋯")
        self.view_btn.setObjectName("steamMenuBtn")
        self.view_btn.setCursor(Qt.PointingHandCursor)
        self.view_btn.clicked.connect(self._open_view_menu)
        m.addWidget(self.view_btn)
        self.friends_menu_btn = QPushButton(i18n.t("nav.friends"))
        self.friends_menu_btn.setObjectName("steamMenuBtn")
        self.friends_menu_btn.setCursor(Qt.PointingHandCursor)
        self.friends_menu_btn.clicked.connect(lambda: self.navigate.emit("friends"))
        m.addWidget(self.friends_menu_btn)
        self.games_btn = QPushButton(i18n.t("nav.library"))
        self.games_btn.setObjectName("steamMenuBtn")
        self.games_btn.setCursor(Qt.PointingHandCursor)
        self.games_btn.clicked.connect(self._open_games_menu)
        m.addWidget(self.games_btn)
        self.help_btn = QPushButton(i18n.t("nav.settings"))
        self.help_btn.setObjectName("steamMenuBtn")
        self.help_btn.setCursor(Qt.PointingHandCursor)
        self.help_btn.clicked.connect(self._open_help_menu)
        m.addWidget(self.help_btn)
        m.addStretch(1)
        self.search = QLineEdit()
        self.search.setObjectName("search")
        self.search.setFixedHeight(24)
        self.search.setPlaceholderText(i18n.t("top.search"))
        self.search.setMinimumWidth(200)
        self.search.setMaximumWidth(300)
        self.search.setClearButtonEnabled(True)
        sp = paths.asset("icons", "search.png")
        if sp.is_file():
            self.search.addAction(QIcon(str(sp)), QLineEdit.LeadingPosition)
        self.search.returnPressed.connect(self._submit_search)
        m.addWidget(self.search)
        self.account_btn = QPushButton(i18n.t("top.login"))
        self.account_btn.setObjectName("account")
        self.account_btn.setCursor(Qt.PointingHandCursor)
        self.account_btn.setMinimumWidth(110)
        self.account_btn.setMaximumWidth(200)
        self.account_btn.setFixedHeight(24)
        self.account_btn.clicked.connect(self.account_clicked.emit)
        m.addWidget(self.account_btn)
        self._update_account(self.account_btn.text())
        root.addWidget(menu)
        nav = QFrame()
        nav.setObjectName("steamNavBar")
        nav.setAttribute(Qt.WA_StyledBackground, True)
        nav.setFixedHeight(STEAM_NAV_TAB_H)
        n = QHBoxLayout(nav)
        n.setContentsMargins(12, 0, 12, 0)
        n.setSpacing(0)
        self.back_btn = icon_button("arrow-left", tip=i18n.t("top.back"), size=30, rtl_flip=True)
        self.back_btn.clicked.connect(self.back_clicked.emit)
        self.back_btn.setEnabled(False)
        self.fwd_btn = icon_button("arrow-right", tip=i18n.t("top.forward"), size=30, rtl_flip=True)
        self.fwd_btn.clicked.connect(self.forward_clicked.emit)
        self.fwd_btn.setEnabled(False)
        n.addWidget(self.back_btn)
        n.addWidget(self.fwd_btn)
        n.addSpacing(10)
        self.tabs: dict[str, QPushButton] = {}
        for key, label_key in self.TABS:
            b = QPushButton(i18n.t(label_key))
            b.setObjectName("navTab")
            b.setProperty("active", "false")
            b.setCursor(Qt.PointingHandCursor)
            b.setFixedHeight(STEAM_NAV_TAB_H - 1)
            b.clicked.connect(lambda _=False, k=key: self.navigate.emit(k))
            n.addWidget(b)
            self.tabs[key] = b
        n.addStretch(1)
        self.account_tab = QPushButton(i18n.t("top.login"))
        self.account_tab.setObjectName("navTab")
        self.account_tab.setProperty("active", "false")
        self.account_tab.setCursor(Qt.PointingHandCursor)
        self.account_tab.setFixedHeight(STEAM_NAV_TAB_H - 1)
        self.account_tab.clicked.connect(self.account_clicked.emit)
        n.addWidget(self.account_tab)
        root.addWidget(nav)

    def _pages(self):
        return [(i18n.t("nav.store"), "store"), (i18n.t("nav.library"), "library"), (i18n.t("nav.friends"), "friends"), (i18n.t("nav.shop"), "shop"), (i18n.t("minecraft.title"), "minecraft"), (i18n.t("nav.account"), "account"), (i18n.t("nav.settings"), "settings")]

    def _popup(self, entries, anchor):
        menu = QMenu(self)
        for text_, cb in entries:
            act = menu.addAction(text_)
            act.triggered.connect(lambda _=False, f=cb: f())
        menu.exec(anchor.mapToGlobal(QPoint(0, anchor.height())))

    def _open_main_menu(self):
        self._popup([(txt, lambda k=key: self.navigate.emit(k)) for txt, key in self._pages()], self.brand_btn)

    def _open_view_menu(self):
        self._popup([(i18n.t("top.back"), lambda: self.back_clicked.emit()), (i18n.t("top.forward"), lambda: self.forward_clicked.emit())], self.view_btn)

    def _open_games_menu(self):
        self._popup([(i18n.t("nav.library"), lambda: self.navigate.emit("library")), (i18n.t("minecraft.title"), lambda: self.navigate.emit("minecraft"))], self.games_btn)

    def _open_help_menu(self):
        self._popup([(i18n.t("nav.settings"), lambda: self.navigate.emit("settings")), (i18n.t("nav.account"), lambda: self.navigate.emit("account"))], self.help_btn)

    def _submit_search(self):
        self.search_submitted.emit(self.search.text().strip())

    def set_placeholder(self):
        self.search.setPlaceholderText(i18n.t("top.search"))

    def set_active(self, key: str):
        for k, b in self.tabs.items():
            b.setProperty("active", "true" if k == key else "false")
            b.style().unpolish(b)
            b.style().polish(b)
        self.account_tab.setProperty("active", "true" if key == "account" else "false")
        self.account_tab.style().unpolish(self.account_tab)
        self.account_tab.style().polish(self.account_tab)

    def retranslate(self):
        for key, label_key in self.TABS:
            if key in self.tabs:
                self.tabs[key].setText(i18n.t(label_key))
        self.account_tab.setText(self.account_btn.text())

    def set_user(self, name: str):
        text = (name or "").strip() or i18n.t("top.login")
        if len(text) > 18:
            text = text[:17] + "…"
        self.account_btn.setText(text)
        self.account_tab.setText(text)
        self._update_account(text)

    def _update_account(self, text: str):
        self.account_btn.setIcon(QIcon(avatar_pixmap(text, 18, self._accent, self._ink)))
        self.account_btn.setIconSize(QSize(18, 18))

    def set_accent(self, accent: str, ink: str):
        self._accent = accent
        self._ink = ink
        self._update_account(self.account_btn.text())

    def set_nav_state(self, can_back: bool, can_forward: bool):
        self.back_btn.setEnabled(can_back)
        self.fwd_btn.setEnabled(can_forward)

    def add_update_button(self, text: str, cb: Callable[[], None]):
        b = button(text, primary=True)
        b.setFixedHeight(24)
        b.clicked.connect(lambda _=False: cb())
        self._menu_row.insertWidget(self._menu_row.count() - 1, b)
        self._update_btn = b

class Dock(QFrame):
    navigate = Signal(str)
    ITEMS = [("store", "nav.store", "home"), ("library", "nav.library", "library"), ("friends", "nav.friends", "user"), ("shop", "nav.shop", "heart"), ("minecraft", "minecraft.title", "gamepad"), ("account", "nav.account", "shield"), ("settings", "nav.settings", "settings")]

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setObjectName("steamBottomBar")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setFixedHeight(STEAM_BOTTOM_BAR_H)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 0, 8, 0)
        lay.setSpacing(4)
        self.dl_btn = QPushButton(i18n.t("library.tab_downloading"))
        self.dl_btn.setObjectName("steamBottomBtn")
        self.dl_btn.setCursor(Qt.PointingHandCursor)
        self.dl_btn.clicked.connect(lambda: self.navigate.emit("library"))
        lay.addWidget(self.dl_btn)
        self.version_label = label(i18n.t("sidebar.version", v=APP_VERSION), "faint", wrap=False)
        lay.addWidget(self.version_label)
        lay.addStretch(1)
        self.friends_btn = QPushButton(i18n.t("nav.friends") + " · " + i18n.t("friends.chat"))
        self.friends_btn.setObjectName("steamBottomBtn")
        self.friends_btn.setCursor(Qt.PointingHandCursor)
        self.friends_btn.clicked.connect(lambda: self.navigate.emit("friends"))
        lay.addWidget(self.friends_btn)
        self.items = {"library": self.dl_btn, "friends": self.friends_btn}

    def set_active(self, key: str):
        for k, b in self.items.items():
            b.setProperty("active", "true" if k == key else "false")
            b.style().unpolish(b)
            b.style().polish(b)

    def set_download_status(self, active: int, pct: int = 0):
        text = i18n.t("library.tab_downloading")
        if active > 0:
            text = f"{text} — {active}"
            if pct > 0:
                text += f" · {pct}%"
        self.dl_btn.setText(text)

    def retranslate(self):
        self.dl_btn.setText(i18n.t("library.tab_downloading"))
        self.friends_btn.setText(i18n.t("nav.friends") + " · " + i18n.t("friends.chat"))
        self.version_label.setText(i18n.t("sidebar.version", v=APP_VERSION))
