"""The 18+ content flag of a listing (release 102).

Adds four columns to ``download_listings``:
  * ``is_adult`` — the public flag cards read for the blurred placeholder and badge;
  * ``adult_source`` — "" / "auto" (image heuristic) / "manual" (staff toggle);
  * ``adult_score`` — the highest skin-colour share the heuristic saw;
  * ``adult_checked_at`` — when the heuristic last looked at this listing.

Guarded with inspect checks so it is safe on an old database, a fresh ``create_all``
database and when run twice. The tree's single head before this was
``0073_profiles_and_steam_crawler``; there is no zip in this release.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0074_listing_adult_flag"
down_revision = "0073_profiles_and_steam_crawler"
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
    if not columns:
        return
    if "is_adult" not in columns:
        op.add_column("download_listings", sa.Column("is_adult", sa.Boolean(), nullable=False,
                                                     server_default=sa.text("false")))
    if "adult_source" not in columns:
        op.add_column("download_listings", sa.Column("adult_source", sa.String(length=16),
                                                     nullable=False, server_default=""))
    if "adult_score" not in columns:
        op.add_column("download_listings", sa.Column("adult_score", sa.Float(), nullable=False,
                                                     server_default="0"))
    if "adult_checked_at" not in columns:
        op.add_column("download_listings", sa.Column("adult_checked_at", sa.DateTime(timezone=True),
                                                     nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    columns = _columns(bind, "download_listings")
    for name in ("adult_checked_at", "adult_score", "adult_source", "is_adult"):
        if name in columns:
            op.drop_column("download_listings", name)
