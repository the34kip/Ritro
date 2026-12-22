"""Supporters flag (release 55).

Adds ``users.is_supporter`` — the admin «حامی‌ها» list marks an account as a site
supporter and shows the small badge beside its name. Guarded with an inspect check so it
is safe on an old database, a fresh ``create_all`` database and when run twice.

Runs after ``0067_mod_imports`` and stays the single head.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0068_supporter"
down_revision = "0067_mod_imports"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    columns = {row["name"] for row in inspect(bind).get_columns("users")}
    if "is_supporter" not in columns:
        op.add_column("users", sa.Column("is_supporter", sa.Boolean(), nullable=False,
                                         server_default=sa.text("false")))


def downgrade() -> None:
    bind = op.get_bind()
    columns = {row["name"] for row in inspect(bind).get_columns("users")}
    if "is_supporter" in columns:
        op.drop_column("users", "is_supporter")
