"""Store page: feed rows, search, kind filter, sort."""
from __future__ import annotations

import json
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ... import i18n, store as local_store
from ...models import Card, FeedData
from ..async_util import run_async
from ..context import AppContext
from ..widgets import CardGrid, GameCard, button, label


class StorePage(QWidget):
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

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 8, 16, 16)
        root.setSpacing(10)

        bar = QHBoxLayout()
        bar.setSpacing(6)
        self.chips: dict[str, QPushButton] = {}
        for key, label_key in self.KINDS:
            b = QPushButton(i18n.t(label_key))
            b.setObjectName("chip")
            b.setProperty("active", key == self.kind)
            b.clicked.connect(lambda _=False, k=key: self.set_kind(k))
            bar.addWidget(b)
            self.chips[key] = b
        bar.addStretch(1)
        self.sort_box = QComboBox()
        for key, label_key in self.SORTS:
            self.sort_box.addItem(i18n.t(label_key), key)
        self.sort_box.currentIndexChanged.connect(self._sort_changed)
        bar.addWidget(self.sort_box)
        self.home_btn = button(i18n.t("store.home"))
        self.home_btn.clicked.connect(self.go_home)
        self.home_btn.hide()
        bar.addWidget(self.home_btn)
        root.addLayout(bar)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.container = QWidget()
        self.content_layout = QVBoxLayout(self.container)
        self.content_layout.setContentsMargins(0, 0, 0, 0)
        self.content_layout.setSpacing(18)
        self.content_layout.setAlignment(Qt.AlignTop)
        self.scroll.setWidget(self.container)
        root.addWidget(self.scroll, 1)

    def refresh(self) -> None:
        if self.query:
            self.search(self.query, reset=True)
        elif not self.content_layout.count():
            self.load_feed()

    def set_kind(self, kind: str) -> None:
        self.kind = kind
        for k, b in self.chips.items():
            b.setProperty("active", k == kind)
            b.style().unpolish(b)
            b.style().polish(b)
        self.search(self.query, reset=True)

    def _sort_changed(self, _index: int) -> None:
        self.sort = str(self.sort_box.currentData() or "newest")
        self.search(self.query, reset=True)

    def go_home(self) -> None:
        self.query = ""
        self.kind = ""
        self.home_btn.hide()
        for k, b in self.chips.items():
            b.setProperty("active", k == "")
            b.style().unpolish(b)
            b.style().polish(b)
        self.load_feed()

    def search(self, query: str, reset: bool = True) -> None:
        if self.loading:
            return
        self.query = query
        self.loading = True
        if reset:
            self.offset = 0
            self.results = []
            self._clear()
        self.home_btn.show()
        loading_lbl = label(i18n.t("store.loading"), "muted")
        self.content_layout.addWidget(loading_lbl)
        start = self.offset
        q, kind, sort = self.query, self.kind, self.sort
        api = self.ctx.api

        def done(res):
            self.loading = False
            loading_lbl.setParent(None)
            items, total = res
            self.offset = start + len(items)
            self.total = total
            if reset:
                self._clear()
            self.results.extend(items)
            self._render_results(items, first_page=reset)

        def fail(err):
            self.loading = False
            loading_lbl.setParent(None)
            self._clear()
            self.content_layout.addWidget(label(i18n.t("common.error", err=err), "muted"))

        run_async(lambda: api.downloads(q=q, kind=kind, sort=sort, limit=self.limit, offset=start), done, fail)

    def load_feed(self) -> None:
        self._clear()
        self.content_layout.addWidget(label(i18n.t("store.loading"), "muted"))
        api = self.ctx.api

        def done(feed: FeedData) -> None:
            self._clear()
            if not feed.rows and not feed.top_picks:
                self.content_layout.addWidget(label(i18n.t("store.empty"), "muted"))
                return
            if feed.top_picks:
                self._add_row(i18n.t("store.top_picks"), feed.top_picks)
            for row in feed.rows:
                self._add_row(row.title, row.items, row.eyebrow)

        def fail(err: str) -> None:
            cached = local_store.cache_read("feed.json")
            self._clear()
            if cached:
                try:
                    feed = FeedData.from_json(json.loads(cached))
                    self.ctx.offline = True
                    if feed.top_picks:
                        self._add_row(i18n.t("store.top_picks"), feed.top_picks)
                    for row in feed.rows:
                        self._add_row(row.title, row.items, row.eyebrow)
                    return
                except ValueError:
                    pass
            self.content_layout.addWidget(label(i18n.t("common.error", err=err), "muted"))

        def work() -> FeedData:
            feed = api.feed()
            try:
                local_store.cache_write("feed.json", json.dumps({"top_picks": [c.__dict__ for c in feed.top_picks], "rows": [{"key": r.key, "title": r.title, "eyebrow": r.eyebrow, "items": [c.__dict__ for c in r.items]} for r in feed.rows]}, ensure_ascii=False))
            except Exception:
                pass
            return feed

        run_async(work, done, fail)

    def _clear(self) -> None:
        while self.content_layout.count():
            item = self.content_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()

    def _add_row(self, title: str, cards: list[Card], eyebrow: str = "") -> None:
        if not cards:
            return
        wrap = QWidget()
        lay = QVBoxLayout(wrap)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        head = QHBoxLayout()
        head.addWidget(label(title, "h2"))
        if eyebrow:
            head.addWidget(label(eyebrow, "eyebrow"))
        head.addStretch(1)
        lay.addLayout(head)
        hscroll = QScrollArea()
        hscroll.setWidgetResizable(True)
        hscroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        hscroll.setFixedHeight(304)
        inner = QWidget()
        row = QHBoxLayout(inner)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(14)
        for c in cards:
            w = GameCard(c, self.ctx.covers, self.ctx.api.base)
            w.clicked.connect(self.ctx.open_detail)
            row.addWidget(w)
        row.addStretch(1)
        hscroll.setWidget(inner)
        lay.addWidget(hscroll)
        self.content_layout.addWidget(wrap)

    def _render_results(self, items: list[Card], first_page: bool) -> None:
        if first_page:
            self.content_layout.addWidget(label(i18n.t("store.results", n=self.total), "muted"))
        if not items and self.offset == 0:
            self.content_layout.addWidget(label(i18n.t("store.empty"), "muted"))
            return
        grid = CardGrid(self.ctx.covers, self.ctx.api.base)
        grid.card_clicked.connect(self.ctx.open_detail)
        per_row = max(2, (max(400, self.width() - 140)) // 166)
        grid.set_cards(items, per_row)
        self.content_layout.addWidget(grid)
        if self.offset < self.total:
            more = button(i18n.t("store.more"))
            more.clicked.connect(lambda: self.search(self.query, reset=False))
            self.content_layout.addWidget(more)
