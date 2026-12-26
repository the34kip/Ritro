"""Shared widgets: backdrop, cards, rows, hero, top bar, dock, toast, dialogs.

RTL note: Qt widget alignment flags are logical — in a RightToLeft direction AlignLeft is the
leading (right) edge and AlignRight is the left edge (docs/feedback/pals-ritropeak-round2.md L1).
"""
from __future__ import annotations

from typing import Any, Callable, Iterable, Optional

from PySide6.QtCore import QEasingCurve, QPoint, QPropertyAnimation, QRect, QSize, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QIcon,
    QLinearGradient,
    QPainter,
    QPixmap,
    QTransform,
)
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QGraphicsOpacityEffect,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .. import APP_VERSION, i18n, paths
from ..models import Card
from . import theme
from .cover_loader import CoverLoader, steam_art_urls


# ---------------------------------------------------------------- helpers

def is_rtl(widget: Optional[QWidget] = None) -> bool:
    if widget is not None:
        return widget.layoutDirection() == Qt.RightToLeft
    return i18n.is_rtl()


def lead_align(rtl: Optional[bool] = None):
    """Logical leading alignment. Qt mirrors AlignLeft to the right edge in RTL."""
    return Qt.AlignLeft | Qt.AlignVCenter


def ui_font(size: float = 10, bold: bool = False) -> QFont:
    f = QFont()
    f.setFamilies(theme.font_families())
    f.setPointSizeF(float(size))
    f.setBold(bold)
    return f


def ease_curve() -> QEasingCurve:
    """CSS `ease`-like curve for the 190ms hover/transition language."""
    return QEasingCurve(QEasingCurve.InOutQuad)


def _stop_safely(anim: Optional[QPropertyAnimation]) -> None:
    if anim is None:
        return
    try:
        anim.stop()
    except RuntimeError:
        pass


def _clear_effect(widget: QWidget, eff) -> None:
    try:
        if widget.graphicsEffect() is eff:
            widget.setGraphicsEffect(None)
    except RuntimeError:
        pass


def fade_in(widget: QWidget, duration: int = theme.DUR_REVEAL) -> Optional[QPropertyAnimation]:
    try:
        eff = QGraphicsOpacityEffect(widget)
        widget.setGraphicsEffect(eff)
        anim = QPropertyAnimation(eff, b"opacity", widget)
        anim.setDuration(int(duration))
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setEasingCurve(ease_curve())
        anim.finished.connect(lambda: _clear_effect(widget, eff))
        anim.start()
        return anim
    except RuntimeError:
        return None


def clear_layout(layout) -> None:
    while layout.count():
        item = layout.takeAt(0)
        w = item.widget()
        if w is not None:
            w.setParent(None)
            w.deleteLater()
        else:
            child = item.layout()
            if child is not None:
                clear_layout(child)


def cover_source_rect(pm: QPixmap, target_aspect: float) -> QRect:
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
        cut = int(h * (1 - vis) / 2)
        return QRect(0, cut, w, max(1, h - 2 * cut))
    return QRect(0, 0, w, h)


def initial_letter(text: str) -> str:
    t = (text or "").strip()
    if not t:
        return "?"
    ch = t[0]
    return ch.upper() if ch.isascii() else ch


def avatar_pixmap(text: str, size: int = 24, accent: str = "#EAEAEA", ink: str = "#000000") -> QPixmap:
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.fillRect(0, 0, size, size, QColor(accent))
    f = ui_font(max(7.0, size * 0.36), True)
    p.setFont(f)
    p.setPen(QColor(ink))
    p.drawText(pm.rect(), Qt.AlignCenter, initial_letter(text))
    p.end()
    return pm


def tinted_pixmap(pm: QPixmap, color: str) -> QPixmap:
    out = QPixmap(pm.size())
    out.fill(Qt.transparent)
    p = QPainter(out)
    p.drawPixmap(0, 0, pm)
    p.setCompositionMode(QPainter.CompositionMode_SourceIn)
    p.fillRect(out.rect(), QColor(color))
    p.end()
    return out


def star_pixmap(size: int = 10, color: str = "#000000") -> QPixmap:
    """Rating star from the bundled icon (Estedad has no U+2605, so never draw it as text)."""
    path = paths.asset("icons", "star.png")
    if not path.is_file():
        return QPixmap()
    pm = QPixmap(str(path))
    if pm.isNull():
        return QPixmap()
    return tinted_pixmap(pm.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation), color)


def chevron_down_icon() -> QIcon:
    path = paths.asset("icons", "arrow-left.png")
    if not path.is_file():
        return QIcon()
    pm = QPixmap(str(path))
    if pm.isNull():
        return QIcon()
    pm = pm.transformed(QTransform().rotate(-90), Qt.SmoothTransformation)
    return QIcon(pm)


# ---------------------------------------------------------------- basic widgets

class BackdropWidget(QWidget):
    def __init__(self, backdrop: theme.Backdrop, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._backdrop = backdrop
        self.setObjectName("root")

    def paintEvent(self, event) -> None:
        self._backdrop.paint(self)


class ElidedLabel(QLabel):
    """Single-line label that elides with an ellipsis instead of clipping."""

    def __init__(self, text: str = "", obj: str = "", parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._full = text or ""
        self._elide_mode = Qt.ElideRight
        if obj:
            self.setObjectName(obj)
        self.setMinimumWidth(24)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.setAlignment(lead_align())
        super().setText(self._full)
        self.setToolTip(self._full)

    def setText(self, text: str) -> None:  # type: ignore[override]
        self._full = text or ""
        self.setToolTip(self._full)
        self._apply_elide()

    def fullText(self) -> str:
        return self._full

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._apply_elide()

    def _apply_elide(self) -> None:
        fm = QFontMetrics(self.font())
        width = max(12, self.width() - 2)
        super().setText(fm.elidedText(self._full, self._elide_mode, width))


def label(text: str = "", obj: str = "", bold: bool = False, size: Optional[int] = None, wrap: bool = True) -> QLabel:
    lbl = QLabel(text)
    if obj:
        lbl.setObjectName(obj)
    lbl.setAlignment(lead_align())
    lbl.setWordWrap(wrap)
    f = lbl.font()
    if size:
        f.setPointSize(size)
    if bold or obj in ("title", "h1", "h2", "h3", "heroTitle", "eyebrow"):
        f.setBold(True)
    lbl.setFont(f)
    lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
    return lbl


def chip_label(text: str, badge: bool = False) -> QLabel:
    lbl = QLabel(text)
    lbl.setObjectName("badge" if badge else "chip")
    lbl.setAlignment(Qt.AlignCenter)
    lbl.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
    return lbl


def button(
    text: str = "",
    primary: bool = False,
    danger: bool = False,
    ghost: bool = False,
    chip: bool = False,
    icon: str = "",
    tip: str = "",
) -> QPushButton:
    b = QPushButton(text)
    if primary:
        b.setObjectName("primary")
    elif danger:
        b.setObjectName("danger")
    elif ghost:
        b.setObjectName("ghost")
    elif chip:
        b.setObjectName("chip")
    if icon:
        p = paths.asset("icons", f"{icon}.png")
        if p.is_file():
            b.setIcon(QIcon(str(p)))
            b.setIconSize(QSize(16, 16))
    if tip:
        b.setToolTip(tip)
    b.setCursor(Qt.PointingHandCursor)
    return b


def icon_button(icon: str, tip: str = "", size: int = 34, rtl_flip: bool = False) -> QPushButton:
    b = QPushButton()
    b.setObjectName("ghost")
    b.setStyleSheet("QPushButton { padding: 0px; }")
    b.setFixedSize(size, size)
    name = icon
    if rtl_flip and i18n.is_rtl():
        name = "arrow-right" if icon == "arrow-left" else ("arrow-left" if icon == "arrow-right" else icon)
    p = paths.asset("icons", f"{name}.png")
    if p.is_file():
        b.setIcon(QIcon(str(p)))
        b.setIconSize(QSize(16, 16))
    if tip:
        b.setToolTip(tip)
    b.setCursor(Qt.PointingHandCursor)
    return b


def panel() -> QFrame:
    f = QFrame()
    f.setObjectName("panel")
    return f


def section_frame() -> QFrame:
    f = QFrame()
    f.setObjectName("section")
    return f


def hline() -> QFrame:
    line = QFrame()
    line.setFixedHeight(1)
    line.setStyleSheet(f"background: {theme.LINE};")
    return line


class ScrollPage(QWidget):
    """Page base: vertical scroll container with consistent gutters."""

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        margins: tuple[int, int, int, int] = (24, 20, 24, 24),
        spacing: int = 16,
    ):
        super().__init__(parent)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.container = QWidget()
        self.body = QVBoxLayout(self.container)
        self.body.setContentsMargins(*margins)
        self.body.setSpacing(spacing)
        self.body.setAlignment(Qt.AlignTop)
        self.scroll.setWidget(self.container)
        outer.addWidget(self.scroll, 1)

    def clear_body(self) -> None:
        clear_layout(self.body)


class StatTile(QFrame):
    def __init__(self, title: str, value: str, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setObjectName("panel")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(4)
        self.value_lbl = QLabel(value)
        self.value_lbl.setObjectName("statValue")
        self.value_lbl.setWordWrap(True)
        self.title_lbl = QLabel(title)
        self.title_lbl.setObjectName("statLabel")
        self.title_lbl.setWordWrap(True)
        lay.addWidget(self.value_lbl)
        lay.addWidget(self.title_lbl)

    def set_value(self, value: str) -> None:
        self.value_lbl.setText(value)


class SectionHeader(QWidget):
    def __init__(self, title: str, eyebrow: str = "", action_text: str = "", action: Optional[Callable[[], None]] = None, parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        lay.addWidget(label(title, "h2", wrap=False))
        if eyebrow:
            lay.addWidget(chip_label(eyebrow))
        lay.addStretch(1)
        if action_text and action is not None:
            b = button(action_text, ghost=True)
            b.clicked.connect(action)
            lay.addWidget(b)


class OnboardingChecklist(QFrame):
    """Guided next-steps card: done steps are marked, the next pending step has its action."""

    def __init__(self, title: str, subtitle: str = "", parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setObjectName("panel")
        self._lay = QVBoxLayout(self)
        self._lay.setContentsMargins(18, 16, 18, 16)
        self._lay.setSpacing(10)
        self._title = label(title, "h3", wrap=False)
        self._lay.addWidget(self._title)
        self._sub = label(subtitle, "muted")
        if subtitle:
            self._lay.addWidget(self._sub)
        self._rows = QVBoxLayout()
        self._rows.setSpacing(8)
        self._lay.addLayout(self._rows)
        self._dismiss_btn = button(i18n.t("common.hide"), ghost=True)
        self._dismiss_btn.clicked.connect(self.hide)
        self._lay.addWidget(self._dismiss_btn, 0, Qt.AlignLeft)

    def set_steps(self, steps: list[dict[str, Any]]) -> None:
        """steps: [{text, done, action, cb}] — first pending step gets the primary action button."""
        clear_layout(self._rows)
        all_done = all(bool(s.get("done")) for s in steps) if steps else False
        for i, step in enumerate(steps):
            row = QWidget()
            rl = QHBoxLayout(row)
            rl.setContentsMargins(0, 0, 0, 0)
            rl.setSpacing(10)
            done = bool(step.get("done"))
            num = QLabel(str(i + 1))
            num.setFixedSize(22, 22)
            num.setAlignment(Qt.AlignCenter)
            num.setStyleSheet(
                f"background: {theme.ACCENT_FALLBACK if done else theme.SURFACE2}; color: "
                f"{'#000000' if done else theme.MUTED}; font-weight: 700;"
            )
            rl.addWidget(num)
            text = label(str(step.get("text") or ""), "title" if done else "", wrap=True)
            if done:
                text.setStyleSheet(f"color: {theme.MUTED};")
            rl.addWidget(text, 1)
            if done:
                rl.addWidget(chip_label(i18n.t("onboarding.done")))
            elif step.get("action") and step.get("cb"):
                b = button(str(step.get("action")), primary=(not step.get("_secondary")))
                b.clicked.connect(lambda _=False, f=step.get("cb"): f())
                rl.addWidget(b)
            self._rows.addWidget(row)
        self._dismiss_btn.setVisible(all_done)


# ---------------------------------------------------------------- cover view

class CoverView(QWidget):
    """Fixed-size widget that paints a cover-cropped image (2:3 by default)."""

    def __init__(self, loader: CoverLoader, aspect: float = 2 / 3, placeholder: str = "RITRO", parent=None):
        super().__init__(parent)
        self.loader = loader
        self.aspect = aspect
        self.placeholder = placeholder
        self._key = ""
        self._pix: Optional[QPixmap] = None
        loader.loaded.connect(self._on_loaded)

    def set_source(self, key: str, urls: Iterable[str], sgdb: Optional[tuple[int, str]] = None) -> None:
        urls = [u for u in urls if u]
        self._key = key or ""
        self._pix = self.loader.request(self._key, urls, sgdb) if self._key else None
        self.update()

    def _on_loaded(self, key: str, pixmap: QPixmap) -> None:
        if key and key == self._key:
            self._pix = pixmap
            self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        r = self.rect()
        if self._pix is not None and not self._pix.isNull():
            src = cover_source_rect(self._pix, self.aspect)
            p.drawPixmap(r, self._pix, src)
        else:
            p.fillRect(r, QColor(theme.SURFACE2))
            p.setPen(QColor(theme.FAINT))
            p.setFont(ui_font(9, True))
            p.drawText(r, Qt.AlignCenter, self.placeholder)
        p.end()


# ---------------------------------------------------------------- cards

class GameCard(QWidget):
    """2:3 cover card: poster, name and rating below, hover tilt (1.045, 1.2°, 190ms ease)."""

    clicked = Signal(object)

    CARD_W = 160
    COVER_H = 240
    BODY_H = 62
    TOTAL_H = COVER_H + BODY_H

    def __init__(
        self,
        card: Card,
        cover_loader: CoverLoader,
        base_url: str,
        badge: str = "",
        selected: bool = False,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.card = card
        self.cover_loader = cover_loader
        self.base_url = base_url
        self.badge = badge
        self.selected = selected
        self._hover = 0.0
        self._pixmap: Optional[QPixmap] = None
        self._cover_key = f"card:{card.id}:{card.slug or card.title}"
        self.setFixedSize(self.CARD_W, self.TOTAL_H)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover, True)
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(theme.DUR_HOVER)
        self._anim.setEasingCurve(ease_curve())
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
        sgdb = (card.steam_appid, card.title) if card.steam_appid else None
        pm = self.cover_loader.request(self._cover_key, urls, sgdb)
        if pm is not None:
            self._pixmap = pm

    def _on_cover(self, key: str, pixmap) -> None:
        if key == self._cover_key:
            self._pixmap = pixmap
            self.update()

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit(self.card)
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        rtl = is_rtl(self)
        cx, cy = self.width() / 2, self.height() / 2
        p.translate(cx, cy)
        scale = 1.0 + 0.045 * self._hover
        p.scale(scale, scale)
        p.rotate((-1.2 if rtl else 1.2) * self._hover)
        p.translate(-cx, -cy)

        cover_rect = QRect(0, 0, self.CARD_W, self.COVER_H)
        if self._pixmap is not None and not self._pixmap.isNull():
            src = cover_source_rect(self._pixmap, self.CARD_W / self.COVER_H)
            p.drawPixmap(cover_rect, self._pixmap, src)
        else:
            p.fillRect(cover_rect, QColor(theme.SURFACE2))
            p.setPen(QColor(theme.FAINT))
            p.setFont(ui_font(10, True))
            p.drawText(cover_rect, Qt.AlignCenter, "RITRO")

        align = lead_align(rtl)

        if self.badge:
            f = ui_font(8, True)
            fm = QFontMetrics(f)
            bw = fm.horizontalAdvance(self.badge) + 12
            bx = (self.CARD_W - bw - 6) if not rtl else 6
            p.fillRect(QRect(bx, 6, bw, 20), QColor(theme.ACCENT_FALLBACK))
            p.setFont(f)
            p.setPen(QColor("#000000"))
            p.drawText(QRect(bx, 6, bw, 20), Qt.AlignCenter, self.badge)

        f_title = ui_font(10.5, True)
        fm_title = QFontMetrics(f_title)
        title = fm_title.elidedText(self.card.title or "—", Qt.ElideRight, self.CARD_W)
        p.setFont(f_title)
        p.setPen(QColor(theme.TITLE))
        p.drawText(QRect(0, self.COVER_H + 8, self.CARD_W, 20), align, title)

        y_meta = self.COVER_H + 34
        meta_h = 22
        meta_x = 0
        if self.card.rating_avg > 0:
            f_badge = ui_font(9.5, True)
            fm_b = QFontMetrics(f_badge)
            txt = f"{self.card.rating_avg:.1f}"
            star = star_pixmap(10, "#000000")
            star_w = (star.width() + 4) if not star.isNull() else 0
            bw = max(34, fm_b.horizontalAdvance(txt) + 16 + star_w)
            bx = (self.CARD_W - bw) if rtl else 0
            p.fillRect(QRect(bx, y_meta, bw, meta_h), QColor(theme.ACCENT_FALLBACK))
            p.setFont(f_badge)
            p.setPen(QColor("#000000"))
            if not star.isNull():
                sx = (bx + bw - 7 - star.width()) if rtl else (bx + 7)
                p.drawPixmap(sx, y_meta + (meta_h - star.height()) // 2, star)
            tx = bx + 7 if not rtl else bx
            tw = bw - 14 - star_w
            p.drawText(QRect(tx + (0 if rtl else star_w), y_meta, max(1, tw), meta_h), Qt.AlignCenter, txt)
            meta_x = bw + 8

        meta_bits = []
        if self.card.size_label:
            meta_bits.append(self.card.size_label)
        elif self.card.version:
            meta_bits.append(self.card.version)
        if self.card.download_count > 0 and not meta_bits:
            meta_bits.append(f"{self.card.download_count}")
        if not meta_bits and not self.card.rating_avg:
            meta_bits.append(self.card.kind_label or self.card.kind or "")
        f_meta = ui_font(9)
        fm_meta = QFontMetrics(f_meta)
        meta_text = fm_meta.elidedText(" · ".join(meta_bits), Qt.ElideRight, max(10, self.CARD_W - meta_x))
        p.setFont(f_meta)
        p.setPen(QColor(theme.MUTED))
        if rtl:
            p.drawText(QRect(0, y_meta, self.CARD_W - meta_x, meta_h), align, meta_text)
        else:
            p.drawText(QRect(meta_x, y_meta, self.CARD_W - meta_x, meta_h), align, meta_text)

        if self.selected or self._hover > 0.02:
            p.fillRect(QRect(0, self.TOTAL_H - 2, self.CARD_W, 2), QColor(theme.ACCENT_FALLBACK))
        p.end()


class CardGrid(QWidget):
    """Responsive grid of GameCards (2:3 portrait), leading-aligned through layout direction."""

    card_clicked = Signal(object)

    def __init__(self, cover_loader: CoverLoader, base_url: str, parent: Optional[QWidget] = None, card_w: int = GameCard.CARD_W):
        super().__init__(parent)
        self.cover_loader = cover_loader
        self.base_url = base_url
        self.card_w = card_w
        self._cards: list[Card] = []
        self._widgets: list[GameCard] = []
        self._cols = 0
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setHorizontalSpacing(16)
        self._grid.setVerticalSpacing(16)
        self._grid.setAlignment(self._align())

    def _align(self):
        return Qt.AlignTop | Qt.AlignLeft

    def clear(self) -> None:
        clear_layout(self._grid)
        self._widgets = []

    def set_cards(self, cards: list[Card], cols: Optional[int] = None) -> None:
        self._cards = list(cards)
        if cols is None:
            cols = self._cols or self._fit_cols()
        self._rebuild(int(cols))

    def _fit_cols(self) -> int:
        return max(2, (max(320, self.width()) + 16) // (self.card_w + 16))

    def _rebuild(self, cols: int) -> None:
        self.clear()
        self._cols = max(2, cols)
        align = self._align()
        self._grid.setAlignment(align)
        for i, card in enumerate(self._cards):
            w = GameCard(card, self.cover_loader, self.base_url)
            w.clicked.connect(self.card_clicked.emit)
            self._grid.addWidget(w, i // self._cols, i % self._cols, align)
            self._widgets.append(w)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if not self._cards:
            return
        cols = self._fit_cols()
        if cols != self._cols:
            self._rebuild(cols)


class HScrollRow(QScrollArea):
    """Horizontal strip of cards that scrolls smoothly with the mouse wheel."""

    card_clicked = Signal(object)

    def __init__(self, cards: list[Card], cover_loader: CoverLoader, base_url: str, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setFrameShape(QFrame.NoFrame)
        self.setFixedHeight(GameCard.TOTAL_H + 26)
        inner = QWidget()
        lay = QHBoxLayout(inner)
        lay.setContentsMargins(8, 10, 8, 6)
        lay.setSpacing(16)
        for c in cards:
            w = GameCard(c, cover_loader, base_url)
            w.clicked.connect(self.card_clicked.emit)
            lay.addWidget(w, 0, Qt.AlignTop)
        lay.addStretch(1)
        self.setWidget(inner)
        self._scroll_anim: Optional[QPropertyAnimation] = None

    def wheelEvent(self, event) -> None:
        delta = event.angleDelta().y() or event.angleDelta().x()
        sb = self.horizontalScrollBar()
        target = max(sb.minimum(), min(sb.maximum(), sb.value() - delta))
        _stop_safely(self._scroll_anim)
        anim = QPropertyAnimation(sb, b"value", self)
        anim.setDuration(theme.DUR_MOVE)
        anim.setStartValue(sb.value())
        anim.setEndValue(target)
        anim.setEasingCurve(ease_curve())
        anim.start()
        self._scroll_anim = anim
        event.accept()


# ---------------------------------------------------------------- hero

class HeroBanner(QFrame):
    """Wide image banner with gradient overlay, title, meta and action buttons (crossfade art)."""

    def __init__(self, covers: CoverLoader, height: int = 320, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setObjectName("hero")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setFixedHeight(height)
        self._covers = covers
        self._key = ""
        self._pix: Optional[QPixmap] = None
        self._prev: Optional[QPixmap] = None
        self._fade = 1.0
        self._fade_anim = QVariantAnimation(self)
        self._fade_anim.setDuration(theme.DUR_REVEAL)
        self._fade_anim.setEasingCurve(ease_curve())
        self._fade_anim.valueChanged.connect(self._on_fade)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(34, 30, 34, 28)
        lay.setSpacing(8)
        self.eyebrow = label("", "eyebrow", wrap=False)
        self.title = label("", "heroTitle", wrap=True)
        self.title.setMaximumWidth(780)
        self.meta = label("", "muted", wrap=False)
        self.meta.setMaximumWidth(700)
        self.summary = label("", "", wrap=True)
        self.summary.setMaximumWidth(660)
        self.btn_row = QHBoxLayout()
        self.btn_row.setSpacing(10)
        lay.addWidget(self.eyebrow)
        lay.addWidget(self.title)
        lay.addWidget(self.meta)
        lay.addWidget(self.summary)
        lay.addSpacing(6)
        lay.addLayout(self.btn_row)
        lay.addStretch(1)
        covers.loaded.connect(self._on_loaded)

    def _on_fade(self, value) -> None:
        self._fade = float(value or 0.0)
        self.update()

    def _on_loaded(self, key: str, pixmap: QPixmap) -> None:
        if key and key == self._key:
            self._prev = self._pix
            self._pix = pixmap
            if self._prev is not None and not self._prev.isNull():
                self._fade_anim.stop()
                self._fade = 0.0
                self._fade_anim.setStartValue(0.0)
                self._fade_anim.setEndValue(1.0)
                self._fade_anim.start()
            self.update()

    def set_content(
        self,
        eyebrow: str,
        title: str,
        meta: str,
        summary: str,
        actions: list[tuple[str, bool, Callable[[], None]]],
        key: str,
        urls: list[str],
        sgdb: Optional[tuple[int, str]] = None,
    ) -> None:
        self.eyebrow.setText(eyebrow or "")
        self.eyebrow.setVisible(bool(eyebrow))
        self.title.setText(title or "")
        self.meta.setText(meta or "")
        self.meta.setVisible(bool(meta))
        text = (summary or "").strip()
        if len(text) > 280:
            text = text[:277].rstrip() + "…"
        self.summary.setText(text)
        self.summary.setVisible(bool(text))
        clear_layout(self.btn_row)
        for text_, primary, cb in actions:
            b = button(text_, primary=primary)
            b.clicked.connect(lambda _=False, f=cb: f())
            self.btn_row.addWidget(b)
        self.btn_row.addStretch(1)
        self._key = key
        self._pix = self._covers.request(key, [u for u in urls if u], sgdb) if key else None
        self._prev = None
        self._fade = 1.0
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        r = self.rect()
        accent = _accent_color()
        p.fillRect(r, QColor(theme.SURFACE2))
        if self._prev is not None and not self._prev.isNull():
            src = cover_source_rect(self._prev, r.width() / max(1, r.height()))
            p.drawPixmap(r, self._prev, src)
        if self._pix is not None and not self._pix.isNull():
            src = cover_source_rect(self._pix, r.width() / max(1, r.height()))
            if self._prev is not None and self._fade < 1.0:
                p.setOpacity(max(0.0, min(1.0, self._fade)))
                p.drawPixmap(r, self._pix, src)
                p.setOpacity(1.0)
            else:
                p.drawPixmap(r, self._pix, src)
        rtl = is_rtl(self)
        if rtl:
            g = QLinearGradient(r.right(), 0, r.left(), 0)
        else:
            g = QLinearGradient(r.left(), 0, r.right(), 0)
        g.setColorAt(0.0, QColor(0, 0, 0, 246))
        g.setColorAt(0.45, QColor(0, 0, 0, 205))
        g.setColorAt(1.0, QColor(0, 0, 0, 60))
        p.fillRect(r, g)
        gb = QLinearGradient(0, r.height() * 0.55, 0, r.height())
        gb.setColorAt(0.0, QColor(0, 0, 0, 0))
        gb.setColorAt(1.0, QColor(0, 0, 0, 190))
        p.fillRect(r, gb)
        p.setPen(QColor(accent.red(), accent.green(), accent.blue(), 90))
        p.drawLine(0, r.height() - 1, r.width(), r.height() - 1)
        p.end()


def _accent_color() -> QColor:
    return QColor(theme.ACCENT_FALLBACK)


# ---------------------------------------------------------------- top bar (base)

class TopBar(QFrame):
    search_submitted = Signal(str)
    account_clicked = Signal()
    back_clicked = Signal()
    forward_clicked = Signal()

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setObjectName("topbar")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setFixedHeight(64)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 10, 16, 10)
        lay.setSpacing(8)
        self._accent = _accent_color().name()
        self._ink = "#000000"

        self.back_btn = icon_button("arrow-left", tip=i18n.t("top.back"), rtl_flip=True)
        self.back_btn.clicked.connect(self.back_clicked.emit)
        self.fwd_btn = icon_button("arrow-right", tip=i18n.t("top.forward"), rtl_flip=True)
        self.fwd_btn.clicked.connect(self.forward_clicked.emit)
        self.back_btn.setEnabled(False)
        self.fwd_btn.setEnabled(False)
        lay.addWidget(self.back_btn)
        lay.addWidget(self.fwd_btn)
        lay.addSpacing(4)

        cat_path = paths.asset("brand", "cat.png")
        if cat_path.is_file():
            cat_pm = QPixmap(str(cat_path))
            if not cat_pm.isNull():
                cat_lbl = QLabel()
                cat_lbl.setPixmap(cat_pm.scaledToHeight(24, Qt.SmoothTransformation))
                lay.addWidget(cat_lbl)

        self.logo = QLabel()
        logo_path = paths.asset("brand", "logo.png")
        if logo_path.is_file():
            pm = QPixmap(str(logo_path))
            if not pm.isNull():
                self.logo.setPixmap(pm.scaledToHeight(18, Qt.SmoothTransformation))
        if self.logo.pixmap() is None or self.logo.pixmap().isNull():
            self.logo.setText("RITROHUB")
            self.logo.setObjectName("title")
        lay.addWidget(self.logo)
        lay.addStretch(1)

        self.search = QLineEdit()
        self.search.setObjectName("search")
        self.search.setPlaceholderText(i18n.t("top.search"))
        self.search.setFixedHeight(32)
        self.search.setMinimumWidth(260)
        self.search.setMaximumWidth(420)
        self.search.setClearButtonEnabled(True)
        sp = paths.asset("icons", "search.png")
        if sp.is_file():
            self.search.addAction(QIcon(str(sp)), QLineEdit.LeadingPosition)
        self.search.returnPressed.connect(self._submit_search)
        lay.addWidget(self.search, 1)

        self.account_btn = QPushButton(i18n.t("top.login"))
        self.account_btn.setObjectName("account")
        self.account_btn.setCursor(Qt.PointingHandCursor)
        self.account_btn.setFixedHeight(32)
        self.account_btn.setMinimumWidth(120)
        self.account_btn.setMaximumWidth(220)
        self.account_btn.clicked.connect(self.account_clicked.emit)
        lay.addWidget(self.account_btn)
        self._update_account(self.account_btn.text())

    def _submit_search(self) -> None:
        self.search_submitted.emit(self.search.text().strip())

    def set_placeholder(self) -> None:
        self.search.setPlaceholderText(i18n.t("top.search"))

    def set_user(self, name: str) -> None:
        text = (name or "").strip() or i18n.t("top.login")
        if len(text) > 18:
            text = text[:17] + "…"
        self.account_btn.setText(text)
        self._update_account(text)

    def _update_account(self, text: str) -> None:
        self.account_btn.setIcon(QIcon(avatar_pixmap(text, 22, self._accent, self._ink)))
        self.account_btn.setIconSize(QSize(22, 22))

    def set_accent(self, accent: str, ink: str) -> None:
        self._accent = accent
        self._ink = ink
        self._update_account(self.account_btn.text())

    def set_nav_state(self, can_back: bool, can_forward: bool) -> None:
        self.back_btn.setEnabled(can_back)
        self.fwd_btn.setEnabled(can_forward)

    def add_update_button(self, text: str, cb: Callable[[], None]) -> None:
        b = button(text, primary=True)
        b.setFixedHeight(32)
        b.clicked.connect(lambda _=False: cb())
        layout = self.layout()
        layout.insertWidget(layout.count() - 1, b)
        self._update_btn = b


# ---------------------------------------------------------------- dock (base)

class DockItem(QWidget):
    clicked = Signal()

    def __init__(self, icon_name: str, text: str, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setFixedHeight(44)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover, True)
        p = paths.asset("icons", f"{icon_name}.png")
        self._icon = QPixmap(str(p)) if p.is_file() else QPixmap()
        self._text = text
        self._active = False
        self._hover = False

    def set_active(self, active: bool) -> None:
        if active != self._active:
            self._active = active
            self.update()

    def set_text(self, text: str) -> None:
        self._text = text
        self.update()

    def enterEvent(self, event) -> None:
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        r = self.rect()
        rtl = is_rtl(self)
        accent = _accent_color()
        ink = theme.accent_ink(theme.ACCENT_FALLBACK)
        if self._active:
            p.fillRect(r, accent)
        elif self._hover:
            p.fillRect(r, QColor(theme.HOVER))

        pad = 18
        icon_size = 18
        ix = (r.width() - pad - icon_size) if rtl else pad
        irect = QRect(ix, (r.height() - icon_size) // 2, icon_size, icon_size)
        if not self._icon.isNull():
            pm = self._icon.scaled(icon_size, icon_size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            if self._active:
                p.drawPixmap(irect.topLeft(), tinted_pixmap(pm, ink))
            else:
                p.setOpacity(0.7)
                p.drawPixmap(irect, pm)
                p.setOpacity(1.0)

        f = ui_font(10, self._active)
        p.setFont(f)
        p.setPen(QColor(ink if self._active else (theme.TITLE if self._hover else theme.TEXT)))
        fm = QFontMetrics(f)
        tw = max(20, r.width() - pad * 2 - icon_size - 10)
        tx = pad if rtl else (pad + icon_size + 10)
        text = fm.elidedText(self._text, Qt.ElideRight, tw)
        align = lead_align(rtl)
        p.drawText(QRect(tx, 0, tw, r.height()), align, text)
        p.end()


class Dock(QFrame):
    navigate = Signal(str)

    ITEMS = [
        ("store", "nav.store", "home"),
        ("library", "nav.library", "library"),
        ("friends", "nav.friends", "user"),
        ("shop", "nav.shop", "heart"),
        ("minecraft", "minecraft.title", "gamepad"),
        ("account", "nav.account", "shield"),
        ("settings", "nav.settings", "settings"),
    ]

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setObjectName("sidebar")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setFixedWidth(212)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 12, 0, 12)
        lay.setSpacing(2)
        self.items: dict[str, DockItem] = {}
        for key, label_key, icon in self.ITEMS:
            text = i18n.t(label_key)
            item = DockItem(icon, text)
            item.clicked.connect(lambda k=key: self.navigate.emit(k))
            lay.addWidget(item)
            self.items[key] = item
        lay.addStretch(1)
        self.dl_label = label("", "faint", wrap=False)
        self.dl_label.setContentsMargins(18, 0, 18, 0)
        self.dl_label.setVisible(False)
        lay.addWidget(self.dl_label)
        self.version_label = label(i18n.t("sidebar.version", v=APP_VERSION), "faint", wrap=False)
        self.version_label.setContentsMargins(18, 0, 18, 4)
        lay.addWidget(self.version_label)

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        p = QPainter(self)
        r = self.rect()
        x = 0 if is_rtl(self) else r.width() - 1
        p.setPen(QColor(theme.LINE))
        p.drawLine(x, 0, x, r.height())
        p.end()

    def set_active(self, key: str) -> None:
        for k, item in self.items.items():
            item.set_active(k == key)

    def set_download_status(self, active: int, pct: int = 0) -> None:
        if active > 0:
            text = i18n.t("sidebar.downloads_active", n=active)
            if pct > 0:
                text += f" · {pct}%"
            self.dl_label.setText(text)
            self.dl_label.setVisible(True)
        else:
            self.dl_label.setVisible(False)

    def retranslate(self) -> None:
        for key, label_key, _icon in self.ITEMS:
            if key in self.items:
                self.items[key].set_text(i18n.t(label_key))
        self.version_label.setText(i18n.t("sidebar.version", v=APP_VERSION))


# ---------------------------------------------------------------- toast

class Toast(QLabel):
    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setObjectName("toast")
        self.setAlignment(Qt.AlignCenter)
        self.setWordWrap(True)
        self.setMaximumWidth(560)
        self.setVisible(False)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(5000)
        self._timer.timeout.connect(self._dismiss)
        self._slide: Optional[QPropertyAnimation] = None

    def show_message(self, text: str) -> None:
        if not text:
            return
        self.setText(text)
        self.adjustSize()
        parent = self.parentWidget()
        if parent:
            x = (parent.width() - self.width()) // 2
            y = parent.height() - self.height() - 16
            self.move(max(0, x), max(0, y))
            _stop_safely(self._slide)
            anim = QPropertyAnimation(self, b"pos", self)
            anim.setDuration(theme.DUR_REVEAL)
            anim.setStartValue(QPoint(max(0, x), max(0, y) + 18))
            anim.setEndValue(QPoint(max(0, x), max(0, y)))
            anim.setEasingCurve(ease_curve())
            anim.start()
            self._slide = anim
        self.raise_()
        self.show()
        self._timer.start()

    def _dismiss(self) -> None:
        self.hide()


# ---------------------------------------------------------------- select / dialogs

class SelectButton(QPushButton):
    """Square-styled dropdown built on QMenu (no raw QComboBox look)."""

    changed = Signal(str)

    def __init__(self, options: list[tuple[str, str]], value: str = "", parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setObjectName("select")
        self.setCursor(Qt.PointingHandCursor)
        self._options = list(options)
        valid = [k for k, _ in self._options]
        self._value = value if value in valid else (valid[0] if valid else "")
        chev = chevron_down_icon()
        if not chev.isNull():
            self.setIcon(chev)
            self.setIconSize(QSize(12, 12))
        self.clicked.connect(self._open)
        self._refresh()

    def value(self) -> str:
        return self._value

    def set_value(self, value: str) -> None:
        if any(k == value for k, _ in self._options):
            self._value = value
            self._refresh()

    def set_options(self, options: list[tuple[str, str]], value: Optional[str] = None) -> None:
        self._options = list(options)
        if value is not None:
            self._value = value
        self._refresh()

    def _refresh(self) -> None:
        text = next((txt for k, txt in self._options if k == self._value), self._value)
        self.setText(text)

    def _open(self) -> None:
        menu = QMenu(self)
        for key, txt in self._options:
            act = menu.addAction(txt)
            act.setCheckable(True)
            act.setChecked(key == self._value)
            act.triggered.connect(lambda _=False, k=key: self._choose(k))
        pos = self.mapToGlobal(QPoint(0, self.height() + 2))
        menu.exec(pos)

    def _choose(self, key: str) -> None:
        if key != self._value:
            self._value = key
            self._refresh()
            self.changed.emit(key)


class _BaseDialog(QDialog):
    def __init__(self, parent: Optional[QWidget], title: str, width: int = 420):
        super().__init__(parent)
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setModal(True)
        self.setObjectName("dlg")
        self.setFixedWidth(width)
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(14)
        root.addWidget(label(title, "h2"))
        self._root = root

    def showEvent(self, event) -> None:
        super().showEvent(event)
        parent = self.parentWidget()
        if parent is not None:
            win = parent.window()
            g = win.geometry()
            self.move(g.center().x() - self.width() // 2, g.center().y() - self.height() // 2)


class InputDialog(_BaseDialog):
    def __init__(self, parent: Optional[QWidget], title: str, placeholder: str = "", text: str = ""):
        super().__init__(parent, title)
        self.edit = QLineEdit(text)
        self.edit.setPlaceholderText(placeholder)
        self._root.addWidget(self.edit)
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addStretch(1)
        cancel = button(i18n.t("common.cancel"))
        cancel.clicked.connect(self.reject)
        ok = button(i18n.t("common.ok"), primary=True)
        ok.clicked.connect(self._accept)
        row.addWidget(cancel)
        row.addWidget(ok)
        self._root.addLayout(row)
        self.edit.returnPressed.connect(self._accept)
        self._result = ""
        self.edit.setFocus()

    def _accept(self) -> None:
        self._result = self.edit.text().strip()
        self.accept()

    @staticmethod
    def ask(parent: Optional[QWidget], title: str, placeholder: str = "", text: str = "") -> str:
        dlg = InputDialog(parent, title, placeholder, text)
        dlg.exec()
        return dlg._result


class ConfirmDialog(_BaseDialog):
    def __init__(self, parent: Optional[QWidget], title: str, message: str, confirm_text: str = "", danger: bool = False):
        super().__init__(parent, title)
        self._root.addWidget(label(message, "muted"))
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addStretch(1)
        cancel = button(i18n.t("common.cancel"))
        cancel.clicked.connect(self.reject)
        ok = button(confirm_text or i18n.t("common.ok"), danger=danger, primary=not danger)
        ok.clicked.connect(self.accept)
        row.addWidget(cancel)
        row.addWidget(ok)
        self._root.addLayout(row)
        self._confirmed = False

    @staticmethod
    def ask(parent: Optional[QWidget], title: str, message: str, confirm_text: str = "", danger: bool = False) -> bool:
        dlg = ConfirmDialog(parent, title, message, confirm_text, danger)
        return dlg.exec() == QDialog.Accepted
