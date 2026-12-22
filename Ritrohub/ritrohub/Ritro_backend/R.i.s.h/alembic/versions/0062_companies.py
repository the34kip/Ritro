"""The companies / publishers registry («شرکت‌ها و ناشران»).

Adds one table and one nullable link column, both guarded so the revision can run on an
old database, a fresh ``create_all`` database and twice in a row:

* ``companies`` — id, slug (unique), name, name_en, logo, url, created_at
* ``download_listings.company_id`` — nullable FK to ``companies.id`` (ON DELETE SET NULL)

After creating them it backfills one company row per distinct legacy ``companies`` JSON
name and points that listing at it, so an existing listing gets a working company page
without being saved again.  Only this revision's table, column, index and FK are dropped
in ``downgrade``.
"""
from __future__ import annotations

import json
import unicodedata
from datetime import datetime, timezone

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect, text

revision = "0062_companies"
down_revision = "0061_community"
branch_labels = None
depends_on = None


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


def _fks(bind, table: str) -> set[str]:
    try:
        return {row.get("name") for row in inspect(bind).get_foreign_keys(table) if row.get("name")}
    except Exception:
        return set()


def _slug(name: str) -> str:
    text_value = unicodedata.normalize("NFKC", str(name or "")).strip().replace("\u200c", "-").lower()
    out = []
    for ch in text_value:
        if ch.isalnum() or ch in {"-", "_"}:
            out.append(ch)
        elif "\u0600" <= ch <= "\u06ff":
            out.append(ch)
        else:
            out.append("-")
    slug = "".join(out)
    while "--" in slug:
        slug = slug.replace("--", "-")
    slug = slug.strip("-_")[:80].strip("-_")
    return slug or "company"


def _backfill(bind) -> None:
    if "download_listings" not in _tables(bind):
        return
    columns = _columns(bind, "download_listings")
    if not {"id", "companies"}.issubset(columns):
        return
    rows = bind.execute(text("SELECT id, companies, company_id FROM download_listings")).mappings().all() if "company_id" in columns \
        else bind.execute(text("SELECT id, companies FROM download_listings")).mappings().all()
    existing = {}
    for row in bind.execute(text("SELECT id, slug, name FROM companies")).mappings().all():
        existing.setdefault(str(row["name"]).strip().lower(), int(row["id"]))
    used_slugs = {str(row["slug"]) for row in bind.execute(text("SELECT slug FROM companies")).mappings().all()}
    now = datetime.now(timezone.utc)
    for row in rows:
        raw = row["companies"]
        if isinstance(raw, str):
            try:
                items = json.loads(raw or "[]")
            except ValueError:
                items = []
        else:
            items = raw or []
        if not isinstance(items, list):
            continue
        first = next((item for item in items if isinstance(item, dict) and str(item.get("name") or "").strip()), None)
        if not first:
            continue
        name = unicodedata.normalize("NFC", str(first.get("name")).strip())[:80]
        key = name.lower()
        company_id = existing.get(key)
        if company_id is None:
            slug = _slug(name)
            base = slug
            suffix = 1
            while slug in used_slugs:
                suffix += 1
                slug = f"{base[:74]}-{suffix}"
            used_slugs.add(slug)
            bind.execute(
                text("INSERT INTO companies (slug, name, name_en, logo, url, created_at) "
                     "VALUES (:slug, :name, NULL, :logo, NULL, :now)"),
                {"slug": slug, "name": name,
                 "logo": (str(first.get("logo") or "").strip()[:1024] or None), "now": now},
            )
            company_id = int(bind.execute(text("SELECT id FROM companies WHERE slug = :slug"),
                                          {"slug": slug}).scalar())
            existing[key] = company_id
        if "company_id" in columns and row.get("company_id") is None:
            bind.execute(text("UPDATE download_listings SET company_id = :cid WHERE id = :lid"),
                         {"cid": company_id, "lid": int(row["id"])})


def upgrade() -> None:
    bind = op.get_bind()
    tables = _tables(bind)
    if "companies" not in tables:
        op.create_table(
            "companies",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("slug", sa.String(length=80), nullable=False),
            sa.Column("name", sa.String(length=80), nullable=False),
            sa.Column("name_en", sa.String(length=80), nullable=True),
            sa.Column("logo", sa.String(length=1024), nullable=True),
            sa.Column("url", sa.String(length=1024), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )
    if "ix_companies_slug" not in _indexes(bind, "companies"):
        op.create_index("ix_companies_slug", "companies", ["slug"], unique=True)

    if "download_listings" in tables and "company_id" not in _columns(bind, "download_listings"):
        op.add_column("download_listings", sa.Column("company_id", sa.Integer(), nullable=True))
    if "download_listings" in _tables(bind):
        if "ix_download_listings_company_id" not in _indexes(bind, "download_listings"):
            op.create_index("ix_download_listings_company_id", "download_listings", ["company_id"], unique=False)
        if "fk_download_listings_company_id" not in _fks(bind, "download_listings"):
            try:
                op.create_foreign_key(
                    "fk_download_listings_company_id", "download_listings", "companies",
                    ["company_id"], ["id"], ondelete="SET NULL",
                )
            except Exception:
                # SQLite cannot ALTER a FK onto an existing table; the column and index stand.
                pass
    _backfill(bind)


def downgrade() -> None:
    bind = op.get_bind()
    tables = _tables(bind)
    if "download_listings" in tables:
        columns = _columns(bind, "download_listings")
        if "fk_download_listings_company_id" in _fks(bind, "download_listings"):
            try:
                op.drop_constraint("fk_download_listings_company_id", "download_listings", type_="foreignkey")
            except Exception:
                pass
        if "ix_download_listings_company_id" in _indexes(bind, "download_listings"):
            op.drop_index("ix_download_listings_company_id", table_name="download_listings")
        if "company_id" in columns:
            op.drop_column("download_listings", "company_id")
    if "companies" in tables:
        op.drop_table("companies")
