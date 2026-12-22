"""The small in-site community («انجمن سایت»).

Text only, no file storage. Adds three tables and seeds the four fixed categories:

* ``community_categories`` — slug, title, description, sort, created_at
* ``community_topics`` — category_id, author_user_id, title, slug, body, pinned, locked,
  reply_count, last_activity_at, created_at, deleted_at (soft delete for moderation)
* ``community_posts`` — topic_id, author_user_id, body, created_at, edited_at, deleted_at

Runs after ``0060_user_level`` and stays the single head. Guarded both ways: every table,
index and seed row is checked before it is created, so the revision runs on an old database,
a fresh one built by ``create_all`` and twice in a row. ``downgrade`` drops only what this
revision added.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect, text
from datetime import datetime, timezone

revision = "0061_community"
down_revision = "0060_user_level"
branch_labels = None
depends_on = None

TABLES = ("community_categories", "community_topics", "community_posts")
SEED = (
    ("talk", "گفت‌وگوی بازی‌ها", "دربارهٔ بازی‌ها، تجربه‌ها و پیشنهادها حرف بزنیم.", 1),
    ("help", "کمک و پرسش", "هر سؤالی دربارهٔ دانلود، نصب یا اجرا داری این‌جا بپرس.", 2),
    ("mods", "مود و فارسی‌ساز", "مود‌ها، فارسی‌سازها و سازگاری‌شان.", 3),
    ("news", "اخبار ریترو", "تازه‌های سایت و تغییرات مهم.", 4),
)


def _tables(bind) -> set[str]:
    return set(inspect(bind).get_table_names())


def _indexes(bind, table: str) -> set[str]:
    try:
        return {row["name"] for row in inspect(bind).get_indexes(table)}
    except Exception:
        return set()


def _index(bind, name: str, table: str, columns: list[str]) -> None:
    if name not in _indexes(bind, table):
        op.create_index(name, table, columns, unique=False)


def upgrade() -> None:
    bind = op.get_bind()
    tables = _tables(bind)
    if "community_categories" not in tables:
        op.create_table(
            "community_categories",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("slug", sa.String(length=64), nullable=False),
            sa.Column("title", sa.String(length=120), nullable=False),
            sa.Column("description", sa.Text(), nullable=False, server_default=""),
            sa.Column("sort", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )
    _index(bind, "ix_community_categories_slug", "community_categories", ["slug"])
    _index(bind, "ix_community_categories_sort", "community_categories", ["sort"])

    if "community_topics" not in tables:
        op.create_table(
            "community_topics",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("category_id", sa.Integer(),
                      sa.ForeignKey("community_categories.id", ondelete="CASCADE"), nullable=False),
            sa.Column("author_user_id", sa.Integer(),
                      sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("title", sa.String(length=160), nullable=False),
            sa.Column("slug", sa.String(length=120), nullable=False),
            sa.Column("body", sa.Text(), nullable=False),
            sa.Column("pinned", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("locked", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("reply_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("last_activity_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        )
    _index(bind, "ix_community_topics_category_id", "community_topics", ["category_id"])
    _index(bind, "ix_community_topics_author_user_id", "community_topics", ["author_user_id"])
    _index(bind, "ix_community_topics_slug", "community_topics", ["slug"])
    _index(bind, "ix_community_topics_last_activity_at", "community_topics", ["last_activity_at"])
    _index(bind, "ix_community_topics_created_at", "community_topics", ["created_at"])
    _index(bind, "ix_community_topics_deleted_at", "community_topics", ["deleted_at"])

    if "community_posts" not in tables:
        op.create_table(
            "community_posts",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("topic_id", sa.Integer(),
                      sa.ForeignKey("community_topics.id", ondelete="CASCADE"), nullable=False),
            sa.Column("author_user_id", sa.Integer(),
                      sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("body", sa.Text(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("edited_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        )
    _index(bind, "ix_community_posts_topic_id", "community_posts", ["topic_id"])
    _index(bind, "ix_community_posts_author_user_id", "community_posts", ["author_user_id"])
    _index(bind, "ix_community_posts_created_at", "community_posts", ["created_at"])
    _index(bind, "ix_community_posts_deleted_at", "community_posts", ["deleted_at"])

    # Seed the four fixed boards once; a second run finds each slug already there.
    if "community_categories" in _tables(bind):
        existing = {row[0] for row in bind.execute(text("SELECT slug FROM community_categories"))}
        for slug, title, description, sort in SEED:
            if slug not in existing:
                bind.execute(
                    text(
                        "INSERT INTO community_categories (slug, title, description, sort, created_at) "
                        "VALUES (:slug, :title, :description, :sort, :created_at)"
                    ),
                    {"slug": slug, "title": title, "description": description,
                     "sort": sort, "created_at": datetime.now(timezone.utc)},
                )


def downgrade() -> None:
    bind = op.get_bind()
    tables = _tables(bind)
    for table in ("community_posts", "community_topics", "community_categories"):
        if table in tables:
            op.drop_table(table)
