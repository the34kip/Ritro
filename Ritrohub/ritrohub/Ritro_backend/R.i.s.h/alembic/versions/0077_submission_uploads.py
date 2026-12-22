"""Submission uploads with a security verdict (release 108).

Creates ``submission_uploads``: one row per uploaded file with its quarantine name, size,
sha256, the scan verdict (clean/suspicious/infected), the reasons JSON and the released
path once a clean file was copied into /data/downloads at approval. Guarded with an inspect
check so it is safe on an old database, a fresh ``create_all`` database and when run twice.
The single head before this was ``0076_github_projects``.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0077_submission_uploads"
down_revision = "0076_github_projects"
branch_labels = None
depends_on = None


def _has_table(bind, table: str) -> bool:
    try:
        return inspect(bind).has_table(table)
    except Exception:
        return False


def upgrade() -> None:
    bind = op.get_bind()
    if _has_table(bind, "submission_uploads"):
        return
    op.create_table(
        "submission_uploads",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("submission_id", sa.Integer(),
                  sa.ForeignKey("content_submissions.id", ondelete="SET NULL"), nullable=True),
        sa.Column("original_name", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("stored_name", sa.String(length=120), nullable=False, server_default=""),
        sa.Column("sha256", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("size_bytes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("extension", sa.String(length=16), nullable=False, server_default=""),
        sa.Column("verdict", sa.String(length=12), nullable=False, server_default="suspicious"),
        sa.Column("reasons", sa.JSON(), nullable=True),
        sa.Column("report", sa.JSON(), nullable=True),
        sa.Column("released_path", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("verdict IN ('clean', 'suspicious', 'infected')",
                           name="ck_submission_uploads_verdict"),
    )
    op.create_index("ix_submission_uploads_user_id", "submission_uploads", ["user_id"])
    op.create_index("ix_submission_uploads_submission_id", "submission_uploads", ["submission_id"])
    op.create_index("ix_submission_uploads_sha256", "submission_uploads", ["sha256"])
    op.create_index("ix_submission_uploads_verdict", "submission_uploads", ["verdict"])
    op.create_index("ix_submission_uploads_created_at", "submission_uploads", ["created_at"])


def downgrade() -> None:
    bind = op.get_bind()
    if _has_table(bind, "submission_uploads"):
        op.drop_table("submission_uploads")
