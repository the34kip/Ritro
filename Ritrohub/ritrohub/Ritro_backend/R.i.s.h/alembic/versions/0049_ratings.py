"""Star ratings (1–5) of the downloads directory, kept apart from the library.

Forward-only and 0048's child: nothing before it is rewritten. Adds:

* ``listing_ratings`` — one row per (user, listing): the 1–5 value, a checked range, and
  ``created_at`` / ``updated_at`` so a changed rating keeps when it was first given. The
  unique pair is what makes "rating again replaces the old value" a fact of the schema
  rather than something only the API remembers.
* ``download_listings.rating_avg`` and ``download_listings.rating_count`` — the denormalised
  average and number of votes, backfilled to 0 for every existing listing. They are
  recomputed from ``listing_ratings`` on every rate / change / delete.
* ``ix_download_listings_rating`` — (``rating_avg``, ``rating_count``), the index behind
  «محبوب‌ترین‌ها», which sorts by the average and then by how many votes it rests on.

The library (``download_favourites``) is untouched by this migration: saving a listing and
rating it are two different actions with two different icons.

Every statement is guarded by an existence check, so this runs both on an existing database
and on a fresh one where ``Base.metadata.create_all`` already made the table.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0049_ratings"
down_revision = "0048_tags_and_reports"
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

    if "listing_ratings" not in tables:
        op.create_table(
            "listing_ratings",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("listing_id", sa.Integer(), nullable=False),
            sa.Column("value", sa.Integer(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["listing_id"], ["download_listings.id"], ondelete="CASCADE"),
            sa.UniqueConstraint("user_id", "listing_id", name="uq_listing_rating_pair"),
            sa.CheckConstraint("value >= 1 AND value <= 5", name="ck_listing_ratings_value"),
        )
        op.create_index("ix_listing_ratings_user_id", "listing_ratings", ["user_id"], unique=False)
        op.create_index("ix_listing_ratings_listing_id", "listing_ratings", ["listing_id"], unique=False)
        # The average for one listing is computed over exactly this pair of columns.
        op.create_index("ix_listing_ratings_listing_value", "listing_ratings",
                        ["listing_id", "value"], unique=False)

    if "download_listings" in _tables(bind):
        columns = _columns(bind, "download_listings")
        if "rating_avg" not in columns:
            op.add_column("download_listings",
                          sa.Column("rating_avg", sa.Float(), nullable=False, server_default="0"))
        if "rating_count" not in columns:
            op.add_column("download_listings",
                          sa.Column("rating_count", sa.Integer(), nullable=False, server_default="0"))
        # Backfill: a listing nobody has rated yet is 0 out of 0 votes, never NULL.
        op.execute(sa.text("UPDATE download_listings SET rating_avg = 0 WHERE rating_avg IS NULL"))
        op.execute(sa.text("UPDATE download_listings SET rating_count = 0 WHERE rating_count IS NULL"))
        if "ix_download_listings_rating" not in _indexes(bind, "download_listings"):
            op.create_index("ix_download_listings_rating", "download_listings",
                            ["rating_avg", "rating_count"], unique=False)


def downgrade() -> None:
    bind = op.get_bind()
    tables = _tables(bind)

    if "download_listings" in tables:
        if "ix_download_listings_rating" in _indexes(bind, "download_listings"):
            op.drop_index("ix_download_listings_rating", table_name="download_listings")
        columns = _columns(bind, "download_listings")
        if "rating_count" in columns:
            op.drop_column("download_listings", "rating_count")
        if "rating_avg" in columns:
            op.drop_column("download_listings", "rating_avg")

    if "listing_ratings" in tables:
        op.drop_index("ix_listing_ratings_listing_value", table_name="listing_ratings")
        op.drop_index("ix_listing_ratings_listing_id", table_name="listing_ratings")
        op.drop_index("ix_listing_ratings_user_id", table_name="listing_ratings")
        op.drop_table("listing_ratings")
