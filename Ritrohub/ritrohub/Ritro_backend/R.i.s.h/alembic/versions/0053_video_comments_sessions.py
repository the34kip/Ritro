"""Listing video, the comment mute flag, per-device sessions and one-time auth flows.

0052's child and the only head. Forward-only: nothing before it is rewritten, and every
block checks what already exists, so it runs on an old database and on a fresh one where
``Base.metadata.create_all`` already made the tables.

* ``download_listings.video_url`` (500, nullable) — the address an admin typed, exactly as
  typed; ``video_provider`` (aparat | youtube | '') and ``video_embed`` (the checked embed
  address) are resolved on save by ``app/services/video.py``, so a page never guesses.
* ``users.comment_muted`` (boolean, default false) — set by a content admin; the server
  refuses new comments from that account while it is on.
* ``sessions.device_id`` / ``device_label`` / ``last_seen_at`` — the device a session
  belongs to, a plain label for the account page, and the last time it was used. Existing
  rows keep working with empty values; ``expires_at`` becomes the 365-day absolute cap.
* ``auth_flows`` — one row per started OAuth/OpenID flow. A callback must match an unused,
  unexpired row and consumes it, so a replayed or foreign ``state`` fails.

No data is copied or reinterpreted.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0053_video_comments_sessions"
down_revision = "0052_feedback"
branch_labels = None
depends_on = None


def _tables(bind) -> set[str]:
    return set(inspect(bind).get_table_names())


def _columns(bind, table: str) -> set[str]:
    try:
        return {column["name"] for column in inspect(bind).get_columns(table)}
    except sa.exc.NoSuchTableError:
        return set()


def _indexes(bind, table: str) -> set[str]:
    try:
        return {index["name"] for index in inspect(bind).get_indexes(table)}
    except sa.exc.NoSuchTableError:
        return set()


def upgrade() -> None:
    bind = op.get_bind()
    tables = _tables(bind)

    if "download_listings" in tables:
        columns = _columns(bind, "download_listings")
        if "video_url" not in columns:
            op.add_column("download_listings", sa.Column("video_url", sa.String(length=500), nullable=True))
        if "video_provider" not in columns:
            op.add_column("download_listings", sa.Column("video_provider", sa.String(length=16),
                                                         nullable=False, server_default=""))
        if "video_embed" not in columns:
            op.add_column("download_listings", sa.Column("video_embed", sa.String(length=500),
                                                         nullable=False, server_default=""))

    if "users" in tables and "comment_muted" not in _columns(bind, "users"):
        op.add_column("users", sa.Column("comment_muted", sa.Boolean(), nullable=False, server_default=sa.false()))

    if "sessions" in tables:
        columns = _columns(bind, "sessions")
        if "device_id" not in columns:
            op.add_column("sessions", sa.Column("device_id", sa.String(length=64), nullable=False, server_default=""))
        if "device_label" not in columns:
            op.add_column("sessions", sa.Column("device_label", sa.String(length=80), nullable=False, server_default=""))
        if "last_seen_at" not in columns:
            op.add_column("sessions", sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True))
        if "ix_sessions_device_id" not in _indexes(bind, "sessions"):
            op.create_index("ix_sessions_device_id", "sessions", ["device_id"], unique=False)

    if "auth_flows" not in tables:
        op.create_table(
            "auth_flows",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("state_hash", sa.String(length=64), nullable=False),
            sa.Column("provider", sa.String(length=16), nullable=False),
            sa.Column("mode", sa.String(length=16), nullable=False, server_default="login"),
            sa.Column("user_id", sa.Integer(), nullable=True),
            sa.Column("ip", sa.String(length=64), nullable=False, server_default=""),
            sa.Column("device_id", sa.String(length=64), nullable=False, server_default=""),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        )
        op.create_index("ix_auth_flows_state_hash", "auth_flows", ["state_hash"], unique=True)
        op.create_index("ix_auth_flows_provider", "auth_flows", ["provider"], unique=False)
        op.create_index("ix_auth_flows_created_at", "auth_flows", ["created_at"], unique=False)


def downgrade() -> None:
    bind = op.get_bind()
    tables = _tables(bind)
    if "auth_flows" in tables:
        op.drop_table("auth_flows")
    if "sessions" in tables:
        for name in ("ix_sessions_device_id",):
            if name in _indexes(bind, "sessions"):
                op.drop_index(name, table_name="sessions")
        for name in ("last_seen_at", "device_label", "device_id"):
            if name in _columns(bind, "sessions"):
                op.drop_column("sessions", name)
    if "users" in tables and "comment_muted" in _columns(bind, "users"):
        op.drop_column("users", "comment_muted")
    if "download_listings" in tables:
        for name in ("video_embed", "video_provider", "video_url"):
            if name in _columns(bind, "download_listings"):
                op.drop_column("download_listings", name)
