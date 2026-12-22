"""Paid-listing price on download_listings (release 117).

Adds one nullable column, ``price_toman``. NULL means the listing is free; a positive
integer is its price in Toman and turns the page's download button into a «خرید» link to
the source site's product page, with a «پولی — N تومان» badge. Guarded with an inspect
check so it is safe on an old database, a fresh ``create_all`` database and when run twice.
The single head before this was ``0080_collections``.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0081_listing_price"
down_revision = "0080_collections"
branch_labels = None
depends_on = None


def _columns(bind, table: str) -> set[str]:
    try:
        return {row["name"] for row in inspect(bind).get_columns(table)}
    except Exception:
        return set()


def upgrade() -> None:
    bind = op.get_bind()
    columns = _columns(bind, "download_listings")
    if columns and "price_toman" not in columns:
        op.add_column("download_listings", sa.Column("price_toman", sa.Integer(), nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    columns = _columns(bind, "download_listings")
    if "price_toman" in columns:
        op.drop_column("download_listings", "price_toman")
