"""Site theme for Qt: palette, QSS, fonts and the tiled background."""
from __future__ import annotations

from typing import Any

from PySide6.QtGui import QColor, QFont, QFontDatabase, QIcon, QPixmap

from .. import config as _config
from .. import paths

SURFACE = "#0b0b0b"
SURFACE2 = "#121212"
HOVER = "#1c1c1c"
TITLE = "#ffffff"
TEXT = "#c9c9c9"
MUTED = "#8f8f8f"
FAINT = "#585858"
LINE = "#1e1e1e"


def parse_hex(hex_color: str) -> tuple[int, int, int]:
    h = (hex_color or "").strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if len(h) < 6:
        return 234, 234, 234
    try:
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    except ValueError:
        return 234, 234, 234


def normalize_accent(hex_color: str) -> str:
    r, g, b = parse_hex(hex_color)
    return f"#{r:02X}{g:02X}{b:02X}"


def palette(accent: str = _config.DEFAULT_ACCENT) -> dict[str, Any]:
    r, g, b = parse_hex(accent)
    lum = 0.299 * r + 0.587 * g + 0.114 * b
    ink = "#000000" if lum > 150 else "#ffffff"
    return {
        "bg": "#000000",
        "surface": SURFACE,
        "surface2": SURFACE2,
        "hover": HOVER,
        "title": TITLE,
        "text": TEXT,
        "muted": MUTED,
        "faint": FAINT,
        "line": LINE,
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
    QLabel#title {{ color: {p['title']}; font-weight: 700; }}
    QLabel#h1 {{ color: {p['title']}; font-weight: 700; font-size: 22px; }}
    QLabel#h2 {{ color: {p['title']}; font-weight: 700; font-size: 16px; }}
    QLabel#muted {{ color: {p['muted']}; }}
    QLabel#faint {{ color: {p['faint']}; }}
    QLabel#eyebrow {{ color: {p['accent']}; font-size: 11px; }}
    QLabel#toast {{
        background: {p['surface']};
        color: {p['title']};
        padding: 10px 18px;
        border-top: 2px solid {p['accent']};
    }}
    QPushButton {{
        background: {p['surface2']};
        color: {p['text']};
        border: none;
        padding: 7px 14px;
        font-weight: 500;
    }}
    QPushButton:hover {{ background: {p['hover']}; color: {p['title']}; }}
    QPushButton:pressed {{ background: {p['accent']}; color: {p['accent_ink']}; }}
    QPushButton:disabled {{ background: {p['surface']}; color: {p['faint']}; }}
    QPushButton#primary {{
        background: {p['accent']};
        color: {p['accent_ink']};
        font-weight: 700;
    }}
    QPushButton#primary:hover {{ background: {p['title']}; color: {p['accent_ink']}; }}
    QPushButton#danger {{ background: #261212; color: #ff8a8a; }}
    QPushButton#danger:hover {{ background: #3a1818; }}
    QPushButton#dock {{
        background: transparent;
        color: {p['muted']};
        padding: 8px 0px;
        font-size: 11px;
    }}
    QPushButton#dock:hover {{ color: {p['title']}; }}
    QPushButton#dock[active="true"] {{
        color: {p['accent']};
        border-bottom: 2px solid {p['accent']};
    }}
    QPushButton#chip {{
        background: {p['surface2']};
        color: {p['text']};
        padding: 5px 12px;
    }}
    QPushButton#chip:hover {{ background: {p['hover']}; }}
    QPushButton#chip[active="true"] {{
        background: {p['accent']};
        color: {p['accent_ink']};
        font-weight: 700;
    }}
    QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QSpinBox {{
        background: {p['surface2']};
        color: {p['title']};
        border: none;
        border-bottom: 1px solid {p['line']};
        padding: 7px 10px;
        selection-background-color: {p['accent']};
        selection-color: {p['accent_ink']};
    }}
    QLineEdit:focus, QTextEdit:focus, QComboBox:focus {{
        border-bottom: 1px solid {p['accent']};
    }}
    QComboBox QAbstractItemView {{
        background: {p['surface']};
        color: {p['text']};
        border: none;
        selection-background-color: {p['accent']};
        selection-color: {p['accent_ink']};
    }}
    QCheckBox {{ color: {p['text']}; spacing: 8px; }}
    QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: none; }}
    QScrollBar:vertical {{ background: transparent; width: 8px; margin: 0; }}
    QScrollBar::handle:vertical {{ background: {p['line']}; min-height: 30px; }}
    QScrollBar::handle:vertical:hover {{ background: {p['faint']}; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
    QScrollBar:horizontal {{ background: transparent; height: 8px; }}
    QScrollBar::handle:horizontal {{ background: {p['line']}; min-width: 30px; }}
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; height: 0; }}
    QProgressBar {{
        background: {p['surface2']};
        border: none;
        height: 6px;
        text-align: center;
    }}
    QProgressBar::chunk {{ background: {p['accent']}; }}
    QTabWidget::pane {{ border: none; }}
    QTabBar::tab {{
        background: transparent;
        color: {p['muted']};
        padding: 8px 16px;
        border-bottom: 2px solid transparent;
    }}
    QTabBar::tab:selected {{ color: {p['accent']}; border-bottom: 2px solid {p['accent']}; }}
    QListWidget, QTreeWidget {{
        background: {p['surface']};
        color: {p['text']};
        border: none;
    }}
    QListWidget::item {{ padding: 8px; }}
    QListWidget::item:selected {{ background: {p['hover']}; color: {p['title']}; }}
    QFrame#card {{ background: {p['surface']}; }}
    QFrame#panel {{ background: {p['surface']}; }}
    """


class Backdrop:
    """Paints the site's #0b0b0b background with the crisp cat tile repeated at 280px."""

    def __init__(self) -> None:
        self.tile: QPixmap | None = None
        path = paths.asset("brand", "bg-tile.jpg")
        if path.is_file():
            self.tile = QPixmap(str(path))

    def paint(self, widget) -> None:
        from PySide6.QtGui import QPainter, QColor, QBrush

        painter = QPainter(widget)
        painter.fillRect(widget.rect(), QColor(SURFACE))
        if self.tile and not self.tile.isNull():
            size = 280
            scaled = self.tile.scaled(size, size)
            brush = QBrush(scaled)
            painter.setBrushOrigin(0, 0)
            painter.fillRect(widget.rect(), brush)
        painter.end()


def app_icon() -> QIcon:
    for rel in (("brand", "cat.png"), ("icon.ico",)):
        p = paths.asset(*rel)
        if p.is_file():
            return QIcon(str(p))
    return QIcon()
