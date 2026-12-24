"""RP shop page: wallet, items, purchases, refund requests."""
from __future__ import annotations

import uuid
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QVBoxLayout, QWidget

from ... import i18n
from ...models import Purchase, ShopItem
from ..async_util import run_async
from ..context import AppContext
from ..widgets import InputDialog, ScrollPage, button, chip_label, clear_layout, label, panel


class ShopPage(ScrollPage):
    def __init__(self, ctx: AppContext, parent: Optional[QWidget] = None):
        super().__init__(parent, margins=(28, 20, 28, 28), spacing=16)
        self.ctx = ctx
        self.balance = 0
        self.items: list[ShopItem] = []
        self.purchases: list[Purchase] = []
        self._loaded = False

    def refresh(self) -> None:
        self._render()
        self._load()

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
            self._loaded = True
            if self.isVisible():
                self._render()

        run_async(work, done, lambda e: self.ctx.toast(i18n.t("common.error", err=e)))

    def _render(self) -> None:
        clear_layout(self.body)
        self.body.addWidget(label(i18n.t("shop.title"), "h1", wrap=False))

        # Balance panel
        bal = panel()
        bl = QHBoxLayout(bal)
        bl.setContentsMargins(20, 16, 20, 16)
        bl.setSpacing(10)
        if self.ctx.logged_in:
            bl.addWidget(label(i18n.t("shop.balance_label"), "muted", wrap=False))
            bl.addWidget(label(f"{self.balance} RP", "statValue", wrap=False))
        else:
            bl.addWidget(label(i18n.t("shop.need_login"), "muted"))
        bl.addStretch(1)
        self.body.addWidget(bal)

        if not self.items:
            self.body.addWidget(label(i18n.t("shop.empty"), "muted"))
        else:
            grid = QGridLayout()
            grid.setHorizontalSpacing(14)
            grid.setVerticalSpacing(14)
            cols = 2 if self.width() < 1200 else 3
            align = Qt.AlignTop | (Qt.AlignRight if i18n.is_rtl() else Qt.AlignLeft)
            for i, item in enumerate(self.items):
                grid.addWidget(self._item_card(item), i // cols, i % cols, align)
            for c in range(cols):
                grid.setColumnStretch(c, 1)
            gw = QWidget()
            gw.setLayout(grid)
            self.body.addWidget(gw)

        if self.purchases:
            self.body.addWidget(label(i18n.t("shop.purchases"), "h2", wrap=False))
            for p in self.purchases:
                rowp = panel()
                rl = QHBoxLayout(rowp)
                rl.setContentsMargins(16, 12, 16, 12)
                rl.setSpacing(10)
                rl.addWidget(label(p.item_name or p.item_key, "title", wrap=False))
                rl.addWidget(chip_label(f"{p.price_rp} RP"))
                rl.addWidget(chip_label(p.status or ""))
                rl.addStretch(1)
                if p.can_request_refund:
                    rf = button(i18n.t("shop.refund"))
                    rf.clicked.connect(lambda _=False, pid=p.id: self._refund(pid))
                    rl.addWidget(rf)
                self.body.addWidget(rowp)

    def _item_card(self, item: ShopItem) -> QWidget:
        card = panel()
        lay = QVBoxLayout(card)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.setSpacing(8)
        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(label(item.name, "h3", wrap=False), 1)
        if item.rarity:
            top.addWidget(chip_label(item.rarity))
        lay.addLayout(top)
        if item.description:
            desc = label(item.description, "muted")
            desc.setWordWrap(True)
            lay.addWidget(desc)
        bottom = QHBoxLayout()
        bottom.setSpacing(8)
        bottom.addWidget(label(f"{item.price_rp} RP", "title", wrap=False))
        bottom.addStretch(1)
        if item.owned:
            bottom.addWidget(chip_label(i18n.t("shop.owned"), badge=True))
        else:
            buy = button(i18n.t("shop.buy"), primary=True)
            buy.clicked.connect(lambda _=False, key=item.key: self._buy(key))
            bottom.addWidget(buy)
        lay.addLayout(bottom)
        return card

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
        reason = InputDialog.ask(self, i18n.t("shop.refund"), i18n.t("shop.refund_reason"))
        if not reason:
            return

        def done(_res) -> None:
            self.ctx.toast(i18n.t("shop.refund_sent"))
            self._load()

        run_async(
            lambda: self.ctx.api.shop_refund(purchase_id, reason),
            done,
            lambda e: self.ctx.toast(i18n.t("common.error", err=e)),
        )
