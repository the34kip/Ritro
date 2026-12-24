"""Account page: sign in (password / API token), profile, achievements, GitHub saves."""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLineEdit,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ... import achievements, gamecfg, i18n
from ... import store as local_store
from ...models import UserInfo
from ..async_util import run_async
from ..context import AppContext
from ..widgets import button, hline, label


class AccountPage(QWidget):
    def __init__(self, ctx: AppContext, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.ctx = ctx
        self.cosmetics: list[dict] = []
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 8, 16, 16)
        root.setSpacing(10)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.container = QWidget()
        self.body = QVBoxLayout(self.container)
        self.body.setContentsMargins(0, 0, 0, 0)
        self.body.setSpacing(10)
        self.body.setAlignment(Qt.AlignTop)
        self.scroll.setWidget(self.container)
        root.addWidget(self.scroll, 1)
        self._render()

    def refresh(self) -> None:
        if self.ctx.logged_in and self.ctx.user is None:
            self._fetch_me()
        else:
            self._render()

    def _clear(self) -> None:
        while self.body.count():
            item = self.body.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()

    def _render(self) -> None:
        self._clear()
        self.body.addWidget(label(i18n.t("account.title"), "h1"))
        if self.ctx.logged_in and self.ctx.user is not None:
            self._render_profile(self.ctx.user)
        elif self.ctx.logged_in:
            self.body.addWidget(label(i18n.t("common.loading"), "muted"))
            self._fetch_me()
        else:
            self._render_login()

    def _render_login(self) -> None:
        self.body.addWidget(label(i18n.t("account.login_password"), "h2"))
        row = QHBoxLayout()
        self.id_input = QLineEdit()
        self.id_input.setPlaceholderText(i18n.t("account.identifier"))
        row.addWidget(self.id_input, 2)
        self.pw_input = QLineEdit()
        self.pw_input.setPlaceholderText(i18n.t("account.password"))
        self.pw_input.setEchoMode(QLineEdit.Password)
        row.addWidget(self.pw_input, 2)
        login_btn = button(i18n.t("account.login"), primary=True)
        login_btn.clicked.connect(self._login_password)
        row.addWidget(login_btn)
        wrap = QWidget()
        wrap.setLayout(row)
        self.body.addWidget(wrap)
        self.body.addWidget(hline())
        self.body.addWidget(label(i18n.t("account.login_token"), "h2"))
        row2 = QHBoxLayout()
        self.token_input = QLineEdit()
        self.token_input.setPlaceholderText(i18n.t("account.token"))
        row2.addWidget(self.token_input, 1)
        tbtn = button(i18n.t("account.login"))
        tbtn.clicked.connect(self._login_token)
        row2.addWidget(tbtn)
        wrap2 = QWidget()
        wrap2.setLayout(row2)
        self.body.addWidget(wrap2)

    def _render_profile(self, u: UserInfo) -> None:
        bits = [u.name]
        if u.username:
            bits.append("@" + u.username)
        if u.email:
            bits.append(u.email)
        self.body.addWidget(label(" · ".join(bits), "h2"))
        meta = [i18n.t("account.level", n=u.level)]
        if u.is_pro:
            meta.append("PRO")
        if u.role:
            meta.append(u.role)
        if u.public_id:
            meta.append(i18n.t("account.friend_code", code=u.public_id))
        self.body.addWidget(label(" · ".join(meta), "muted"))
        row = QHBoxLayout()
        out = button(i18n.t("account.logout"), danger=True)
        out.clicked.connect(self._logout)
        row.addWidget(out)
        ach = button(i18n.t("account.sync_achievements"))
        ach.clicked.connect(self._sync_achievements)
        row.addWidget(ach)
        row.addStretch(1)
        w = QWidget()
        w.setLayout(row)
        self.body.addWidget(w)
        self.body.addWidget(hline())

        self.body.addWidget(label(i18n.t("account.sync_saves") + " / " + i18n.t("account.restore_saves"), "h2"))
        grid = QHBoxLayout()
        col1 = QVBoxLayout()
        self.saves_repo = QLineEdit(self.ctx.cfg.saves_repo_default or "")
        self.saves_repo.setPlaceholderText(i18n.t("account.saves_repo"))
        col1.addWidget(self.saves_repo)
        self.saves_path = QLineEdit("saves")
        self.saves_path.setPlaceholderText(i18n.t("account.saves_path"))
        col1.addWidget(self.saves_path)
        self.saves_dir = QLineEdit()
        self.saves_dir.setPlaceholderText(i18n.t("account.saves_dir"))
        col1.addWidget(self.saves_dir)
        pick = button(i18n.t("settings.browse"))
        pick.clicked.connect(self._pick_saves_dir)
        col1.addWidget(pick)
        grid.addLayout(col1, 1)
        col2 = QVBoxLayout()
        self.saves_token = QLineEdit(self.ctx.cfg.github_saves_token or "")
        self.saves_token.setPlaceholderText(i18n.t("account.saves_token"))
        self.saves_token.setEchoMode(QLineEdit.Password)
        col2.addWidget(self.saves_token)
        b1 = button(i18n.t("account.sync_saves"), primary=True)
        b1.clicked.connect(self._saves_upload)
        col2.addWidget(b1)
        b2 = button(i18n.t("account.restore_saves"))
        b2.clicked.connect(self._saves_restore)
        col2.addWidget(b2)
        grid.addLayout(col2, 1)
        gw = QWidget()
        gw.setLayout(grid)
        self.body.addWidget(gw)
        self.body.addWidget(hline())

        self.body.addWidget(label(i18n.t("account.profile_cosmetics"), "h2"))
        if self.cosmetics:
            for it in self.cosmetics:
                self.body.addWidget(label(f"• {it.get('item_name') or it.get('item_key')} ({it.get('rarity') or ''})"))
        else:
            self.body.addWidget(label(i18n.t("account.no_cosmetics"), "muted"))
            self._fetch_cosmetics()

    def _fetch_cosmetics(self) -> None:
        api = self.ctx.api

        def done(items) -> None:
            self.cosmetics = items
            self._render()

        run_async(lambda: api.shop_inventory(), done, lambda e: None)

    def _fetch_me(self) -> None:
        api = self.ctx.api

        def done(user: Optional[UserInfo]) -> None:
            if user is None:
                self.ctx.cfg.cookie = ""
                self.ctx.cfg.token = ""
                self.ctx.save()
                self.ctx.user = None
            else:
                self.ctx.user = user
                local_store.cache_write("user.json", __import__("json").dumps({"id": user.id, "username": user.username, "display_name": user.display_name, "email": user.email, "level": user.level, "is_pro": user.is_pro, "public_id": user.public_id}))
            self._render()

        run_async(lambda: api.me(), done, lambda e: self._render())

    def _login_password(self) -> None:
        ident = self.id_input.text().strip()
        pw = self.pw_input.text()
        if not ident or not pw:
            return
        base = self.ctx.api.base

        def work():
            from ...api import ApiClient

            client = ApiClient(base)
            return client.login(ident, pw)

        def done(res) -> None:
            cookie, user = res
            self.ctx.cfg.cookie = cookie
            self.ctx.cfg.token = ""
            self.ctx.cfg.username = user.username
            self.ctx.save()
            self.ctx.user = user
            self.ctx.toast(i18n.t("account.logged_in", name=user.name))
            self._render()

        def fail(err: str) -> None:
            self.ctx.toast(i18n.t("account.login_failed", err=err))

        run_async(work, done, fail)

    def _login_token(self) -> None:
        token = self.token_input.text().strip()
        if not token:
            return
        self.ctx.cfg.token = token
        self.ctx.cfg.cookie = ""
        self.ctx.save()

        def done(user: Optional[UserInfo]) -> None:
            if user is None:
                self.ctx.toast(i18n.t("account.login_failed", err="توکن معتبر نیست"))
                self.ctx.cfg.token = ""
                self.ctx.save()
                return
            self.ctx.user = user
            self.ctx.toast(i18n.t("account.logged_in", name=user.name))
            self._render()

        run_async(lambda: self.ctx.api.me(), done, lambda e: self.ctx.toast(i18n.t("account.login_failed", err=e)))

    def _logout(self) -> None:
        self.ctx.cfg.cookie = ""
        self.ctx.cfg.token = ""
        self.ctx.cfg.username = ""
        self.ctx.save()
        self.ctx.user = None
        self.cosmetics = []
        self._render()

    def _sync_achievements(self) -> None:
        installed = [str(x.get("path") or "") for x in local_store.load_installed()]

        def work():
            rows = achievements.scan(installed)
            payload = achievements.to_json(rows)
            if rows and self.ctx.logged_in:
                self.ctx.api.sync_achievements(payload)
                return achievements.summary_line(rows, uploaded=True)
            return achievements.summary_line(rows, uploaded=False)

        run_async(work, lambda msg: self.ctx.toast(str(msg)), lambda e: self.ctx.toast(i18n.t("common.error", err=e)))

    def _pick_saves_dir(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, i18n.t("account.saves_dir"))
        if folder:
            self.saves_dir.setText(folder)

    def _saves_settings(self) -> tuple[str, str, str]:
        repo = self.saves_repo.text().strip()
        token = self.saves_token.text().strip()
        path = self.saves_path.text().strip()
        if token and token != self.ctx.cfg.github_saves_token:
            self.ctx.cfg.github_saves_token = token
            self.ctx.save()
        return repo, token, path

    def _saves_upload(self) -> None:
        folder = self.saves_dir.text().strip()
        if not folder:
            return
        repo, token, path = self._saves_settings()
        run_async(
            lambda: gamecfg.github_upload_saves(Path(folder), repo, token, path),
            lambda msg: self.ctx.toast(str(msg)),
            lambda e: self.ctx.toast(i18n.t("common.error", err=e)),
        )

    def _saves_restore(self) -> None:
        folder = self.saves_dir.text().strip()
        if not folder:
            return
        repo, token, path = self._saves_settings()
        run_async(
            lambda: gamecfg.github_restore_saves(Path(folder), repo, token, path),
            lambda msg: self.ctx.toast(str(msg)),
            lambda e: self.ctx.toast(i18n.t("common.error", err=e)),
        )
