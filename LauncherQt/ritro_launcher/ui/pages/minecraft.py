"""Minecraft server page (address from /api/mobile/minecraft)."""
from __future__ import annotations

from typing import Optional

from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from ... import i18n
from ..async_util import run_async
from ..context import AppContext
from ..widgets import ScrollPage, button, label, panel


class MinecraftPage(ScrollPage):
    def __init__(self, ctx: AppContext, parent: Optional[QWidget] = None):
        super().__init__(parent, margins=(28, 20, 28, 28), spacing=16)
        self.ctx = ctx
        self.info: dict = {}

    def refresh(self) -> None:
        self._render()
        api = self.ctx.api
        run_async(api.minecraft, self._done, lambda e: self.ctx.toast(i18n.t("common.error", err=e)))

    def _done(self, info: dict) -> None:
        self.info = info or {}
        if self.isVisible():
            self._render()

    def _render(self) -> None:
        self.clear_body()
        self.body.addWidget(label(i18n.t("minecraft.title"), "h1", wrap=False))
        info = self.info
        host = str(info.get("server_host") or "")
        port = int(info.get("server_port") or 0)
        version = str(info.get("server_version") or "")
        card = panel()
        lay = QVBoxLayout(card)
        lay.setContentsMargins(22, 20, 22, 20)
        lay.setSpacing(10)
        if host:
            addr = f"{host}:{port}" if port else host
            lay.addWidget(label(i18n.t("minecraft.server", addr=addr), "h2", wrap=False))
            if version:
                lay.addWidget(label(i18n.t("minecraft.version", v=version), "muted", wrap=False))
            row = QHBoxLayout()
            row.setSpacing(8)
            copy_btn = button(i18n.t("minecraft.copy"), primary=True)
            copy_btn.clicked.connect(
                lambda: (QGuiApplication.clipboard().setText(addr), self.ctx.toast(i18n.t("minecraft.copied")))
            )
            row.addWidget(copy_btn)
            row.addStretch(1)
            lay.addLayout(row)
        else:
            lay.addWidget(label(i18n.t("minecraft.locked"), "muted"))
            note = str(info.get("note") or "")
            if note:
                lay.addWidget(label(note, "faint"))
        self.body.addWidget(card)
