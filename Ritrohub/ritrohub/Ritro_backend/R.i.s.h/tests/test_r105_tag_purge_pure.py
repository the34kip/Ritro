"""Pure tests for the automatic unused-tag purge (release 105).

No database, no network, no pytest needed: run ``python tests/test_r105_tag_purge_pure.py``.
The tag service is loaded with lightweight stand-in models so the purge logic itself runs.
"""
from __future__ import annotations

import sys
import types
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class _AnyColumn:
    def in_(self, values):
        return True

    def __eq__(self, other):
        return True


class FakeTag:
    slug = _AnyColumn()

    def __init__(self, id, name, *, slug=None, aliases=None, created_at=None,
                 approved=True, usage_count=0):
        self.id = id
        self.name = name
        self.slug = slug or f"{name}-slug"
        self.aliases = list(aliases or [])
        self.created_at = created_at or datetime.now(timezone.utc)
        self.updated_at = self.created_at
        self.approved = approved
        self.usage_count = usage_count


class FakeListing:
    tags = "tags"
    tags_pending = "tags_pending"
    status = _AnyColumn()


class FakeQuery:
    def __init__(self, rows):
        self._rows = rows

    def filter(self, *args, **kwargs):
        return self

    def limit(self, *args, **kwargs):
        return self

    def order_by(self, *args, **kwargs):
        return self

    def all(self):
        return list(self._rows)


class FakeInspector:
    def __init__(self, tables, columns=None):
        self.tables = set(tables)
        self.columns = columns or {}

    def get_table_names(self):
        return list(self.tables)

    def get_columns(self, table):
        return [{"name": name} for name in self.columns.get(table, [])]


class FakeResult:
    def __init__(self, rows):
        self._rows = rows

    def all(self):
        return list(self._rows)


class FakeSession:
    def __init__(self, tags=None, listings=None):
        self.tags = list(tags or [])
        self.listings = list(listings or [])   # [(tags, tags_pending)]
        self.deleted = []
        self.join_rows = []                    # [(tag_id, listing_id)]
        self.inspect_tables = []
        self.inspect_columns = {}
        self.join_broken = False

    def query(self, *cols):
        if cols == (FakeTag,):
            return FakeQuery(self.tags)
        if cols == (FakeListing.tags, FakeListing.tags_pending):
            return FakeQuery([(list(t or []), list(p or [])) for t, p in self.listings])
        if cols == (FakeListing.tags,):
            return FakeQuery([(list(t or []),) for t, _p in self.listings])
        raise AssertionError(cols)

    def delete(self, row):
        self.tags.remove(row)
        self.deleted.append(row)

    def flush(self):
        pass

    def get_bind(self):
        return object()

    def execute(self, sql, params=None):
        if self.join_broken:
            raise RuntimeError("unreadable join table")
        text = str(sql)
        if "listing_tags" not in text:
            raise AssertionError(text)
        if "tag_id" in text:
            return FakeResult([(tid,) for tid, _lid in self.join_rows])
        raise AssertionError(text)


def _load_tags_service():
    """Import app.services.tags with stand-in models (works on SQLAlchemy 1.4 and 2.0)."""
    models = types.ModuleType("app.models")
    models.Tag = FakeTag
    models.DownloadListing = FakeListing
    sys.modules["app.models"] = models
    for name in list(sys.modules):
        if name == "app.services.tags":
            del sys.modules[name]
    from app.services import tags  # noqa: E402
    return tags


def _wire_inspector(tags, session):
    def fake_inspect(bind):
        return FakeInspector(session.inspect_tables, session.inspect_columns)
    tags.inspect = fake_inspect


def _old(hours=48.0):
    return datetime.now(timezone.utc) - timedelta(hours=hours)


def test_purge_keeps_used_and_removes_old_unused():
    tags = _load_tags_service()
    used1 = FakeTag(1, "Deadlock#", created_at=_old())
    used2 = FakeTag(2, "تازه", created_at=_old())
    unused = FakeTag(3, "بی استفاده", created_at=_old())
    s = FakeSession(tags=[used1, used2, unused],
                    listings=[(["Deadlock#"], ["تازه"])])
    _wire_inspector(tags, s)
    assert tags.purge_unused_tags(s) == 1
    assert [t.name for t in s.tags] == ["Deadlock#", "تازه"]
    assert s.deleted == [unused]


def test_grace_keeps_fresh_tag_and_zero_removes_it():
    tags = _load_tags_service()
    fresh = FakeTag(1, "تازه ساخته شده", created_at=_old(1))
    old = FakeTag(2, "قدیمی", created_at=_old(tags.DEFAULT_TAG_GRACE_HOURS + 1))
    s = FakeSession(tags=[fresh, old])
    _wire_inspector(tags, s)
    assert tags.DEFAULT_TAG_GRACE_HOURS == 24.0
    assert tags.purge_unused_tags(s, grace_hours=tags.DEFAULT_TAG_GRACE_HOURS) == 1
    assert s.tags == [fresh]
    assert tags.purge_unused_tags(s, grace_hours=tags.DEFAULT_TAG_GRACE_HOURS) == 0
    assert tags.purge_unused_tags(s, grace_hours=0) == 1
    assert s.tags == []
    # Naive timestamps (SQLite) are read as UTC, never crashing the compare.
    naive_old = FakeTag(3, "naive", created_at=_old(5).replace(tzinfo=None))
    s2 = FakeSession(tags=[naive_old])
    _wire_inspector(tags, s2)
    assert tags.purge_unused_tags(s2, grace_hours=24) == 0
    assert tags.purge_unused_tags(s2, grace_hours=0) == 1


def test_alias_and_pending_count_as_used():
    tags = _load_tags_service()
    a = FakeTag(1, "فارسی ساز", aliases=["Persian"], created_at=_old())
    b = FakeTag(2, "مترادف", aliases=["فارسی ساز"], created_at=_old())
    s = FakeSession(tags=[a, b], listings=[(["فارسی ساز"], [])])
    _wire_inspector(tags, s)
    assert tags.purge_unused_tags(s) == 0
    assert len(s.tags) == 2


def test_recount_uses_grace_window():
    tags = _load_tags_service()
    row = FakeTag(1, "موقت", created_at=_old(1))
    s = FakeSession(tags=[row], listings=[(["موقت"], [])])
    _wire_inspector(tags, s)
    tags.recount_tags(s, ["موقت"])
    assert s.tags == [row]
    s.listings = []
    tags.recount_tags(s, ["موقت"], purge_grace_hours=0)
    assert s.tags == []


def test_listing_tags_join_table_is_respected_and_unreadable_table_aborts():
    tags = _load_tags_service()
    keep = FakeTag(1, "پیوندی", created_at=_old())
    gone = FakeTag(2, "رها", created_at=_old())
    s = FakeSession(tags=[keep, gone])
    s.inspect_tables = ["listing_tags", "download_listings"]
    s.inspect_columns = {"listing_tags": ["listing_id", "tag_id"],
                         "download_listings": ["id"]}
    s.join_rows = [(keep.id, 999)]
    _wire_inspector(tags, s)
    assert tags.purge_unused_tags(s, grace_hours=0) == 1
    assert s.tags == [keep]

    # If the join table exists but cannot be read, nothing is deleted.
    tags2 = _load_tags_service()
    a = FakeTag(1, "x", created_at=_old())
    s2 = FakeSession(tags=[a])
    s2.inspect_tables = ["listing_tags"]
    s2.inspect_columns = {"listing_tags": ["listing_id", "tag_id"]}
    s2.join_broken = True
    _wire_inspector(tags2, s2)
    assert tags2.purge_unused_tags(s2, grace_hours=0) == 0
    assert s2.tags == [a]


def test_main_loop_sweeps_and_script_and_admin_button():
    main = (ROOT / "app/main.py").read_text(encoding="utf-8")
    script = (ROOT / "scripts/purge_unused_tags.py").read_text(encoding="utf-8")
    api = (ROOT / "app/api/tags.py").read_text(encoding="utf-8")
    service = (ROOT / "app/services/tags.py").read_text(encoding="utf-8")
    assert "purge_unused_tag_rows" in main
    assert "purge_unused_tags(db, grace_hours=DEFAULT_TAG_GRACE_HOURS)" in main
    assert "_purge_loop" in main and "await asyncio.to_thread(purge_unused_tag_rows)" in main
    assert "purge_unused_tags" in script and "--grace-hours" in script
    assert "purge_unused_tags(db" in service and "DEFAULT_TAG_GRACE_HOURS" in service
    assert "purge_unused(db)" in api  # the staff purge button stays immediate


def _run_all():
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)


if __name__ == "__main__":
    _run_all()
