"""Owner-controlled admin capabilities (R1-final8).

The owner's ask: admin capabilities must be switchable on and off by the owner, per role
and per staff member. This revision adds one table and nothing else:

* ``admin_capabilities`` — one row per switched capability, either for a role
  (``role`` set, ``user_id`` NULL) or for one staff account (``user_id`` set, ``role``
  NULL). ``enabled`` is the switch, ``updated_at``/``updated_by`` keep who last moved it.
  The built-in role defaults live in ``app/services/roles.py``; the table only stores
  overrides, so a fresh database works with no seed rows.

Current head when this was written: ``0057_telegram_channel`` (57 revisions). This one runs
after it and stays the single head.

Guarded both ways: the table, its check constraint and its indexes are each checked before
they are created, so the revision runs on an old database, a fresh one built by
``create_all``, and twice in a row. ``downgrade`` drops only what this revision added.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0058_admin_capabilities"
down_revision = "0057_telegram_channel"
branch_labels = None
depends_on = None

TABLE = "admin_capabilities"


def _tables(bind) -> set[str]:
    return set(inspect(bind).get_table_names())


def _indexes(bind, table: str) -> set[str]:
    if table not in _tables(bind):
        return set()
    return {row["name"] for row in inspect(bind).get_indexes(table)}


def upgrade() -> None:
    bind = op.get_bind()
    tables = _tables(bind)

    if TABLE not in tables:
        op.create_table(
            TABLE,
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.Integer(),
                      sa.ForeignKey("users.id", ondelete="CASCADE",
                                    name="fk_admin_capabilities_user"),
                      nullable=True),
            sa.Column("role", sa.String(length=16), nullable=True),
            sa.Column("capability", sa.String(length=48), nullable=False),
            sa.Column("enabled", sa.Boolean(), nullable=False, server_default="true"),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False,
                      server_default=sa.text("CURRENT_TIMESTAMP")),
            sa.Column("updated_by", sa.Integer(),
                      sa.ForeignKey("users.id", ondelete="SET NULL",
                                    name="fk_admin_capabilities_updated_by"),
                      nullable=True),
            sa.UniqueConstraint("user_id", "capability", name="uq_admin_capabilities_user_cap"),
            sa.UniqueConstraint("role", "capability", name="uq_admin_capabilities_role_cap"),
            sa.CheckConstraint("(user_id IS NOT NULL) <> (role IS NOT NULL)",
                               name="ck_admin_capabilities_one_scope"),
        )

    existing = _indexes(bind, TABLE)
    wanted = {
        "ix_admin_capabilities_user_id": ["user_id"],
        "ix_admin_capabilities_role": ["role"],
        "ix_admin_capabilities_capability": ["capability"],
    }
    for name, cols in wanted.items():
        if name not in existing:
            try:
                op.create_index(name, TABLE, cols)
            except Exception:                   # SQLite may already have it from create_all
                pass


def downgrade() -> None:
    bind = op.get_bind()
    if TABLE in _tables(bind):
        op.drop_table(TABLE)
