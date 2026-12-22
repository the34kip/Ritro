"""GameBanana imports and run summaries (release 54).

Adds two tables: ``import_runs`` (one row per finished pipeline batch, read by the admin
dashboard's «وضعیت آخرین اجرای گیم‌بانانا» line) and ``mod_imports`` (one row per source
record, deduplicated by the unique sha256 of its source URL). Both creations are guarded
with an inspect check so the revision is safe on an old database, a fresh ``create_all``
database and when run twice.

Runs after ``0066_site_visits`` and stays the single head.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0067_mod_imports"
down_revision = "0066_site_visits"
branch_labels = None
depends_on = None

HASH_INDEX = "uq_mod_imports_source_url_hash"


def _tables(bind) -> set[str]:
    return set(inspect(bind).get_table_names())


def _indexes(bind, table: str) -> set[str]:
    try:
        return {row["name"] for row in inspect(bind).get_indexes(table)}
    except Exception:
        return set()


def upgrade() -> None:
    bind = op.get_bind()
    tables = _tables(bind)
    if "import_runs" not in tables:
        op.create_table(
            "import_runs",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("source", sa.String(length=32), nullable=False, server_default="gamebanana"),
            sa.Column("actor_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("total", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("created", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("updated", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("failed", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("published", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("note", sa.String(length=500), nullable=False, server_default=""),
        )
        op.create_index("ix_import_runs_source", "import_runs", ["source"])
        op.create_index("ix_import_runs_finished_at", "import_runs", ["finished_at"])
    if "mod_imports" not in tables:
        op.create_table(
            "mod_imports",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("source", sa.String(length=32), nullable=False, server_default="gamebanana"),
            sa.Column("source_id", sa.String(length=64), nullable=False, server_default=""),
            sa.Column("source_url", sa.String(length=1024), nullable=False, server_default=""),
            sa.Column("source_url_hash", sa.String(length=64), nullable=False),
            sa.Column("listing_id", sa.Integer(),
                      sa.ForeignKey("download_listings.id", ondelete="SET NULL"), nullable=True),
            sa.Column("game_listing_id", sa.Integer(), nullable=True),
            sa.Column("title", sa.String(length=120), nullable=False, server_default=""),
            sa.Column("author", sa.String(length=120), nullable=False, server_default=""),
            sa.Column("likes", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("downloads_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("action", sa.String(length=16), nullable=False, server_default="created"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        )
        op.create_index("ix_mod_imports_source", "mod_imports", ["source"])
        op.create_index("ix_mod_imports_listing_id", "mod_imports", ["listing_id"])
    if "mod_imports" in _tables(bind) and HASH_INDEX not in _indexes(bind, "mod_imports"):
        op.create_index(HASH_INDEX, "mod_imports", ["source_url_hash"], unique=True)


def downgrade() -> None:
    bind = op.get_bind()
    tables = _tables(bind)
    if "mod_imports" in tables:
        if HASH_INDEX in _indexes(bind, "mod_imports"):
            op.drop_index(HASH_INDEX, table_name="mod_imports")
        op.drop_table("mod_imports")
    if "import_runs" in tables:
        op.drop_table("import_runs")
