"""User content submissions («ارسال مطلب») for the admin panel (release 29).

Adds one guarded table after ``0063_xp_events`` (the head when this was written):

* ``content_submissions`` — id, user_id (FK users, CASCADE), kind, title, description,
  download_parts (JSON: [{label, url}]), source_name, source_url, images (JSON),
  pricing ('free'|'paid'), pricing_note, price_amount (nullable, Toman), payment_status
  ('free'|'awaiting_payment'|'paid'), status ('pending'|'approved'|'rejected'),
  admin_note, listing_id (FK download_listings, SET NULL), reviewed_by_id (FK users,
  SET NULL), reviewed_at, created_at, updated_at.

Runs on an old database, a fresh ``create_all`` database and twice in a row; ``downgrade``
drops only what this revision added.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0064_content_submissions"
down_revision = "0063_xp_events"
branch_labels = None
depends_on = None

TABLE = "content_submissions"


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
            sa.Column("kind", sa.String(length=20), nullable=False, server_default="mod"),
            sa.Column("title", sa.String(length=120), nullable=False),
            sa.Column("description", sa.Text(), nullable=False, server_default=""),
            sa.Column("download_parts", sa.JSON(), nullable=True),
            sa.Column("source_name", sa.String(length=120), nullable=False, server_default=""),
            sa.Column("source_url", sa.String(length=1024), nullable=False, server_default=""),
            sa.Column("images", sa.JSON(), nullable=True),
            sa.Column("pricing", sa.String(length=12), nullable=False, server_default="free"),
            sa.Column("pricing_note", sa.String(length=500), nullable=False, server_default=""),
            sa.Column("price_amount", sa.Integer(), nullable=True),
            sa.Column("payment_status", sa.String(length=20), nullable=False,
                      server_default="free"),
            sa.Column("status", sa.String(length=12), nullable=False, server_default="pending"),
            sa.Column("admin_note", sa.String(length=500), nullable=False, server_default=""),
            sa.Column("listing_id", sa.Integer(),
                      sa.ForeignKey("download_listings.id", ondelete="SET NULL"),
                      nullable=True),
            sa.Column("reviewed_by_id", sa.Integer(),
                      sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
            sa.CheckConstraint("kind IN ('game', 'mod', 'localization', 'tool')",
                               name="ck_content_submissions_kind"),
            sa.CheckConstraint("pricing IN ('free', 'paid')",
                               name="ck_content_submissions_pricing"),
            sa.CheckConstraint("status IN ('pending', 'approved', 'rejected')",
                               name="ck_content_submissions_status"),
            sa.CheckConstraint("payment_status IN ('free', 'awaiting_payment', 'paid')",
                               name="ck_content_submissions_payment_status"),
        )
    _index(bind, "ix_content_submissions_user_id", ["user_id"])
    _index(bind, "ix_content_submissions_kind", ["kind"])
    _index(bind, "ix_content_submissions_pricing", ["pricing"])
    _index(bind, "ix_content_submissions_payment_status", ["payment_status"])
    _index(bind, "ix_content_submissions_status", ["status"])
    _index(bind, "ix_content_submissions_listing_id", ["listing_id"])
    _index(bind, "ix_content_submissions_created_at", ["created_at"])


def downgrade() -> None:
    bind = op.get_bind()
    if TABLE not in _tables(bind):
        return
    for name in ("ix_content_submissions_created_at", "ix_content_submissions_listing_id",
                 "ix_content_submissions_status", "ix_content_submissions_payment_status",
                 "ix_content_submissions_pricing", "ix_content_submissions_kind",
                 "ix_content_submissions_user_id"):
        try:
            if name in _indexes(bind, TABLE):
                op.drop_index(name, table_name=TABLE)
        except Exception:
            pass
    try:
        op.drop_table(TABLE)
    except Exception:
        pass
