"""XP ledger for levels from real site actions (release 8: امتیاز و لول از کارهای سایت).

Adds one guarded table, after ``0062_companies`` (the head when this was written):

* ``xp_events`` — id, user_id (FK users, CASCADE), kind, ref_type, ref_id (nullable),
  points, created_at, with the unique guard ``uq_xp_events_award`` on
  (user_id, kind, ref_type, ref_id) so a first-time action cannot be awarded twice.

Runs on an old database, a fresh ``create_all`` database and twice in a row; ``downgrade``
drops only what this revision added.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0063_xp_events"
down_revision = "0062_companies"
branch_labels = None
depends_on = None

TABLE = "xp_events"


def _tables(bind) -> set[str]:
    return set(inspect(bind).get_table_names())


def _indexes(bind, table: str) -> set[str]:
    try:
        return {row["name"] for row in inspect(bind).get_indexes(table)}
    except Exception:
        return set()


def _index(bind, name: str, columns: list[str]) -> None:
    if name not in _indexes(bind, TABLE):
        op.create_index(name, TABLE, columns, unique=False)


def upgrade() -> None:
    bind = op.get_bind()
    if TABLE not in _tables(bind):
        op.create_table(
            TABLE,
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.Integer(),
                      sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("kind", sa.String(length=32), nullable=False),
            sa.Column("ref_type", sa.String(length=24), nullable=False, server_default=""),
            sa.Column("ref_id", sa.Integer(), nullable=True),
            sa.Column("points", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
            sa.UniqueConstraint("user_id", "kind", "ref_type", "ref_id",
                                name="uq_xp_events_award"),
        )
    _index(bind, "ix_xp_events_user_id", ["user_id"])
    _index(bind, "ix_xp_events_kind", ["kind"])
    _index(bind, "ix_xp_events_created_at", ["created_at"])


def downgrade() -> None:
    bind = op.get_bind()
    if TABLE not in _tables(bind):
        return
    for name in ("ix_xp_events_created_at", "ix_xp_events_kind", "ix_xp_events_user_id"):
        try:
            if name in _indexes(bind, TABLE):
                op.drop_index(name, table_name=TABLE)
        except Exception:
            pass
    try:
        op.drop_table(TABLE)
    except Exception:
        pass
