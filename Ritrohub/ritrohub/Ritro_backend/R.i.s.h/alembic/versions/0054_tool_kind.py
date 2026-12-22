"""The ``tool`` kind for download listings: a program of its own next to game/mod/localization.

The owner asked for a Tools section — a Persian-localization maker, a mod manager, a patcher —
so ``download_listings.kind`` gains a fifth value. The only schema change is that one check
constraint; no table, column, index or row is touched, and nothing is rewritten.

* PostgreSQL (production): drop ``ck_download_listings_kind`` and recreate it with ``'tool'``
  in the list.
* SQLite (development only): a no-op, exactly like the earlier guarded migrations here. A
  SQLite database cannot drop a check constraint without rebuilding the whole table, and this
  project has never shipped a SQLite database; the ORM model carries the five kinds, so a
  database made by ``Base.metadata.create_all`` already has them.

Guarded both ways: a missing table, a missing constraint or a constraint that already lists
``tool`` is skipped, so the revision runs on an old database, a fresh one, and twice in a row.

``downgrade`` narrows the list back only when no ``tool`` row exists — narrowing it over live
rows would leave data the constraint forbids, so in that case it leaves the wider list alone.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0054_tool_kind"
down_revision = "0053_video_comments_sessions"
branch_labels = None
depends_on = None

TABLE = "download_listings"
CONSTRAINT = "ck_download_listings_kind"
OLD_KINDS = "kind IN ('mod', 'game', 'localization', 'featured')"
NEW_KINDS = "kind IN ('mod', 'game', 'localization', 'featured', 'tool')"


def _tables(bind) -> set[str]:
    return set(inspect(bind).get_table_names())


def _checks(bind, table: str) -> dict[str, str]:
    try:
        rows = inspect(bind).get_check_constraints(table)
    except sa.exc.NoSuchTableError:
        return {}
    return {(row.get("name") or ""): (str(row.get("sqltext") or "")) for row in rows}


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    if TABLE not in _tables(bind):
        return
    checks = _checks(bind, TABLE)
    if "tool" in checks.get(CONSTRAINT, ""):
        return
    if CONSTRAINT in checks:
        op.drop_constraint(CONSTRAINT, TABLE, type_="check")
    op.create_check_constraint(CONSTRAINT, TABLE, NEW_KINDS)


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    if TABLE not in _tables(bind):
        return
    checks = _checks(bind, TABLE)
    if CONSTRAINT not in checks:
        return
    tools = bind.execute(sa.text(f"SELECT COUNT(*) FROM {TABLE} WHERE kind = 'tool'")).scalar() or 0
    if tools:
        # The rows this revision made possible are still there; the list stays wide.
        return
    op.drop_constraint(CONSTRAINT, TABLE, type_="check")
    op.create_check_constraint(CONSTRAINT, TABLE, OLD_KINDS)
