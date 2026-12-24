"""Friends page: friends list, chat panel, party, voice, virtual LAN (Steam-like)."""
from __future__ import annotations

import html
import time
from typing import Optional

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor, QIcon, QPainter
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLineEdit,
    QMenu,
    QPushButton,
    QScrollArea,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from ... import i18n, netplay, paths, social
from ...models import ChatMsg, SocialState, SocialUser
from ...voice import VoiceSession
from ..async_util import run_async
from ..context import AppContext
from ..widgets import (
    ElidedLabel,
    avatar_pixmap,
    button,
    clear_layout,
    is_rtl,
    label,
    panel,
)
from .. import theme


class FriendRow(QWidget):
    clicked = Signal(object)
    more_clicked = Signal(object)

    def __init__(self, user: SocialUser, status_text: str, selected: bool, unread: int, accent: str, ink: str, parent=None):
        super().__init__(parent)
        self.user = user
        self.selected = selected
        self.unread = unread
        self.setFixedHeight(54)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover, True)
        self._hover = False

        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 6, 6, 6)
        lay.setSpacing(10)

        av = label("", wrap=False)
        av.setPixmap(avatar_pixmap(user.name, 32, accent, ink))
        av.setFixedSize(32, 32)
        lay.addWidget(av)

        col = QVBoxLayout()
        col.setSpacing(1)
        col.addWidget(ElidedLabel(user.name, "title"))
        col.addWidget(ElidedLabel(status_text, "muted"))
        lay.addLayout(col, 1)

        if unread > 0:
            badge = label(str(unread), "badge", wrap=False)
            badge.setAlignment(Qt.AlignCenter)
            badge.setMinimumWidth(22)
            lay.addWidget(badge)

        self.more_btn = QPushButton("")
        self.more_btn.setObjectName("ghost")
        self.more_btn.setFixedSize(26, 26)
        self.more_btn.setCursor(Qt.PointingHandCursor)
        more_icon = paths.asset("menus", "more.png")
        if not more_icon.is_file():
            more_icon = paths.asset("icons", "more.png")
        if more_icon.is_file():
            self.more_btn.setIcon(QIcon(str(more_icon)))
        else:
            self.more_btn.setText("...")
        self.more_btn.clicked.connect(lambda: self.more_clicked.emit(self.user))
        lay.addWidget(self.more_btn)

    def enterEvent(self, event) -> None:
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit(self.user)
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        if self.selected:
            p.fillRect(self.rect(), QColor(theme.HOVER))
        elif self._hover:
            p.fillRect(self.rect(), QColor(theme.SURFACE2))
        p.end()


class FriendsPage(QWidget):
    def __init__(self, ctx: AppContext, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.ctx = ctx
        self.state = SocialState()
        self.chat_with: Optional[SocialUser] = None
        self.chat_msgs: list[ChatMsg] = []
        self._chat_last_id = 0
        self._state_sig = ""
        self.voice: Optional[VoiceSession] = None
        self.lan = netplay.LanDiscovery()
        self.lan.start()
        self._lan_status = netplay.LanStatus(network_id=netplay.configured_network(ctx.cfg.lan_network))
        self._voice_status = ""
        self._auto_lan_tried = False
        self._friends_sig = ""

        pal = theme.palette(ctx.cfg.accent)
        self._accent = pal["accent"]
        self._ink = pal["accent_ink"]

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ---------------- left column: friends
        left = QFrame()
        left.setObjectName("panel")
        left.setFixedWidth(300)
        left_lay = QVBoxLayout(left)
        left_lay.setContentsMargins(14, 16, 14, 14)
        left_lay.setSpacing(10)

        title_row = QHBoxLayout()
        title_row.setSpacing(6)
        title_row.addWidget(label(i18n.t("friends.title"), "h2", wrap=False))
        title_row.addStretch(1)
        self.code_btn = button(i18n.t("friends.title"), ghost=True)
        self.code_btn.hide()
        left_lay.addLayout(title_row)
        self.code_lbl = label("", "eyebrow", wrap=False)
        self.code_lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        left_lay.addWidget(self.code_lbl)

        add_row = QHBoxLayout()
        add_row.setSpacing(6)
        self.code_input = QLineEdit()
        self.code_input.setPlaceholderText(i18n.t("friends.add_code"))
        self.code_input.setMinimumWidth(120)
        add_row.addWidget(self.code_input, 1)
        add = button(i18n.t("friends.add"), primary=True)
        add.clicked.connect(self._add_friend)
        add_row.addWidget(add)
        left_lay.addLayout(add_row)

        self.requests_box = QVBoxLayout()
        self.requests_box.setSpacing(6)
        left_lay.addLayout(self.requests_box)
        self.invites_box = QVBoxLayout()
        self.invites_box.setSpacing(6)
        left_lay.addLayout(self.invites_box)

        self.friends_scroll = QScrollArea()
        self.friends_scroll.setWidgetResizable(True)
        self.friends_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.friends_scroll.setFrameShape(QFrame.NoFrame)
        self.friends_container = QWidget()
        self.friends_box = QVBoxLayout(self.friends_container)
        self.friends_box.setContentsMargins(0, 0, 0, 0)
        self.friends_box.setSpacing(2)
        self.friends_box.setAlignment(Qt.AlignTop)
        self.friends_scroll.setWidget(self.friends_container)
        left_lay.addWidget(self.friends_scroll, 1)
        root.addWidget(left)

        # ---------------- center column: chat (own panel, tile never shows through)
        center = QFrame()
        center.setObjectName("panel")
        center.setAttribute(Qt.WA_StyledBackground, True)
        center_lay = QVBoxLayout(center)
        center_lay.setContentsMargins(0, 0, 0, 0)
        center_lay.setSpacing(0)
        head_wrap = QWidget()
        head = QVBoxLayout(head_wrap)
        head.setContentsMargins(20, 16, 20, 10)
        head.setSpacing(2)
        self.chat_title = label(i18n.t("friends.chat"), "h2", wrap=False)
        self.chat_status = label("", "muted", wrap=False)
        head.addWidget(self.chat_title)
        head.addWidget(self.chat_status)
        center_lay.addWidget(head_wrap)

        self.chat_view = QTextBrowser()
        self.chat_view.setOpenLinks(False)
        self.chat_view.setFrameShape(QFrame.NoFrame)
        self.chat_view.setStyleSheet(
            f"QTextBrowser {{ background: #0d0d0d; border: none; padding: 10px 14px; color: {theme.TEXT}; }}"
        )
        center_lay.addWidget(self.chat_view, 1)

        input_wrap = QWidget()
        input_row = QHBoxLayout(input_wrap)
        input_row.setContentsMargins(20, 10, 20, 16)
        input_row.setSpacing(8)
        self.chat_input = QLineEdit()
        self.chat_input.setPlaceholderText(i18n.t("friends.message"))
        self.chat_input.returnPressed.connect(self._send_chat)
        input_row.addWidget(self.chat_input, 1)
        self.send_btn = button(i18n.t("friends.send"), primary=True)
        self.send_btn.clicked.connect(self._send_chat)
        input_row.addWidget(self.send_btn)
        center_lay.addWidget(input_wrap)
        root.addWidget(center, 1)

        # ---------------- right column: party / voice / LAN
        right = QFrame()
        right.setObjectName("panel")
        right.setFixedWidth(320)
        right_outer = QVBoxLayout(right)
        right_outer.setContentsMargins(0, 0, 0, 0)
        right_scroll = QScrollArea()
        right_scroll.setWidgetResizable(True)
        right_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        right_scroll.setFrameShape(QFrame.NoFrame)
        right_content = QWidget()
        rl = QVBoxLayout(right_content)
        rl.setContentsMargins(16, 16, 16, 16)
        rl.setSpacing(10)

        rl.addWidget(label(i18n.t("friends.party"), "h2", wrap=False))
        self.party_input = QLineEdit()
        self.party_input.setPlaceholderText(i18n.t("friends.party_code"))
        rl.addWidget(self.party_input)
        pj = button(i18n.t("friends.party_join"))
        pj.clicked.connect(self._party_join)
        rl.addWidget(pj)

        rl.addSpacing(6)
        rl.addWidget(label(i18n.t("friends.voice_room"), "h2", wrap=False))
        self.voice_room_input = QLineEdit()
        self.voice_room_input.setPlaceholderText(i18n.t("friends.voice_room"))
        rl.addWidget(self.voice_room_input)
        self.voice_btn = button(i18n.t("friends.voice_start"))
        self.voice_btn.clicked.connect(self._toggle_voice)
        rl.addWidget(self.voice_btn)
        self.voice_status_lbl = label("", "muted")
        rl.addWidget(self.voice_status_lbl)

        rl.addSpacing(6)
        rl.addWidget(label(i18n.t("friends.lan_title"), "h2", wrap=False))
        self.lan_input = QLineEdit(self.ctx.cfg.lan_network or "")
        self.lan_input.setPlaceholderText(i18n.t("friends.lan_network"))
        rl.addWidget(self.lan_input)
        lan_btns = QHBoxLayout()
        lan_btns.setSpacing(6)
        conn = button(i18n.t("friends.lan_connect"), primary=True)
        conn.clicked.connect(lambda: self._lan_connect(auto=False))
        lan_btns.addWidget(conn)
        disc = button(i18n.t("friends.lan_disconnect"))
        disc.clicked.connect(self._lan_disconnect)
        lan_btns.addWidget(disc)
        rl.addLayout(lan_btns)
        inst = button(i18n.t("friends.lan_install"))
        inst.clicked.connect(self._lan_install)
        rl.addWidget(inst)
        self.lan_status_lbl = label(self._lan_status.message or "", "muted")
        rl.addWidget(self.lan_status_lbl)
        self.lan_ip_lbl = label("", "faint")
        rl.addWidget(self.lan_ip_lbl)

        rl.addWidget(label(i18n.t("friends.lan_servers"), "h3", wrap=False))
        self.servers_box = QVBoxLayout()
        self.servers_box.setSpacing(4)
        rl.addLayout(self.servers_box)
        rl.addStretch(1)
        right_scroll.setWidget(right_content)
        right_outer.addWidget(right_scroll)
        root.addWidget(right)

        self._poll = QTimer(self)
        self._poll.setInterval(5000)
        self._poll.timeout.connect(self._poll_tick)
        self._poll.start()

        self._render_chat()
        self._render_friends()
        self._render_servers()

    # ------------------------------------------------------------ lifecycle

    def shutdown(self) -> None:
        try:
            self._poll.stop()
        except Exception:
            pass
        try:
            self.lan.stop()
        except Exception:
            pass
        if self.voice is not None:
            try:
                self.voice.stop()
            except Exception:
                pass
            self.voice = None

    def refresh(self) -> None:
        if self.ctx.logged_in:
            self._fetch_state()
        else:
            self.state = SocialState()
            self._render_friends()
        self._render_servers()
        if (
            self.ctx.cfg.lan_auto_connect
            and self.ctx.logged_in
            and not self._lan_status.connected()
            and not self._auto_lan_tried
        ):
            self._auto_lan_tried = True
            self._lan_connect(auto=True)

    def _poll_tick(self) -> None:
        if not self.isVisible():
            return
        if self.ctx.logged_in:
            self._fetch_state(silent=True)
        if self.chat_with is not None:
            self._load_chat(self.chat_with.user_id, silent=True)
        self._render_servers()

    # ------------------------------------------------------------ state

    def _fetch_state(self, silent: bool = False) -> None:
        def done(st: SocialState) -> None:
            self.state = st
            sig = (
                tuple((u.user_id, u.status, u.game_title, u.name) for u in st.friends),
                tuple(u.user_id for u in st.incoming),
                tuple(i.id for i in st.invites),
                tuple(sorted((int(k), int(v)) for k, v in st.unread.items())),
                st.friend_code,
            )
            if st.friend_code:
                self.code_lbl.setText(i18n.t("account.friend_code", code=st.friend_code))
            else:
                self.code_lbl.setText("")
            if sig != self._state_sig:
                self._state_sig = sig
                self._render_friends()
                self._render_requests()
                self._render_invites()
            self._update_chat_header()

        run_async(
            lambda: self.ctx.api.social_state(),
            done,
            (lambda e: None) if silent else (lambda e: self.ctx.toast(i18n.t("common.error", err=e))),
        )

    def _render_friends(self) -> None:
        clear_layout(self.friends_box)
        if not self.ctx.logged_in:
            self.friends_box.addWidget(label(i18n.t("friends.empty"), "muted"))
            lb = button(i18n.t("top.login"), primary=True)
            lb.clicked.connect(lambda: self.ctx.navigate("account"))
            self.friends_box.addWidget(lb)
            return
        friends = list(self.state.friends)
        if not friends:
            self.friends_box.addWidget(label(i18n.t("friends.empty"), "muted"))
            self._render_chat()
            return
        online = [u for u in friends if u.status != "offline"]
        offline = [u for u in friends if u.status == "offline"]
        selected_id = self.chat_with.user_id if self.chat_with is not None else -1
        for title, group in ((i18n.t("friends.online"), online), (i18n.t("friends.offline"), offline)):
            if not group:
                continue
            self.friends_box.addWidget(label(f"{title} — {len(group)}", "muted", wrap=False))
            for u in group:
                status = (
                    i18n.t("friends.playing", game=u.game_title)
                    if u.playing()
                    else (i18n.t("friends.online") if u.status != "offline" else i18n.t("friends.offline"))
                )
                row = FriendRow(
                    u, status, u.user_id == selected_id, int(self.state.unread.get(u.user_id, 0)),
                    self._accent, self._ink,
                )
                row.clicked.connect(self._open_chat)
                row.more_clicked.connect(self._friend_menu)
                self.friends_box.addWidget(row)
        self._render_chat()

    def _friend_menu(self, user: SocialUser) -> None:
        menu = QMenu(self)
        menu.addAction(i18n.t("friends.chat")).triggered.connect(lambda: self._open_chat(user))
        menu.addAction(i18n.t("friends.invite")).triggered.connect(lambda: self._send_invite(user))
        menu.addAction(i18n.t("friends.remove")).triggered.connect(lambda: self._remove(user.user_id))
        menu.exec(self.cursor().pos())

    def _render_requests(self) -> None:
        clear_layout(self.requests_box)
        if not self.state.incoming:
            return
        self.requests_box.addWidget(label(i18n.t("friends.incoming"), "h3", wrap=False))
        for u in self.state.incoming:
            r = QHBoxLayout()
            r.setSpacing(6)
            n = label(u.name, wrap=False)
            r.addWidget(n, 1)
            acc = button(i18n.t("friends.accept"), primary=True)
            acc.clicked.connect(lambda _=False, uid=u.user_id: self._respond(uid, True))
            r.addWidget(acc)
            dec = button(i18n.t("friends.decline"))
            dec.clicked.connect(lambda _=False, uid=u.user_id: self._respond(uid, False))
            r.addWidget(dec)
            rw = QWidget()
            rw.setLayout(r)
            self.requests_box.addWidget(rw)

    def _render_invites(self) -> None:
        clear_layout(self.invites_box)
        if not self.state.invites:
            return
        self.invites_box.addWidget(label(i18n.t("friends.invites"), "h3", wrap=False))
        for inv in self.state.invites:
            r = QHBoxLayout()
            r.setSpacing(6)
            text = f"{inv.from_user.name} · {inv.title or inv.room_code}"
            r.addWidget(label(text, wrap=False), 1)
            acc = button(i18n.t("friends.invite_accept"), primary=True)
            acc.clicked.connect(lambda _=False, iid=inv.id: self._respond_invite(iid, True))
            r.addWidget(acc)
            dec = button(i18n.t("friends.decline"))
            dec.clicked.connect(lambda _=False, iid=inv.id: self._respond_invite(iid, False))
            r.addWidget(dec)
            rw = QWidget()
            rw.setLayout(r)
            self.invites_box.addWidget(rw)

    # ------------------------------------------------------------ chat

    def _update_chat_header(self) -> None:
        if self.chat_with is None:
            return
        u = next((x for x in self.state.friends if x.user_id == self.chat_with.user_id), self.chat_with)
        self.chat_with = u
        self.chat_title.setText(u.name)
        status = (
            i18n.t("friends.playing", game=u.game_title)
            if u.playing()
            else (i18n.t("friends.online") if u.status != "offline" else i18n.t("friends.offline"))
        )
        self.chat_status.setText(status)

    def _open_chat(self, user: SocialUser) -> None:
        self.chat_with = user
        self.chat_msgs = []
        self._chat_last_id = 0
        self.chat_input.setEnabled(True)
        self.send_btn.setEnabled(True)
        self._update_chat_header()
        self._render_friends()
        self._render_chat()
        self._load_chat(user.user_id)
        self.chat_input.setFocus()

    def _load_chat(self, user_id: int, silent: bool = False) -> None:
        def done(msgs) -> None:
            if self.chat_with is None or self.chat_with.user_id != user_id:
                return
            new = [ChatMsg.from_json(m) for m in msgs]
            if new:
                self.chat_msgs.extend(new)
                self._chat_last_id = max(self._chat_last_id, max(m.id for m in new))
                self._render_chat()

        run_async(
            lambda: self.ctx.api.chat_history(user_id, self._chat_last_id),
            done,
            (lambda e: None) if silent else (lambda e: self.ctx.toast(i18n.t("common.error", err=e))),
        )

    def _render_chat(self) -> None:
        if self.chat_with is None:
            self.chat_title.setText(i18n.t("friends.chat"))
            self.chat_status.setText("")
            self.chat_input.setEnabled(False)
            self.send_btn.setEnabled(False)
            self.chat_view.setHtml(
                f"<div style='color:#9a9a9a;text-align:center;margin-top:40px'>{html.escape(i18n.t('friends.pick_chat'))}</div>"
            )
            return
        parts: list[str] = []
        for m in self.chat_msgs:
            who = i18n.t("friends.me") if m.from_me else self.chat_with.name
            color = "#ffffff" if m.from_me else "#c9c9c9"
            parts.append(
                "<div dir='auto' style='margin:6px 0'>"
                f"<span style='color:#9a9a9a;font-size:11px'>{html.escape(who)}</span><br/>"
                f"<span style='color:{color}'>{html.escape(m.body)}</span></div>"
            )
        if not parts:
            parts.append(f"<div style='color:#9a9a9a'>{html.escape(i18n.t('friends.chat_empty'))}</div>")
        self.chat_view.setHtml("".join(parts))
        sb = self.chat_view.verticalScrollBar()
        sb.setValue(sb.maximum())

    def _send_chat(self) -> None:
        if self.chat_with is None:
            return
        text = self.chat_input.text().strip()
        if not text:
            return
        self.chat_input.clear()
        uid = self.chat_with.user_id

        def done(_res) -> None:
            self._load_chat(uid)

        run_async(lambda: self.ctx.api.chat_send(uid, text), done, lambda e: self.ctx.toast(i18n.t("common.error", err=e)))

    # ------------------------------------------------------------ friends actions

    def _add_friend(self) -> None:
        code = self.code_input.text().strip()
        if not code:
            return
        self.code_input.clear()
        run_async(
            lambda: social.add_friend(self.ctx.api, code),
            lambda res: (self.ctx.toast(f"{i18n.t('friends.add')}: {res[0]}"), self._fetch_state()),
            lambda e: self.ctx.toast(i18n.t("common.error", err=e)),
        )

    def _respond(self, user_id: int, accept: bool) -> None:
        run_async(
            lambda: social.respond_friend(self.ctx.api, user_id, accept),
            lambda _: self._fetch_state(),
            lambda e: self.ctx.toast(i18n.t("common.error", err=e)),
        )

    def _remove(self, user_id: int) -> None:
        run_async(
            lambda: social.remove_friend(self.ctx.api, user_id),
            lambda _: self._fetch_state(),
            lambda e: self.ctx.toast(i18n.t("common.error", err=e)),
        )

    def _send_invite(self, user: SocialUser) -> None:
        title = ""
        appid = 0
        run_async(
            lambda: social.send_invite(self.ctx.api, user.user_id, title, appid, 0),
            lambda res: (self.ctx.toast(f"room {res[1]}"), self._fetch_state()),
            lambda e: self.ctx.toast(i18n.t("common.error", err=e)),
        )

    def _respond_invite(self, invite_id: int, accept: bool) -> None:
        def work():
            return social.respond_invite(self.ctx.api, invite_id, accept)

        def done(res: dict) -> None:
            self._fetch_state()
            if accept:
                nwid = str(res.get("network_id") or "")
                host_ip = str(res.get("host_zt_ip") or "")
                room = str(res.get("room_code") or "")
                if room:
                    self.voice_room_input.setText(room)
                if nwid and netplay.valid_network_id(nwid):
                    self.ctx.cfg.lan_network = nwid
                    self.ctx.save()
                    self._lan_connect(auto=False, peers=[host_ip] if host_ip else [])

        run_async(work, done, lambda e: self.ctx.toast(i18n.t("common.error", err=e)))

    # ------------------------------------------------------------ party / voice / LAN

    def _party_join(self) -> None:
        code = self.party_input.text().strip()
        if not code:
            return
        run_async(
            lambda: self.ctx.api.party_join(code),
            lambda res: self.ctx.toast(f"{i18n.t('friends.party')} {res.get('code')} · {len(res.get('members') or [])}"),
            lambda e: self.ctx.toast(i18n.t("common.error", err=e)),
        )

    def _toggle_voice(self) -> None:
        if self.voice is not None:
            self.voice.stop()
            self.voice = None
            self._voice_status = ""
            self.voice_btn.setText(i18n.t("friends.voice_start"))
            self.voice_status_lbl.setText("")
            return
        room = self.voice_room_input.text().strip()
        if not room:
            self.ctx.toast(i18n.t("friends.voice_room"))
            return

        def on_status(text: str) -> None:
            self._voice_status = text
            self.voice_status_lbl.setText(text)

        self.voice = VoiceSession(self.ctx.api.voice_ws_url(room), on_status=on_status)
        self.voice.start()
        self._voice_status = i18n.t("common.loading")
        self.voice_status_lbl.setText(self._voice_status)
        self.voice_btn.setText(i18n.t("friends.voice_stop"))

    def _lan_network(self) -> str:
        typed = self.lan_input.text().strip()
        nwid = netplay.configured_network(typed or self.ctx.cfg.lan_network)
        if typed and netplay.valid_network_id(typed):
            self.ctx.cfg.lan_network = typed.lower()
            self.ctx.save()
        return nwid

    def _lan_connect(self, auto: bool = False, peers: Optional[list[str]] = None) -> None:
        nwid = self._lan_network()
        cfg = self.ctx.cfg

        def work():
            return netplay.ensure_connected(nwid, cfg.lan_auto_install, wait_seconds=15)

        def done(st: netplay.LanStatus) -> None:
            self._lan_status = st
            self.ctx.lan_status = st
            if self.ctx.logged_in:
                try:
                    self.ctx.api.lan_report(st.network_id, st.ip_cidr, st.broadcast)
                except Exception:
                    pass
            self._update_lan_labels()

        def fail(err: str) -> None:
            self._lan_status = netplay.LanStatus(network_id=nwid, message=err)
            if not auto:
                self.ctx.toast(i18n.t("common.error", err=err))
            self._update_lan_labels()

        run_async(work, done, fail)

    def _lan_disconnect(self) -> None:
        nwid = self._lan_network()

        def work():
            netplay.leave_network(nwid)
            return netplay.status(nwid)

        def done(st) -> None:
            self._lan_status = st
            self._update_lan_labels()

        run_async(work, done, lambda e: self.ctx.toast(i18n.t("common.error", err=e)))

    def _lan_install(self) -> None:
        run_async(
            netplay.install_service,
            lambda msg: self.ctx.toast(str(msg)),
            lambda e: self.ctx.toast(i18n.t("common.error", err=e)),
        )

    def _update_lan_labels(self) -> None:
        self.lan_status_lbl.setText(self._lan_status.message or "")
        if self._lan_status.connected():
            self.lan_ip_lbl.setText(i18n.t("friends.lan_ip", ip=self._lan_status.ip or "—", bc=self._lan_status.broadcast or "—"))
        else:
            self.lan_ip_lbl.setText("")

    def _render_servers(self) -> None:
        clear_layout(self.servers_box)
        servers = self.lan.servers()
        if not servers:
            self.servers_box.addWidget(label(i18n.t("friends.lan_no_servers"), "muted"))
            return
        for s in servers[:12]:
            age = int(time.time() - float(s.get("last_seen") or 0))
            text = f"{s.get('name') or s.get('raw') or 'server'} — {s.get('addr')}:{s.get('port')} ({age}s)"
            self.servers_box.addWidget(label(text, "muted", wrap=False))
