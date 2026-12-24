"""Models for the two sign-in features the owner approved on 24 Dec:

* ``TelegramPhoneLink`` — a phone number a Telegram user proved with the contact-share
  button in @Ritro_peak_bot. Phone login can then deliver its 6-digit code in that chat,
  and the bot can confirm a QR sign-in for the account bound to that phone.
* ``LoginQrRequest`` — one Steam-Guard-style QR sign-in attempt: the desktop/site creates
  it with a public token (inside the QR) and a private poll secret; a signed-in phone or
  the Telegram bot confirms it; the desktop polls with its secret and receives the session.
"""
from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


def _utcnow():
    return datetime.now(timezone.utc)


class TelegramPhoneLink(Base):
    __tablename__ = "telegram_phone_links"
    __table_args__ = (
        Index("ix_telegram_phone_links_user", "user_id"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    phone: Mapped[str] = mapped_column(String(20), unique=True, index=True, nullable=False)
    chat_id: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)
    telegram_user_id: Mapped[str] = mapped_column(String(32), default="", server_default="")
    username: Mapped[str] = mapped_column(String(64), default="", server_default="")
    first_name: Mapped[str] = mapped_column(String(128), default="", server_default="")
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


class LoginQrRequest(Base):
    __tablename__ = "login_qr_requests"
    __table_args__ = (
        Index("ix_login_qr_token_status", "token_hash", "status"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    poll_hash: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    purpose: Mapped[str] = mapped_column(String(12), default="site", server_default="site")   # site | launcher
    status: Mapped[str] = mapped_column(String(12), default="pending", server_default="pending", index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    chat_id: Mapped[str] = mapped_column(String(32), default="", server_default="")
    client_label: Mapped[str] = mapped_column(String(80), default="", server_default="")
    origin: Mapped[str] = mapped_column(String(12), default="", server_default="")   # site | bot
    ip: Mapped[str] = mapped_column(String(64), default="", server_default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
