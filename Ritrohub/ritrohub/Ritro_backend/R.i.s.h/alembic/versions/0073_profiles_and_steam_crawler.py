"""Profile / group appearance and the Steam most-popular crawler (release 81).

Adds:
  * ``users.profile_appearance`` — JSON look of the public profile (avatar, bio, pinned
    favourite games; banner and colours for Pro accounts);
  * ``upload_groups.profile_appearance`` — JSON look of the group page (logo, banner,
    colours);
  * ``steam_crawler_settings`` — the persisted on/off switch, optional daily window
    (HH:MM Asia/Tehran), max per run and polite delay; off by default;
  * ``steam_crawler_runs`` — one row per pass with counts, current item and the drafts.

Guarded with inspect checks so it is safe on an old database, a fresh ``create_all``
database and when run twice. The tree's single head before this was
``0072_steam_sync_and_groups``; this migration runs after it and stays the single head.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0073_profiles_and_steam_crawler"
down_revision = "0072_steam_sync_and_groups"
branch_labels = None
depends_on = None


def _tables(bind) -> set[str]:
    try:
        return set(inspect(bind).get_table_names())
    except Exception:
        return set()


def _columns(bind, table: str) -> set[str]:
    try:
        return {row["name"] for row in inspect(bind).get_columns(table)}
    except Exception:
        return set()


def upgrade() -> None:
    bind = op.get_bind()
    tables = _tables(bind)

    if "users" in tables:
        columns = _columns(bind, "users")
        if "profile_appearance" not in columns:
            op.add_column("users", sa.Column("profile_appearance", sa.JSON(), nullable=True))

    if "upload_groups" in tables:
        columns = _columns(bind, "upload_groups")
        if "profile_appearance" not in columns:
            op.add_column("upload_groups", sa.Column("profile_appearance", sa.JSON(), nullable=True))

    if "steam_crawler_settings" not in tables:
        op.create_table(
            "steam_crawler_settings",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
            sa.Column("window_start", sa.String(length=5), nullable=False, server_default=""),
            sa.Column("window_end", sa.String(length=5), nullable=False, server_default=""),
            sa.Column("max_per_run", sa.Integer(), nullable=False, server_default="25"),
            sa.Column("delay_seconds", sa.Float(), nullable=False, server_default="1.5"),
            sa.Column("updated_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )

    if "steam_crawler_runs" not in tables:
        op.create_table(
            "steam_crawler_runs",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("status", sa.String(length=16), nullable=False, server_default="running"),
            sa.Column("actor_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("payload", sa.JSON(), nullable=True),
        )
        for name, cols in (("ix_steam_crawler_runs_status", ["status"]),
                           ("ix_steam_crawler_runs_started_at", ["started_at"])):
            try:
                op.create_index(name, "steam_crawler_runs", cols, unique=False)
            except Exception:
                pass


def downgrade() -> None:
    bind = op.get_bind()
    tables = _tables(bind)
    for table in ("steam_crawler_runs", "steam_crawler_settings"):
        if table in tables:
            try:
                op.drop_table(table)
            except Exception:
                pass
    if "upload_groups" in tables:
        columns = _columns(bind, "upload_groups")
        if "profile_appearance" in columns:
            try:
                op.drop_column("upload_groups", "profile_appearance")
            except Exception:
                pass
    if "users" in tables:
        columns = _columns(bind, "users")
        if "profile_appearance" in columns:
            try:
                op.drop_column("users", "profile_appearance")
            except Exception:
                pass
