"""Friends & Messenger page: friends, chat, invites, party, voice, virtual LAN."""
from __future__ import annotations

import time
from typing import Optional

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLineEdit,
    QScrollArea,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ... import i18n, netplay, social
from ...models import ChatMsg, SocialState, SocialUser
from ...voice import VoiceSession
from ..async_util import run_async
from ..context import AppContext
from ..widgets import button, hline, label


class FriendsPage(QWidget):
    def __init__(self, ctx: AppContext, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.ctx = ctx
        self.state = SocialState()
        self.chat_with: Optional[SocialUser] = None
        self.chat_msgs: list[ChatMsg] = []
        self._chat_last_id = 0
        self.voice: Optional[VoiceSession] = None
        self.lan = netplay.LanDiscovery()
        self.lan.start()
        self._lan_status = netplay.LanStatus(network_id=netplay.configured_network(ctx.cfg.lan_network))
        self._voice_status = ""
        self._auto_lan_tried = False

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

        self._poll = QTimer(self)
        self._poll.setInterval(5000)
        self._poll.timeout.connect(self._poll_tick)
        self._poll.start()

    def refresh(self) -> None:
        self._render()
        if self.ctx.logged_in:
            self._fetch_state()
        if (
            self.ctx.cfg.lan_auto_connect
            and self.ctx.logged_in
            and not self._lan_status.connected()
            and not self._auto_lan_tried
        ):
            self._auto_lan_tried = True
            self._lan_connect(auto=True)

    def _poll_tick(self) -> None:
        if not self.isVisible() or not self.ctx.logged_in:
            return
        self._fetch_state(silent=True)
        if self.chat_with is not None:
            self._load_chat(self.chat_with.user_id, silent=True)

    def _fetch_state(self, silent: bool = False) -> None:
        def done(st: SocialState) -> None:
            self.state = st
            self._render()

        run_async(lambda: self.ctx.api.social_state(), done, lambda e: None if silent else self.ctx.toast(i18n.t("common.error", err=e)))

    def _clear(self) -> None:
        while self.body.count():
            item = self.body.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()

    def _render(self) -> None:
        self._clear()
        self.body.addWidget(label(i18n.t("friends.title"), "h1"))
        if not self.ctx.logged_in:
            self.body.addWidget(label(i18n.t("top.login"), "muted"))
            return
        self.body.addWidget(label(i18n.t("friends.messenger_note"), "faint"))
        if self.state.friend_code:
            self.body.addWidget(label(i18n.t("account.friend_code", code=self.state.friend_code), "eyebrow"))

        row = QHBoxLayout()
        self.code_input = QLineEdit()
        self.code_input.setPlaceholderText(i18n.t("friends.add_code"))
        row.addWidget(self.code_input, 1)
        add = button(i18n.t("friends.add"), primary=True)
        add.clicked.connect(self._add_friend)
        row.addWidget(add)
        w = QWidget()
        w.setLayout(row)
        self.body.addWidget(w)
        self.body.addWidget(hline())

        if self.state.incoming:
            self.body.addWidget(label(i18n.t("friends.incoming"), "h2"))
            for u in self.state.incoming:
                r = QHBoxLayout()
                r.addWidget(label(u.name), 1)
                acc = button(i18n.t("friends.accept"), primary=True)
                acc.clicked.connect(lambda _=False, uid=u.user_id: self._respond(uid, True))
                r.addWidget(acc)
                dec = button(i18n.t("friends.decline"))
                dec.clicked.connect(lambda _=False, uid=u.user_id: self._respond(uid, False))
                r.addWidget(dec)
                rw = QWidget()
                rw.setLayout(r)
                self.body.addWidget(rw)

        if self.state.invites:
            self.body.addWidget(label(i18n.t("friends.invites"), "h2"))
            for inv in self.state.invites:
                r = QHBoxLayout()
                r.addWidget(label(f"{inv.from_user.name} · {inv.title or inv.room_code}"), 1)
                acc = button(i18n.t("friends.invite_accept"), primary=True)
                acc.clicked.connect(lambda _=False, iid=inv.id: self._respond_invite(iid, True))
                r.addWidget(acc)
                dec = button(i18n.t("friends.decline"))
                dec.clicked.connect(lambda _=False, iid=inv.id: self._respond_invite(iid, False))
                r.addWidget(dec)
                rw = QWidget()
                rw.setLayout(r)
                self.body.addWidget(rw)

        self.body.addWidget(label(i18n.t("friends.online") + " / " + i18n.t("friends.offline"), "h2"))
        if not self.state.friends:
            self.body.addWidget(label(i18n.t("friends.empty"), "muted"))
        for u in self.state.friends:
            r = QHBoxLayout()
            status = i18n.t("friends.playing", game=u.game_title) if u.playing() else (i18n.t("friends.online") if u.status != "offline" else i18n.t("friends.offline"))
            unread = self.state.unread.get(u.user_id, 0)
            text = f"{u.name} — {status}" + (f" ({unread})" if unread else "")
            r.addWidget(label(text), 1)
            chat = button(i18n.t("friends.chat"))
            chat.clicked.connect(lambda _=False, user=u: self._open_chat(user))
            r.addWidget(chat)
            inv = button(i18n.t("friends.invite"))
            inv.clicked.connect(lambda _=False, user=u: self._send_invite(user))
            r.addWidget(inv)
            rm = button(i18n.t("friends.remove"), danger=True)
            rm.clicked.connect(lambda _=False, uid=u.user_id: self._remove(uid))
            r.addWidget(rm)
            rw = QWidget()
            rw.setLayout(r)
            self.body.addWidget(rw)

        if self.chat_with is not None:
            self.body.addWidget(hline())
            self.body.addWidget(label(f"{i18n.t('friends.chat')} — {self.chat_with.name}", "h2"))
            self.chat_view = QTextEdit()
            self.chat_view.setReadOnly(True)
            self.chat_view.setFixedHeight(200)
            self.body.addWidget(self.chat_view)
            self._render_chat()
            cr = QHBoxLayout()
            self.chat_input = QLineEdit()
            self.chat_input.setPlaceholderText(i18n.t("friends.message"))
            self.chat_input.returnPressed.connect(self._send_chat)
            cr.addWidget(self.chat_input, 1)
            send = button(i18n.t("friends.send"), primary=True)
            send.clicked.connect(self._send_chat)
            cr.addWidget(send)
            cw = QWidget()
            cw.setLayout(cr)
            self.body.addWidget(cw)

        self.body.addWidget(hline())
        self.body.addWidget(label(i18n.t("friends.party"), "h2"))
        pr = QHBoxLayout()
        self.party_input = QLineEdit()
        self.party_input.setPlaceholderText(i18n.t("friends.party_join"))
        pr.addWidget(self.party_input, 1)
        pj = button(i18n.t("friends.party_join"))
        pj.clicked.connect(self._party_join)
        pr.addWidget(pj)
        self.voice_room_input = QLineEdit()
        self.voice_room_input.setPlaceholderText("VOICE ROOM")
        pr.addWidget(self.voice_room_input, 1)
        self.voice_btn = button(i18n.t("friends.voice_stop") if self.voice else i18n.t("friends.voice_start"))
        self.voice_btn.clicked.connect(self._toggle_voice)
        pr.addWidget(self.voice_btn)
        pw = QWidget()
        pw.setLayout(pr)
        self.body.addWidget(pw)
        if self._voice_status:
            self.body.addWidget(label(self._voice_status, "muted"))

        self.body.addWidget(hline())
        self.body.addWidget(label(i18n.t("friends.lan_title"), "h2"))
        lr = QHBoxLayout()
        self.lan_input = QLineEdit(self.ctx.cfg.lan_network or "")
        self.lan_input.setPlaceholderText(i18n.t("friends.lan_network"))
        lr.addWidget(self.lan_input, 1)
        conn = button(i18n.t("friends.lan_connect"), primary=True)
        conn.clicked.connect(lambda: self._lan_connect(auto=False))
        lr.addWidget(conn)
        disc = button(i18n.t("friends.lan_disconnect"))
        disc.clicked.connect(self._lan_disconnect)
        lr.addWidget(disc)
        inst = button(i18n.t("friends.lan_install"))
        inst.clicked.connect(self._lan_install)
        lr.addWidget(inst)
        lw = QWidget()
        lw.setLayout(lr)
        self.body.addWidget(lw)
        self.lan_status_label = label(self._lan_status.message or "", "muted")
        self.body.addWidget(self.lan_status_label)
        if self._lan_status.connected() and self.ctx.logged_in:
            self.body.addWidget(label(f"IP: {self._lan_status.ip} · {self._lan_status.broadcast}", "faint"))

        servers = self.lan.servers()
        self.body.addWidget(label(i18n.t("friends.lan_servers"), "h2"))
        if not servers:
            self.body.addWidget(label(i18n.t("friends.lan_no_servers"), "muted"))
        for s in servers[:12]:
            age = int(time.time() - float(s.get("last_seen") or 0))
            self.body.addWidget(label(f"{s.get('name') or s.get('raw') or 'server'} — {s.get('addr')}:{s.get('port')} ({age}s)"))

    def _add_friend(self) -> None:
        code = self.code_input.text().strip()
        if not code:
            return
        run_async(
            lambda: social.add_friend(self.ctx.api, code),
            lambda res: (self.ctx.toast(f"{i18n.t('friends.add')}: {res[0]}"), self._fetch_state()),
            lambda e: self.ctx.toast(i18n.t("common.error", err=e)),
        )

    def _respond(self, user_id: int, accept: bool) -> None:
        run_async(lambda: social.respond_friend(self.ctx.api, user_id, accept), lambda _: self._fetch_state(), lambda e: self.ctx.toast(i18n.t("common.error", err=e)))

    def _remove(self, user_id: int) -> None:
        run_async(lambda: social.remove_friend(self.ctx.api, user_id), lambda _: self._fetch_state(), lambda e: self.ctx.toast(i18n.t("common.error", err=e)))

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

    def _open_chat(self, user: SocialUser) -> None:
        self.chat_with = user
        self.chat_msgs = []
        self._chat_last_id = 0
        self._render()
        self._load_chat(user.user_id)

    def _load_chat(self, user_id: int, silent: bool = False) -> None:
        def done(msgs) -> None:
            if self.chat_with is None or self.chat_with.user_id != user_id:
                return
            new = [ChatMsg.from_json(m) for m in msgs]
            if new:
                self.chat_msgs.extend(new)
                self._chat_last_id = max(self._chat_last_id, max(m.id for m in new))
                if not silent:
                    self._render_chat()
                else:
                    self._render_chat()

        run_async(lambda: self.ctx.api.chat_history(user_id, self._chat_last_id), done, lambda e: None if silent else self.ctx.toast(i18n.t("common.error", err=e)))

    def _render_chat(self) -> None:
        if not hasattr(self, "chat_view"):
            return
        lines = []
        for m in self.chat_msgs:
            who = "من" if m.from_me else (self.chat_with.name if self.chat_with else "")
            lines.append(f"{who}: {m.body}")
        self.chat_view.setPlainText("\n".join(lines))

    def _send_chat(self) -> None:
        if self.chat_with is None or not hasattr(self, "chat_input"):
            return
        text = self.chat_input.text().strip()
        if not text:
            return
        self.chat_input.clear()
        uid = self.chat_with.user_id

        def done(_res) -> None:
            self._load_chat(uid)

        run_async(lambda: self.ctx.api.chat_send(uid, text), done, lambda e: self.ctx.toast(i18n.t("common.error", err=e)))

    def _party_join(self) -> None:
        code = self.party_input.text().strip()
        if not code:
            return
        run_async(
            lambda: self.ctx.api.party_join(code),
            lambda res: self.ctx.toast(f"party {res.get('code')} · {len(res.get('members') or [])}"),
            lambda e: self.ctx.toast(i18n.t("common.error", err=e)),
        )

    def _toggle_voice(self) -> None:
        if self.voice is not None:
            self.voice.stop()
            self.voice = None
            self._voice_status = ""
            self.voice_btn.setText(i18n.t("friends.voice_start"))
            self._render()
            return
        room = self.voice_room_input.text().strip()
        if not room:
            self.ctx.toast(i18n.t("friends.party_join"))
            return

        def on_status(text: str) -> None:
            self._voice_status = text

        self.voice = VoiceSession(self.ctx.api.voice_ws_url(room), on_status=on_status)
        self.voice.start()
        self._voice_status = "اتصال به اتاق صوتی…"
        self.voice_btn.setText(i18n.t("friends.voice_stop"))
        self._render()

    def _lan_network(self) -> str:
        typed = self.lan_input.text().strip() if hasattr(self, "lan_input") else ""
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
            self._render()

        def fail(err: str) -> None:
            self._lan_status = netplay.LanStatus(network_id=nwid, message=err)
            if not auto:
                self.ctx.toast(i18n.t("common.error", err=err))
            self._render()

        run_async(work, done, fail)

    def _lan_disconnect(self) -> None:
        nwid = self._lan_network()

        def work():
            netplay.leave_network(nwid)
            return netplay.status(nwid)

        def done(st) -> None:
            self._lan_status = st
            self._render()

        run_async(work, done, lambda e: self.ctx.toast(i18n.t("common.error", err=e)))

    def _lan_install(self) -> None:
        run_async(netplay.install_service, lambda msg: self.ctx.toast(str(msg)), lambda e: self.ctx.toast(i18n.t("common.error", err=e)))
