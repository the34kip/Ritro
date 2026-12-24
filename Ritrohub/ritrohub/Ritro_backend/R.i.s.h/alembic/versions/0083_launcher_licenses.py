"""Launcher license layer table (Ritro license on the user's account).

Creates ``launcher_licenses``: one row per account and game, guarded with
``inspect.has_table`` so the migration is safe on an existing or fresh database.
The single head before this was ``0082_launcher_social``.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0083_launcher_licenses"
down_revision = "0082_launcher_social"
branch_labels = None
depends_on = None


def _has_table(bind, name: str) -> bool:
    try:
        return inspect(bind).has_table(name)
    except Exception:
        return False


def _has_index(bind, table: str, name: str) -> bool:
    try:
        return any(row.get("name") == name for row in inspect(bind).get_indexes(table))
    except Exception:
        return False


def upgrade() -> None:
    bind = op.get_bind()
    if not _has_table(bind, "launcher_licenses"):
        op.create_table(
            "launcher_licenses",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("listing_id", sa.Integer(), sa.ForeignKey("download_listings.id", ondelete="SET NULL"), nullable=True),
            sa.Column("slug", sa.String(160), nullable=False, server_default=""),
            sa.Column("title", sa.String(160), nullable=False, server_default=""),
            sa.Column("steam_appid", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("token_hash", sa.String(64), nullable=False),
            sa.Column("token_prefix", sa.String(12), nullable=False, server_default=""),
            sa.Column("issued_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
            sa.UniqueConstraint("token_hash", name="uq_launcher_licenses_token_hash"),
        )
    for name, cols in (
        ("ix_launcher_licenses_user_id", ["user_id"]),
        ("ix_launcher_licenses_listing_id", ["listing_id"]),
        ("ix_launcher_licenses_slug", ["slug"]),
        ("ix_launcher_licenses_steam_appid", ["steam_appid"]),
        ("ix_launcher_licenses_token_hash", ["token_hash"]),
        ("ix_launcher_licenses_user_listing", ["user_id", "listing_id"]),
        ("ix_launcher_licenses_user_slug", ["user_id", "slug"]),
    ):
        if not _has_index(bind, "launcher_licenses", name):
            op.create_index(name, "launcher_licenses", cols)


def downgrade() -> None:
    bind = op.get_bind()
    if _has_table(bind, "launcher_licenses"):
        op.drop_table("launcher_licenses")
