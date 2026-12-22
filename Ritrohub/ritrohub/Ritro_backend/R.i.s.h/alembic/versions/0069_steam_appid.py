"""Steam App ID on a listing (release 68).

Adds ``download_listings.steam_appid`` — a nullable integer that remembers which Steam
game a listing's details and cover were imported from, so the panel can pull the images
again with ``POST /api/admin/steam/refresh/{listing_id}``.

Guarded with an inspect check so it is safe on an old database, a fresh ``create_all``
database and when run twice.

Runs after ``0068_supporter`` and stays the single head.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0069_steam_appid"
down_revision = "0068_supporter"
branch_labels = None
depends_on = None

TABLE = "download_listings"
COLUMN = "steam_appid"
INDEX = "ix_download_listings_steam_appid"


def _tables(bind) -> set[str]:
    return set(inspect(bind).get_table_names())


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
    if TABLE not in _tables(bind):
        return
    if COLUMN not in _columns(bind, TABLE):
        op.add_column(TABLE, sa.Column(COLUMN, sa.Integer(), nullable=True))
    if INDEX not in _indexes(bind, TABLE):
        try:
            op.create_index(INDEX, TABLE, [COLUMN], unique=False)
        except Exception:
            pass


def downgrade() -> None:
    bind = op.get_bind()
    if TABLE not in _tables(bind):
        return
    if INDEX in _indexes(bind, TABLE):
        try:
            op.drop_index(INDEX, table_name=TABLE)
        except Exception:
            pass
    if COLUMN in _columns(bind, TABLE):
        try:
            op.drop_column(TABLE, COLUMN)
        except Exception:                   # SQLite builds without DROP COLUMN support
            pass
