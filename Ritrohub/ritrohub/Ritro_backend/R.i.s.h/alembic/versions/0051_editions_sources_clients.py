"""Editions/DLCs, several sources and client logos per listing; the new role vocabulary.

Forward-only and 0050's child: nothing before it is rewritten, and this is the only head.
Adds, every block guarded by an existence check so it runs on an old database and on a
fresh one where ``Base.metadata.create_all`` already made the tables:

* ``source_sites.kind`` — ``source`` (a download site) or ``client`` (a launcher, store or
  platform: Steam, Epic, Windows, Android, PlayStation). Default ``source``, so every row
  that exists today keeps meaning what it meant.
* ``source_sites.platform`` — for a client row, the edition platform its logo stands for
  (``pc``, ``android``, ``ios``, ``console``, ``mac``, ``linux``, ``other``); empty on a
  source row.
* ``listing_editions`` — the platform builds and DLCs of one listing (platform, kind,
  title, version, size, format, notes, numbered parts, archive password, default flag,
  order). At most one default per (platform, kind); the API enforces it.
* ``listing_sources`` and ``listing_clients`` — ordered join tables between a listing and
  the registry, so several source sites and several platform logos can be attached to one
  thing. Deleting a registry row removes its links, never the listing.
* The eight well-known platform clients, seeded as **names only** (no logo, no url): the
  owner uploads the marks in the same panel the sources live in.
* The role vocabulary: ``creator`` -> ``member`` and ``moderator`` -> ``content_admin``.
  A moderator was a content role, so it keeps exactly the content powers it had; every
  ordinary account becomes a ``member``. ``admin`` and ``owner`` rows are untouched.

Old data keeps rendering: a listing with no edition rows still draws its own version,
parts and archive password, and a listing with no join rows still shows its own
``source_site_name/links``. Nothing is copied between the two shapes.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0051_editions_sources_clients"
down_revision = "0050_listing_version_and_patches"
branch_labels = None
depends_on = None

CLIENT_SEED = (
    ("Windows", "pc"),
    ("Android", "android"),
    ("iOS", "ios"),
    ("Steam", "pc"),
    ("Epic", "pc"),
    ("PlayStation", "console"),
    ("Xbox", "console"),
    ("Nintendo", "console"),
)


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


def _seed_clients(bind) -> None:
    """The platform entries, by name only. An existing name is left as the owner set it."""
    existing = {row[0].strip().lower() for row in
                bind.execute(sa.text("SELECT name FROM source_sites")).fetchall()}
    order = bind.execute(sa.text("SELECT COALESCE(MAX(sort_order), 0) FROM source_sites")).scalar() or 0
    for name, platform in CLIENT_SEED:
        if name.strip().lower() in existing:
            continue
        order += 1
        bind.execute(
            sa.text("INSERT INTO source_sites (name, url, logo, kind, platform, sort_order, is_active,"
                    " created_at, updated_at) VALUES (:name, '', '', 'client', :platform, :order,"
                    " :active, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"),
            {"name": name, "platform": platform, "order": order, "active": True},
        )


def upgrade() -> None:
    bind = op.get_bind()
    tables = _tables(bind)

    # ---- the registry gains a kind and, for clients, the platform they stand for
    if "source_sites" in tables:
        columns = _columns(bind, "source_sites")
        if "kind" not in columns:
            op.add_column("source_sites",
                          sa.Column("kind", sa.String(length=16), nullable=False, server_default="source"))
            op.create_index("ix_source_sites_kind", "source_sites", ["kind"], unique=False)
        if "platform" not in columns:
            op.add_column("source_sites",
                          sa.Column("platform", sa.String(length=16), nullable=False, server_default=""))
            op.create_index("ix_source_sites_platform", "source_sites", ["platform"], unique=False)
        op.execute(sa.text("UPDATE source_sites SET kind = 'source' WHERE kind IS NULL OR kind = ''"))
        op.execute(sa.text("UPDATE source_sites SET platform = '' WHERE platform IS NULL"))
        _seed_clients(bind)

    # ---- editions and DLCs of one listing
    if "listing_editions" not in _tables(bind):
        op.create_table(
            "listing_editions",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("listing_id", sa.Integer(), nullable=False),
            sa.Column("kind", sa.String(length=16), nullable=False, server_default="edition"),
            sa.Column("platform", sa.String(length=16), nullable=False, server_default="pc"),
            sa.Column("title", sa.String(length=120), nullable=False, server_default=""),
            sa.Column("version", sa.String(length=40), nullable=False, server_default=""),
            sa.Column("size_label", sa.String(length=40), nullable=False, server_default=""),
            sa.Column("file_format", sa.String(length=16), nullable=False, server_default=""),
            sa.Column("notes", sa.Text(), nullable=False, server_default=""),
            sa.Column("download_parts", sa.JSON(), nullable=False),
            sa.Column("archive_password", sa.String(length=40), nullable=False, server_default=""),
            sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.ForeignKeyConstraint(["listing_id"], ["download_listings.id"], ondelete="CASCADE"),
            sa.CheckConstraint("kind IN ('edition', 'dlc')", name="ck_listing_editions_kind"),
            sa.CheckConstraint("platform IN ('pc', 'android', 'ios', 'console', 'mac', 'linux', 'other')",
                               name="ck_listing_editions_platform"),
        )
        op.create_index("ix_listing_editions_listing_id", "listing_editions", ["listing_id"], unique=False)
        op.create_index("ix_listing_editions_kind", "listing_editions", ["kind"], unique=False)
        op.create_index("ix_listing_editions_platform", "listing_editions", ["platform"], unique=False)
        op.create_index("ix_listing_editions_order", "listing_editions",
                        ["listing_id", "sort_order"], unique=False)

    # ---- several sources and several client logos per listing
    if "listing_sources" not in _tables(bind):
        op.create_table(
            "listing_sources",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("listing_id", sa.Integer(), nullable=False),
            sa.Column("source_id", sa.Integer(), nullable=False),
            sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
            sa.ForeignKeyConstraint(["listing_id"], ["download_listings.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["source_id"], ["source_sites.id"], ondelete="CASCADE"),
            sa.UniqueConstraint("listing_id", "source_id", name="uq_listing_source_pair"),
        )
        op.create_index("ix_listing_sources_listing_id", "listing_sources", ["listing_id"], unique=False)
        op.create_index("ix_listing_sources_source_id", "listing_sources", ["source_id"], unique=False)

    if "listing_clients" not in _tables(bind):
        op.create_table(
            "listing_clients",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("listing_id", sa.Integer(), nullable=False),
            sa.Column("source_id", sa.Integer(), nullable=False),
            sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
            sa.ForeignKeyConstraint(["listing_id"], ["download_listings.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["source_id"], ["source_sites.id"], ondelete="CASCADE"),
            sa.UniqueConstraint("listing_id", "source_id", name="uq_listing_client_pair"),
        )
        op.create_index("ix_listing_clients_listing_id", "listing_clients", ["listing_id"], unique=False)
        op.create_index("ix_listing_clients_source_id", "listing_clients", ["source_id"], unique=False)

    # ---- the role vocabulary: one ordinary role, one content role
    if "users" in tables and "role" in _columns(bind, "users"):
        op.execute(sa.text("UPDATE users SET role = 'member' WHERE role IN ('creator', 'finance_admin')"))
        op.execute(sa.text("UPDATE users SET role = 'content_admin' WHERE role = 'moderator'"))


def downgrade() -> None:
    bind = op.get_bind()
    tables = _tables(bind)

    if "users" in tables and "role" in _columns(bind, "users"):
        op.execute(sa.text("UPDATE users SET role = 'moderator' WHERE role = 'content_admin'"))
        op.execute(sa.text("UPDATE users SET role = 'creator' WHERE role = 'member'"))

    for table in ("listing_clients", "listing_sources", "listing_editions"):
        if table in _tables(bind):
            for name in list(_indexes(bind, table)):
                op.drop_index(name, table_name=table)
            op.drop_table(table)

    if "source_sites" in tables:
        columns = _columns(bind, "source_sites")
        for name in ("platform", "kind"):
            if name in columns:
                if f"ix_source_sites_{name}" in _indexes(bind, "source_sites"):
                    op.drop_index(f"ix_source_sites_{name}", table_name="source_sites")
                op.drop_column("source_sites", name)
