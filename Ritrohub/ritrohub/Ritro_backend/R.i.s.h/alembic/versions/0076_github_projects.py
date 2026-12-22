"""User-submitted GitHub projects table (release 108).

Creates ``github_projects``: one row per repository (lowercase owner/repo unique key) with
the public repo facts, the submitter, the pending/approved/rejected status and the review
fields. Guarded with an inspect check so it is safe on an old database, a fresh
``create_all`` database and when run twice. The single head before this was
``0075_user_achievements``.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0076_github_projects"
down_revision = "0076_ai_content_flags"
branch_labels = None
depends_on = None


def _has_table(bind, table: str) -> bool:
    try:
        return inspect(bind).has_table(table)
    except Exception:
        return False


def upgrade() -> None:
    bind = op.get_bind()
    if _has_table(bind, "github_projects"):
        return
    op.create_table(
        "github_projects",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("owner_login", sa.String(length=100), nullable=False),
        sa.Column("repo_name", sa.String(length=100), nullable=False),
        sa.Column("full_name_key", sa.String(length=200), nullable=False),
        sa.Column("url", sa.String(length=512), nullable=False, server_default=""),
        sa.Column("description", sa.String(length=500), nullable=False, server_default=""),
        sa.Column("stars", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("language", sa.String(length=40), nullable=False, server_default=""),
        sa.Column("last_release_tag", sa.String(length=120), nullable=False, server_default=""),
        sa.Column("last_release_url", sa.String(length=512), nullable=False, server_default=""),
        sa.Column("topics", sa.JSON(), nullable=True),
        sa.Column("submitted_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("status", sa.String(length=12), nullable=False, server_default="pending"),
        sa.Column("admin_note", sa.String(length=500), nullable=False, server_default=""),
        sa.Column("reviewed_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("full_name_key", name="uq_github_projects_full_name"),
        sa.CheckConstraint("status IN ('pending', 'approved', 'rejected')", name="ck_github_projects_status"),
    )
    op.create_index("ix_github_projects_owner_login", "github_projects", ["owner_login"])
    op.create_index("ix_github_projects_full_name_key", "github_projects", ["full_name_key"])
    op.create_index("ix_github_projects_submitted_by", "github_projects", ["submitted_by"])
    op.create_index("ix_github_projects_status", "github_projects", ["status"])
    op.create_index("ix_github_projects_created_at", "github_projects", ["created_at"])


def downgrade() -> None:
    bind = op.get_bind()
    if _has_table(bind, "github_projects"):
        op.drop_table("github_projects")
