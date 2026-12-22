"""Tagged gallery media (images with orientation + external trailers) (release 108).

Adds ``download_listings.gallery_media`` (JSON list). ``images`` stays the plain URL
list; this column carries each image's orientation and the external trailer links.
Guarded with an inspect check so it is safe on an old database, a fresh ``create_all``
database and when run twice. The single head before this was ``0077_submission_uploads``.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0078_listing_gallery_media"
down_revision = "0077_submission_uploads"
branch_labels = None
depends_on = None


def _has_column(bind, table: str, column: str) -> bool:
    try:
        inspector = inspect(bind)
        if not inspector.has_table(table):
            return False
        return column in {col["name"] for col in inspector.get_columns(table)}
    except Exception:
        return False


def upgrade() -> None:
    bind = op.get_bind()
    if _has_column(bind, "download_listings", "gallery_media"):
        return
    op.add_column("download_listings", sa.Column("gallery_media", sa.JSON(), nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    if not _has_column(bind, "download_listings", "gallery_media"):
        return
    op.drop_column("download_listings", "gallery_media")
