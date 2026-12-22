"""Pro accounts and per-listing special appearance (release 78).

Adds:
  * ``users.is_pro`` — the owner-only Pro flag (false by default);
  * ``users.pro_expires_at`` — optional expiry of that flag (NULL means no expiry);
  * ``download_listings.pro_appearance`` — JSON block with the Pro-only look of one
    listing page (hide Ritro mark, accent/background colour, background image); NULL or
    empty means the page looks exactly as before.

Guarded with inspect checks so it is safe on an old database, a fresh ``create_all``
database and when run twice. The tree's head before this was ``0070_bot_localizations``,
so this migration runs after it and stays the single head.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0071_pro_and_appearance"
down_revision = "0070_bot_localizations"
branch_labels = None
depends_on = None


def _columns(bind, table: str) -> set[str]:
    try:
        return {row["name"] for row in inspect(bind).get_columns(table)}
    except Exception:
        return set()


def _tables(bind) -> set[str]:
    return set(inspect(bind).get_table_names())


def upgrade() -> None:
    bind = op.get_bind()
    tables = _tables(bind)
    if "users" in tables:
        columns = _columns(bind, "users")
        if "is_pro" not in columns:
            op.add_column("users", sa.Column("is_pro", sa.Boolean(), nullable=False,
                                             server_default=sa.text("false")))
        if "pro_expires_at" not in columns:
            op.add_column("users", sa.Column("pro_expires_at", sa.DateTime(timezone=True),
                                             nullable=True))
    if "download_listings" in tables:
        columns = _columns(bind, "download_listings")
        if "pro_appearance" not in columns:
            op.add_column("download_listings", sa.Column("pro_appearance", sa.JSON(),
                                                         nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    tables = _tables(bind)
    if "download_listings" in tables:
        columns = _columns(bind, "download_listings")
        if "pro_appearance" in columns:
            try:
                op.drop_column("download_listings", "pro_appearance")
            except Exception:
                pass
    if "users" in tables:
        columns = _columns(bind, "users")
        for name in ("pro_expires_at", "is_pro"):
            if name in columns:
                try:
                    op.drop_column("users", name)
                except Exception:
                    pass
