"""Shared widgets: backdrop, card, flow layout, top bar, dock, toast."""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt, QRect, QSize, QTimer, Signal, QVariantAnimation, QEasingCurve
from PySide6.QtGui import QPainter, QPixmap, QColor, QFont, QFontMetrics, QIcon
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .. import i18n, paths
from ..models import Card
from . import theme
from .cover_loader import CoverLoader, steam_art_urls


class BackdropWidget(QWidget):
    def __init__(self, backdrop: theme.Backdrop, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._backdrop = backdrop
        self.setObjectName("root")

    def paintEvent(self, event) -> None:
        self._backdrop.paint(self)


class FlowLayout(QVBoxLayout):
    """Simple vertical list container; pages use QGridLayout for card grids."""

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setContentsMargins(0, 0, 0, 0)
        self.setSpacing(12)


class QGridLayoutLite:
    """Thin wrapper around QGridLayout with clear()."""

    def __init__(self, parent: QWidget):
        from PySide6.QtWidgets import QGridLayout

        self._grid = QGridLayout(parent)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setHorizontalSpacing(14)
        self._grid.setVerticalSpacing(18)
        self._grid.setAlignment(Qt.AlignLeft | Qt.AlignTop)

    def addWidget(self, w, r, c) -> None:
        self._grid.addWidget(w, r, c)

    def clear(self) -> None:
        while self._grid.count():
            item = self._grid.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)


class CardGrid(QWidget):
    """Responsive grid of GameCards (2:3 portrait)."""

    card_clicked = Signal(int)

    def __init__(self, cover_loader: CoverLoader, base_url: str, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.cover_loader = cover_loader
        self.base_url = base_url
        self._cards: list[GameCard] = []
        self._layout = QGridLayoutLite(self)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addLayout(self._layout._grid)

    def clear(self) -> None:
        for c in self._cards:
            c.setParent(None)
            c.deleteLater()
        self._cards = []
        self._layout.clear()

    def set_cards(self, cards: list[Card], cards_per_row: int = 8) -> None:
        self.clear()
        per_row = max(2, cards_per_row)
        for i, card in enumerate(cards):
            w = GameCard(card, self.cover_loader, self.base_url)
            w.clicked.connect(self.card_clicked.emit)
            self._layout.addWidget(w, i // per_row, i % per_row)
            self._cards.append(w)

    def resizeEvent(self, event) -> None:
        width = max(1, self.width())
        per_row = max(2, width // 166)
        if self._cards:
            cards = [c.card for c in self._cards]
            self.set_cards(cards, per_row)
        super().resizeEvent(event)


class GameCard(QWidget):
    """2:3 cover card with the owner's hover tilt (scale 1.045, rotate 1.2°)."""

    clicked = Signal(int)

    CARD_W = 150
    COVER_H = 225
    BODY_H = 56

    def __init__(self, card: Card, cover_loader: CoverLoader, base_url: str, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.card = card
        self.cover_loader = cover_loader
        self.base_url = base_url
        self._hover = 0.0
        self._pixmap: Optional[QPixmap] = None
        self._cover_key = ""
        self.setFixedSize(self.CARD_W, self.COVER_H + self.BODY_H)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover, True)
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(160)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._anim.valueChanged.connect(self._on_anim)
        cover_loader.loaded.connect(self._on_cover)
        self._request_cover()

    def _on_anim(self, value) -> None:
        self._hover = float(value or 0.0)
        self.update()

    def enterEvent(self, event) -> None:
        self._animate(1.0)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._animate(0.0)
        super().leaveEvent(event)

    def _animate(self, target: float) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._hover)
        self._anim.setEndValue(target)
        self._anim.start()

    def _request_cover(self) -> None:
        card = self.card
        urls: list[str] = []
        if card.cover:
            urls.append(card.cover if card.cover.startswith("http") else self.base_url.rstrip("/") + "/" + card.cover.lstrip("/"))
        urls.extend(steam_art_urls(card.steam_appid))
        self._cover_key = f"card:{card.id or card.slug or card.title}"
        pm = self.cover_loader.request(self._cover_key, urls, (card.steam_appid, card.title) if card.steam_appid else (0, card.title))
        if pm is not None:
            self._pixmap = pm

    def _on_cover(self, key: str, pixmap) -> None:
        if key == self._cover_key:
            self._pixmap = pixmap
            self.update()

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit(self.card.id)
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        cx, cy = self.width() / 2, self.height() / 2
        p.translate(cx, cy)
        scale = 1.0 + 0.045 * self._hover
        p.scale(scale, scale)
        p.rotate(1.2 * self._hover)
        p.translate(-cx, -cy)

        cover_rect = QRect(0, 0, self.CARD_W, self.COVER_H)
        if self._pixmap and not self._pixmap.isNull():
            src = self._cover_source_rect(self._pixmap, self.CARD_W / self.COVER_H)
            p.drawPixmap(cover_rect, self._pixmap, src)
        else:
            p.fillRect(cover_rect, QColor(theme.SURFACE2))
            p.setPen(QColor(theme.FAINT))
            p.setFont(QFont("Estedad", 10))
            p.drawText(cover_rect, Qt.AlignCenter, self.card.kind_label or "Ritro")
        if self._hover > 0.02:
            p.fillRect(QRect(0, self.COVER_H - 2, self.CARD_W, 2), QColor(theme.HOVER))

        fm_title = QFontMetrics(QFont("Estedad", 9, QFont.Bold))
        title = fm_title.elidedText(self.card.title or "—", Qt.ElideRight, self.CARD_W - 4)
        p.setPen(QColor(theme.TITLE))
        p.setFont(QFont("Estedad", 9, QFont.Bold))
        p.drawText(QRect(0, self.COVER_H + 4, self.CARD_W, 18), Qt.AlignLeft | Qt.AlignVCenter, title)

        meta = []
        if self.card.rating_avg > 0:
            meta.append(f"★ {self.card.rating_avg:.1f}")
        if self.card.size_label:
            meta.append(self.card.size_label)
        elif self.card.version:
            meta.append(self.card.version)
        p.setPen(QColor(theme.MUTED))
        p.setFont(QFont("Estedad", 8))
        p.drawText(QRect(0, self.COVER_H + 22, self.CARD_W, 16), Qt.AlignLeft | Qt.AlignVCenter, " · ".join(meta))
        p.setPen(QColor(theme.FAINT))
        p.drawText(QRect(0, self.COVER_H + 38, self.CARD_W, 14), Qt.AlignLeft | Qt.AlignVCenter, fm_title.elidedText(self.card.kind_label or self.card.kind, Qt.ElideRight, self.CARD_W))
        p.end()

    @staticmethod
    def _cover_source_rect(pm: QPixmap, target_aspect: float) -> QRect:
        w, h = pm.width(), pm.height()
        if w <= 0 or h <= 0:
            return QRect(0, 0, w, h)
        img_aspect = w / h
        if img_aspect > target_aspect:
            vis = target_aspect / img_aspect
            cut = int(w * (1 - vis) / 2)
            return QRect(cut, 0, max(1, w - 2 * cut), h)
        if img_aspect < target_aspect:
            vis = img_aspect / target_aspect
            return QRect(0, 0, w, max(1, int(h * vis)))
        return QRect(0, 0, w, h)


class TopBar(QWidget):
    search_submitted = Signal(str)
    account_clicked = Signal()

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setFixedHeight(56)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 8, 14, 8)
        lay.setSpacing(10)
        self.cat = QLabel()
        cat_path = paths.asset("brand", "cat.png")
        if cat_path.is_file():
            self.cat.setPixmap(QPixmap(str(cat_path)).scaled(36, 36, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        self.logo = QLabel("RITROHUB")
        self.logo.setObjectName("title")
        self.logo.setFont(QFont("Estedad", 14, QFont.Bold))
        lay.addWidget(self.cat)
        lay.addWidget(self.logo)
        lay.addSpacing(12)
        self.search = QLineEdit()
        self.search.setPlaceholderText(i18n.t("top.search"))
        self.search.returnPressed.connect(lambda: self.search_submitted.emit(self.search.text().strip()))
        self.search.setMinimumWidth(240)
        lay.addWidget(self.search, 1)
        self.account_btn = QPushButton(i18n.t("top.login"))
        self.account_btn.clicked.connect(self.account_clicked.emit)
        lay.addWidget(self.account_btn)

    def set_placeholder(self) -> None:
        self.search.setPlaceholderText(i18n.t("top.search"))


class Dock(QWidget):
    navigate = Signal(str)

    ITEMS = [
        ("store", "home"),
        ("library", "library"),
        ("friends", "user"),
        ("shop", "heart"),
        ("minecraft", "gamepad"),
        ("account", "shield"),
        ("settings", "settings"),
    ]

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setFixedWidth(72)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 10, 4, 10)
        lay.setSpacing(6)
        self.buttons: dict[str, QPushButton] = {}
        for key, icon_name in self.ITEMS:
            btn = QPushButton()
            btn.setObjectName("dock")
            btn.setProperty("active", False)
            btn.setToolTip(i18n.t(f"nav.{key}") if key != "minecraft" else i18n.t("minecraft.title"))
            btn.setIcon(self._icon(icon_name))
            btn.setIconSize(QSize(22, 22))
            btn.setFixedHeight(54)
            label_text = i18n.t(f"nav.{key}") if key not in ("minecraft",) else i18n.t("minecraft.title")
            btn.setText(label_text[:10])
            btn.clicked.connect(lambda _=False, k=key: self.navigate.emit(k))
            lay.addWidget(btn)
            self.buttons[key] = btn
        lay.addStretch(1)

    @staticmethod
    def _icon(name: str) -> QIcon:
        p = paths.asset("icons", f"{name}.png")
        return QIcon(str(p)) if p.is_file() else QIcon()

    def set_active(self, key: str) -> None:
        for k, btn in self.buttons.items():
            btn.setProperty("active", k == key)
            btn.style().unpolish(btn)
            btn.style().polish(btn)
            btn.update()


class Toast(QLabel):
    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setObjectName("toast")
        self.setAlignment(Qt.AlignCenter)
        self.setVisible(False)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(5000)
        self._timer.timeout.connect(self.hide)

    def show_message(self, text: str) -> None:
        self.setText(text)
        self.adjustSize()
        parent = self.parentWidget()
        if parent:
            x = (parent.width() - self.width()) // 2
            y = parent.height() - self.height() - 24
            self.move(max(0, x), max(0, y))
        self.raise_()
        self.show()
        self._timer.start()


def label(text: str = "", obj: str = "", bold: bool = False, size: int = 13) -> QLabel:
    lbl = QLabel(text)
    if obj:
        lbl.setObjectName(obj)
    f = lbl.font()
    f.setPointSize(size)
    f.setBold(bold or obj in ("title", "h1", "h2"))
    lbl.setFont(f)
    lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
    lbl.setWordWrap(True)
    return lbl


def button(text: str, primary: bool = False, danger: bool = False) -> QPushButton:
    b = QPushButton(text)
    if primary:
        b.setObjectName("primary")
    elif danger:
        b.setObjectName("danger")
    b.setCursor(Qt.PointingHandCursor)
    return b


def panel() -> QFrame:
    f = QFrame()
    f.setObjectName("panel")
    return f


def hline() -> QFrame:
    line = QFrame()
    line.setFixedHeight(1)
    line.setStyleSheet(f"background: {theme.LINE};")
    return line
