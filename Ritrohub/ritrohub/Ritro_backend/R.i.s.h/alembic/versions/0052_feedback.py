"""The general feedback table: one row per message from /feedback.

0051's child and the only head. Forward-only: nothing before it is rewritten, and every
block is guarded by an existence check so it runs on an old database and on a fresh one
where ``Base.metadata.create_all`` already made the table.

* ``feedback`` — what a visitor says is wrong or missing: an optional account
  (a guest may write too), an optional contact, the kind of problem, the listing it is
  about when the form was opened from one (or when the typed item matched), what they
  typed as the item, a page link, the message itself, where staff got to, who handled it
  and when. ``source_key`` is a short hash of the address and the browser, used only to
  drop the same visitor's identical repeat within a few hours.
* Two indexes the panel actually reads: ``status + created_at`` (the queue, newest first)
  and ``kind`` (the filter).

No data is copied, and no existing row changes meaning.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0052_feedback"
down_revision = "0051_editions_sources_clients"
branch_labels = None
depends_on = None


def _tables(bind) -> set[str]:
    return set(inspect(bind).get_table_names())


def _indexes(bind, table: str) -> set[str]:
    try:
        return {index["name"] for index in inspect(bind).get_indexes(table)}
    except sa.exc.NoSuchTableError:
        return set()


def upgrade() -> None:
    bind = op.get_bind()
    if "feedback" in _tables(bind):
        return
    op.create_table(
        "feedback",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("contact", sa.String(length=320), nullable=False, server_default=""),
        sa.Column("kind", sa.String(length=24), nullable=False, server_default="other"),
        sa.Column("listing_id", sa.Integer(), nullable=True),
        sa.Column("item_label", sa.String(length=160), nullable=False, server_default=""),
        sa.Column("page_url", sa.String(length=1024), nullable=False, server_default=""),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=12), nullable=False, server_default="open"),
        sa.Column("note", sa.String(length=1000), nullable=False, server_default=""),
        sa.Column("handled_by_id", sa.Integer(), nullable=True),
        sa.Column("source_key", sa.String(length=40), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["listing_id"], ["download_listings.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["handled_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.CheckConstraint("kind IN ('broken_link', 'wrong_file', 'wrong_info', 'request', 'other')",
                           name="ck_feedback_kind"),
        sa.CheckConstraint("status IN ('open', 'read', 'resolved')", name="ck_feedback_status"),
    )
    op.create_index("ix_feedback_user_id", "feedback", ["user_id"], unique=False)
    op.create_index("ix_feedback_listing_id", "feedback", ["listing_id"], unique=False)
    op.create_index("ix_feedback_kind", "feedback", ["kind"], unique=False)
    op.create_index("ix_feedback_status", "feedback", ["status"], unique=False)
    op.create_index("ix_feedback_created_at", "feedback", ["created_at"], unique=False)
    op.create_index("ix_feedback_source_key", "feedback", ["source_key"], unique=False)
    # The queue the panel reads: newest first inside one status.
    op.create_index("ix_feedback_status_created", "feedback", ["status", "created_at"], unique=False)


def downgrade() -> None:
    bind = op.get_bind()
    if "feedback" not in _tables(bind):
        return
    for name in list(_indexes(bind, "feedback")):
        op.drop_index(name, table_name="feedback")
    op.drop_table("feedback")
