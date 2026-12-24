from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


def _utcnow():
    return datetime.now(timezone.utc)

class LauncherLicense(Base):
    """Ritro license layer record for a signed-in launcher account's installed game.

    The launcher posts a game (listing_id / slug / steam_appid) to
    POST /api/launcher/licenses/activate; the server keeps one row per account+game and
    hands back a fresh plain token once. Only its sha256 digest is stored. The game folder
    itself is never touched; the launcher writes a small .ritro-license.json beside the exe.
    """
    __tablename__ = "launcher_licenses"
    __table_args__ = (
        Index("ix_launcher_licenses_user_listing", "user_id", "listing_id"),
        Index("ix_launcher_licenses_user_slug", "user_id", "slug"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    listing_id: Mapped[int | None] = mapped_column(ForeignKey("download_listings.id", ondelete="SET NULL"), nullable=True, index=True)
    slug: Mapped[str] = mapped_column(String(160), default="", index=True)
    title: Mapped[str] = mapped_column(String(160), default="")
    steam_appid: Mapped[int] = mapped_column(Integer, default=0, index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    token_prefix: Mapped[str] = mapped_column(String(12), default="")
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)
