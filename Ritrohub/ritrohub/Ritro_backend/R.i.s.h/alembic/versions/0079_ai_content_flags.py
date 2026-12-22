"""AI-made content flags on listings and submissions (release 108)."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0079_ai_content_flags"
down_revision = "0078_listing_gallery_media"
branch_labels = None
depends_on = None


def _cols(table: str) -> set[str]:
    bind = op.get_bind()
    return {c["name"] for c in inspect(bind).get_columns(table)}


def upgrade() -> None:
    listing_cols = _cols("download_listings")
    if "ai_declared" not in listing_cols:
        op.add_column("download_listings", sa.Column("ai_declared", sa.Boolean(), nullable=False, server_default="false"))
    if "ai_code_declared" not in listing_cols:
        op.add_column("download_listings", sa.Column("ai_code_declared", sa.Boolean(), nullable=False, server_default="false"))
    if "ai_detected" not in listing_cols:
        op.add_column("download_listings", sa.Column("ai_detected", sa.Boolean(), nullable=False, server_default="false"))
    if "ai_reasons" not in listing_cols:
        op.add_column("download_listings", sa.Column("ai_reasons", sa.JSON(), nullable=True))
    if "ai_checked_at" not in listing_cols:
        op.add_column("download_listings", sa.Column("ai_checked_at", sa.DateTime(timezone=True), nullable=True))
    sub_cols = _cols("content_submissions")
    if "ai_declared" not in sub_cols:
        op.add_column("content_submissions", sa.Column("ai_declared", sa.Boolean(), nullable=False, server_default="false"))
    if "ai_code_declared" not in sub_cols:
        op.add_column("content_submissions", sa.Column("ai_code_declared", sa.Boolean(), nullable=False, server_default="false"))
    if "ai_detected" not in sub_cols:
        op.add_column("content_submissions", sa.Column("ai_detected", sa.Boolean(), nullable=False, server_default="false"))
    if "ai_reasons" not in sub_cols:
        op.add_column("content_submissions", sa.Column("ai_reasons", sa.JSON(), nullable=True))
    if "ai_checked_at" not in sub_cols:
        op.add_column("content_submissions", sa.Column("ai_checked_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    for table in ("content_submissions", "download_listings"):
        for col in ("ai_checked_at", "ai_reasons", "ai_detected", "ai_code_declared", "ai_declared"):
            try:
                op.drop_column(table, col)
            except Exception:
                pass
