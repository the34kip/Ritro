"""Site theme for Qt: palette, QSS, fonts and the low-contrast tiled backdrop.

Aligned with docs/LAUNCHER-SITE-TOKEN-PARITY-FA.md (site R1 tokens).
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QIcon, QPainter, QPixmap

from .. import config as _config
from .. import paths
from ..config import normalize_accent, parse_hex

# Surfaces — site R1 tokens (OLED black family, square corners, matte)
BG = "#000000"
SURFACE = "#0b0b0b"
SURFACE2 = "#121212"
SURFACE3 = "#121212"
HOVER = "#1c1c1c"
LINE = "#1a1a1a"
LINE2 = "#2c2c2c"
FIELD_LINE = "#2a2a2a"
TITLE = "#ffffff"
TEXT = "#c9c9c9"
MUTED = "#9a9a9a"
FAINT = "#666666"

# Backdrop tile: 128px like the site (SiteBackground / bg-tile), low contrast.
TILE_SIZE = 128
TILE_OPACITY = 0.40

# Motion scale (site R1: press 90 / fast 120 / hover 150 / move 180 / reveal 220 / hover-card 190)
DUR_PRESS = 90
DUR_FAST = 120
DUR_HOVER = 190
DUR_MOVE = 180
DUR_REVEAL = 220

_FAMILY = "Estedad"
# Fallback families: Estedad has no Cyrillic (ru UI) and missing glyphs fall back to a system font.
FALLBACK_FAMILIES = ("Segoe UI", "Tahoma", "Arial", "DejaVu Sans", "Noto Sans Arabic", "Noto Sans")
# Live accent used by custom-painted widgets (cards, dock, hero).
ACCENT_FALLBACK = _config.DEFAULT_ACCENT


def set_family(name: str) -> None:
    global _FAMILY
    _FAMILY = (name or "Estedad").strip() or "Estedad"


def font_family() -> str:
    return _FAMILY


def _base_family(name: str) -> str:
    name = (name or "").strip()
    for suffix in (" Regular", " Medium", " Bold", " SemiBold", " ExtraBold", " Light"):
        if name.endswith(suffix):
            return name[: -len(suffix)].strip()
    return name


def font_families(primary: Optional[str] = None) -> list[str]:
    """Font family list: the loaded family first, then fallbacks that exist on this system."""
    fam = (primary or font_family() or "Estedad").strip() or "Estedad"
    out: list[str] = [fam]
    try:
        available = set(QFontDatabase.families())
    except Exception:
        available = set()
    for fallback in FALLBACK_FAMILIES:
        if fallback in out:
            continue
        if not available or fallback in available:
            out.append(fallback)
    return out


def set_accent(hex_color: str) -> str:
    global ACCENT_FALLBACK
    ACCENT_FALLBACK = normalize_accent(hex_color)
    return ACCENT_FALLBACK


def _channel_lum(c: int) -> float:
    v = c / 255.0
    return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4


def accent_ink(accent: str) -> str:
    """WCAG relative luminance: light accents get black ink (site accentInk())."""
    r, g, b = parse_hex(accent)
    lum = 0.2126 * _channel_lum(r) + 0.7152 * _channel_lum(g) + 0.0722 * _channel_lum(b)
    return "#000000" if lum >= 0.179 else "#ffffff"


def palette(accent: str = _config.DEFAULT_ACCENT) -> dict[str, Any]:
    r, g, b = parse_hex(accent)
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
        "accent_ink": accent_ink(accent),
        "accent_rgb": (r, g, b),
    }


def load_fonts() -> str:
    """Register Estedad (SIL OFL) and return the family name Qt actually exposes."""
    family = "Estedad"
    loaded: list[str] = []
    for name in ("Estedad-Regular.ttf", "Estedad-Medium.ttf", "Estedad-Bold.ttf", "Estedad-ExtraBold.ttf"):
        path = paths.asset("fonts", name)
        if path.is_file():
            fid = QFontDatabase.addApplicationFont(str(path))
            if fid >= 0:
                for fam in QFontDatabase.applicationFontFamilies(fid):
                    if fam and fam not in loaded:
                        loaded.append(fam)
    try:
        available = set(QFontDatabase.families())
    except Exception:
        available = set()
    candidates: list[str] = []
    for fam in loaded:
        for cand in (_base_family(fam), fam):
            if cand and cand not in candidates:
                candidates.append(cand)
    candidates.append("Estedad")
    for cand in candidates:
        if cand in available:
            family = cand
            break
    set_family(family)
    return family


def app_font(family: str, size: int = 10, bold: bool = False) -> QFont:
    f = QFont()
    f.setFamilies(font_families(family))
    f.setPointSize(size)
    f.setBold(bold)
    return f


def build_qss(p: dict[str, Any], family: str) -> str:
    return f"""
    * {{
        border-radius: 0px;
        outline: none;
    }}
    QMainWindow, QWidget#root {{
        background: {p['bg']};
    }}
    QWidget {{
        color: {p['text']};
        font-size: 15px;
    }}
    QDialog, QDialog#dlg {{
        background: {p['surface']};
        border: 1px solid #232323;
    }}
    QLabel {{
        background: transparent;
    }}
    QLabel#title {{ color: {p['title']}; font-weight: 700; }}
    QLabel#h1 {{ color: {p['title']}; font-weight: 800; font-size: 28px; }}
    QLabel#h2 {{ color: {p['title']}; font-weight: 800; font-size: 22px; }}
    QLabel#h3 {{ color: {p['title']}; font-weight: 700; font-size: 18px; }}
    QLabel#muted {{ color: {p['muted']}; }}
    QLabel#faint {{ color: {p['faint']}; font-size: 12px; }}
    QLabel#eyebrow {{ color: {p['accent']}; font-size: 11px; font-weight: 700; letter-spacing: 2px; }}
    QLabel#heroTitle {{ color: #ffffff; font-size: 34px; font-weight: 600; }}
    QLabel#chip {{
        background: {p['surface']};
        color: {p['text']};
        border: 1px solid {p['line2']};
        padding: 4px 10px;
        font-size: 12px;
    }}
    QLabel#badge {{
        background: {p['accent']};
        color: {p['accent_ink']};
        padding: 3px 8px;
        font-size: 11px;
        font-weight: 700;
    }}
    QLabel#statValue {{ color: {p['title']}; font-size: 20px; font-weight: 700; }}
    QLabel#statLabel {{ color: {p['muted']}; font-size: 12px; }}
    QLabel#toast {{
        background: {p['surface2']};
        color: {p['title']};
        padding: 12px 22px;
        border: 1px solid {p['line2']};
        border-bottom: 3px solid {p['accent']};
    }}
    QFrame#topbar {{
        background: {p['surface']};
        border-bottom: 1px solid {p['line']};
    }}
    QFrame#sidebar {{
        background: {p['surface']};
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
        background: transparent;
        color: {p['text']};
        border: 1px solid {p['line2']};
        padding: 8px 16px;
        font-weight: 500;
    }}
    QPushButton:hover {{ background: {p['hover']}; color: {p['title']}; }}
    QPushButton:pressed {{ background: {p['accent']}; color: {p['accent_ink']}; }}
    QPushButton:focus {{ border: 1px solid {p['accent']}; }}
    QPushButton:disabled {{ background: {p['surface']}; color: {p['faint']}; border: 1px solid {p['line']}; }}
    QPushButton#primary {{
        background: {p['accent']};
        color: {p['accent_ink']};
        border: 1px solid {p['accent']};
        font-weight: 700;
        padding: 10px 22px;
    }}
    QPushButton#primary:hover {{ background: #ffffff; color: #000000; border: 1px solid #ffffff; }}
    QPushButton#primary:disabled {{ background: {p['surface2']}; color: {p['faint']}; border: 1px solid {p['line']}; }}
    QPushButton#danger {{ background: transparent; color: #ffffff; border: 1px solid {p['line2']}; font-weight: 700; }}
    QPushButton#danger:hover {{ background: {p['hover']}; color: #ffffff; }}
    QPushButton#ghost {{
        background: transparent;
        color: {p['muted']};
        border: 1px solid transparent;
        padding: 6px 10px;
    }}
    QPushButton#ghost:hover {{ background: {p['hover']}; color: {p['title']}; }}
    QPushButton#chip {{
        background: {p['surface']};
        color: {p['text']};
        border: 1px solid {p['line2']};
        padding: 6px 14px;
    }}
    QPushButton#chip:hover {{ background: {p['hover']}; color: {p['title']}; }}
    QPushButton#chip[active="true"] {{
        background: {p['accent']};
        color: {p['accent_ink']};
        border: 1px solid {p['accent']};
        font-weight: 700;
    }}
    QPushButton#account {{
        background: {p['surface2']};
        color: {p['title']};
        border: 1px solid {p['line2']};
        padding: 6px 12px;
        text-align: center;
    }}
    QPushButton#account:hover {{ background: {p['hover']}; }}
    QPushButton#select {{
        background: {p['surface2']};
        color: {p['title']};
        border: 1px solid {p['line2']};
        padding: 8px 12px;
    }}
    QPushButton#select:hover {{ background: {p['hover']}; }}
    QLineEdit, QTextEdit, QPlainTextEdit, QTextBrowser, QComboBox, QSpinBox {{
        background: {p['surface2']};
        color: {p['title']};
        border: 1px solid {FIELD_LINE};
        padding: 7px 10px;
        selection-background-color: {p['accent']};
        selection-color: {p['accent_ink']};
    }}
    QLineEdit:hover, QTextEdit:hover {{ border: 1px solid {p['line2']}; }}
    QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QSpinBox:focus {{
        border: 1px solid {p['accent']};
    }}
    QLineEdit#search {{
        background: {p['surface2']};
        padding: 4px 10px;
        border: 1px solid {FIELD_LINE};
    }}
    QLineEdit#search:focus {{ border: 1px solid {p['accent']}; }}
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
        background: {p['surface2']};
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
    """Paints the site's #000 background with the 128px low-contrast cat tile."""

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
