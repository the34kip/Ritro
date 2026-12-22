"""Site visit analytics (release 50).

Adds ``site_visits``: one row per Tehran day and public page path with a running
``hits`` counter and a light ``unique_guess`` estimate. The unique index on
``(day, path)`` is what lets a ping be a single upsert-increment.

Runs after ``0065_community_heal`` and stays the single head. Guarded: the table and
its index are checked before they are created, so the revision is safe on an old
database, a fresh ``create_all`` database and twice in a row. ``downgrade`` drops only
what this revision added.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0066_site_visits"
down_revision = "0065_community_heal"
branch_labels = None
depends_on = None

INDEX_NAME = "uq_site_visits_day_path"


def _tables(bind) -> set[str]:
    return set(inspect(bind).get_table_names())


def _indexes(bind, table: str) -> set[str]:
    try:
        return {row["name"] for row in inspect(bind).get_indexes(table)}
    except Exception:
        return set()


def upgrade() -> None:
    bind = op.get_bind()
    if "site_visits" not in _tables(bind):
        op.create_table(
            "site_visits",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("day", sa.Date(), nullable=False),
            sa.Column("path", sa.String(length=255), nullable=False),
            sa.Column("hits", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("unique_guess", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        )
    if INDEX_NAME not in _indexes(bind, "site_visits"):
        op.create_index(INDEX_NAME, "site_visits", ["day", "path"], unique=True)


def downgrade() -> None:
    bind = op.get_bind()
    if "site_visits" in _tables(bind):
        if INDEX_NAME in _indexes(bind, "site_visits"):
            op.drop_index(INDEX_NAME, table_name="site_visits")
        op.drop_table("site_visits")
