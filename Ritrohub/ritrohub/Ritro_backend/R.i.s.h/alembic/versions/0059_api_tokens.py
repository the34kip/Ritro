"""Launcher API tokens (R1-final10).

The owner's ask: connect the Ritro account to the Windows launcher. This revision adds one
table and nothing else:

* ``api_tokens`` — one row per token the account created. ``token_hash`` is the sha256 hex
  digest of the plain bearer token (shown once at creation, never stored), ``prefix`` is its
  first eight characters as a label, ``scopes`` is a JSON list of allowed actions, and
  ``expires_at`` defaults to 180 days while ``revoked_at`` marks an owner's «لغو».

Current head when this was written: ``0058_admin_capabilities`` (58 revisions). This one runs
after it and stays the single head.

Guarded both ways: the table and its indexes are each checked before they are created, so
the revision runs on an old database, a fresh one built by ``create_all``, and twice in a
row. ``downgrade`` drops only what this revision added.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0059_api_tokens"
down_revision = "0058_admin_capabilities"
branch_labels = None
depends_on = None

TABLE = "api_tokens"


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
                                    name="fk_api_tokens_user"),
                      nullable=False),
            sa.Column("name", sa.String(length=40), nullable=False, server_default=""),
            sa.Column("token_hash", sa.String(length=64), nullable=False),
            sa.Column("prefix", sa.String(length=8), nullable=False, server_default=""),
            sa.Column("scopes", sa.JSON(), nullable=False, server_default="[]"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                      server_default=sa.text("CURRENT_TIMESTAMP")),
            sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
            sa.UniqueConstraint("token_hash", name="uq_api_tokens_token_hash"),
        )

    existing = _indexes(bind, TABLE)
    wanted = {
        "ix_api_tokens_user_id": ["user_id"],
        "ix_api_tokens_token_hash": ["token_hash"],
        "ix_api_tokens_prefix": ["prefix"],
        "ix_api_tokens_created_at": ["created_at"],
        "ix_api_tokens_expires_at": ["expires_at"],
    }
    for name, cols in wanted.items():
        if name not in existing:
            try:
                op.create_index(name, TABLE, cols, unique=(name == "ix_api_tokens_token_hash"))
            except Exception:                   # SQLite may already have it from create_all
                pass


def downgrade() -> None:
    bind = op.get_bind()
    if TABLE in _tables(bind):
        op.drop_table(TABLE)
