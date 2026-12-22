"""Steam popularity sync, Steam profile cache and upload groups (release 79).

Adds:
  * ``download_listings.steam_rank`` — integer position on Steam's public popularity
    lists (lower is more popular), nullable;
  * ``download_listings.steam_synced_at`` — when the last sync touched this listing;
  * ``download_listings.steam_match_score`` and ``download_listings.steam_match`` —
    crawler-discovered Steam match with its confidence and proposal state;
  * ``steam_profiles`` — one day-cached Steam profile per App ID;
  * ``steam_sync_runs`` — the history of sync runs (lists, counts, source errors);
  * ``upload_groups`` and ``upload_group_members`` — team registration and membership
    that gates uploads until an admin approves the group.

Guarded with inspect checks so it is safe on an old database, a fresh ``create_all``
database and when run twice. The tree's single head before this was
``0071_pro_and_appearance``; this migration runs after it and stays the single head.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0072_steam_sync_and_groups"
down_revision = "0071_pro_and_appearance"
branch_labels = None
depends_on = None


def _tables(bind) -> set[str]:
    try:
        return set(inspect(bind).get_table_names())
    except Exception:
        return set()


def _columns(bind, table: str) -> set[str]:
    try:
        return {row["name"] for row in inspect(bind).get_columns(table)}
    except Exception:
        return set()


def _indexes(bind, table: str) -> set[str]:
    try:
        return {row["name"] for row in inspect(bind).get_indexes(table)}
    except Exception:
        return set()


def upgrade() -> None:
    bind = op.get_bind()
    tables = _tables(bind)

    if "download_listings" in tables:
        columns = _columns(bind, "download_listings")
        if "steam_rank" not in columns:
            op.add_column("download_listings", sa.Column("steam_rank", sa.Integer(), nullable=True))
        if "steam_synced_at" not in columns:
            op.add_column("download_listings", sa.Column("steam_synced_at", sa.DateTime(timezone=True), nullable=True))
        if "steam_match_score" not in columns:
            op.add_column("download_listings", sa.Column("steam_match_score", sa.Float(), nullable=True))
        if "steam_match" not in columns:
            op.add_column("download_listings", sa.Column("steam_match", sa.JSON(), nullable=True))
        indexes = _indexes(bind, "download_listings")
        if "ix_download_listings_steam_rank" not in indexes:
            try:
                op.create_index("ix_download_listings_steam_rank", "download_listings", ["steam_rank"], unique=False)
            except Exception:
                pass

    if "steam_profiles" not in tables:
        op.create_table(
            "steam_profiles",
            sa.Column("appid", sa.Integer(), primary_key=True),
            sa.Column("ok", sa.Boolean(), nullable=False, server_default=sa.text("false")),
            sa.Column("error", sa.String(length=240), nullable=False, server_default=""),
            sa.Column("payload", sa.JSON(), nullable=True),
            sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        )
        try:
            op.create_index("ix_steam_profiles_fetched_at", "steam_profiles", ["fetched_at"], unique=False)
        except Exception:
            pass

    if "steam_sync_runs" not in tables:
        op.create_table(
            "steam_sync_runs",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("status", sa.String(length=16), nullable=False, server_default="running"),
            sa.Column("actor_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("payload", sa.JSON(), nullable=True),
        )
        for name, cols in (("ix_steam_sync_runs_status", ["status"]),
                           ("ix_steam_sync_runs_started_at", ["started_at"]),
                           ("ix_steam_sync_runs_actor_id", ["actor_id"])):
            try:
                op.create_index(name, "steam_sync_runs", cols, unique=False)
            except Exception:
                pass

    if "upload_groups" not in tables:
        op.create_table(
            "upload_groups",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("name", sa.String(length=80), nullable=False),
            sa.Column("description", sa.String(length=500), nullable=False, server_default=""),
            sa.Column("link", sa.String(length=500), nullable=False, server_default=""),
            sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("status", sa.String(length=16), nullable=False, server_default="pending"),
            sa.Column("moderation_note", sa.String(length=500), nullable=False, server_default=""),
            sa.Column("reviewed_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.CheckConstraint("status IN ('pending', 'approved', 'rejected')", name="ck_upload_groups_status"),
        )
        for name, cols in (("ix_upload_groups_name", ["name"]),
                           ("ix_upload_groups_status", ["status"]),
                           ("ix_upload_groups_created_by_id", ["created_by_id"]),
                           ("ix_upload_groups_created_at", ["created_at"])):
            try:
                op.create_index(name, "upload_groups", cols, unique=False)
            except Exception:
                pass

    if "upload_group_members" not in tables:
        op.create_table(
            "upload_group_members",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("group_id", sa.Integer(), sa.ForeignKey("upload_groups.id", ondelete="CASCADE"), nullable=False),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("role", sa.String(length=16), nullable=False, server_default="member"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("group_id", "user_id", name="uq_upload_group_members_group_user"),
        )
        for name, cols in (("ix_upload_group_members_group_id", ["group_id"]),
                           ("ix_upload_group_members_user_id", ["user_id"])):
            try:
                op.create_index(name, "upload_group_members", cols, unique=False)
            except Exception:
                pass


def downgrade() -> None:
    bind = op.get_bind()
    tables = _tables(bind)
    for table in ("upload_group_members", "upload_groups", "steam_sync_runs", "steam_profiles"):
        if table in tables:
            try:
                op.drop_table(table)
            except Exception:
                pass
    if "download_listings" in tables:
        indexes = _indexes(bind, "download_listings")
        if "ix_download_listings_steam_rank" in indexes:
            try:
                op.drop_index("ix_download_listings_steam_rank", table_name="download_listings")
            except Exception:
                pass
        columns = _columns(bind, "download_listings")
        for name in ("steam_match", "steam_match_score", "steam_synced_at", "steam_rank"):
            if name in columns:
                try:
                    op.drop_column("download_listings", name)
                except Exception:
                    pass
