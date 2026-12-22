"""Tag registry, broken-link reports and the favourites index.

Forward-only and 0047's child: nothing before it is rewritten. Adds:

* ``tags`` — the registry behind the tag index, the tag pages and the publishing form's
  autocomplete: display name, URL slug (unique), aliases, ``usage_count``, ``approved``,
  ``created_by`` and timestamps. A tag a regular contributor invents stays
  ``approved = false`` until staff approve it, so only approved tags count publicly.
* ``download_listings.tags_pending`` — the brand-new tags of a listing that still wait for
  that approval. Approved tags stay in ``download_listings.tags`` as before.
* ``listing_reports`` — one row per «گزارش لینک خراب»: listing, numbered part (NULL for the
  whole item), reason, note, reporter (nullable for guests), status and timestamps.
* ``ix_download_favourites_user_created`` — the index the favourites page reads
  (one account's stars, newest first).

Every statement is guarded by an existence check, so the migration is safe both on an
existing database and on a fresh SQLite install where ``Base.metadata.create_all`` already
made the tables. Existing listings' tags are copied into the registry once (approved, with
their counts), so the homepage tag strip is not empty right after the migration.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0048_tags_and_reports"
down_revision = "0047_lite_stripdown"
branch_labels = None
depends_on = None

MAX_TAGS_PER_LISTING = 12


def _tables(bind) -> set[str]:
    return set(inspect(bind).get_table_names())


def _columns(bind, table: str) -> set[str]:
    try:
        return {column["name"] for column in inspect(bind).get_columns(table)}
    except sa.exc.NoSuchTableError:
        return set()


def _indexes(bind, table: str) -> set[str]:
    try:
        return {index["name"] for index in inspect(bind).get_indexes(table)}
    except sa.exc.NoSuchTableError:
        return set()


def _tag_key(value) -> str:
    """Lowercased, without the trailing # marker. Mirrors app.services.downloads.tag_key."""
    return str(value or "").strip().rstrip("#").strip().lower()


def _tag_slug(value) -> str:
    """Mirrors app.services.tags.tag_slug; kept local so the migration never imports app code."""
    import unicodedata

    text = unicodedata.normalize("NFKC", str(value or "")).strip().rstrip("#").strip()
    text = text.replace("\u200c", "-").lower()
    out = []
    for ch in text:
        if ch.isalnum() or ch in {"-", "_", "+"}:
            out.append(ch)
        elif "\u0600" <= ch <= "\u06ff":
            out.append(ch)
        else:
            out.append("-")
    slug = "".join(out)
    while "--" in slug:
        slug = slug.replace("--", "-")
    return slug.strip("-_")[:80] or "tag"


def _decode_tags(value) -> list[str]:
    """The tags column is JSON; drivers hand back a list or a string depending on the engine."""
    if value is None:
        return []
    if isinstance(value, list):
        return [str(item) for item in value if str(item or "").strip()]
    import json

    try:
        decoded = json.loads(value)
    except (TypeError, ValueError):
        return []
    return [str(item) for item in decoded if str(item or "").strip()] if isinstance(decoded, list) else []


def upgrade() -> None:
    bind = op.get_bind()
    tables = _tables(bind)

    if "tags" not in tables:
        op.create_table(
            "tags",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("name", sa.String(length=60), nullable=False),
            sa.Column("slug", sa.String(length=80), nullable=False),
            sa.Column("aliases", sa.JSON(), nullable=False, server_default="[]"),
            sa.Column("usage_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("approved", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        )
        op.create_index("ix_tags_name", "tags", ["name"], unique=False)
        op.create_index("ix_tags_slug", "tags", ["slug"], unique=True)
        op.create_index("ix_tags_usage_count", "tags", ["usage_count"], unique=False)
        op.create_index("ix_tags_approved", "tags", ["approved"], unique=False)
        op.create_index("ix_tags_created_by", "tags", ["created_by"], unique=False)

    if "listing_reports" not in tables:
        op.create_table(
            "listing_reports",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("listing_id", sa.Integer(), nullable=False),
            sa.Column("part_index", sa.Integer(), nullable=True),
            sa.Column("reason", sa.String(length=24), nullable=False, server_default="link_dead"),
            sa.Column("note", sa.String(length=500), nullable=False, server_default=""),
            sa.Column("reporter_id", sa.Integer(), nullable=True),
            sa.Column("status", sa.String(length=12), nullable=False, server_default="open"),
            sa.Column("resolved_by_id", sa.Integer(), nullable=True),
            sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.ForeignKeyConstraint(["listing_id"], ["download_listings.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["reporter_id"], ["users.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["resolved_by_id"], ["users.id"], ondelete="SET NULL"),
            sa.CheckConstraint("status IN ('open', 'resolved', 'ignored')", name="ck_listing_reports_status"),
            sa.CheckConstraint(
                "reason IN ('link_dead', 'file_corrupt', 'password_wrong', 'wrong_content', 'other')",
                name="ck_listing_reports_reason"),
        )
        op.create_index("ix_listing_reports_listing_id", "listing_reports", ["listing_id"], unique=False)
        op.create_index("ix_listing_reports_reporter_id", "listing_reports", ["reporter_id"], unique=False)
        op.create_index("ix_listing_reports_status", "listing_reports", ["status"], unique=False)
        op.create_index("ix_listing_reports_created_at", "listing_reports", ["created_at"], unique=False)

    if "download_listings" in tables and "tags_pending" not in _columns(bind, "download_listings"):
        op.add_column("download_listings",
                      sa.Column("tags_pending", sa.JSON(), nullable=False, server_default="[]"))

    if "download_favourites" in _tables(bind) and "ix_download_favourites_user_created" not in _indexes(bind, "download_favourites"):
        op.create_index("ix_download_favourites_user_created", "download_favourites",
                        ["user_id", "created_at"], unique=False)

    # One-time copy of the tags already on approved listings into the registry.
    if "download_listings" in _tables(bind) and "tags" in _tables(bind):
        existing = bind.execute(sa.text("SELECT COUNT(*) FROM tags")).scalar() or 0
        if not existing:
            counts: dict[str, int] = {}
            labels: dict[str, str] = {}
            rows = bind.execute(sa.text(
                "SELECT tags FROM download_listings WHERE status = 'approved' LIMIT 5000")).fetchall()
            for (raw,) in rows:
                seen: set[str] = set()
                for name in _decode_tags(raw)[:MAX_TAGS_PER_LISTING]:
                    key = _tag_key(name)
                    if not key or key in seen:
                        continue
                    seen.add(key)
                    counts[key] = counts.get(key, 0) + 1
                    labels.setdefault(key, " ".join(name.split())[:60])
            tags_table = sa.table(
                "tags",
                sa.column("name", sa.String),
                sa.column("slug", sa.String),
                sa.column("aliases", sa.JSON),
                sa.column("usage_count", sa.Integer),
                sa.column("approved", sa.Boolean),
            )
            payload = []
            for key, count in counts.items():
                name = labels.get(key) or key
                payload.append({"name": name, "slug": _tag_slug(name), "aliases": [],
                                "usage_count": count, "approved": True})
            if payload:
                op.bulk_insert(tags_table, payload)


def downgrade() -> None:
    bind = op.get_bind()
    tables = _tables(bind)

    if "download_favourites" in tables and "ix_download_favourites_user_created" in _indexes(bind, "download_favourites"):
        op.drop_index("ix_download_favourites_user_created", table_name="download_favourites")

    if "download_listings" in tables and "tags_pending" in _columns(bind, "download_listings"):
        op.drop_column("download_listings", "tags_pending")

    if "listing_reports" in tables:
        op.drop_index("ix_listing_reports_created_at", table_name="listing_reports")
        op.drop_index("ix_listing_reports_status", table_name="listing_reports")
        op.drop_index("ix_listing_reports_reporter_id", table_name="listing_reports")
        op.drop_index("ix_listing_reports_listing_id", table_name="listing_reports")
        op.drop_table("listing_reports")

    if "tags" in tables:
        op.drop_index("ix_tags_created_by", table_name="tags")
        op.drop_index("ix_tags_approved", table_name="tags")
        op.drop_index("ix_tags_usage_count", table_name="tags")
        op.drop_index("ix_tags_slug", table_name="tags")
        op.drop_index("ix_tags_name", table_name="tags")
        op.drop_table("tags")
