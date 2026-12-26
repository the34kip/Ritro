"""Steam UI source port for the Ritro launcher.

Copied directly from Steam's own client stylesheet, not re-imagined:
  SteamTracking/SteamTracking  ClientExtracted/steamui/css/ui.css  (master)
    .kazAfamIakw-   library sidebar: width 320px; padding 32px 16px; border-inline 1px #ffffff14
    .S5lyNLyIyDg-  sidebar item: padding 14px 18px; font-size 18px; font-weight 500; margin-bottom 6px;
                    color #ffffffa6; hover background #ffffff12; active ._34iXUofWgGw- background #ffffff21;
                    transition background-color .15s, color .15s
    .yw5HCqvYFNw-  collection row: .uXHcrpEW11k- 16px icon + ._2pEfNHw1jpQ- 12px/700 label, color .3s
    .QNxOM2pwDjk-  tile hover: transform scale(1.02), transition .3s cubic-bezier(0.16, 0.86, 0.43, 0.99)
    .zYX3D27Vovg-  capsule grid: gap 12px
    .nHdn-Ea4zSg-  Library Home "Recent Games" shelf: heading clamp(1rem, 1.75cqi, 1.5rem) weight 600,
                    subtitle clamp(.75rem, 1.5cqi, 1.25rem), margin-bottom 20px, gap 8px
    .jQDeazzGQps-  shelf capsule: width 320px; height 320/1.6 = 200px; padding 12px; flex-end
    .mxYjuHGbhZo-  shelf capsule title: font-size 16px; font-weight 500

Colours stay Ritro's (black/white square theme); only Steam's structure, metrics, motion and
hover/active alphas are copied.
"""
from __future__ import annotations

from typing import Any, Iterable, Optional

from PySide6.QtCore import QEasingCurve, QRect, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFontMetrics, QLinearGradient, QPainter, QPixmap
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QPushButton, QScrollArea, QVBoxLayout, QWidget

from .. import i18n
from ..models import Card
from . import theme
from .cover_loader import CoverLoader, clean_appid, steam_art_url, steam_art_urls
from .widgets import HeroBanner, clear_layout, cover_source_rect, is_rtl, label, ui_font

STEAM_HOVER_MS = 150
STEAM_TILE_MS = 300
STEAM_CARD_W = 220
STEAM_GAP = 12
STEAM_SHELF_W = 320
STEAM_SHELF_H = 200
STEAM_ROW_H = 32
STEAM_ICON = 16

RITRO_IMAGE_LOGOS = "https://raw.githubusercontent.com/the34kip/ritro-images/main/logos/steam"
STEAM_CDN = "https://shared.steamstatic.com/store_item_assets/steam/apps"

# Extra strings for this pass (kept beside the Steam UI code so i18n.py parity stays untouched).
_EXTRA: dict[str, dict[str, str]] = {
    "fa": {
        "nav.home": "خانه",
        "library.recent": "بازیهای اخیر",
        "library.recent_sub": "از همون جایی که موندی ادامه بده",
        "library.all_games": "همه بازیها",
        "library.collections": "مجموعهها",
        "library.installed_n": "{n} بازی نصب شده",
        "game.properties": "ویژگیها",
        "game.props_title": "ویژگیهای بازی",
        "game.props_close": "بستن",
        "game.props_path": "مسیر نصب",
        "game.props_exe": "فایل اجرایی",
        "game.props_appid": "App ID ریترو",
        "game.props_source": "منبع",
        "game.props_version": "نسخه",
        "game.cloud": "ابر",
        "game.cloud_synced": "همگام",
        "game.cloud_off": "تنظیم نشده",
    },
    "en": {
        "nav.home": "Home",
        "library.recent": "Recent Games",
        "library.recent_sub": "Pick up where you left off",
        "library.all_games": "All Games",
        "library.collections": "Collections",
        "library.installed_n": "{n} installed",
        "game.properties": "Properties",
        "game.props_title": "Game Properties",
        "game.props_close": "Close",
        "game.props_path": "Install path",
        "game.props_exe": "Executable",
        "game.props_appid": "Ritro App ID",
        "game.props_source": "Source",
        "game.props_version": "Version",
        "game.cloud": "Cloud",
        "game.cloud_synced": "Synced",
        "game.cloud_off": "Not set up",
    },
    "ru": {
        "nav.home": "Главная",
        "library.recent": "Недавние игры",
        "library.recent_sub": "Продолжите с места, где остановились",
        "library.all_games": "Все игры",
        "library.collections": "Коллекции",
        "library.installed_n": "{n} установлено",
        "game.properties": "Свойства",
        "game.props_title": "Свойства игры",
        "game.props_close": "Закрыть",
        "game.props_path": "Папка установки",
        "game.props_exe": "Исполняемый файл",
        "game.props_appid": "Ritro App ID",
        "game.props_source": "Источник",
        "game.props_version": "Версия",
        "game.cloud": "Облако",
        "game.cloud_synced": "Синхронизировано",
        "game.cloud_off": "Не настроено",
    },
}


def tr(key: str, **kw) -> str:
    lang = i18n.get_language()
    table = _EXTRA.get(lang) or _EXTRA["fa"]
    text = table.get(key) or i18n.STRINGS.get(lang, {}).get(key) or i18n.STRINGS["fa"].get(key) or key
    return text.format(**kw) if kw else text


def logo_urls(appid) -> list[str]:
    aid = clean_appid(appid)
    if not aid:
        return []
    urls = [f"{RITRO_IMAGE_LOGOS}/{aid}.webp", f"{RITRO_IMAGE_LOGOS}/{aid}.png", steam_art_url(aid, "logo")]
    cdn = f"{STEAM_CDN}/{aid}/logo.png"
    if cdn not in urls:
        urls.append(cdn)
    return urls


def icon_urls(appid) -> list[str]:
    aid = clean_appid(appid)
    if not aid:
        return []
    return logo_urls(aid) + steam_art_urls(aid)


def _ease() -> QEasingCurve:
    return QEasingCurve(QEasingCurve.OutCubic)


class _AnimatedButton(QPushButton):
    """Base: 150ms hover/active fades painted by hand so QSS cannot break them."""

    def __init__(self, text: str = "", parent: Optional[QWidget] = None):
        super().__init__(text, parent)
        self.setFlat(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover, True)
        self._hover = 0.0
        self._active = 0.0
        self._hover_anim = self._mk(self._on_hover)
        self._active_anim = self._mk(self._on_active)

    def _mk(self, cb) -> QVariantAnimation:
        a = QVariantAnimation(self)
        a.setDuration(STEAM_HOVER_MS)
        a.setEasingCurve(_ease())
        a.valueChanged.connect(lambda v: cb(float(v or 0.0)))
        return a

    def _on_hover(self, v: float) -> None:
        self._hover = v
        self.update()

    def _on_active(self, v: float) -> None:
        self._active = v
        self.update()

    @staticmethod
    def _to(anim: QVariantAnimation, cur: float, target: float) -> None:
        anim.stop()
        anim.setStartValue(cur)
        anim.setEndValue(target)
        anim.start()

    def enterEvent(self, event) -> None:
        self._to(self._hover_anim, self._hover, 1.0)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._to(self._hover_anim, self._hover, 0.0)
        super().leaveEvent(event)

    def setActive(self, on: bool) -> None:
        self._to(self._active_anim, self._active, 1.0 if on else 0.0)


class SteamTabButton(_AnimatedButton):
    """Top navigation tab (64px, 20px bold, 3px active underline, hover #ffffff12)."""

    def __init__(self, text: str = "", parent: Optional[QWidget] = None):
        super().__init__(text, parent)
        self.setObjectName("navTab")
        self.setFixedHeight(63)
        self.setMinimumWidth(96)

    def setText(self, text: str) -> None:  # noqa: N802 (Qt API)
        super().setText(text)
        self.updateGeometry()

    def sizeHint(self) -> QSize:  # noqa: N802
        fm = QFontMetrics(ui_font(14.5, True))
        return QSize(fm.horizontalAdvance(self.text()) + 34, 63)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        r = self.rect()
        alpha = int(min(1.0, max(self._hover, self._active)) * 18)  # #ffffff12
        if alpha > 0:
            p.fillRect(r, QColor(255, 255, 255, alpha))
        if self._active > 0.01:
            accent = QColor(theme.ACCENT_FALLBACK)
            accent.setAlphaF(max(0.0, min(1.0, self._active)))
            p.fillRect(QRect(0, r.height() - 3, r.width(), 3), accent)
        text_col = QColor(theme.TITLE if max(self._hover, self._active) > 0.5 else theme.MUTED)
        p.setPen(text_col)
        p.setFont(ui_font(14.5, True))
        rtl = is_rtl(self)
        p.drawText(r.adjusted(16, 0, -16, -2), (Qt.AlignRight if rtl else Qt.AlignLeft) | Qt.AlignVCenter, self.text())
        p.end()


class SteamSideItem(_AnimatedButton):
    """Library sidebar item (Home / collections): 14x18 padding, 18px/500, active #ffffff21."""

    def __init__(self, text: str = "", parent: Optional[QWidget] = None):
        super().__init__(text, parent)
        self.setObjectName("steamSide")
        self.setFixedHeight(52)

    def setText(self, text: str) -> None:  # noqa: N802
        super().setText(text)
        self.updateGeometry()

    def sizeHint(self) -> QSize:  # noqa: N802
        fm = QFontMetrics(ui_font(13.5, False))
        return QSize(fm.horizontalAdvance(self.text()) + 110, 52)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        r = self.rect()
        alpha = min(33, int(18 * self._hover + 33 * self._active))
        if alpha > 0:
            p.fillRect(r, QColor(255, 255, 255, alpha))
        t = max(self._hover, self._active)
        col = QColor(theme.TEXT)
        col.setAlphaF(0.65 + 0.35 * t)
        p.setPen(col)
        p.setFont(ui_font(13.5, False))
        rtl = is_rtl(self)
        p.drawText(r.adjusted(18, 0, -18, 0), (Qt.AlignRight if rtl else Qt.AlignLeft) | Qt.AlignVCenter, self.text())
        p.end()


class SteamGameRow(QWidget):
    """Sidebar game row: 16px icon + title, 32px high, hover #ffffff12, click opens the game."""

    clicked = Signal(object)

    def __init__(
        self,
        item: dict[str, Any],
        covers: CoverLoader,
        urls: Iterable[str],
        key: str,
        title: str,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.item = item
        self.title = title
        self._hover = 0.0
        self._icon: Optional[QPixmap] = None
        self._icon_key = key
        self.setFixedHeight(STEAM_ROW_H)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover, True)
        self.setToolTip(title)
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(STEAM_HOVER_MS)
        self._anim.setEasingCurve(_ease())
        self._anim.valueChanged.connect(self._on_anim)
        covers.loaded.connect(self._on_loaded)
        pm = covers.request(self._icon_key, [u for u in urls if u])
        if pm is not None:
            self._set_icon(pm)

    def _on_anim(self, value) -> None:
        self._hover = float(value or 0.0)
        self.update()

    def _on_loaded(self, key: str, pixmap: QPixmap) -> None:
        if key and key == self._icon_key:
            self._set_icon(pixmap)

    def _set_icon(self, pm: QPixmap) -> None:
        if pm is not None and not pm.isNull():
            self._icon = pm.scaled(STEAM_ICON, STEAM_ICON, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            self.update()

    def enterEvent(self, event) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._hover)
        self._anim.setEndValue(1.0)
        self._anim.start()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._hover)
        self._anim.setEndValue(0.0)
        self._anim.start()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit(self.item)
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        r = self.rect()
        if self._hover > 0.01:
            p.fillRect(r, QColor(255, 255, 255, int(18 * self._hover)))
        rtl = is_rtl(self)
        ix = (r.width() - 8 - STEAM_ICON) if rtl else 8
        iy = (r.height() - STEAM_ICON) // 2
        if self._icon is not None and not self._icon.isNull():
            p.drawPixmap(ix, iy, self._icon)
        else:
            p.fillRect(QRect(ix, iy, STEAM_ICON, STEAM_ICON), QColor(theme.SURFACE2))
            p.setPen(QColor(theme.FAINT))
            p.setFont(ui_font(7, True))
            p.drawText(QRect(ix, iy, STEAM_ICON, STEAM_ICON), Qt.AlignCenter, (self.title or "?").strip()[:1].upper())
        p.setFont(ui_font(9.5, False))
        p.setPen(QColor(theme.TITLE if self._hover > 0.5 else theme.TEXT))
        tx = QRect(8 + STEAM_ICON + 8, 0, max(10, r.width() - (8 + STEAM_ICON + 8) * 2), r.height())
        fm = QFontMetrics(p.font())
        text = fm.elidedText(self.title, Qt.ElideRight, tx.width())
        p.drawText(tx, (Qt.AlignRight if rtl else Qt.AlignLeft) | Qt.AlignVCenter, text)
        p.end()


class SteamCapsuleCard(QWidget):
    """Library Home shelf capsule (Steam .jQDeazzGQps-): 320x200 landscape art, 12px padding."""

    clicked = Signal(object)
    W = STEAM_SHELF_W
    H = STEAM_SHELF_H

    def __init__(
        self,
        item: dict[str, Any],
        covers: CoverLoader,
        urls: list[str],
        key: str,
        title: str,
        subtitle: str = "",
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.item = item
        self.title = title
        self.subtitle = subtitle
        self._key = key
        self._pix: Optional[QPixmap] = None
        self._hover = 0.0
        self.setFixedSize(self.W, self.H)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover, True)
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(STEAM_TILE_MS)
        self._anim.setEasingCurve(_ease())
        self._anim.valueChanged.connect(self._on_anim)
        covers.loaded.connect(self._on_loaded)
        pm = covers.request(f"shelf:{key}", [u for u in urls if u])
        if pm is not None:
            self._pix = pm

    def _on_anim(self, value) -> None:
        self._hover = float(value or 0.0)
        self.update()

    def _on_loaded(self, key: str, pixmap: QPixmap) -> None:
        if key == f"shelf:{self._key}":
            self._pix = pixmap
            self.update()

    def enterEvent(self, event) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._hover)
        self._anim.setEndValue(1.0)
        self._anim.start()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._hover)
        self._anim.setEndValue(0.0)
        self._anim.start()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit(self.item)
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        r = self.rect()
        p.setClipRect(r)
        scale = 1.0 + 0.02 * self._hover  # Steam .QNxOM2pwDjk- scale(1.02)
        cx, cy = r.width() / 2, r.height() / 2
        p.translate(cx, cy)
        p.scale(scale, scale)
        p.translate(-cx, -cy)
        p.fillRect(r, QColor(theme.SURFACE2))
        if self._pix is not None and not self._pix.isNull():
            src = cover_source_rect(self._pix, r.width() / max(1, r.height()))
            p.drawPixmap(r, self._pix, src)
        gb = QLinearGradient(0, r.height() * 0.45, 0, r.height())
        gb.setColorAt(0.0, QColor(0, 0, 0, 0))
        gb.setColorAt(1.0, QColor(0, 0, 0, 220))
        p.fillRect(r, gb)
        if self._hover > 0.01:
            p.fillRect(r, QColor(255, 255, 255, int(12 * self._hover)))
        rtl = is_rtl(self)
        align = (Qt.AlignRight if rtl else Qt.AlignLeft) | Qt.AlignBottom
        p.setPen(QColor(theme.TITLE))
        p.setFont(ui_font(12, True))
        p.drawText(r.adjusted(12, 0, -12, -24), align, self.title)
        if self.subtitle:
            p.setPen(QColor(theme.TEXT))
            p.setFont(ui_font(8.5, False))
            p.drawText(r.adjusted(12, 0, -12, -8), align, self.subtitle)
        p.end()


class SteamShelf(QWidget):
    """Library Home shelf (Steam .nHdn-Ea4zSg-): heading + subtitle + horizontal row of capsules."""

    card_clicked = Signal(object)

    def __init__(self, title: str, subtitle: str, cards: list[dict[str, Any]], covers: CoverLoader, parent: Optional[QWidget] = None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        head = QWidget()
        hl = QVBoxLayout(head)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(2)
        hl.addWidget(label(title, "h2", wrap=False))
        if subtitle:
            hl.addWidget(label(subtitle, "muted", wrap=False))
        lay.addWidget(head)
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setFrameShape(QScrollArea.NoFrame)
        scroll.setFixedHeight(STEAM_SHELF_H + 16)
        inner = QWidget()
        row = QHBoxLayout(inner)
        row.setContentsMargins(0, 4, 0, 4)
        row.setSpacing(8)  # Steam .G-LD8NIz4gI- gap: 8px
        for c in cards:
            card = SteamCapsuleCard(c["item"], covers, c["urls"], c["key"], c["title"], c.get("subtitle", ""))
            card.clicked.connect(self.card_clicked.emit)
            row.addWidget(card, 0, Qt.AlignTop)
        row.addStretch(1)
        scroll.setWidget(inner)
        lay.addWidget(scroll)


class SteamCard(QWidget):
    """2:3 library card at Steam's ~220px library capsule width, hover scale 1.02 (Steam .QNxOM2pwDjk-)."""

    clicked = Signal(object)

    def __init__(self, card: Card, cover_loader: CoverLoader, base_url: str, card_w: int = STEAM_CARD_W, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.card = card
        self.cover_loader = cover_loader
        self.base_url = base_url
        self.card_w = int(card_w)
        self.cover_h = int(round(self.card_w * 1.5))
        self.body_h = 56
        self.total_h = self.cover_h + self.body_h
        self._hover = 0.0
        self._pixmap: Optional[QPixmap] = None
        self._cover_key = f"card:{card.id}:{card.slug or card.title}:{self.card_w}"
        self.setFixedSize(self.card_w, self.total_h)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover, True)
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(STEAM_TILE_MS)
        self._anim.setEasingCurve(_ease())
        self._anim.valueChanged.connect(self._on_anim)
        cover_loader.loaded.connect(self._on_cover)
        self._request_cover()

    def _on_anim(self, value) -> None:
        self._hover = float(value or 0.0)
        self.update()

    def enterEvent(self, event) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._hover)
        self._anim.setEndValue(1.0)
        self._anim.start()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._hover)
        self._anim.setEndValue(0.0)
        self._anim.start()
        super().leaveEvent(event)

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

    def _on_cover(self, key: str, pixmap: QPixmap) -> None:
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
        r = self.rect()
        p.setClipRect(r)
        rtl = is_rtl(self)
        cx, cy = r.width() / 2, r.height() / 2
        p.translate(cx, cy)
        scale = 1.0 + 0.02 * self._hover
        p.scale(scale, scale)
        p.translate(-cx, -cy)
        cover_rect = QRect(0, 0, self.card_w, self.cover_h)
        if self._pixmap is not None and not self._pixmap.isNull():
            src = cover_source_rect(self._pixmap, self.card_w / max(1, self.cover_h))
            p.drawPixmap(cover_rect, self._pixmap, src)
        else:
            p.fillRect(cover_rect, QColor(theme.SURFACE2))
            p.setPen(QColor(theme.FAINT))
            p.setFont(ui_font(10, True))
            p.drawText(cover_rect, Qt.AlignCenter, "RITRO")
        if self._hover > 0.01:
            p.fillRect(cover_rect, QColor(255, 255, 255, int(10 * self._hover)))
        align = (Qt.AlignRight if rtl else Qt.AlignLeft) | Qt.AlignVCenter
        f_title = ui_font(10.5, True)
        fm_title = QFontMetrics(f_title)
        title = fm_title.elidedText(self.card.title or "—", Qt.ElideRight, self.card_w)
        p.setFont(f_title)
        p.setPen(QColor(theme.TITLE))
        p.drawText(QRect(0, self.cover_h + 8, self.card_w, 20), align, title)
        meta_bits = []
        if self.card.rating_avg > 0:
            meta_bits.append(f"{self.card.rating_avg:.1f}/5")
        if self.card.size_label:
            meta_bits.append(self.card.size_label)
        elif self.card.version:
            meta_bits.append(self.card.version)
        if not meta_bits:
            meta_bits.append(self.card.kind_label or self.card.kind or "")
        f_meta = ui_font(9)
        fm_meta = QFontMetrics(f_meta)
        meta = fm_meta.elidedText(" · ".join(meta_bits), Qt.ElideRight, self.card_w)
        p.setFont(f_meta)
        p.setPen(QColor(theme.MUTED))
        p.drawText(QRect(0, self.cover_h + 30, self.card_w, 20), align, meta)
        if self._hover > 0.02:
            p.fillRect(QRect(0, self.total_h - 2, self.card_w, 2), QColor(theme.ACCENT_FALLBACK))
        p.end()


class SteamCardGrid(QWidget):
    """Grid of SteamCard with Steam's 12px gap (.zYX3D27Vovg-)."""

    card_clicked = Signal(object)

    def __init__(self, cover_loader: CoverLoader, base_url: str, card_w: int = STEAM_CARD_W, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.cover_loader = cover_loader
        self.base_url = base_url
        self.card_w = int(card_w)
        self._cards: list[Card] = []
        self._widgets: list[SteamCard] = []
        self._cols = 0
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setHorizontalSpacing(STEAM_GAP)
        self._grid.setVerticalSpacing(STEAM_GAP)
        self._grid.setAlignment(Qt.AlignTop | Qt.AlignLeft)

    def clear(self) -> None:
        clear_layout(self._grid)
        self._widgets = []

    def set_cards(self, cards: list[Card], cols: Optional[int] = None) -> None:
        self._cards = list(cards)
        if cols is None:
            cols = self._fit_cols()
        self._rebuild(max(2, int(cols)))

    def _fit_cols(self) -> int:
        return max(2, (max(320, self.width()) + STEAM_GAP) // (self.card_w + STEAM_GAP))

    def _rebuild(self, cols: int) -> None:
        self.clear()
        self._cols = max(2, cols)
        align = Qt.AlignTop | Qt.AlignLeft
        for i, card in enumerate(self._cards):
            w = SteamCard(card, self.cover_loader, self.base_url, self.card_w)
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


class SteamHeroBanner(HeroBanner):
    """HeroBanner + the game's own logo drawn on the hero art (Steam AppHub shows the logo, not text)."""

    def __init__(self, covers: CoverLoader, height: int = 360, parent: Optional[QWidget] = None):
        super().__init__(covers, height=height, parent=parent)
        self._logo_key = ""
        self._logo: Optional[QPixmap] = None
        covers.loaded.connect(self._on_logo_loaded)

    def set_content(self, eyebrow, title, meta, summary, actions, key, urls, sgdb=None) -> None:  # noqa: N802
        self._logo_key = ""
        self._logo = None
        super().set_content(eyebrow, title, meta, summary, actions, key, urls, sgdb)

    def set_logo(self, appid, tag: str = "") -> None:
        urls = logo_urls(appid)
        if not urls:
            return
        self._logo_key = f"logo:{clean_appid(appid)}:{tag}"
        pm = self._covers.request(self._logo_key, urls)
        if pm is not None:
            self._apply_logo(pm)

    def _on_logo_loaded(self, key: str, pixmap: QPixmap) -> None:
        if self._logo_key and key == self._logo_key:
            self._apply_logo(pixmap)

    def _apply_logo(self, pm: QPixmap) -> None:
        if pm is None or pm.isNull():
            return
        self._logo = pm
        try:
            self.title.setVisible(False)
        except RuntimeError:
            pass
        self.update()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        logo = self._logo
        if logo is None or logo.isNull():
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        max_w = min(460, int(self.width() * 0.42))
        max_h = 132
        scaled = logo.scaled(max_w, max_h, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        rtl = is_rtl(self)
        x = (self.width() - 34 - scaled.width()) if rtl else 34
        y = 56
        p.drawPixmap(x, y, scaled)
        p.end()
