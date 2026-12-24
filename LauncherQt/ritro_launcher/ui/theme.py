"""Site theme for Qt: palette, QSS, fonts and the low-contrast tiled backdrop."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QIcon, QPainter, QPixmap

from .. import config as _config
from .. import paths
from ..config import normalize_accent, parse_hex

# Surfaces (dark OLED black family, square corners, matte)
BG = "#0b0b0b"
SURFACE = "#111111"
SURFACE2 = "#181818"
SURFACE3 = "#202020"
HOVER = "#262626"
LINE = "#1e1e1e"
LINE2 = "#2c2c2c"
TITLE = "#f4f4f4"
TEXT = "#c9c9c9"
MUTED = "#8f8f8f"
FAINT = "#5c5c5c"

# Backdrop tile: small, crisp and low contrast (cat mark on the site's #0b0b0b).
TILE_SIZE = 104
TILE_OPACITY = 0.62

_FAMILY = "Estedad"
# Live accent used by custom-painted widgets (cards, dock, hero).
ACCENT_FALLBACK = _config.DEFAULT_ACCENT


def set_family(name: str) -> None:
    global _FAMILY
    _FAMILY = (name or "Estedad").strip() or "Estedad"


def font_family() -> str:
    return _FAMILY


def set_accent(hex_color: str) -> str:
    global ACCENT_FALLBACK
    ACCENT_FALLBACK = normalize_accent(hex_color)
    return ACCENT_FALLBACK


def palette(accent: str = _config.DEFAULT_ACCENT) -> dict[str, Any]:
    r, g, b = parse_hex(accent)
    lum = 0.299 * r + 0.587 * g + 0.114 * b
    ink = "#000000" if lum > 150 else "#ffffff"
    return {
        "bg": BG,
        "surface": SURFACE,
        "surface2": SURFACE2,
        "surface3": SURFACE3,
        "hover": HOVER,
        "title": TITLE,
        "text": TEXT,
        "muted": MUTED,
        "faint": FAINT,
        "line": LINE,
        "line2": LINE2,
        "accent": f"#{r:02X}{g:02X}{b:02X}",
        "accent_ink": ink,
        "accent_rgb": (r, g, b),
    }


def load_fonts() -> str:
    """Register Estedad (SIL OFL) and return the family name to use."""
    family = "Estedad"
    for name in ("Estedad-Regular.ttf", "Estedad-Medium.ttf", "Estedad-Bold.ttf"):
        path = paths.asset("fonts", name)
        if path.is_file():
            fid = QFontDatabase.addApplicationFont(str(path))
            if fid >= 0:
                fams = QFontDatabase.applicationFontFamilies(fid)
                if fams:
                    family = fams[0]
    set_family(family)
    return family


def app_font(family: str, size: int = 10, bold: bool = False) -> QFont:
    f = QFont(family, size)
    f.setBold(bold)
    return f


def build_qss(p: dict[str, Any], family: str) -> str:
    return f"""
    * {{
        font-family: "{family}";
        border-radius: 0px;
        outline: none;
    }}
    QMainWindow, QWidget#root {{
        background: {p['bg']};
    }}
    QWidget {{
        color: {p['text']};
        font-size: 13px;
    }}
    QDialog, QDialog#dlg {{
        background: {p['surface']};
        border: 1px solid {p['line2']};
    }}
    QLabel {{
        background: transparent;
    }}
    QLabel#title {{ color: {p['title']}; font-weight: 700; }}
    QLabel#h1 {{ color: {p['title']}; font-weight: 700; font-size: 26px; }}
    QLabel#h2 {{ color: {p['title']}; font-weight: 700; font-size: 17px; }}
    QLabel#h3 {{ color: {p['title']}; font-weight: 700; font-size: 14px; }}
    QLabel#muted {{ color: {p['muted']}; }}
    QLabel#faint {{ color: {p['faint']}; font-size: 12px; }}
    QLabel#eyebrow {{ color: {p['accent']}; font-size: 11px; font-weight: 700; }}
    QLabel#heroTitle {{ color: #ffffff; font-size: 30px; font-weight: 700; }}
    QLabel#chip {{
        background: {p['surface2']};
        color: {p['text']};
        padding: 4px 10px;
        font-size: 11px;
    }}
    QLabel#badge {{
        background: {p['accent']};
        color: {p['accent_ink']};
        padding: 3px 8px;
        font-size: 11px;
        font-weight: 700;
    }}
    QLabel#statValue {{ color: {p['title']}; font-size: 20px; font-weight: 700; }}
    QLabel#statLabel {{ color: {p['muted']}; font-size: 11px; }}
    QLabel#toast {{
        background: {p['surface3']};
        color: {p['title']};
        padding: 12px 22px;
        border: 1px solid {p['line2']};
        border-bottom: 3px solid {p['accent']};
    }}
    QFrame#topbar {{
        background: #0e0e0e;
        border-bottom: 1px solid {p['line']};
    }}
    QFrame#sidebar {{
        background: #0e0e0e;
    }}
    QFrame#panel {{
        background: {p['surface']};
        border: none;
    }}
    QFrame#section {{
        background: {p['surface']};
        border: none;
    }}
    QPushButton {{
        background: {p['surface2']};
        color: {p['text']};
        border: none;
        padding: 8px 14px;
        font-weight: 500;
    }}
    QPushButton:hover {{ background: {p['hover']}; color: {p['title']}; }}
    QPushButton:pressed {{ background: {p['accent']}; color: {p['accent_ink']}; }}
    QPushButton:disabled {{ background: {p['surface']}; color: {p['faint']}; }}
    QPushButton#primary {{
        background: {p['accent']};
        color: {p['accent_ink']};
        font-weight: 700;
        padding: 10px 22px;
    }}
    QPushButton#primary:hover {{ background: #ffffff; color: #000000; }}
    QPushButton#primary:disabled {{ background: {p['surface2']}; color: {p['faint']}; }}
    QPushButton#danger {{ background: #2a1414; color: #ff8a8a; }}
    QPushButton#danger:hover {{ background: #3a1818; color: #ffb0b0; }}
    QPushButton#ghost {{
        background: transparent;
        color: {p['muted']};
        padding: 6px 10px;
    }}
    QPushButton#ghost:hover {{ background: {p['surface2']}; color: {p['title']}; }}
    QPushButton#chip {{
        background: {p['surface2']};
        color: {p['text']};
        padding: 6px 14px;
    }}
    QPushButton#chip:hover {{ background: {p['hover']}; color: {p['title']}; }}
    QPushButton#chip[active="true"] {{
        background: {p['accent']};
        color: {p['accent_ink']};
        font-weight: 700;
    }}
    QPushButton#account {{
        background: {p['surface2']};
        color: {p['title']};
        padding: 6px 12px;
        text-align: center;
    }}
    QPushButton#account:hover {{ background: {p['hover']}; }}
    QPushButton#select {{
        background: {p['surface2']};
        color: {p['title']};
        padding: 8px 12px;
    }}
    QPushButton#select:hover {{ background: {p['hover']}; }}
    QLineEdit, QTextEdit, QPlainTextEdit, QTextBrowser, QComboBox, QSpinBox {{
        background: {p['surface2']};
        color: {p['title']};
        border: 1px solid transparent;
        border-bottom: 1px solid {p['line2']};
        padding: 8px 10px;
        selection-background-color: {p['accent']};
        selection-color: {p['accent_ink']};
    }}
    QLineEdit:hover, QTextEdit:hover {{ border-bottom: 1px solid {p['faint']}; }}
    QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QSpinBox:focus {{
        border-bottom: 1px solid {p['accent']};
    }}
    QLineEdit#search {{
        background: {p['surface2']};
        padding: 8px 10px;
        border-bottom: 1px solid transparent;
    }}
    QLineEdit#search:focus {{ border-bottom: 1px solid {p['accent']}; }}
    QComboBox::drop-down {{ border: none; width: 26px; }}
    QComboBox QAbstractItemView {{
        background: {p['surface']};
        color: {p['text']};
        border: 1px solid {p['line2']};
        selection-background-color: {p['accent']};
        selection-color: {p['accent_ink']};
    }}
    QMenu {{
        background: {p['surface']};
        color: {p['text']};
        border: 1px solid {p['line2']};
        padding: 4px;
    }}
    QMenu::item {{ padding: 8px 18px; }}
    QMenu::item:selected {{ background: {p['hover']}; color: {p['title']}; }}
    QMenu::item:checked {{ color: {p['accent']}; }}
    QToolTip {{
        background: {p['surface3']};
        color: {p['title']};
        border: 1px solid {p['line2']};
        padding: 5px 8px;
    }}
    QCheckBox {{ color: {p['text']}; spacing: 10px; }}
    QCheckBox::indicator {{
        width: 16px;
        height: 16px;
        background: {p['surface2']};
        border: 1px solid {p['line2']};
    }}
    QCheckBox::indicator:hover {{ border: 1px solid {p['muted']}; }}
    QCheckBox::indicator:checked {{
        background: {p['accent']};
        border: 1px solid {p['accent']};
    }}
    QScrollArea, QScrollArea > QWidget, QScrollArea > QWidget > QWidget {{ background: transparent; border: none; }}
    QScrollBar:vertical {{ background: transparent; width: 8px; margin: 0; }}
    QScrollBar::handle:vertical {{ background: {p['line2']}; min-height: 36px; }}
    QScrollBar::handle:vertical:hover {{ background: {p['faint']}; }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; width: 0; }}
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
    QScrollBar:horizontal {{ background: transparent; height: 8px; margin: 0; }}
    QScrollBar::handle:horizontal {{ background: {p['line2']}; min-width: 36px; }}
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; height: 0; }}
    QProgressBar {{
        background: {p['surface2']};
        border: none;
        height: 6px;
        text-align: center;
    }}
    QProgressBar::chunk {{ background: {p['accent']}; }}
    QTabWidget::pane {{ border: none; }}
    QListWidget, QTreeWidget {{
        background: {p['surface']};
        color: {p['text']};
        border: none;
    }}
    QListWidget::item {{ padding: 8px; }}
    QListWidget::item:selected {{ background: {p['hover']}; color: {p['title']}; }}
    """


class Backdrop:
    """Paints the site's #0b0b0b background with the small, low-contrast cat tile."""

    def __init__(self) -> None:
        self.tile: QPixmap | None = None
        path = paths.asset("brand", "bg-tile.jpg")
        if path.is_file():
            pm = QPixmap(str(path))
            if not pm.isNull():
                self.tile = pm.scaled(TILE_SIZE, TILE_SIZE, Qt.KeepAspectRatio, Qt.SmoothTransformation)

    def paint(self, widget) -> None:
        painter = QPainter(widget)
        painter.fillRect(widget.rect(), QColor(BG))
        tile = self.tile
        if tile is not None and not tile.isNull():
            painter.setOpacity(TILE_OPACITY)
            size = TILE_SIZE
            w, h = widget.width(), widget.height()
            y = 0
            while y < h:
                x = 0
                while x < w:
                    painter.drawPixmap(x, y, tile)
                    x += size
                y += size
            painter.setOpacity(1.0)
        painter.end()


def app_icon() -> QIcon:
    """Outer window/exe icon only: the cat in the black circle."""
    here = Path(__file__).resolve().parent.parent / "appicon"
    for p in (
        paths.asset("app-icon.png"),
        here / "ritro-icon.png",
        paths.asset("icon.ico"),
        here / "ritro-icon.ico",
    ):
        if p.is_file():
            return QIcon(str(p))
    return QIcon()
