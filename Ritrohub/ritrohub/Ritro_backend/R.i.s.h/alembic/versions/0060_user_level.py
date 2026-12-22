"""Player level on the account (R1-final11).

The owner's ask: the level the Windows launcher computes must show in the Ritro account
and on the site, and any account (member, content admin or admin) may hide it from its
public page. This revision adds columns to ``users`` and nothing else:

* ``xp`` — experience points, default 0
* ``level`` — level computed from xp with 50 * k^2 steps, default 1
* ``achievements_count`` — achievements unlocked in the launcher, default 0
* ``games_count`` — games in the launcher library, default 0
* ``level_updated_at`` — when the launcher last synced, nullable
* ``show_level`` — whether the public member page shows the level, default true

And on ``download_listings``:

* ``game_listing_id`` — nullable self-FK: the game a mod / فارسی‌ساز / ابزار is for

Current head when this was written: ``0059_api_tokens`` (59 revisions). This one runs after
it and stays the single head.

Guarded both ways: each column is checked before it is added, so the revision runs on an
old database, a fresh one built by ``create_all``, and twice in a row. ``downgrade`` drops
only what this revision added.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0060_user_level"
down_revision = "0059_api_tokens"
branch_labels = None
depends_on = None

TABLE = "users"
def _tables(bind) -> set[str]:
    return set(inspect(bind).get_table_names())


def _columns(bind, table: str) -> set[str]:
    if table not in _tables(bind):
        return set()
    return {column["name"] for column in inspect(bind).get_columns(table)}


def upgrade() -> None:
    bind = op.get_bind()
    if TABLE not in _tables(bind):
        return
    columns = _columns(bind, TABLE)
    if "xp" not in columns:
        op.add_column(TABLE, sa.Column("xp", sa.Integer(), nullable=False, server_default="0"))
    if "level" not in columns:
        op.add_column(TABLE, sa.Column("level", sa.Integer(), nullable=False, server_default="1"))
    if "achievements_count" not in columns:
        op.add_column(TABLE, sa.Column("achievements_count", sa.Integer(), nullable=False,
                                       server_default="0"))
    if "games_count" not in columns:
        op.add_column(TABLE, sa.Column("games_count", sa.Integer(), nullable=False,
                                       server_default="0"))
    if "level_updated_at" not in columns:
        op.add_column(TABLE, sa.Column("level_updated_at", sa.DateTime(timezone=True), nullable=True))
    if "show_level" not in columns:
        op.add_column(TABLE, sa.Column("show_level", sa.Boolean(), nullable=False,
                                       server_default=sa.true()))
    # The explicit mod -> game relation lives in the same revision; guarded like the rest.
    if "download_listings" in _tables(bind):
        listing_columns = _columns(bind, "download_listings")
        if "game_listing_id" not in listing_columns:
            op.add_column("download_listings",
                          sa.Column("game_listing_id", sa.Integer(), nullable=True))
        try:
            indexes = {row["name"] for row in inspect(bind).get_indexes("download_listings")}
        except Exception:
            indexes = set()
        if "ix_download_listings_game_listing_id" not in indexes:
            try:
                op.create_index("ix_download_listings_game_listing_id", "download_listings",
                                ["game_listing_id"], unique=False)
            except Exception:
                pass
        try:
            fks = {fk.get("name") for fk in inspect(bind).get_foreign_keys("download_listings")}
        except Exception:
            fks = set()
        if "fk_download_listings_game_listing_id" not in fks:
            try:
                op.create_foreign_key("fk_download_listings_game_listing_id",
                                      "download_listings", "download_listings",
                                      ["game_listing_id"], ["id"], ondelete="SET NULL")
            except Exception:                   # SQLite cannot ALTER a foreign key in place
                pass


def downgrade() -> None:
    bind = op.get_bind()
    columns = _columns(bind, TABLE)
    for name in ("show_level", "level_updated_at", "games_count", "achievements_count",
                 "level", "xp"):
        if name in columns:
            try:
                op.drop_column(TABLE, name)
            except Exception:                   # SQLite builds without DROP COLUMN support
                pass
    if "download_listings" in _tables(bind) and "game_listing_id" in _columns(bind, "download_listings"):
        try:
            op.drop_column("download_listings", "game_listing_id")
        except Exception:
            pass
