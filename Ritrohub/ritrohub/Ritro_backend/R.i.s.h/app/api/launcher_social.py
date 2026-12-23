"""Launcher social API (Ritro Launcher v1.0.21).

Friends, friend requests by friend code (the account's public_id), typed chat,
presence ("playing <game>"), game invites, private play parties and voice rooms
(WebSocket audio relay on the Ritro server itself, no TeamSpeak needed).

Tables are created lazily with ``create_all`` so this module needs no alembic
revision and cannot collide with the site's own migrations.
"""
from __future__ import annotations

import json
import os
import secrets
import threading
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field
from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func, or_
from sqlalchemy.orm import DeclarativeBase, Session

from app.api.deps import token_user
from app.core.security import digest_token
from app.db.session import SessionLocal, engine, get_db
from app.models import SessionToken, User
from app.services import api_tokens
from app.services import profiles as profiles_service

router = APIRouter(prefix="/api/launcher", tags=["launcher"])

COOKIE_NAME = "ritro_session"

# Default virtual LAN network (ZeroTier "Earth", public join) — kept in sync with
# Launcher/src/netplay.rs BAKED_NETWORK_ID. RITRO_LAN_NETWORK overrides it.
DEFAULT_LAN_NETWORK = "8056c2e21c000001"


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


class SocialBase(DeclarativeBase):
    pass


class Friend(SocialBase):
    __tablename__ = "launcher_friends"
    id = Column(Integer, primary_key=True)
    requester_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    addressee_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    status = Column(String(16), default="pending", nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow)
    updated_at = Column(DateTime(timezone=True), default=utcnow)
    __table_args__ = (UniqueConstraint("requester_id", "addressee_id", name="uq_launcher_friend_pair"),)


class Presence(SocialBase):
    __tablename__ = "launcher_presence"
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    status = Column(String(16), default="online", nullable=False)
    game_title = Column(String(160), default="", nullable=False)
    appid = Column(Integer, default=0, nullable=False)
    slug = Column(String(160), default="", nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow)


class ChatMessage(SocialBase):
    __tablename__ = "launcher_chat"
    id = Column(Integer, primary_key=True)
    sender_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    recipient_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    body = Column(Text, default="", nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow)
    read_at = Column(DateTime(timezone=True), nullable=True)


class Invite(SocialBase):
    __tablename__ = "launcher_invites"
    id = Column(Integer, primary_key=True)
    from_user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    to_user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    listing_id = Column(Integer, default=0, nullable=False)
    appid = Column(Integer, default=0, nullable=False)
    title = Column(String(200), default="", nullable=False)
    room_code = Column(String(12), default="", nullable=False)
    status = Column(String(16), default="pending", nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow)


class Party(SocialBase):
    __tablename__ = "launcher_parties"
    code = Column(String(12), primary_key=True)
    host_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    appid = Column(Integer, default=0, nullable=False)
    title = Column(String(200), default="", nullable=False)
    listing_id = Column(Integer, default=0, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow)


class PartyMember(SocialBase):
    __tablename__ = "launcher_party_members"
    id = Column(Integer, primary_key=True)
    party_code = Column(String(12), ForeignKey("launcher_parties.code", ondelete="CASCADE"), index=True, nullable=False)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    joined_at = Column(DateTime(timezone=True), default=utcnow)
    __table_args__ = (UniqueConstraint("party_code", "user_id", name="uq_launcher_party_member"),)


class LauncherLan(SocialBase):
    """The virtual LAN a launched client is on (reported by Launcher, v1.0.25).

    Its own table (not a new column on an existing one) so create_all adds it
    on any running database without an alembic revision.
    """
    __tablename__ = "launcher_lan"
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    network_id = Column(String(32), default="", nullable=False)
    ip = Column(String(64), default="", nullable=False)
    cidr = Column(String(64), default="", nullable=False)
    broadcast = Column(String(64), default="", nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow)


_tables_ready = False
_tables_lock = threading.Lock()


def ensure_tables() -> None:
    global _tables_ready
    if _tables_ready:
        return
    with _tables_lock:
        if _tables_ready:
            return
        SocialBase.metadata.create_all(bind=engine, checkfirst=True)
        _tables_ready = True


def _avatar(u: User) -> str:
    app = profiles_service.public_user_appearance(getattr(u, "profile_appearance", None)) or {}
    av = str(app.get("avatar") or "").strip()
    if av:
        return av
    for attr in ("github_avatar_url", "steam_avatar_url", "google_avatar_url"):
        v = str(getattr(u, attr, "") or "").strip()
        if v:
            return v
    return ""


def _user_public(u: User) -> dict:
    return {
        "user_id": int(u.id),
        "public_id": str(u.public_id or ""),
        "username": str(u.username or ""),
        "display_name": str(u.display_name or ""),
        "avatar": _avatar(u),
        "level": int(getattr(u, "level", 1) or 1),
        "is_pro": bool(getattr(u, "is_pro", False)),
    }


def _presence_info(db: Session, uid: int) -> tuple[str, str, int, str, int]:
    p = db.get(Presence, uid)
    if p is None:
        return ("offline", "", 0, "", 0)
    when = _aware(p.updated_at)
    age = (utcnow() - when).total_seconds() if when else 999999.0
    updated = int(when.timestamp()) if when else 0
    if age > 90.0:
        return ("offline", "", 0, "", updated)
    status = str(p.status or "online")
    return (status, str(p.game_title or ""), int(p.appid or 0), str(p.slug or ""), updated)


def _default_lan_network() -> str:
    env = (os.environ.get("RITRO_LAN_NETWORK") or "").strip().lower()
    if len(env) == 16 and all(ch in "0123456789abcdef" for ch in env):
        return env
    return DEFAULT_LAN_NETWORK


def _lan_info(db: Session, uid: int) -> dict:
    """Virtual LAN of one user as last reported by their Launcher.

    A report older than 5 minutes counts as offline (the launcher stopped), so a
    friend never connects to a stale ZeroTier IP.
    """
    row = db.get(LauncherLan, int(uid))
    if row is None:
        return {"network_id": _default_lan_network(), "zt_ip": "", "broadcast": "", "lan_updated": 0}
    when = _aware(row.updated_at)
    updated = int(when.timestamp()) if when else 0
    age = (utcnow() - when).total_seconds() if when else 999999.0
    nwid = str(row.network_id or "") or _default_lan_network()
    if age > 300.0:
        return {"network_id": nwid, "zt_ip": "", "broadcast": str(row.broadcast or ""), "lan_updated": updated}
    return {"network_id": nwid, "zt_ip": str(row.ip or ""), "broadcast": str(row.broadcast or ""), "lan_updated": updated}


def _apply_lan(target: dict, lan: dict) -> None:
    target.update({
        "zt_ip": lan["zt_ip"],
        "lan_network": lan["network_id"],
        "broadcast": lan["broadcast"],
        "lan_updated": lan["lan_updated"],
    })


def _friend_payload(db: Session, other: User, me_id: int) -> dict:
    item = _user_public(other)
    status, game_title, appid, slug, updated = _presence_info(db, other.id)
    item.update({
        "status": status,
        "game_title": game_title,
        "appid": appid,
        "slug": slug,
        "last_seen": updated,
    })
    _apply_lan(item, _lan_info(db, other.id))
    return item


def _pair(db: Session, a: int, b: int) -> Optional[Friend]:
    return (
        db.query(Friend)
        .filter(
            or_(
                (Friend.requester_id == a) & (Friend.addressee_id == b),
                (Friend.requester_id == b) & (Friend.addressee_id == a),
            )
        )
        .first()
    )


def _are_friends(db: Session, a: int, b: int) -> bool:
    row = _pair(db, a, b)
    return bool(row and row.status == "accepted")


def _new_code(n: int = 6) -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "".join(secrets.choice(alphabet) for _ in range(n))


def _find_user(db: Session, code: str) -> Optional[User]:
    c = (code or "").strip().lstrip("@").strip()
    if not c:
        return None
    u = db.query(User).filter(User.public_id == c).first()
    if u:
        return u
    u = db.query(User).filter(func.lower(User.username) == c.lower()).first()
    if u:
        return u
    if c.isdigit() and len(c) <= 9:
        u = db.query(User).filter(User.id == int(c)).first()
        if u:
            return u
    return None


class AddFriendIn(BaseModel):
    code: str = Field(min_length=1, max_length=40)


class RespondIn(BaseModel):
    user_id: int
    accept: bool = True


class RemoveIn(BaseModel):
    user_id: int


class PresenceIn(BaseModel):
    status: str = Field(default="online", max_length=16)
    game_title: str = Field(default="", max_length=160)
    appid: int = 0
    slug: str = Field(default="", max_length=160)


class ChatIn(BaseModel):
    body: str = Field(min_length=1, max_length=2000)


class InviteIn(BaseModel):
    to_user_id: int
    title: str = Field(default="", max_length=200)
    appid: int = 0
    listing_id: int = 0


class InviteRespondIn(BaseModel):
    accept: bool = True


class LanIn(BaseModel):
    network_id: str = Field(default="", max_length=32)
    ip: str = Field(default="", max_length=64)
    cidr: str = Field(default="", max_length=64)
    broadcast: str = Field(default="", max_length=64)


class PartyIn(BaseModel):
    code: str = Field(default="", max_length=12)
    title: str = Field(default="", max_length=200)
    appid: int = 0
    listing_id: int = 0


@router.get("/me")
def launcher_me(user: User = Depends(token_user)):
    ensure_tables()
    out = _user_public(user)
    out["friend_code"] = out["public_id"]
    return out


@router.get("/social/state")
def social_state(user: User = Depends(token_user), db: Session = Depends(get_db)):
    ensure_tables()
    me = int(user.id)
    rows = db.query(Friend).filter(or_(Friend.requester_id == me, Friend.addressee_id == me)).all()
    friends: list[dict] = []
    incoming: list[dict] = []
    outgoing: list[dict] = []
    for row in rows:
        other_id = row.addressee_id if row.requester_id == me else row.requester_id
        other = db.get(User, other_id)
        if other is None or not getattr(other, "is_active", True):
            continue
        if row.status == "accepted":
            friends.append(_friend_payload(db, other, me))
        elif row.status == "pending":
            item = _friend_payload(db, other, me)
            if row.requester_id == me:
                outgoing.append(item)
            else:
                incoming.append(item)

    invites: list[dict] = []
    since = utcnow() - timedelta(minutes=30)
    inv_rows = (
        db.query(Invite)
        .filter(Invite.to_user_id == me, Invite.status == "pending")
        .order_by(Invite.id.desc())
        .limit(20)
        .all()
    )
    for inv in inv_rows:
        when = _aware(inv.created_at)
        if when and when < since:
            continue
        sender = db.get(User, inv.from_user_id)
        if sender is None:
            continue
        host_lan = _lan_info(db, inv.from_user_id)
        invites.append({
            "id": int(inv.id),
            "from": _user_public(sender),
            "title": str(inv.title or ""),
            "appid": int(inv.appid or 0),
            "listing_id": int(inv.listing_id or 0),
            "room_code": str(inv.room_code or ""),
            "network_id": host_lan["network_id"],
            "host_zt_ip": host_lan["zt_ip"],
            "broadcast": host_lan["broadcast"],
            "created_at": int(when.timestamp()) if when else 0,
        })

    unread_rows = (
        db.query(ChatMessage.sender_id, func.count(ChatMessage.id))
        .filter(ChatMessage.recipient_id == me, ChatMessage.read_at.is_(None))
        .group_by(ChatMessage.sender_id)
        .all()
    )
    unread = {str(int(uid)): int(cnt) for uid, cnt in unread_rows}

    cutoff = utcnow() - timedelta(seconds=90)
    playing_rows = (
        db.query(Presence)
        .filter(Presence.status == "playing", Presence.updated_at >= cutoff)
        .order_by(Presence.updated_at.desc())
        .limit(20)
        .all()
    )
    playing: list[dict] = []
    for p in playing_rows:
        u = db.get(User, p.user_id)
        if u is None or not getattr(u, "is_active", True):
            continue
        item = _user_public(u)
        item.update({"game_title": str(p.game_title or ""), "appid": int(p.appid or 0), "slug": str(p.slug or "")})
        _apply_lan(item, _lan_info(db, p.user_id))
        playing.append(item)

    friends.sort(key=lambda x: (0 if x["status"] != "offline" else 1, x["display_name"] or x["username"]))
    return {
        "me": _user_public(user),
        "friend_code": str(user.public_id or ""),
        "friends": friends,
        "incoming": incoming,
        "outgoing": outgoing,
        "invites": invites,
        "unread": unread,
        "playing": playing,
        "server_time": int(utcnow().timestamp()),
    }


@router.post("/friends/add")
def friend_add(body: AddFriendIn, user: User = Depends(token_user), db: Session = Depends(get_db)):
    ensure_tables()
    me = int(user.id)
    other = _find_user(db, body.code)
    if other is None:
        raise HTTPException(status_code=404, detail="کاربری با این کد پیدا نشد.")
    if int(other.id) == me:
        raise HTTPException(status_code=400, detail="نمی‌توانی خودت را اضافه کنی.")
    if not getattr(other, "is_active", True):
        raise HTTPException(status_code=404, detail="این حساب فعال نیست.")
    row = _pair(db, me, int(other.id))
    if row is not None:
        if row.status == "accepted":
            return {"status": "accepted", "user": _friend_payload(db, other, me)}
        if row.status == "pending":
            if row.addressee_id == me:
                row.status = "accepted"
                row.updated_at = utcnow()
                db.commit()
                return {"status": "accepted", "user": _friend_payload(db, other, me)}
            return {"status": "pending", "user": _friend_payload(db, other, me)}
        row.requester_id = me
        row.addressee_id = int(other.id)
        row.status = "pending"
        row.updated_at = utcnow()
        db.commit()
        return {"status": "pending", "user": _friend_payload(db, other, me)}
    fresh = Friend(requester_id=me, addressee_id=int(other.id), status="pending")
    db.add(fresh)
    db.commit()
    return {"status": "pending", "user": _friend_payload(db, other, me)}


@router.post("/friends/respond")
def friend_respond(body: RespondIn, user: User = Depends(token_user), db: Session = Depends(get_db)):
    ensure_tables()
    me = int(user.id)
    row = _pair(db, me, int(body.user_id))
    if row is None or row.status != "pending" or row.addressee_id != me:
        raise HTTPException(status_code=404, detail="درخواست دوستی پیدا نشد.")
    row.status = "accepted" if body.accept else "declined"
    row.updated_at = utcnow()
    db.commit()
    return {"ok": True, "status": row.status}


@router.post("/friends/remove")
def friend_remove(body: RemoveIn, user: User = Depends(token_user), db: Session = Depends(get_db)):
    ensure_tables()
    me = int(user.id)
    row = _pair(db, me, int(body.user_id))
    if row is not None:
        db.delete(row)
        db.commit()
    return {"ok": True}


@router.post("/presence")
def set_presence(body: PresenceIn, user: User = Depends(token_user), db: Session = Depends(get_db)):
    ensure_tables()
    p = db.get(Presence, int(user.id))
    status = (body.status or "online").strip().lower()
    if status not in ("online", "playing", "away"):
        status = "online"
    title = body.game_title.strip()[:160]
    if status == "playing" and not title:
        status = "online"
    if p is None:
        p = Presence(user_id=int(user.id))
        db.add(p)
    p.status = status
    p.game_title = title if status == "playing" else ""
    p.appid = int(body.appid or 0) if status == "playing" else 0
    p.slug = body.slug.strip()[:160] if status == "playing" else ""
    p.updated_at = utcnow()
    db.commit()
    return {"ok": True}


@router.post("/lan")
def set_lan(body: LanIn, user: User = Depends(token_user), db: Session = Depends(get_db)):
    """Launcher reports the virtual LAN it is on (ZeroTier network + assigned IP)."""
    ensure_tables()
    uid = int(user.id)
    nwid = "".join(ch for ch in (body.network_id or "").strip().lower() if ch in "0123456789abcdef")[:16]
    if len(nwid) != 16:
        nwid = _default_lan_network()
    row = db.get(LauncherLan, uid)
    if row is None:
        row = LauncherLan(user_id=uid)
        db.add(row)
    row.network_id = nwid
    row.ip = (body.ip or "").strip()[:64]
    row.cidr = (body.cidr or "").strip()[:64]
    row.broadcast = (body.broadcast or "").strip()[:64]
    row.updated_at = utcnow()
    db.commit()
    return {"ok": True, "network_id": nwid}


@router.get("/chat/{user_id}")
def chat_history(
    user_id: int,
    after_id: int = 0,
    limit: int = 80,
    user: User = Depends(token_user),
    db: Session = Depends(get_db),
):
    ensure_tables()
    me = int(user.id)
    if not _are_friends(db, me, user_id):
        raise HTTPException(status_code=403, detail="فقط با دوستانت می‌توانی چت کنی.")
    limit = max(1, min(int(limit or 80), 200))
    q = db.query(ChatMessage).filter(
        or_(
            (ChatMessage.sender_id == me) & (ChatMessage.recipient_id == user_id),
            (ChatMessage.sender_id == user_id) & (ChatMessage.recipient_id == me),
        )
    )
    if after_id > 0:
        rows = q.filter(ChatMessage.id > after_id).order_by(ChatMessage.id.asc()).limit(limit).all()
    else:
        rows = q.order_by(ChatMessage.id.desc()).limit(limit).all()
        rows.reverse()
    db.query(ChatMessage).filter(
        ChatMessage.sender_id == user_id,
        ChatMessage.recipient_id == me,
        ChatMessage.read_at.is_(None),
    ).update({ChatMessage.read_at: utcnow()}, synchronize_session=False)
    db.commit()
    out = []
    for m in rows:
        when = _aware(m.created_at)
        out.append({
            "id": int(m.id),
            "from_me": m.sender_id == me,
            "body": str(m.body or ""),
            "created_at": int(when.timestamp()) if when else 0,
        })
    return {"messages": out}


@router.post("/chat/{user_id}")
def chat_send(user_id: int, body: ChatIn, user: User = Depends(token_user), db: Session = Depends(get_db)):
    ensure_tables()
    me = int(user.id)
    other = db.get(User, user_id)
    if other is None:
        raise HTTPException(status_code=404, detail="کاربر پیدا نشد.")
    if not _are_friends(db, me, user_id):
        raise HTTPException(status_code=403, detail="فقط با دوستانت می‌توانی چت کنی.")
    text = body.body.strip()
    if not text:
        raise HTTPException(status_code=400, detail="پیام خالی است.")
    m = ChatMessage(sender_id=me, recipient_id=user_id, body=text[:2000], created_at=utcnow())
    db.add(m)
    db.commit()
    when = _aware(m.created_at)
    return {"id": int(m.id), "created_at": int(when.timestamp()) if when else 0}


def _ensure_party(db: Session, code: str, host_id: int, title: str, appid: int, listing_id: int) -> Party:
    party = db.get(Party, code)
    if party is None:
        party = Party(code=code, host_id=host_id, title=title[:200], appid=int(appid or 0), listing_id=int(listing_id or 0))
        db.add(party)
    mem = db.query(PartyMember).filter(PartyMember.party_code == code, PartyMember.user_id == host_id).first()
    if mem is None:
        db.add(PartyMember(party_code=code, user_id=host_id))
    return party


@router.post("/invites")
def send_invite(body: InviteIn, user: User = Depends(token_user), db: Session = Depends(get_db)):
    ensure_tables()
    me = int(user.id)
    other = db.get(User, body.to_user_id)
    if other is None:
        raise HTTPException(status_code=404, detail="کاربر پیدا نشد.")
    if body.to_user_id == me:
        raise HTTPException(status_code=400, detail="نمی‌توانی خودت را دعوت کنی.")
    if not _are_friends(db, me, body.to_user_id):
        raise HTTPException(status_code=403, detail="فقط دوستانت را می‌توانی دعوت کنی.")
    code = _new_code()
    _ensure_party(db, code, me, body.title, body.appid, body.listing_id)
    inv = Invite(
        from_user_id=me,
        to_user_id=body.to_user_id,
        listing_id=int(body.listing_id or 0),
        appid=int(body.appid or 0),
        title=body.title[:200],
        room_code=code,
        status="pending",
        created_at=utcnow(),
    )
    db.add(inv)
    db.commit()
    return {"invite_id": int(inv.id), "room_code": code}


@router.post("/invites/{invite_id}/respond")
def respond_invite(invite_id: int, body: InviteRespondIn, user: User = Depends(token_user), db: Session = Depends(get_db)):
    ensure_tables()
    me = int(user.id)
    inv = db.get(Invite, invite_id)
    if inv is None or inv.to_user_id != me:
        raise HTTPException(status_code=404, detail="دعوت پیدا نشد.")
    if inv.status != "pending":
        raise HTTPException(status_code=409, detail="این دعوت قبلا پاسخ داده شده.")
    inv.status = "accepted" if body.accept else "declined"
    host_lan = _lan_info(db, inv.from_user_id)
    out = {
        "ok": True,
        "status": inv.status,
        "room_code": inv.room_code,
        "title": inv.title,
        "appid": inv.appid,
        "listing_id": inv.listing_id,
        "network_id": host_lan["network_id"],
        "host_zt_ip": host_lan["zt_ip"],
        "broadcast": host_lan["broadcast"],
        "from_user_id": int(inv.from_user_id),
    }
    if body.accept and inv.room_code:
        _ensure_party(db, inv.room_code, inv.from_user_id, inv.title, inv.appid, inv.listing_id)
        mem = db.query(PartyMember).filter(PartyMember.party_code == inv.room_code, PartyMember.user_id == me).first()
        if mem is None:
            db.add(PartyMember(party_code=inv.room_code, user_id=me))
    db.commit()
    return out


@router.post("/party/join")
def party_join(body: PartyIn, user: User = Depends(token_user), db: Session = Depends(get_db)):
    ensure_tables()
    code = (body.code or "").strip().upper()
    party = db.get(Party, code)
    if party is None:
        if body.title.strip() or body.appid:
            party = _ensure_party(db, code, int(user.id), body.title, body.appid, body.listing_id)
            db.commit()
        else:
            raise HTTPException(status_code=404, detail="اتاق پیدا نشد.")
    else:
        mem = db.query(PartyMember).filter(PartyMember.party_code == code, PartyMember.user_id == int(user.id)).first()
        if mem is None:
            db.add(PartyMember(party_code=code, user_id=int(user.id)))
            db.commit()
    return _party_payload(db, party)


@router.post("/party/leave")
def party_leave(body: PartyIn, user: User = Depends(token_user), db: Session = Depends(get_db)):
    ensure_tables()
    code = (body.code or "").strip().upper()
    db.query(PartyMember).filter(PartyMember.party_code == code, PartyMember.user_id == int(user.id)).delete(synchronize_session=False)
    db.commit()
    return {"ok": True}


def _party_payload(db: Session, party: Party) -> dict:
    members = db.query(PartyMember).filter(PartyMember.party_code == party.code).all()
    out_members = []
    for m in members:
        u = db.get(User, m.user_id)
        if u is None:
            continue
        item = _user_public(u)
        st, game_title, appid, slug, updated = _presence_info(db, u.id)
        item.update({"status": st, "game_title": game_title, "appid": appid, "slug": slug})
        _apply_lan(item, _lan_info(db, u.id))
        out_members.append(item)
    host_lan = _lan_info(db, party.host_id)
    return {
        "code": party.code,
        "host_id": int(party.host_id),
        "title": party.title,
        "appid": int(party.appid or 0),
        "listing_id": int(party.listing_id or 0),
        "network_id": host_lan["network_id"],
        "host_zt_ip": host_lan["zt_ip"],
        "broadcast": host_lan["broadcast"],
        "members": out_members,
    }


@router.get("/party/{code}")
def party_state(code: str, user: User = Depends(token_user), db: Session = Depends(get_db)):
    ensure_tables()
    party = db.get(Party, (code or "").strip().upper())
    if party is None:
        raise HTTPException(status_code=404, detail="اتاق پیدا نشد.")
    return _party_payload(db, party)


_rooms: dict[str, dict[int, WebSocket]] = {}
_rooms_lock = threading.Lock()


def _ws_auth(db: Session, token: str, cookie: str) -> Optional[User]:
    if token:
        row = api_tokens.lookup(db, token)
        if row is not None:
            return db.get(User, row.user_id)
    if cookie:
        raw = cookie.split(COOKIE_NAME + "=", 1)[-1].split(";", 1)[0].strip()
        if raw:
            s = db.query(SessionToken).filter(SessionToken.token_hash == digest_token(raw)).first()
            if s is not None:
                return db.get(User, s.user_id)
    return None


@router.websocket("/voice/{room}")
async def voice_room(websocket: WebSocket, room: str):
    """Relay voice packets (binary, 4-bit ADPCM frames) between room members."""
    await websocket.accept()
    token = websocket.query_params.get("token", "")
    cookie = websocket.query_params.get("cookie", "")
    db = SessionLocal()
    try:
        user = _ws_auth(db, token, cookie)
        uid = int(user.id) if user is not None else 0
        uname = (str(user.display_name or "") or str(user.username or "")) if user is not None else ""
    finally:
        db.close()
    code = (room or "").strip().upper()[:12]
    if uid == 0 or not code:
        await websocket.close(code=4401)
        return
    with _rooms_lock:
        members = _rooms.setdefault(code, {})
        members[uid] = websocket
        count = len(members)
    await _broadcast(code, json.dumps({"type": "joined", "user_id": uid, "name": uname, "members": count}))
    try:
        while True:
            msg = await websocket.receive()
            if msg.get("type") == "websocket.disconnect":
                break
            data = msg.get("bytes")
            if data is not None:
                with _rooms_lock:
                    targets = [ws for k, ws in _rooms.get(code, {}).items() if k != uid]
                for ws in targets:
                    try:
                        await ws.send_bytes(data)
                    except Exception:
                        pass
                continue
            text = msg.get("text")
            if text:
                try:
                    info = json.loads(text)
                except Exception:
                    info = {}
                if isinstance(info, dict) and info.get("type"):
                    info["user_id"] = uid
                    await _broadcast(code, json.dumps(info), skip=uid)
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        with _rooms_lock:
            members = _rooms.get(code, {})
            members.pop(uid, None)
            if not members:
                _rooms.pop(code, None)
            count = len(members)
        await _broadcast(code, json.dumps({"type": "left", "user_id": uid, "members": count}))


async def _broadcast(code: str, text: str, skip: int = 0) -> None:
    with _rooms_lock:
        targets = [(k, ws) for k, ws in _rooms.get(code, {}).items() if k != skip]
    for _k, ws in targets:
        try:
            await ws.send_text(text)
        except Exception:
            pass
