"""Bot localization files table (release 74).

Adds ``bot_localizations``: the فارسی‌ساز files the ریت bot hands out in Telegram by their
``file_id``. Each row carries the game name and its aliases (for matching a group
question), the Telegram document ``file_id``, an optional caption, a link back to the
source chat or post, whether the row is enabled, and when it was added.

Guarded with an inspect check so it is safe on an old database, a fresh ``create_all``
database and when run twice. Runs after ``0069_steam_appid`` and stays the single head.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0070_bot_localizations"
down_revision = "0069_steam_appid"
branch_labels = None
depends_on = None

TABLE = "bot_localizations"


def _tables(bind) -> set[str]:
    return set(inspect(bind).get_table_names())


def _indexes(bind, table: str) -> set[str]:
    try:
        return {row["name"] for row in inspect(bind).get_indexes(table)}
    except Exception:
        return set()


def upgrade() -> None:
    bind = op.get_bind()
    if TABLE not in _tables(bind):
        op.create_table(
            TABLE,
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("game", sa.String(length=120), nullable=False, server_default=""),
            sa.Column("title", sa.String(length=160), nullable=False, server_default=""),
            sa.Column("aliases", sa.JSON(), nullable=True),
            sa.Column("file_id", sa.String(length=512), nullable=False, server_default=""),
            sa.Column("caption", sa.String(length=1000), nullable=False, server_default=""),
            sa.Column("source_url", sa.String(length=1024), nullable=False, server_default=""),
            sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("created_by", sa.Integer(),
                      sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("added_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        )
    existing = _indexes(bind, TABLE)
    for name, columns in (
        ("ix_bot_localizations_game", ["game"]),
        ("ix_bot_localizations_enabled", ["enabled"]),
        ("ix_bot_localizations_added_at", ["added_at"]),
    ):
        if name not in existing:
            try:
                op.create_index(name, TABLE, columns, unique=False)
            except Exception:
                pass


def downgrade() -> None:
    bind = op.get_bind()
    if TABLE in _tables(bind):
        try:
            op.drop_table(TABLE)
        except Exception:
            pass
