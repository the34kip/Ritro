"""Store page: Steam-style home with onboarding checklist, hero, rows, kind filter, sort and search."""
from __future__ import annotations

import json
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QPushButton, QVBoxLayout, QWidget

from ... import i18n
from ... import store as local_store
from ...models import Card, FeedData
from ..async_util import run_async
from ..context import AppContext
from ..cover_loader import card_hero_urls, steam_art_urls, steam_hero_urls
from ..widgets import (
    CardGrid,
    HScrollRow,
    HeroBanner,
    OnboardingChecklist,
    ScrollPage,
    SectionHeader,
    SelectButton,
    button,
    clear_layout,
    label,
)


class StorePage(QWidget):
    """Steam-style store: left category rail + scrolling home hero and rows / results grid."""
    KINDS = [
        ("", "store.all"),
        ("game", "store.game"),
        ("mod", "store.mod"),
        ("localization", "store.localization"),
        ("tool", "store.tool"),
    ]
    SORTS = [("newest", "store.sort_newest"), ("popular", "store.sort_popular"), ("rating", "store.sort_rating")]
    RAIL_W = 210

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
        self._listing = False
        self._active_sort_label = "store.sort_newest"

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Steam store left rail: Home / New & Trending / Top Sellers / Top Rated + categories
        rail = QFrame()
        rail.setObjectName("storeRail")
        rail.setAttribute(Qt.WA_StyledBackground, True)
        rail.setFixedWidth(self.RAIL_W)
        rl = QVBoxLayout(rail)
        rl.setContentsMargins(12, 16, 12, 12)
        rl.setSpacing(2)
        self.rail_btns: dict[str, QPushButton] = {}

        def add_rail(key: str, text: str) -> QPushButton:
            b = QPushButton(text)
            b.setObjectName("libraryCollection")
            b.setProperty("active", "false")
            b.setCursor(Qt.PointingHandCursor)
            rl.addWidget(b)
            self.rail_btns[key] = b
            return b

        b = add_rail("home", i18n.t("store.home"))
        b.clicked.connect(lambda _=False: self.go_home())
        rl.addSpacing(10)
        for key, label_key in (("newest", "store.sort_newest"), ("popular", "store.sort_popular"), ("rating", "store.sort_rating")):
            b = add_rail("sort_" + key, i18n.t(label_key))
            b.clicked.connect(lambda _=False, k=key: self.set_sort(k))
        rl.addSpacing(10)
        for key, label_key in self.KINDS:
            if not key:
                continue
            b = add_rail("kind_" + key, i18n.t(label_key))
            b.clicked.connect(lambda _=False, k=key: self.set_kind(k))
        rl.addStretch(1)
        root.addWidget(rail)

        self.sp = ScrollPage(margins=(20, 4, 24, 28), spacing=20)
        self.scroll = self.sp.scroll
        self.container = self.sp.container
        self.body = self.sp.body
        root.addWidget(self.sp, 1)
        self._sync_rail()

    def _sync_rail(self) -> None:
        for key, b in self.rail_btns.items():
            active = False
            if key == "home":
                active = not self._listing and not self.query and not self.kind
            elif key.startswith("sort_"):
                active = self._listing and self.sort == key[5:] and not self.query and not self.kind
            elif key.startswith("kind_"):
                active = self.kind == key[5:]
            b.setProperty("active", "true" if active else "false")
            b.style().unpolish(b)
            b.style().polish(b)

    # ------------------------------------------------------------ navigation

    def refresh(self) -> None:
        if self.query:
            self.search(self.query, reset=True)
        elif not self._feed_loaded:
            self.load_feed()
        else:
            # Re-render so the onboarding checklist follows the latest state.
            self._feed_loaded = False
            self.load_feed()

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

    # ------------------------------------------------------------ feed

    def load_feed(self) -> None:
        self._clear()
        self.body.addWidget(label(i18n.t("nav.store"), "h1", wrap=False))
        ob = self._onboarding_widget()
        if ob is not None:
            self.body.addWidget(ob)
        self.content_loading = label(i18n.t("store.loading"), "muted")
        self.body.addWidget(self.content_loading)
        api = self.ctx.api

        def done(feed: FeedData) -> None:
            self._feed_loaded = True
            self._render_feed(feed)

        def fail(err: str) -> None:
            cached = local_store.cache_read("feed.json")
            if cached:
                try:
                    feed = FeedData.from_json(json.loads(cached))
                    self.ctx.offline = True
                    self._render_feed(feed)
                    return
                except ValueError:
                    pass
            self._clear()
            self.body.addWidget(label(i18n.t("nav.store"), "h1", wrap=False))
            box = label(i18n.t("store.empty") + " " + i18n.t("top.offline"), "muted")
            self.body.addWidget(box)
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

    def _render_feed(self, feed: FeedData) -> None:
        self._clear()
        self.body.addWidget(label(i18n.t("nav.store"), "h1", wrap=False))
        ob = self._onboarding_widget()
        if ob is not None:
            self.body.addWidget(ob)
        hero_card: Optional[Card] = feed.top_picks[0] if feed.top_picks else None
        if hero_card is None:
            for row in feed.rows:
                if row.items:
                    hero_card = row.items[0]
                    break
        if hero_card is not None:
            banner = HeroBanner(self.ctx.covers, height=330)
            meta_bits = []
            if hero_card.kind_label:
                meta_bits.append(hero_card.kind_label)
            if hero_card.rating_avg > 0:
                meta_bits.append(f"★ {hero_card.rating_avg:.1f}")
            if hero_card.size_label:
                meta_bits.append(hero_card.size_label)
            urls: list[str] = []
            if hero_card.steam_appid:
                urls.extend(steam_hero_urls(hero_card.steam_appid))
            if hero_card.cover:
                urls.append(self.ctx.api.abs(hero_card.cover))
            urls.extend(steam_art_urls(hero_card.steam_appid))
            banner.set_content(
                i18n.t("store.hero_eyebrow"),
                hero_card.title or "",
                " · ".join(meta_bits),
                hero_card.summary or "",
                [(i18n.t("store.hero_open"), True, lambda c=hero_card: self.ctx.open_detail(c.id))],
                f"hero:{hero_card.id}:{hero_card.slug or hero_card.title}",
                urls,
                (hero_card.steam_appid, hero_card.title) if hero_card.steam_appid else None,
            )
            self.body.addWidget(banner)

        if feed.top_picks:
            self._add_row(i18n.t("store.top_picks"), feed.top_picks)
        for row in feed.rows:
            self._add_row(row.title, row.items, row.eyebrow)
        if not feed.rows and not feed.top_picks:
            self.body.addWidget(label(i18n.t("store.empty"), "muted"))

    def _add_row(self, title: str, cards: list[Card], eyebrow: str = "") -> None:
        if not cards:
            return
        wrap = QWidget()
        lay = QVBoxLayout(wrap)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        lay.addWidget(SectionHeader(title, eyebrow))
        row = HScrollRow(cards, self.ctx.covers, self.ctx.api.base)
        row.card_clicked.connect(lambda card: self.ctx.open_detail(card.id))
        lay.addWidget(row)
        self.body.addWidget(wrap)

    # ------------------------------------------------------------ search

    def search(self, query: str, reset: bool = True) -> None:
        if self.loading:
            return
        self.query = query
        self._listing = True
        self._sync_rail()
        self.loading = True
        if reset:
            self.offset = 0
            self.results = []
            self._clear()
        loading_lbl = label(i18n.t("store.loading"), "muted")
        self.body.addWidget(loading_lbl)
        start = self.offset
        q, kind, sort = self.query, self.kind, self.sort
        api = self.ctx.api

        def done(res) -> None:
            self.loading = False
            loading_lbl.setParent(None)
            items, total = res
            self.offset = start + len(items)
            self.total = total
            if reset:
                self._clear()
            self.results.extend(items)
            self._render_results(items, first_page=reset)

        def fail(err: str) -> None:
            self.loading = False
            loading_lbl.setParent(None)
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
        grid = CardGrid(self.ctx.covers, self.ctx.api.base)
        grid.card_clicked.connect(lambda card: self.ctx.open_detail(card.id))
        grid.set_cards(items, max(2, (max(400, self.width() - self.RAIL_W - 90)) // 174))
        self.body.addWidget(grid)
        if self.offset < self.total:
            more = button(i18n.t("store.more"))
            more.clicked.connect(lambda: self.search(self.query, reset=False))
            self.body.addWidget(more, 0, Qt.AlignLeft)

    def _clear(self) -> None:
        clear_layout(self.body)
