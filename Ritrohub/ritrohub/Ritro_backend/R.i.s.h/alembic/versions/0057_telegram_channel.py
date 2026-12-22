"""Automatic Telegram channel posts: settings and outbox (R1-final3).

The owner's ask: when a listing is published to the site, post it to his Telegram channel
automatically, from the owner panel, with an optional proxy for hosts where Telegram is
filtered. This revision adds the two tables that make it possible and nothing else:

* ``app_settings`` — a small key/value table for server-side settings that must never sit
  in the repository. The Telegram bot token is stored here, read by the backend only, and
  never returned by any API (the panel only hears ``has_token``).
* ``telegram_outbox`` — the post queue: one row per listing post or patch entry with its
  caption payload, a content hash (so approving unchanged content twice posts once), the
  pending/sent/failed status, attempts, last error, next attempt time, sent time and
  creation time.

Current head when this was written: ``0056_private_comments`` (56 revisions). This one runs
after it and stays the single head.

Guarded both ways: each table is checked before it is created, so the revision runs on an
old database, a fresh one built by ``create_all``, and twice in a row. ``downgrade`` drops
only what this revision added.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0057_telegram_channel"
down_revision = "0056_private_comments"
branch_labels = None
depends_on = None

SETTINGS = "app_settings"
OUTBOX = "telegram_outbox"


def _tables(bind) -> set[str]:
    return set(inspect(bind).get_table_names())


def _indexes(bind, table: str) -> set[str]:
    if table not in _tables(bind):
        return set()
    return {row["name"] for row in inspect(bind).get_indexes(table)}


def upgrade() -> None:
    bind = op.get_bind()
    tables = _tables(bind)

    if SETTINGS not in tables:
        op.create_table(
            SETTINGS,
            sa.Column("key", sa.String(length=80), primary_key=True),
            sa.Column("value", sa.Text(), nullable=False, server_default=""),
            sa.Column("updated_by", sa.Integer(),
                      sa.ForeignKey("users.id", ondelete="SET NULL", name="fk_app_settings_updated_by"),
                      nullable=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )

    if OUTBOX not in tables:
        op.create_table(
            OUTBOX,
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("listing_id", sa.Integer(),
                      sa.ForeignKey("download_listings.id", ondelete="CASCADE",
                                    name="fk_telegram_outbox_listing"),
                      nullable=False),
            sa.Column("kind", sa.String(length=16), nullable=False, server_default="listing"),
            sa.Column("ref_id", sa.Integer(), nullable=True),
            sa.Column("payload", sa.Text(), nullable=False, server_default=""),
            sa.Column("content_hash", sa.String(length=64), nullable=False, server_default=""),
            sa.Column("status", sa.String(length=12), nullable=False, server_default="pending"),
            sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("last_error", sa.Text(), nullable=False, server_default=""),
            sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.CheckConstraint("kind IN ('listing', 'patch')", name="ck_telegram_outbox_kind"),
            sa.CheckConstraint("status IN ('pending', 'sent', 'failed')",
                               name="ck_telegram_outbox_status"),
        )

    existing = _indexes(bind, OUTBOX)
    wanted = {
        "ix_telegram_outbox_listing_id": ["listing_id"],
        "ix_telegram_outbox_kind": ["kind"],
        "ix_telegram_outbox_content_hash": ["content_hash"],
        "ix_telegram_outbox_status": ["status"],
        "ix_telegram_outbox_next_attempt_at": ["next_attempt_at"],
        "ix_telegram_outbox_created_at": ["created_at"],
    }
    for name, cols in wanted.items():
        if name not in existing:
            try:
                op.create_index(name, OUTBOX, cols)
            except Exception:                   # SQLite may already have it from create_all
                pass


def downgrade() -> None:
    bind = op.get_bind()
    tables = _tables(bind)
    if OUTBOX in tables:
        op.drop_table(OUTBOX)
    if SETTINGS in tables:
        op.drop_table(SETTINGS)
