"""Stars on comments, and the two ways staff keep a comment alive (R1-lite21).

The owner's rule: a comment that collects no star at all for two weeks is removed
automatically. This revision adds what that rule needs and nothing else:

* ``comment_stars`` — one row per (comment, account), unique pair, both sides cascade;
* ``download_comments.star_count`` — the denormalised count the list and the sweep read;
* ``download_comments.kept`` — the panel's «نگه‌دار», exempt for good;
* ``download_comments.pinned`` / ``pinned_at`` — a comment an admin put at the top of the
  thread (at most three per listing, enforced in the API), also exempt for good;
* ``download_comments.age_anchor_at`` — when the two-week clock started. NULL means
  ``created_at``; unpinning sets it to that moment so the comment gets two fresh weeks.

Current head when this was written: ``0054_tool_kind`` (54 revisions). This one runs after
it and stays the single head.

Guarded every way: every column and the table are checked first, so the revision runs on an
old database, a fresh one made by ``create_all``, and twice in a row. ``downgrade`` drops
only what this revision added, and only when it is there.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0055_comment_stars"
down_revision = "0054_tool_kind"
branch_labels = None
depends_on = None

COMMENTS = "download_comments"
STARS = "comment_stars"


def _tables(bind) -> set[str]:
    return set(inspect(bind).get_table_names())


def _columns(bind, table: str) -> set[str]:
    if table not in _tables(bind):
        return set()
    return {col["name"] for col in inspect(bind).get_columns(table)}


def upgrade() -> None:
    bind = op.get_bind()
    sqlite = bind.dialect.name == "sqlite"
    false_default = sa.text("0") if sqlite else sa.text("false")

    cols = _columns(bind, COMMENTS)
    if cols:
        if "star_count" not in cols:
            op.add_column(COMMENTS, sa.Column("star_count", sa.Integer(), nullable=False,
                                              server_default=sa.text("0")))
        if "kept" not in cols:
            op.add_column(COMMENTS, sa.Column("kept", sa.Boolean(), nullable=False,
                                              server_default=false_default))
        if "pinned" not in cols:
            op.add_column(COMMENTS, sa.Column("pinned", sa.Boolean(), nullable=False,
                                              server_default=false_default))
        if "pinned_at" not in cols:
            op.add_column(COMMENTS, sa.Column("pinned_at", sa.DateTime(timezone=True), nullable=True))
        if "age_anchor_at" not in cols:
            op.add_column(COMMENTS, sa.Column("age_anchor_at", sa.DateTime(timezone=True), nullable=True))

    if STARS not in _tables(bind):
        op.create_table(
            STARS,
            sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
            sa.Column("comment_id", sa.Integer(),
                      sa.ForeignKey(f"{COMMENTS}.id", ondelete="CASCADE"), nullable=False),
            sa.Column("user_id", sa.Integer(),
                      sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("comment_id", "user_id", name="uq_comment_stars_pair"),
        )
        op.create_index("ix_comment_stars_comment_id", STARS, ["comment_id"])
        op.create_index("ix_comment_stars_user_id", STARS, ["user_id"])
        op.create_index("ix_comment_stars_created_at", STARS, ["created_at"])
    else:
        indexes = {row["name"] for row in inspect(bind).get_indexes(STARS)}
        if "ix_comment_stars_comment_id" not in indexes:
            op.create_index("ix_comment_stars_comment_id", STARS, ["comment_id"])
        if "ix_comment_stars_user_id" not in indexes:
            op.create_index("ix_comment_stars_user_id", STARS, ["user_id"])


def downgrade() -> None:
    bind = op.get_bind()
    if STARS in _tables(bind):
        op.drop_table(STARS)
    cols = _columns(bind, COMMENTS)
    for name in ("age_anchor_at", "pinned_at", "pinned", "kept", "star_count"):
        if name in cols:
            op.drop_column(COMMENTS, name)
