"""RP shop page: wallet, items, purchases, refund requests."""
from __future__ import annotations

import uuid
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QInputDialog, QScrollArea, QVBoxLayout, QWidget

from ... import i18n
from ...models import Purchase, ShopItem
from ..async_util import run_async
from ..context import AppContext
from ..widgets import button, hline, label


class ShopPage(QWidget):
    def __init__(self, ctx: AppContext, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.ctx = ctx
        self.balance = 0
        self.items: list[ShopItem] = []
        self.purchases: list[Purchase] = []
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 8, 16, 16)
        root.setSpacing(8)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.container = QWidget()
        self.body = QVBoxLayout(self.container)
        self.body.setContentsMargins(0, 0, 0, 0)
        self.body.setSpacing(8)
        self.body.setAlignment(Qt.AlignTop)
        self.scroll.setWidget(self.container)
        root.addWidget(self.scroll, 1)

    def refresh(self) -> None:
        self._render()
        self._load()

    def _clear(self) -> None:
        while self.body.count():
            item = self.body.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()

    def _load(self) -> None:
        api = self.ctx.api
        logged = self.ctx.logged_in

        def work():
            items = api.shop_items()
            wallet = api.shop_wallet() if logged else {}
            purchases = api.shop_purchases() if logged else []
            return items, wallet, purchases

        def done(res) -> None:
            items, wallet, purchases = res
            self.items = items
            self.balance = int(wallet.get("balance_rp") or 0)
            self.purchases = [Purchase.from_json(x) for x in purchases]
            self._render()

        run_async(work, done, lambda e: self.ctx.toast(i18n.t("common.error", err=e)))

    def _render(self) -> None:
        self._clear()
        self.body.addWidget(label(i18n.t("shop.title"), "h1"))
        if self.ctx.logged_in:
            self.body.addWidget(label(i18n.t("shop.balance", n=self.balance), "h2"))
        else:
            self.body.addWidget(label(i18n.t("shop.need_login"), "muted"))
        if not self.items:
            self.body.addWidget(label(i18n.t("shop.empty"), "muted"))
        for item in self.items:
            row = QHBoxLayout()
            row.addWidget(label(f"{item.name} — {item.rarity}"), 2)
            row.addWidget(label(i18n.t("shop.buy") + f": {item.price_rp} RP", "muted"), 1)
            if item.owned:
                row.addWidget(label(i18n.t("shop.owned"), "eyebrow"))
            else:
                buy = button(i18n.t("shop.buy"), primary=True)
                buy.clicked.connect(lambda _=False, key=item.key: self._buy(key))
                row.addWidget(buy)
            w = QWidget()
            w.setLayout(row)
            self.body.addWidget(w)
            if item.description:
                self.body.addWidget(label(item.description, "faint"))
            self.body.addWidget(hline())
        if self.purchases:
            self.body.addWidget(label(i18n.t("shop.purchases"), "h2"))
            for p in self.purchases:
                row = QHBoxLayout()
                row.addWidget(label(f"{p.item_name or p.item_key} — {p.price_rp} RP · {p.status}"), 1)
                if p.can_request_refund:
                    rf = button(i18n.t("shop.refund"))
                    rf.clicked.connect(lambda _=False, pid=p.id: self._refund(pid))
                    row.addWidget(rf)
                w = QWidget()
                w.setLayout(row)
                self.body.addWidget(w)

    def _buy(self, key: str) -> None:
        if not self.ctx.logged_in:
            self.ctx.toast(i18n.t("shop.need_login"))
            return
        idem = uuid.uuid4().hex

        def done(res) -> None:
            self.balance = int(res.get("balance_rp") or self.balance)
            self.ctx.toast(str(res.get("message") or i18n.t("shop.owned")))
            self._load()

        run_async(lambda: self.ctx.api.shop_buy(key, idem), done, lambda e: self.ctx.toast(i18n.t("common.error", err=e)))

    def _refund(self, purchase_id: int) -> None:
        reason, ok = QInputDialog.getText(self, i18n.t("shop.refund"), i18n.t("shop.refund_reason"))
        if not ok or not reason.strip():
            return

        def done(_res) -> None:
            self.ctx.toast(i18n.t("shop.refund_sent"))
            self._load()

        run_async(lambda: self.ctx.api.shop_refund(purchase_id, reason.strip()), done, lambda e: self.ctx.toast(i18n.t("common.error", err=e)))
