"""User collections: public lists of approved listings (release 110).

Adds ``collections`` and ``collection_listings``. The guard checks every table before
creating it, so it is safe on an old database, a fresh ``create_all`` database and when run
twice. The single head before this was ``0079_ai_content_flags``.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0080_collections"
down_revision = "0079_ai_content_flags"
branch_labels = None
depends_on = None


def _has_table(bind, table: str) -> bool:
    try:
        return inspect(bind).has_table(table)
    except Exception:
        return False


def upgrade() -> None:
    bind = op.get_bind()
    if not _has_table(bind, "collections"):
        op.create_table(
            "collections",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("name", sa.String(length=80), nullable=False),
            sa.Column("slug", sa.String(length=80), nullable=False),
            sa.Column("description", sa.String(length=300), nullable=False, server_default=""),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_collections_user_id", "collections", ["user_id"])
        op.create_index("ix_collections_slug", "collections", ["slug"], unique=True)
        op.create_index("ix_collections_created_at", "collections", ["created_at"])
    if not _has_table(bind, "collection_listings"):
        op.create_table(
            "collection_listings",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("collection_id", sa.Integer(),
                      sa.ForeignKey("collections.id", ondelete="CASCADE"), nullable=False),
            sa.Column("listing_id", sa.Integer(),
                      sa.ForeignKey("download_listings.id", ondelete="CASCADE"), nullable=False),
            sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("collection_id", "listing_id", name="uq_collection_listing_pair"),
        )
        op.create_index("ix_collection_listings_collection_id", "collection_listings", ["collection_id"])
        op.create_index("ix_collection_listings_listing_id", "collection_listings", ["listing_id"])
        op.create_index("ix_collection_listings_sort_order", "collection_listings", ["sort_order"])


def downgrade() -> None:
    bind = op.get_bind()
    for table in ("collection_listings", "collections"):
        if _has_table(bind, table):
            op.drop_table(table)
