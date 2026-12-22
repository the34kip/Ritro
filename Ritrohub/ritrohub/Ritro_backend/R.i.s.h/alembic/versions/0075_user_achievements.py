"""User achievements table (release 105).

Creates ``user_achievements``: one row per (user, appid, api_name) with the unlock state,
the unlock time, the game title, Steam's icon hash (never the image) and last_synced.
Guarded with an inspect check so it is safe on an old database, a fresh create_all
database and when run twice. The single head before this was ``0074_listing_adult_flag``.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0075_user_achievements"
down_revision = "0074_listing_adult_flag"
branch_labels = None
depends_on = None


def _has_table(bind, table: str) -> bool:
    try:
        return inspect(bind).has_table(table)
    except Exception:
        return False


def upgrade() -> None:
    bind = op.get_bind()
    if _has_table(bind, "user_achievements"):
        return
    op.create_table(
        "user_achievements",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("appid", sa.Integer(), nullable=False),
        sa.Column("api_name", sa.String(length=191), nullable=False),
        sa.Column("unlocked", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("unlocked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("game_title", sa.String(length=200), nullable=False, server_default=""),
        sa.Column("icon_hash", sa.String(length=80), nullable=False, server_default=""),
        sa.Column("last_synced", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "appid", "api_name", name="uq_user_achievement"),
    )
    op.create_index("ix_user_achievements_user_id", "user_achievements", ["user_id"])
    op.create_index("ix_user_achievements_appid", "user_achievements", ["appid"])


def downgrade() -> None:
    bind = op.get_bind()
    if _has_table(bind, "user_achievements"):
        op.drop_table("user_achievements")
