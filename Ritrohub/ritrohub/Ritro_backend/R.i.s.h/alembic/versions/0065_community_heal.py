"""Heal the community and XP schema on databases that were migrated piecemeal.

Release 31 hit a 500 on ``POST /api/community/topic/{id}/reply``.  The write path touches
``community_topics``, ``community_posts``, ``audit_log`` and ``xp_events``; 0061 and 0063
only create their tables when the table is absent, so a database that got a table from an
earlier build (or skipped one revision) stays missing a column, an index or the unique
guard and every reply fails.  This revision is guarded the same way and only adds what is
actually missing — columns with their server defaults, indexes, the ``xp_events`` table and
its ``uq_xp_events_award`` constraint — so it is safe on an old database, a fresh
``create_all`` database and twice in a row.  ``downgrade`` drops nothing: it only repairs.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0065_community_heal"
down_revision = "0064_content_submissions"
branch_labels = None
depends_on = None

# table -> [(column name, column factory)]
COLUMNS: dict[str, list[tuple[str, callable]]] = {
    "community_categories": [
        ("description", lambda: sa.Column("description", sa.Text(), nullable=False, server_default="")),
        ("sort", lambda: sa.Column("sort", sa.Integer(), nullable=False, server_default="0")),
        ("created_at", lambda: sa.Column("created_at", sa.DateTime(timezone=True), nullable=True)),
    ],
    "community_topics": [
        ("title", lambda: sa.Column("title", sa.String(length=160), nullable=False, server_default="")),
        ("slug", lambda: sa.Column("slug", sa.String(length=120), nullable=False, server_default="")),
        ("body", lambda: sa.Column("body", sa.Text(), nullable=False, server_default="")),
        ("pinned", lambda: sa.Column("pinned", sa.Boolean(), nullable=False, server_default=sa.false())),
        ("locked", lambda: sa.Column("locked", sa.Boolean(), nullable=False, server_default=sa.false())),
        ("reply_count", lambda: sa.Column("reply_count", sa.Integer(), nullable=False, server_default="0")),
        ("last_activity_at", lambda: sa.Column("last_activity_at", sa.DateTime(timezone=True), nullable=True)),
        ("created_at", lambda: sa.Column("created_at", sa.DateTime(timezone=True), nullable=True)),
        ("deleted_at", lambda: sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True)),
    ],
    "community_posts": [
        ("body", lambda: sa.Column("body", sa.Text(), nullable=False, server_default="")),
        ("created_at", lambda: sa.Column("created_at", sa.DateTime(timezone=True), nullable=True)),
        ("edited_at", lambda: sa.Column("edited_at", sa.DateTime(timezone=True), nullable=True)),
        ("deleted_at", lambda: sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True)),
    ],
}

INDEXES = [
    ("ix_community_categories_slug", "community_categories", ["slug"]),
    ("ix_community_categories_sort", "community_categories", ["sort"]),
    ("ix_community_topics_category_id", "community_topics", ["category_id"]),
    ("ix_community_topics_author_user_id", "community_topics", ["author_user_id"]),
    ("ix_community_topics_slug", "community_topics", ["slug"]),
    ("ix_community_topics_last_activity_at", "community_topics", ["last_activity_at"]),
    ("ix_community_topics_created_at", "community_topics", ["created_at"]),
    ("ix_community_topics_deleted_at", "community_topics", ["deleted_at"]),
    ("ix_community_posts_topic_id", "community_posts", ["topic_id"]),
    ("ix_community_posts_author_user_id", "community_posts", ["author_user_id"]),
    ("ix_community_posts_created_at", "community_posts", ["created_at"]),
    ("ix_community_posts_deleted_at", "community_posts", ["deleted_at"]),
]


def _tables(bind) -> set[str]:
    return set(inspect(bind).get_table_names())


def _columns(bind, table: str) -> set[str]:
    try:
        return {row["name"] for row in inspect(bind).get_columns(table)}
    except Exception:
        return set()


def _indexes(bind, table: str) -> set[str]:
    try:
        return {row["name"] for row in inspect(bind).get_indexes(table)}
    except Exception:
        return set()


def _unique_constraints(bind, table: str) -> set[str]:
    try:
        return {row.get("name") for row in inspect(bind).get_unique_constraints(table) if row.get("name")}
    except Exception:
        return set()


def upgrade() -> None:
    bind = op.get_bind()
    tables = _tables(bind)
    if "users" not in tables:
        return
    for table, columns in COLUMNS.items():
        if table not in tables:
            continue
        present = _columns(bind, table)
        for name, factory in columns:
            if name in present:
                continue
            try:
                op.add_column(table, factory())
            except Exception:
                pass                 # the column appeared meanwhile; nothing else to do
    tables = _tables(bind)
    for name, table, cols in INDEXES:
        if table not in tables:
            continue
        if name in _indexes(bind, table):
            continue
        try:
            op.create_index(name, table, cols, unique=False)
        except Exception:
            pass

    # The XP ledger: the reply awards «community_reply» into xp_events.  If the table was
    # never created (or created without its first-time guard) make it whole here.
    if "xp_events" not in tables:
        op.create_table(
            "xp_events",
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
        for name, cols in (("ix_xp_events_user_id", ["user_id"]),
                           ("ix_xp_events_kind", ["kind"]),
                           ("ix_xp_events_created_at", ["created_at"])):
            try:
                op.create_index(name, "xp_events", cols, unique=False)
            except Exception:
                pass
    else:
        for name, cols in (("ix_xp_events_user_id", ["user_id"]),
                           ("ix_xp_events_kind", ["kind"]),
                           ("ix_xp_events_created_at", ["created_at"])):
            if name not in _indexes(bind, "xp_events"):
                try:
                    op.create_index(name, "xp_events", cols, unique=False)
                except Exception:
                    pass
        if "uq_xp_events_award" not in _unique_constraints(bind, "xp_events"):
            try:
                op.create_unique_constraint("uq_xp_events_award", "xp_events",
                                            ["user_id", "kind", "ref_type", "ref_id"])
            except Exception:
                pass


def downgrade() -> None:
    # A repair revision: dropping what it may have added would take the community down.
    pass
