"""AI-made content flags — placeholder in the chain (release 108).

The real column adds live in ``0079_ai_content_flags`` (the single head). This file is
kept so the chain stays 0075 → 0076_ai_content_flags → 0076_github_projects → 0077 → 0078
→ 0079 with one head; it changes nothing on its own.
"""
from alembic import op  # noqa: F401
import sqlalchemy as sa  # noqa: F401

revision = "0076_ai_content_flags"
down_revision = "0075_user_achievements"
branch_labels = None
depends_on = None


def upgrade() -> None:
    return


def downgrade() -> None:
    return
