"""In-game overlay window (Shift+F9 global hotkey on Windows)."""
from __future__ import annotations

import sys
from typing import Optional

from PySide6.QtCore import Qt, QAbstractNativeEventFilter
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget, QPushButton

from . import i18n
from .ui import theme

HOTKEY_ID = 0x5254
MOD_SHIFT = 0x0004
VK_F9 = 0x78


class OverlayWindow(QWidget):
    def __init__(self, palette_getter, parent: Optional[QWidget] = None):
        super().__init__(parent, Qt.Window | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self._palette_getter = palette_getter
        self.setFixedSize(360, 200)
        self.setAttribute(Qt.WA_TranslucentBackground, False)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(8)
        self.title = QLabel(i18n.t("overlay.title"))
        self.title.setFont(theme.app_font(theme.font_family(), 14, True))
        self.game_label = QLabel(i18n.t("overlay.no_game"))
        self.friends_label = QLabel(i18n.t("overlay.friends_online", n=0))
        self.note = QLabel("")
        self.note.setWordWrap(True)
        close_btn = QPushButton(i18n.t("common.close"))
        close_btn.clicked.connect(self.hide)
        for w in (self.title, self.game_label, self.friends_label, self.note, close_btn):
            lay.addWidget(w)
        self.apply_theme()

    def apply_theme(self) -> None:
        p = self._palette_getter()
        self.setStyleSheet(
            f"QWidget {{ background: #0b0b0b; color: {p['text']}; }}"
            f"QLabel {{ background: transparent; }}"
            f"QPushButton {{ background: {p['surface2']}; color: {p['text']}; border: none; padding: 6px 12px; }}"
            f"QPushButton:hover {{ background: {p['hover']}; }}"
        )
        self.title.setStyleSheet(f"color: {p['title']}; font-weight: 700;")

    def set_state(self, game_title: str = "", friends_online: int = 0, note: str = "") -> None:
        self.game_label.setText(game_title or i18n.t("overlay.no_game"))
        self.friends_label.setText(i18n.t("overlay.friends_online", n=friends_online))
        self.note.setText(note)

    def toggle(self) -> None:
        if self.isVisible():
            self.hide()
        else:
            self.apply_theme()
            self.show()
            self.raise_()


class _WinHotkeyFilter(QAbstractNativeEventFilter):
    def __init__(self, callback):
        super().__init__()
        self.callback = callback

    def nativeEventFilter(self, event_type, message):
        try:
            if event_type in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
                import ctypes
                from ctypes import wintypes

                class MSG(ctypes.Structure):
                    _fields_ = [
                        ("hwnd", wintypes.HWND),
                        ("message", wintypes.UINT),
                        ("wParam", wintypes.WPARAM),
                        ("lParam", wintypes.LPARAM),
                        ("time", wintypes.DWORD),
                        ("pt", wintypes.POINT),
                    ]

                ptr = int(message)
                if ptr:
                    m = ctypes.cast(ptr, ctypes.POINTER(MSG)).contents
                    if m.message == 0x0312 and int(m.wParam) == HOTKEY_ID:
                        self.callback()
                        return True, 0
        except Exception:
            pass
        return False, 0


def install_overlay(app: QApplication, palette_getter, main_window: QWidget) -> OverlayWindow:
    """Create the overlay and bind Shift+F9 (global on Windows, in-app fallback)."""
    overlay = OverlayWindow(palette_getter, main_window)
    overlay.hide()
    if sys.platform == "win32":
        try:
            import ctypes

            user32 = ctypes.windll.user32
            user32.RegisterHotKey(None, HOTKEY_ID, MOD_SHIFT, VK_F9)
            filt = _WinHotkeyFilter(overlay.toggle)
            app.installNativeEventFilter(filt)
            overlay._hotkey_filter = filt
        except Exception:
            pass
    try:
        from PySide6.QtGui import QShortcut, QKeySequence

        sc = QShortcut(QKeySequence("Shift+F9"), main_window)
        sc.activated.connect(overlay.toggle)
        overlay._shortcut = sc
    except Exception:
        pass
    return overlay
