"""Account page: one-click sign-in via site, profile, achievements sync, GitHub saves, cosmetics."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Optional
from urllib.parse import quote

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)

from ... import achievements, gamecfg, i18n
from ... import store as local_store
from ...api import friendly_error
from ...models import UserInfo
from ..async_util import run_async
from ..context import AppContext
from .. import theme
from ..widgets import (
    ScrollPage,
    avatar_pixmap,
    button,
    chip_label,
    clear_layout,
    label,
    panel,
)


class AccountPage(ScrollPage):
    def __init__(self, ctx: AppContext, parent: Optional[QWidget] = None):
        super().__init__(parent, margins=(24, 20, 24, 24), spacing=16)
        self.ctx = ctx
        self.cosmetics: list[dict] = []
        self._cosmetics_loaded = False

    def refresh(self) -> None:
        if self.ctx.logged_in and self.ctx.user is None:
            self._fetch_me()
        else:
            self._render()

    # ------------------------------------------------------------ render

    def _render(self) -> None:
        self.clear_body()
        self.body.addWidget(label(i18n.t("account.title"), "h1", wrap=False))
        if self.ctx.logged_in and self.ctx.user is not None:
            self._render_profile(self.ctx.user)
        elif self.ctx.logged_in:
            self.body.addWidget(label(i18n.t("common.loading"), "muted"))
            self._fetch_me()
        else:
            self._render_login()

    def _center(self, card: QWidget, max_w: int = 460) -> None:
        card.setMaximumWidth(max_w)
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.addStretch(1)
        row.addWidget(card, 1)
        row.addStretch(1)
        wrap = QWidget()
        wrap.setLayout(row)
        self.body.addWidget(wrap)

    def _quick_login_url(self) -> str:
        return f"{self.ctx.api.base}/login?next={quote('ritro://login', safe=':/')}"

    def _render_login(self) -> None:
        # One-click: open the site sign-in; the launcher is signed in when ritro:// comes back.
        quick = panel()
        ql = QVBoxLayout(quick)
        ql.setContentsMargins(26, 22, 26, 22)
        ql.setSpacing(10)
        ql.addWidget(label(i18n.t("account.quick_login"), "h2", wrap=False))
        ql.addWidget(label(i18n.t("account.quick_login_hint"), "muted"))
        qbtn = button(i18n.t("account.quick_login"), primary=True)
        qbtn.clicked.connect(self._quick_login)
        ql.addWidget(qbtn)
        self._center(quick)

        card = panel()
        lay = QVBoxLayout(card)
        lay.setContentsMargins(26, 24, 26, 24)
        lay.setSpacing(10)
        lay.addWidget(label(i18n.t("account.login_password"), "h2", wrap=False))
        lay.addWidget(label(i18n.t("account.login_hint"), "muted"))

        lay.addWidget(label(i18n.t("account.identifier"), "muted", wrap=False))
        self.id_input = QLineEdit()
        self.id_input.setPlaceholderText(i18n.t("account.identifier"))
        lay.addWidget(self.id_input)
        lay.addWidget(label(i18n.t("account.password"), "muted", wrap=False))
        self.pw_input = QLineEdit()
        self.pw_input.setPlaceholderText(i18n.t("account.password"))
        self.pw_input.setEchoMode(QLineEdit.Password)
        self.pw_input.returnPressed.connect(self._login_password)
        lay.addWidget(self.pw_input)
        login_btn = button(i18n.t("account.login"), primary=True)
        login_btn.clicked.connect(self._login_password)
        lay.addWidget(login_btn)

        lay.addSpacing(8)
        lay.addWidget(label(i18n.t("account.or_token"), "muted", wrap=False))
        self.token_input = QLineEdit()
        self.token_input.setPlaceholderText(i18n.t("account.token"))
        self.token_input.returnPressed.connect(self._login_token)
        lay.addWidget(self.token_input)
        tbtn = button(i18n.t("account.login_token"))
        tbtn.clicked.connect(self._login_token)
        lay.addWidget(tbtn)
        self._center(card)

    def _quick_login(self) -> None:
        QDesktopServices.openUrl(QUrl(self._quick_login_url()))
        self.ctx.toast(i18n.t("account.quick_login_hint"))

    def _render_profile(self, u: UserInfo) -> None:
        pal = theme.palette(self.ctx.cfg.accent)
        head = panel()
        hlay = QHBoxLayout(head)
        hlay.setContentsMargins(20, 18, 20, 18)
        hlay.setSpacing(16)
        av = label("", wrap=False)
        av.setPixmap(avatar_pixmap(u.name, 64, pal["accent"], pal["accent_ink"]))
        av.setFixedSize(64, 64)
        hlay.addWidget(av)

        col = QVBoxLayout()
        col.setSpacing(4)
        col.addWidget(label(u.name, "h2", wrap=False))
        bits = []
        if u.username:
            bits.append("@" + u.username)
        if u.email:
            bits.append(u.email)
        if bits:
            col.addWidget(label(" · ".join(bits), "muted", wrap=False))
        chips = QHBoxLayout()
        chips.setSpacing(6)
        chips.addWidget(chip_label(i18n.t("account.level", n=u.level)))
        if u.is_pro:
            chips.addWidget(chip_label("PRO", badge=True))
        if u.role:
            chips.addWidget(chip_label(u.role))
        if u.public_id:
            code = chip_label(i18n.t("account.friend_code", code=u.public_id))
            code.setTextInteractionFlags(Qt.TextSelectableByMouse)
            chips.addWidget(code)
        chips.addStretch(1)
        col.addLayout(chips)
        hlay.addLayout(col, 1)

        btns = QVBoxLayout()
        btns.setSpacing(8)
        ach = button(i18n.t("account.sync_achievements"), icon="check")
        ach.clicked.connect(self._sync_achievements)
        btns.addWidget(ach)
        out = button(i18n.t("account.logout"), danger=True)
        out.clicked.connect(self._logout)
        btns.addWidget(out)
        hlay.addLayout(btns)
        self.body.addWidget(head)

        saves = panel()
        slay = QVBoxLayout(saves)
        slay.setContentsMargins(20, 16, 20, 18)
        slay.setSpacing(12)
        slay.addWidget(label(i18n.t("account.saves_title"), "h2", wrap=False))
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(8)
        self.saves_repo = QLineEdit(self.ctx.cfg.saves_repo_default or "")
        self.saves_repo.setPlaceholderText(i18n.t("account.saves_repo"))
        self.saves_path = QLineEdit("saves")
        self.saves_path.setPlaceholderText(i18n.t("account.saves_path"))
        self.saves_dir = QLineEdit()
        self.saves_dir.setPlaceholderText(i18n.t("account.saves_dir"))
        self.saves_token = QLineEdit(self.ctx.cfg.github_saves_token or "")
        self.saves_token.setPlaceholderText(i18n.t("account.saves_token"))
        self.saves_token.setEchoMode(QLineEdit.Password)

        fields = [
            (i18n.t("account.saves_repo"), self.saves_repo),
            (i18n.t("account.saves_path"), self.saves_path),
            (i18n.t("account.saves_dir"), self.saves_dir),
            (i18n.t("account.saves_token"), self.saves_token),
        ]
        for r, (lbl, widget) in enumerate(fields):
            grid.addWidget(label(lbl, "muted", wrap=False), r, 0)
            grid.addWidget(widget, r, 1)
        pick = button(i18n.t("settings.browse"))
        pick.clicked.connect(self._pick_saves_dir)
        grid.addWidget(pick, 2, 2)
        grid.setColumnStretch(1, 1)
        grid_wrap = QWidget()
        grid_wrap.setLayout(grid)
        slay.addWidget(grid_wrap)

        row = QHBoxLayout()
        row.setSpacing(8)
        b1 = button(i18n.t("account.sync_saves"), primary=True)
        b1.clicked.connect(self._saves_upload)
        row.addWidget(b1)
        b2 = button(i18n.t("account.restore_saves"))
        b2.clicked.connect(self._saves_restore)
        row.addWidget(b2)
        row.addStretch(1)
        rw = QWidget()
        rw.setLayout(row)
        slay.addWidget(rw)
        self.body.addWidget(saves)

        cos = panel()
        clay = QVBoxLayout(cos)
        clay.setContentsMargins(20, 16, 20, 18)
        clay.setSpacing(10)
        clay.addWidget(label(i18n.t("account.profile_cosmetics"), "h2", wrap=False))
        if self.cosmetics:
            for it in self.cosmetics:
                name = it.get("item_name") or it.get("item_key") or ""
                rarity = it.get("rarity") or ""
                line = QHBoxLayout()
                line.setSpacing(8)
                line.addWidget(label(str(name), "title", wrap=False))
                if rarity:
                    line.addWidget(chip_label(str(rarity)))
                line.addStretch(1)
                lw = QWidget()
                lw.setLayout(line)
                clay.addWidget(lw)
        else:
            clay.addWidget(label(i18n.t("account.no_cosmetics"), "muted"))
            if not self._cosmetics_loaded:
                self._fetch_cosmetics()
        self.body.addWidget(cos)

    # ------------------------------------------------------------ data

    def _fetch_cosmetics(self) -> None:
        api = self.ctx.api

        def done(items) -> None:
            self.cosmetics = items
            self._cosmetics_loaded = True
            if self.isVisible():
                self._render()

        def fail(_err: str) -> None:
            self._cosmetics_loaded = True

        run_async(lambda: api.shop_inventory(), done, fail)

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
                local_store.cache_write(
                    "user.json",
                    json.dumps(
                        {
                            "id": user.id, "username": user.username, "display_name": user.display_name,
                            "email": user.email, "level": user.level, "is_pro": user.is_pro, "public_id": user.public_id,
                        }
                    ),
                )
            self._render()

        run_async(lambda: api.me(), done, lambda e: self._render())

    # ------------------------------------------------------------ auth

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
            self.ctx.notify_auth_change()
            self._render()

        def fail(err: str) -> None:
            self.ctx.toast(i18n.t("account.login_failed", err=friendly_error(Exception(str(err))) if not isinstance(err, BaseException) else friendly_error(err)))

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
                self.ctx.toast(i18n.t("account.login_failed", err="—"))
                self.ctx.cfg.token = ""
                self.ctx.save()
                return
            self.ctx.user = user
            self.ctx.toast(i18n.t("account.logged_in", name=user.name))
            self.ctx.notify_auth_change()
            self._render()

        run_async(lambda: self.ctx.api.me(), done, lambda e: self.ctx.toast(i18n.t("account.login_failed", err=friendly_error(e) if isinstance(e, BaseException) else str(e))))

    def _logout(self) -> None:
        self.ctx.cfg.cookie = ""
        self.ctx.cfg.token = ""
        self.ctx.cfg.username = ""
        self.ctx.save()
        self.ctx.user = None
        self.cosmetics = []
        self._cosmetics_loaded = False
        self.ctx.notify_auth_change()
        self._render()

    # ------------------------------------------------------------ achievements / saves

    def _sync_achievements(self) -> None:
        installed = [str(x.get("path") or "") for x in local_store.load_installed()]

        def work():
            rows = achievements.scan(installed)
            payload = achievements.to_json(rows)
            if rows and self.ctx.logged_in:
                self.ctx.api.sync_achievements(payload)
                return achievements.summary_line(rows, uploaded=True)
            return achievements.summary_line(rows, uploaded=False)

        run_async(work, lambda msg: self.ctx.toast(str(msg)), lambda e: self.ctx.toast(friendly_error(e) if isinstance(e, BaseException) else str(e)))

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
            lambda e: self.ctx.toast(i18n.t("common.error", err=friendly_error(e) if isinstance(e, BaseException) else str(e))),
        )

    def _saves_restore(self) -> None:
        folder = self.saves_dir.text().strip()
        if not folder:
            return
        repo, token, path = self._saves_settings()
        run_async(
            lambda: gamecfg.github_restore_saves(Path(folder), repo, token, path),
            lambda msg: self.ctx.toast(str(msg)),
            lambda e: self.ctx.toast(i18n.t("common.error", err=friendly_error(e) if isinstance(e, BaseException) else str(e))),
        )
