"""A comment only one account can see (R1-lite23).

The owner's ask: any signed-in user may write a comment that exactly one chosen account can
read — a note to the publisher, a report that should not sit in public, a hello meant for one
person. This revision adds the one column that makes it possible and nothing else:

* ``download_comments.visible_to_user_id`` — NULL for every existing and ordinary comment
  (so the whole thread keeps working untouched); a value means only that account and staff
  may read it. ``ondelete=CASCADE``: deleting the account removes notes written *to* it, the
  same way deleting an author removes what they wrote. Indexed, because the read filters on
  it and the panel lists by it.

Nothing is backfilled: NULL already means "public", which is what every row was.

Current head when this was written: ``0055_comment_stars`` (55 revisions). This one runs
after it and stays the single head.

Guarded both ways, like its neighbours: the table and column are checked first, so it runs on
an old database, on a fresh one built by ``create_all``, and twice in a row. ``downgrade``
drops only what this revision added.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0056_private_comments"
down_revision = "0055_comment_stars"
branch_labels = None
depends_on = None

COMMENTS = "download_comments"
COLUMN = "visible_to_user_id"
INDEX = "ix_download_comments_visible_to_user_id"


def _tables(bind) -> set[str]:
    return set(inspect(bind).get_table_names())


def _columns(bind, table: str) -> set[str]:
    if table not in _tables(bind):
        return set()
    return {col["name"] for col in inspect(bind).get_columns(table)}


def upgrade() -> None:
    bind = op.get_bind()
    cols = _columns(bind, COMMENTS)
    if not cols:
        return                                  # a database without comments: nothing owed
    if COLUMN not in cols:
        op.add_column(COMMENTS, sa.Column(
            COLUMN, sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE", name="fk_download_comments_visible_to"),
            nullable=True))
    indexes = {row["name"] for row in inspect(bind).get_indexes(COMMENTS)} if COMMENTS in _tables(bind) else set()
    if INDEX not in indexes:
        try:
            op.create_index(INDEX, COMMENTS, [COLUMN])
        except Exception:                       # SQLite may already have it from the column
            pass


def downgrade() -> None:
    bind = op.get_bind()
    cols = _columns(bind, COMMENTS)
    if COLUMN not in cols:
        return
    try:
        op.drop_index(INDEX, table_name=COMMENTS)
    except Exception:
        pass
    op.drop_column(COMMENTS, COLUMN)
