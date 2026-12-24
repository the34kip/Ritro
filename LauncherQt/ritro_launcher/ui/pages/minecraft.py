"""Minecraft server page (address from /api/mobile/minecraft)."""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from ... import i18n
from ..async_util import run_async
from ..context import AppContext
from ..widgets import button, label


class MinecraftPage(QWidget):
    def __init__(self, ctx: AppContext, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.ctx = ctx
        self.info: dict = {}
        self.root = QVBoxLayout(self)
        self.root.setContentsMargins(16, 8, 16, 16)
        self.root.setSpacing(10)
        self.root.setAlignment(Qt.AlignTop)

    def refresh(self) -> None:
        self._render()
        api = self.ctx.api
        run_async(api.minecraft, self._done, lambda e: self.ctx.toast(i18n.t("common.error", err=e)))

    def _done(self, info: dict) -> None:
        self.info = info or {}
        self._render()

    def _clear(self) -> None:
        while self.root.count():
            item = self.root.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()

    def _render(self) -> None:
        self._clear()
        self.root.addWidget(label(i18n.t("minecraft.title"), "h1"))
        info = self.info
        host = str(info.get("server_host") or "")
        port = int(info.get("server_port") or 0)
        version = str(info.get("server_version") or "")
        if host:
            addr = f"{host}:{port}" if port else host
            self.root.addWidget(label(i18n.t("minecraft.server", addr=addr), "h2"))
            if version:
                self.root.addWidget(label(i18n.t("minecraft.version", v=version), "muted"))
            row = QHBoxLayout()
            copy_btn = button(i18n.t("minecraft.copy"), primary=True)
            copy_btn.clicked.connect(lambda: (QGuiApplication.clipboard().setText(addr), self.ctx.toast(i18n.t("minecraft.copied"))))
            row.addWidget(copy_btn)
            row.addStretch(1)
            w = QWidget()
            w.setLayout(row)
            self.root.addWidget(w)
        else:
            self.root.addWidget(label(i18n.t("minecraft.locked"), "muted"))
            note = str(info.get("note") or "")
            if note:
                self.root.addWidget(label(note, "faint"))
