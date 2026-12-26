"""Store page: Steam-store layout (top category bar, hero banner, wide capsule shelves, search grid)."""
from __future__ import annotations

import json
from typing import Callable, Optional

from PySide6.QtCore import QEasingCurve, QRect, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFontMetrics, QLinearGradient, QPainter, QPixmap
from PySide6.QtWidgets import QFrame, QHBoxLayout, QPushButton, QScrollArea, QVBoxLayout, QWidget

from ... import i18n
from ... import store as local_store
from ...models import Card, FeedData
from .. import theme
from ..async_util import run_async
from ..context import AppContext
from ..cover_loader import CoverLoader, capsule_key, card_capsule_urls, hero_key, steam_art_urls, steam_hero_urls
from ..steam_ui import SteamCardGrid, SteamHeroBanner
from ..widgets import (
    OnboardingChecklist,
    ScrollPage,
    button,
    clear_layout,
    cover_source_rect,
    is_rtl,
    label,
    ui_font,
)

STEAM_WIDE_W = 380
STEAM_WIDE_H = 178


def _ease() -> QEasingCurve:
    return QEasingCurve(QEasingCurve.OutCubic)


class StorePage(QWidget):
    """Steam-style store: horizontal browse/sort/category bar + scrolling home hero and shelves."""

    KINDS = [
        ("", "store.all"),
        ("game", "store.game"),
        ("mod", "store.mod"),
        ("localization", "store.localization"),
        ("tool", "store.tool"),
    ]
    SORTS = [("newest", "store.sort_newest"), ("popular", "store.sort_popular"), ("rating", "store.sort_rating")]

    def __init__(self, ctx: AppContext, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.ctx = ctx
        self.kind = ""
        self.sort = "newest"
        self.query = ""
        self.results: list[Card] = []
        self.total = 0
        self.offset = 0
        self.limit = 24
        self.loading = False
        self._feed_loaded = False
        self._feed: Optional[FeedData] = None
        self._listing = False
        self._active_sort_label = "store.sort_newest"

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Steam store horizontal sub-navigation (Browse / sort tabs / categories).
        subnav = QFrame()
        subnav.setObjectName("storeSubNav")
        subnav.setAttribute(Qt.WA_StyledBackground, True)
        subnav.setFixedHeight(46)
        nav = QHBoxLayout(subnav)
        nav.setContentsMargins(24, 0, 24, 0)
        nav.setSpacing(2)
        self.nav_btns: dict[str, QPushButton] = {}

        def add_nav(key: str, text: str, cb: Callable[[], None]) -> QPushButton:
            b = QPushButton(text)
            b.setObjectName("storeNavBtn")
            b.setProperty("active", "false")
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False: cb())
            nav.addWidget(b)
            self.nav_btns[key] = b
            return b

        add_nav("home", i18n.t("store.home"), self.go_home)
        nav.addSpacing(10)
        for key, label_key in (("newest", "store.sort_newest"), ("popular", "store.sort_popular"), ("rating", "store.sort_rating")):
            add_nav("sort_" + key, i18n.t(label_key), lambda k=key: self.set_sort(k))
        nav.addSpacing(18)
        for key, label_key in self.KINDS:
            add_nav("kind_" + (key or "all"), i18n.t(label_key), lambda k=key: self.set_kind(k))
        nav.addStretch(1)
        root.addWidget(subnav)

        self.sp = ScrollPage(margins=(24, 16, 24, 32), spacing=18)
        self.scroll = self.sp.scroll
        self.container = self.sp.container
        self.body = self.sp.body
        root.addWidget(self.sp, 1)
        self._sync_rail()

    def _sync_rail(self) -> None:
        for key, b in self.nav_btns.items():
            active = False
            if key == "home":
                active = not self._listing and not self.query and not self.kind
            elif key.startswith("sort_"):
                active = self._listing and self.sort == key[5:] and not self.kind
            elif key.startswith("kind_"):
                active = self.kind == ("" if key == "kind_all" else key[5:])
            b.setProperty("active", "true" if active else "false")
            b.style().unpolish(b)
            b.style().polish(b)

    # ------------------------------------------------------------ navigation

    def refresh(self) -> None:
        if self.query:
            self.search(self.query, reset=True)
        elif self._feed is None:
            self.load_feed()
        else:
            self._render_feed(self._feed)

    def set_kind(self, kind: str) -> None:
        self.kind = kind
        self._sync_rail()
        if not self.query and not kind:
            self.go_home()
            return
        self.search(self.query, reset=True)

    def set_sort(self, key: str) -> None:
        self.sort = key or "newest"
        self._sync_rail()
        self.search(self.query, reset=True)

    def _sort_changed(self, value: str) -> None:
        self.set_sort(value)

    def go_home(self) -> None:
        self.query = ""
        self.kind = ""
        self._listing = False
        self._sync_rail()
        if self._feed is not None:
            self._render_feed(self._feed)
        else:
            self.load_feed()

    def submit_search(self, query: str) -> None:
        self.query = query
        if not query:
            self.go_home()
        else:
            self.search(query, reset=True)

    # ------------------------------------------------------------ onboarding

    def _onboarding_widget(self) -> Optional[OnboardingChecklist]:
        try:
            if local_store.cache_read("onboarding_done") == "1":
                return None
        except Exception:
            pass
        installed = local_store.load_installed()
        steps = [
            {"text": i18n.t("onboarding.login"), "done": bool(self.ctx.logged_in), "action": i18n.t("onboarding.login_action"), "cb": lambda: self.ctx.navigate("account")},
            {"text": i18n.t("onboarding.scan"), "done": bool(installed), "action": i18n.t("onboarding.scan_action"), "cb": lambda: self.ctx.navigate("library")},
            {"text": i18n.t("onboarding.pick"), "done": bool(installed) or bool(local_store.load_favs()), "action": i18n.t("onboarding.pick_action"), "cb": lambda: self.ctx.navigate("library")},
        ]
        if all(s["done"] for s in steps):
            try:
                local_store.cache_write("onboarding_done", "1")
            except Exception:
                pass
            return None
        box = OnboardingChecklist(i18n.t("onboarding.title"), i18n.t("onboarding.subtitle"))
        box.set_steps(steps)
        return box

    # ------------------------------------------------------------ loading skeleton

    def _show_loading(self, text: str = "") -> None:
        clear_layout(self.body)
        hero = QFrame()
        hero.setObjectName("skeleton")
        hero.setAttribute(Qt.WA_StyledBackground, True)
        hero.setFixedHeight(300)
        hl = QVBoxLayout(hero)
        hl.addStretch(1)
        lbl = label(text or i18n.t("store.loading"), "muted", wrap=False)
        lbl.setAlignment(Qt.AlignCenter)
        hl.addWidget(lbl)
        hl.addStretch(1)
        self.body.addWidget(hero)
        for _ in range(2):
            row = QHBoxLayout()
            row.setSpacing(12)
            for _ in range(3):
                c = QFrame()
                c.setObjectName("skeletonCard")
                c.setAttribute(Qt.WA_StyledBackground, True)
                c.setFixedSize(300, 150)
                row.addWidget(c)
            self.body.addLayout(row)

    # ------------------------------------------------------------ feed

    def load_feed(self) -> None:
        self._show_loading()
        api = self.ctx.api

        def done(feed: FeedData) -> None:
            self._feed_loaded = True
            self._feed = feed
            self._render_feed(feed)

        def fail(err: str) -> None:
            cached = local_store.cache_read("feed.json")
            if cached:
                try:
                    feed = FeedData.from_json(json.loads(cached))
                    self.ctx.offline = True
                    self._feed = feed
                    self._render_feed(feed)
                    return
                except ValueError:
                    pass
            self._clear()
            self.body.addWidget(label(i18n.t("store.empty") + " " + i18n.t("top.offline"), "muted"))
            retry = button(i18n.t("common.retry"), primary=True)
            retry.clicked.connect(self.load_feed)
            self.body.addWidget(retry, 0, Qt.AlignLeft)

        def work() -> FeedData:
            feed = api.feed()
            try:
                local_store.cache_write(
                    "feed.json",
                    json.dumps(
                        {
                            "top_picks": [c.__dict__ for c in feed.top_picks],
                            "rows": [
                                {"key": r.key, "title": r.title, "eyebrow": r.eyebrow, "items": [c.__dict__ for c in r.items]}
                                for r in feed.rows
                            ],
                        },
                        ensure_ascii=False,
                    ),
                )
            except Exception:
                pass
            return feed

        run_async(work, done, fail)

    def _hero_urls(self, card: Card) -> list[str]:
        urls: list[str] = []
        if card.steam_appid:
            urls.extend(steam_hero_urls(card.steam_appid))
        if card.cover:
            urls.append(self.ctx.api.abs(card.cover))
        urls.extend(steam_art_urls(card.steam_appid))
        return urls

    def _wide_urls(self, card: Card) -> list[str]:
        urls = list(card_capsule_urls(card, self.ctx.api.base))
        if card.cover:
            direct = self.ctx.api.abs(card.cover)
            if direct and direct not in urls:
                urls.append(direct)
        return urls

    def _render_feed(self, feed: FeedData) -> None:
        self._clear()
        hero_card: Optional[Card] = feed.top_picks[0] if feed.top_picks else None
        if hero_card is None:
            for row in feed.rows:
                if row.items:
                    hero_card = row.items[0]
                    break
        if hero_card is not None:
            banner = SteamHeroBanner(self.ctx.covers, height=300)
            meta_bits = []
            if hero_card.kind_label:
                meta_bits.append(hero_card.kind_label)
            if hero_card.rating_avg > 0:
                meta_bits.append(f"{hero_card.rating_avg:.1f}/5")
            if hero_card.size_label:
                meta_bits.append(hero_card.size_label)
            banner.set_content(
                i18n.t("store.hero_eyebrow"),
                hero_card.title or "",
                " · ".join(meta_bits),
                hero_card.summary or "",
                [(i18n.t("store.hero_open"), True, lambda c=hero_card: self.ctx.open_detail(c.id))],
                hero_key(hero_card),
                self._hero_urls(hero_card),
                (hero_card.steam_appid, hero_card.title) if hero_card.steam_appid else None,
            )
            if hero_card.steam_appid:
                banner.set_logo(hero_card.steam_appid, str(hero_card.slug or hero_card.title))
            self.body.addWidget(banner)

        ob = self._onboarding_widget()
        if ob is not None:
            self.body.addWidget(ob)

        if feed.top_picks:
            self._add_row(i18n.t("store.top_picks"), feed.top_picks)
        for row in feed.rows:
            self._add_row(row.title, row.items, row.eyebrow)
        if not feed.rows and not feed.top_picks:
            self.body.addWidget(label(i18n.t("store.empty"), "muted"))

    def _add_row(self, title: str, cards: list[Card], eyebrow: str = "") -> None:
        if not cards:
            return
        shelf = SteamWideShelf(title, eyebrow, cards, self.ctx.covers, self._wide_urls)
        shelf.card_clicked.connect(lambda card: self.ctx.open_detail(card.id))
        self.body.addWidget(shelf)

    # ------------------------------------------------------------ search

    def search(self, query: str, reset: bool = True) -> None:
        if self.loading:
            return
        self.query = query
        self._listing = True
        self._sync_rail()
        self.loading = True
        extra_lbl = None
        if reset:
            self.offset = 0
            self.results = []
            self._clear()
            self._show_loading(i18n.t("store.loading"))
        else:
            extra_lbl = label(i18n.t("store.loading"), "muted")
            self.body.addWidget(extra_lbl)
        start = self.offset
        q, kind, sort = self.query, self.kind, self.sort
        api = self.ctx.api

        def done(res) -> None:
            self.loading = False
            items, total = res
            self.offset = start + len(items)
            self.total = total
            if extra_lbl is not None:
                extra_lbl.setParent(None)
            if reset:
                self._clear()
            self.results.extend(items)
            self._render_results(items, first_page=reset)

        def fail(err: str) -> None:
            self.loading = False
            if extra_lbl is not None:
                extra_lbl.setParent(None)
            self._clear()
            self.body.addWidget(label(i18n.t("store.empty"), "muted"))
            retry = button(i18n.t("common.retry"))
            retry.clicked.connect(lambda: self.search(self.query, reset=True))
            self.body.addWidget(retry, 0, Qt.AlignLeft)

        run_async(lambda: api.downloads(q=q, kind=kind, sort=sort, limit=self.limit, offset=start), done, fail)

    def _listing_title(self) -> str:
        if self.kind:
            return i18n.t(dict(self.KINDS).get(self.kind, "store.all"))
        return i18n.t(dict(self.SORTS).get(self.sort, self._active_sort_label))

    def _render_results(self, items: list[Card], first_page: bool) -> None:
        if first_page:
            if not self.query:
                self.body.addWidget(label(self._listing_title(), "h1", wrap=False))
            self.body.addWidget(label(i18n.t("store.results", n=self.total), "muted", wrap=False))
        if not items and self.offset == 0:
            self.body.addWidget(label(i18n.t("store.empty"), "muted"))
            return
        card_w = 200
        gap = 16
        grid = SteamCardGrid(self.ctx.covers, self.ctx.api.base, card_w=card_w)
        grid.card_clicked.connect(lambda card: self.ctx.open_detail(card.id))
        cols = max(2, (max(400, self.width() - 70) + gap) // (card_w + gap))
        grid.set_cards(items, cols)
        self.body.addWidget(grid)
        if self.offset < self.total:
            more = button(i18n.t("store.more"))
            more.clicked.connect(lambda: self.search(self.query, reset=False))
            self.body.addWidget(more, 0, Qt.AlignLeft)

    def _clear(self) -> None:
        clear_layout(self.body)


class SteamWideCard(QWidget):
    """Wide store capsule (Steam store home tile ~380x178 landscape capsule)."""

    clicked = Signal(object)

    def __init__(self, card: Card, covers: CoverLoader, urls: list[str], parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.card = card
        self._urls = [u for u in urls if u]
        self._key = capsule_key(card)
        self._pix: Optional[QPixmap] = None
        self._hover = 0.0
        self.setFixedSize(STEAM_WIDE_W, STEAM_WIDE_H)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover, True)
        self.setToolTip(card.title or "")
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(300)
        self._anim.setEasingCurve(_ease())
        self._anim.valueChanged.connect(self._on_anim)
        sgdb = (card.steam_appid, card.title) if card.steam_appid else None
        pm = covers.load(self._key, self._urls, self._on_loaded, sgdb)
        if pm is not None:
            self._pix = pm

    def _on_anim(self, value) -> None:
        self._hover = float(value or 0.0)
        self.update()

    def _on_loaded(self, key: str, pm: QPixmap) -> None:
        if key == self._key:
            self._pix = pm
            self.update()

    def enterEvent(self, event) -> None:
        self._anim.stop(); self._anim.setStartValue(self._hover); self._anim.setEndValue(1.0); self._anim.start()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._anim.stop(); self._anim.setStartValue(self._hover); self._anim.setEndValue(0.0); self._anim.start()
        super().leaveEvent(event)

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
        cx, cy = r.width() / 2, r.height() / 2
        p.translate(cx, cy)
        scale = 1.0 + 0.02 * self._hover
        p.scale(scale, scale)
        p.translate(-cx, -cy)
        p.fillRect(r, QColor(theme.SURFACE2))
        if self._pix is not None and not self._pix.isNull():
            src = cover_source_rect(self._pix, r.width() / max(1, r.height()))
            p.drawPixmap(r, self._pix, src)
        else:
            p.setPen(QColor(theme.FAINT)); p.setFont(ui_font(10, True))
            p.drawText(r, Qt.AlignCenter, "RITRO")
        gb = QLinearGradient(0, r.height() * 0.45, 0, r.height())
        gb.setColorAt(0.0, QColor(0, 0, 0, 0))
        gb.setColorAt(1.0, QColor(0, 0, 0, 228))
        p.fillRect(r, gb)
        if self._hover > 0.01:
            p.fillRect(r, QColor(255, 255, 255, int(10 * self._hover)))
        rtl = is_rtl(self)
        align = (Qt.AlignRight if rtl else Qt.AlignLeft) | Qt.AlignBottom
        p.setPen(QColor(theme.TITLE))
        p.setFont(ui_font(11, True))
        fm_title = QFontMetrics(p.font())
        title = fm_title.elidedText(self.card.title or "—", Qt.ElideRight, r.width() - 24)
        p.drawText(r.adjusted(12, 0, -12, -24), align, title)
        bits = []
        if self.card.kind_label:
            bits.append(self.card.kind_label)
        if self.card.rating_avg > 0:
            bits.append(f"{self.card.rating_avg:.1f}/5")
        if self.card.size_label:
            bits.append(self.card.size_label)
        if bits:
            p.setPen(QColor(theme.TEXT))
            p.setFont(ui_font(8.5, False))
            fm_meta = QFontMetrics(p.font())
            meta = fm_meta.elidedText(" · ".join(bits), Qt.ElideRight, r.width() - 24)
            p.drawText(r.adjusted(12, 0, -12, -8), align, meta)
        p.end()


class SteamWideShelf(QWidget):
    """Horizontal shelf of wide store capsules (store home rows)."""

    card_clicked = Signal(object)

    def __init__(self, title: str, eyebrow: str, cards: list[Card], covers: CoverLoader, url_fn, parent: Optional[QWidget] = None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        head = QWidget()
        hl = QHBoxLayout(head)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(10)
        hl.addWidget(label(title, "h2", wrap=False))
        if eyebrow:
            hl.addWidget(label(eyebrow, "muted", wrap=False))
        hl.addStretch(1)
        lay.addWidget(head)
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setFrameShape(QScrollArea.NoFrame)
        scroll.setFixedHeight(STEAM_WIDE_H + 16)
        inner = QWidget()
        row = QHBoxLayout(inner)
        row.setContentsMargins(0, 4, 0, 4)
        row.setSpacing(12)
        for card in cards:
            w = SteamWideCard(card, covers, url_fn(card))
            w.clicked.connect(self.card_clicked.emit)
            row.addWidget(w, 0, Qt.AlignTop)
        row.addStretch(1)
        scroll.setWidget(inner)
        lay.addWidget(scroll)


