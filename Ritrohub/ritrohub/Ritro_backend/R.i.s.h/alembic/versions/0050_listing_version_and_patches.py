"""The listing's version label and its patch notes («اخبار و تغییرات»), Steam-style.

Forward-only and 0049's child: nothing before it is rewritten, and this is the only head.
Adds, all guarded by existence checks so it runs on an old database and on a fresh one
where ``Base.metadata.create_all`` already made the tables:

* ``download_listings.version`` — the publisher's own label under the title («v1.2.3»,
  «نسخهٔ ۲٫۱», a build tag). Plain text, at most 40 characters, empty when nobody typed one.
* ``listing_patches`` — many entries per listing: ``version``, ``title``, plain-text ``body``,
  an optional ``released_at`` (the date the publisher gives the entry), ``created_by`` and
  timestamps. The feed reads it newest first, by ``released_at`` and then by ``created_at``.
* ``download_listings.patch_count``, ``last_update_at`` and ``latest_version`` — the
  denormalised summary a card draws («+N تغییر»، «آخرین تغییر: …»). They are recomputed from
  the entries on every add, edit and delete (see ``app/services/patches.py``), and
  ``last_update_at`` is left NULL for a listing with no entries.

No data is copied: every existing listing gets an empty version and a zero patch count,
which is exactly what it has.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0050_listing_version_and_patches"
down_revision = "0049_ratings"
branch_labels = None
depends_on = None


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


def upgrade() -> None:
    bind = op.get_bind()
    tables = _tables(bind)

    if "download_listings" in tables:
        columns = _columns(bind, "download_listings")
        if "version" not in columns:
            op.add_column("download_listings",
                          sa.Column("version", sa.String(length=40), nullable=True, server_default=""))
        if "patch_count" not in columns:
            op.add_column("download_listings",
                          sa.Column("patch_count", sa.Integer(), nullable=False, server_default="0"))
        if "last_update_at" not in columns:
            op.add_column("download_listings",
                          sa.Column("last_update_at", sa.DateTime(timezone=True), nullable=True))
        if "file_format" not in columns:
            op.add_column("download_listings",
                          sa.Column("file_format", sa.String(length=16), nullable=True, server_default=""))
        if "latest_version" not in columns:
            op.add_column("download_listings",
                          sa.Column("latest_version", sa.String(length=40), nullable=True, server_default=""))
        # A listing that already exists has no entries yet: zero, never NULL.
        op.execute(sa.text("UPDATE download_listings SET patch_count = 0 WHERE patch_count IS NULL"))

    if "listing_patches" not in _tables(bind):
        op.create_table(
            "listing_patches",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("listing_id", sa.Integer(), nullable=False),
            sa.Column("version", sa.String(length=40), nullable=False, server_default=""),
            sa.Column("title", sa.String(length=120), nullable=False, server_default=""),
            sa.Column("body", sa.Text(), nullable=False, server_default=""),
            sa.Column("released_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.ForeignKeyConstraint(["listing_id"], ["download_listings.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        )
        op.create_index("ix_listing_patches_listing_id", "listing_patches", ["listing_id"], unique=False)
        op.create_index("ix_listing_patches_released_at", "listing_patches", ["released_at"], unique=False)
        op.create_index("ix_listing_patches_created_at", "listing_patches", ["created_at"], unique=False)
        # The feed reads one listing's entries newest first: (listing, released) answers it,
        # and this one answers the newest-first ordering that mixes both date columns.
        op.create_index("ix_listing_patches_listing_released", "listing_patches",
                        ["listing_id", "released_at"], unique=False)


def downgrade() -> None:
    bind = op.get_bind()
    tables = _tables(bind)

    if "listing_patches" in tables:
        for name in ("ix_listing_patches_listing_released", "ix_listing_patches_created_at",
                     "ix_listing_patches_released_at", "ix_listing_patches_listing_id"):
            if name in _indexes(bind, "listing_patches"):
                op.drop_index(name, table_name="listing_patches")
        op.drop_table("listing_patches")

    if "download_listings" in tables:
        columns = _columns(bind, "download_listings")
        for name in ("latest_version", "last_update_at", "patch_count", "version", "file_format"):
            if name in columns:
                op.drop_column("download_listings", name)
