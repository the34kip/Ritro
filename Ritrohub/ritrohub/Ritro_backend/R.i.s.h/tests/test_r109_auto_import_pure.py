"""Pure tests for release 109: automatic Par30Games -> Steam game import panel.

No database, no network, no pytest required. Run ``python tests/test_r109_auto_import_pure.py``.
Covers option validation, the compact-page walk with injected fetchers, title matching with
the real scripts/match_par30_steam.py scoring rules and fake Steam responders, the map merge,
state / run-history shapes and the wiring of the backend routes and admin page.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parents[1]
FRONT = REPO / "RitroHUB.ir" / "frontend"
SRC = FRONT / "src"
BUILD = ROOT.parents[2]
sys.path.insert(0, str(ROOT))

from app.services import auto_import as svc  # noqa: E402


def test_options_defaults_and_patch():
    opts = svc.normalize_options({})
    assert opts == svc.DEFAULT_OPTIONS
    assert opts["source"] == "par30games_compact"
    assert opts["page_from"] == 1 and opts["page_to"] == 1
    assert opts["limit"] == 60 and opts["max_games"] == 20
    assert opts["threshold"] == 85 and opts["details"] is True and opts["build_cover"] is False
    assert opts["rematch"] is False

    changed = svc.normalize_options({
        "page_from": "2", "page_to": 4, "limit": "120", "max_games": 5,
        "threshold": 90, "delay": 0.25, "details": False, "rematch": True,
    }, opts)
    assert changed["page_from"] == 2 and changed["page_to"] == 4
    assert changed["limit"] == 120 and changed["max_games"] == 5
    assert changed["threshold"] == 90 and changed["delay"] == 0.25
    assert changed["details"] is False and changed["rematch"] is True
    assert changed["source"] == "par30games_compact"
    # The compact URL is accepted as the source and maps back to its key.
    url_opts = svc.normalize_options({"source": "https://par30games.net/pc/compact"})
    assert url_opts["source"] == "par30games_compact"
    assert svc.source_url(url_opts["source"]) == "https://par30games.net/pc/compact/"
    # Another Par30Games listing URL is accepted and kept as a normalised URL.
    custom = svc.normalize_options({"source": "https://par30games.net/pc/"})
    assert custom["source"] == "https://par30games.net/pc/"
    assert svc.source_url(custom["source"]) == "https://par30games.net/pc/"


def test_options_reject_bad_values():
    cases = [
        ({"source": "https://evil.example/pc/compact/"}, svc.MESSAGE_BAD_SOURCE),
        ({"source": "gameq"}, svc.MESSAGE_BAD_SOURCE),
        ({"page_from": 0}, svc.MESSAGE_BAD_PAGES),
        ({"page_from": "abc"}, svc.MESSAGE_BAD_PAGES),
        ({"page_from": 5, "page_to": 4}, svc.MESSAGE_BAD_RANGE),
        ({"page_from": 1, "page_to": 25}, svc.MESSAGE_BAD_RANGE),
        ({"limit": 0}, svc.MESSAGE_BAD_LIMIT),
        ({"limit": 301}, svc.MESSAGE_BAD_LIMIT),
        ({"max_games": 0}, svc.MESSAGE_BAD_MAX_GAMES),
        ({"max_games": 101}, svc.MESSAGE_BAD_MAX_GAMES),
        ({"threshold": 40}, svc.MESSAGE_BAD_THRESHOLD),
        ({"threshold": 101}, svc.MESSAGE_BAD_THRESHOLD),
        ({"delay": -1}, svc.MESSAGE_BAD_DELAY),
        ({"delay": 11}, svc.MESSAGE_BAD_DELAY),
    ]
    for patch, expected in cases:
        try:
            svc.normalize_options(patch)
        except ValueError as exc:
            assert str(exc) == expected, (patch, str(exc))
        else:
            raise AssertionError(f"accepted: {patch}")
    # is_par30_listing_url only accepts par30games.net pages.
    assert svc.is_par30_listing_url("https://par30games.net/pc/compact/")
    assert svc.is_par30_listing_url("http://www.par30games.net/123/game/")
    assert not svc.is_par30_listing_url("https://par30games.net/")
    assert not svc.is_par30_listing_url("https://par30games.net.evil.example/pc/compact/")
    assert not svc.is_par30_listing_url("javascript:alert(1)")


def test_page_url_shapes():
    base = "https://par30games.net/pc/compact/"
    assert svc.page_url(base, 1) == base
    assert svc.page_url(base, 2) == "https://par30games.net/pc/compact/page/2/"
    assert svc.page_url("https://par30games.net/pc/compact", 3) == "https://par30games.net/pc/compact/page/3/"


def test_collect_posts_walks_pages_dedupes_and_caps():
    pages = {
        1: [{"title": "A", "url": "https://par30games.net/1/a/"},
            {"title": "B", "url": "https://par30games.net/2/b/"}],
        2: [{"title": "B", "url": "https://par30games.net/2/b/"},
            {"title": "C", "url": "https://par30games.net/3/c/"}],
        3: [{"title": "D", "url": "https://par30games.net/4/d/"}],
    }
    calls = []

    def get_page(url):
        page = 1 if "/page/" not in url else int(url.split("/page/")[1].split("/")[0])
        calls.append((url, page))
        return {"page": page}, "text/html", url

    def parse_posts(raw, base):
        return pages.get(raw["page"], [])

    result = svc.collect_posts("https://par30games.net/pc/compact/", 1, 3, limit=10,
                               get_page=get_page, parse_posts=parse_posts)
    assert [p["url"] for p in result["posts"]] == [
        "https://par30games.net/1/a/", "https://par30games.net/2/b/", "https://par30games.net/3/c/",
        "https://par30games.net/4/d/",
    ]
    assert result["pages_read"] == 3 and result["truncated"] is False
    assert result["errors"] == [] and result["stopped"] is False
    assert len(result["sources"]) == 3

    capped = svc.collect_posts("https://par30games.net/pc/compact/", 1, 3, limit=2,
                               get_page=get_page, parse_posts=parse_posts)
    assert len(capped["posts"]) == 2 and capped["truncated"] is True


def test_collect_posts_records_page_error_and_honours_stop():
    def failing(url):
        raise RuntimeError("network down")

    bad = svc.collect_posts("https://par30games.net/pc/compact/", 1, 2, limit=5,
                            get_page=failing, parse_posts=lambda raw, base: [])
    assert bad["posts"] == [] and bad["pages_read"] == 0
    assert bad["errors"] and "network down" in bad["errors"][0]

    seen = []

    def get_page(url):
        return b"<html></html>", "text/html", url

    stopped = svc.collect_posts(
        "https://par30games.net/pc/compact/", 1, 3, limit=50,
        get_page=get_page,
        parse_posts=lambda raw, base: [{"title": base, "url": base}],
        on_page=lambda info: (seen.append(info["page"]), info["page"] == 2)[1],
    )
    assert seen == [1, 2] and stopped["stopped"] is True
    assert len(stopped["posts"]) == 2


def test_match_posts_with_real_matcher_and_fake_steam():
    matcher = svc.load_matcher()
    posts = [
        {"title": "دانلود بازی Hollow Knight برای کامپیوتر", "url": "https://par30games.net/1/hk/"},
        {"title": "دانلود بازی Mystery Quest برای PC", "url": "https://par30games.net/2/mq/"},
        {"title": "دانلود بازی Unknown Thing برای کامپیوتر", "url": "https://par30games.net/3/ut/"},
        {"title": "دانلود بازی Bad Details Game برای PC", "url": "https://par30games.net/4/bd/"},
    ]
    calls = []

    def search(term):
        calls.append(term)
        if term == "Hollow Knight":
            return [{"id": 367520, "name": "Hollow Knight", "type": "app"}]
        if term == "Mystery Quest":
            return [{"id": 999001, "name": "Mystery Quest", "type": "app"}]
        if term == "Bad Details Game":
            return [{"id": 999002, "name": "Bad Details Game", "type": "app"}]
        return [{"id": 123, "name": "Totally Different", "type": "app"}]

    def fetch_details(appid):
        if appid == 367520:
            return {"name": "Hollow Knight", "shots": 7}
        if appid == 999001:
            return {"name": "Mystery Quest", "shots": 3}
        return None  # unconfirmed App ID is rejected

    progress = []
    result = svc.match_posts(
        posts, threshold=85, details=True, matcher=matcher,
        search=search, fetch_details=fetch_details,
        on_progress=lambda info: (progress.append(info), False)[1],
    )
    assert calls == ["Hollow Knight", "Mystery Quest", "Unknown Thing", "Bad Details Game"]
    assert [m["appid"] for m in result["matches"]] == [367520, 999001]
    assert result["matches"][0]["steam_name"] == "Hollow Knight"
    assert result["matches"][0]["score"] == 100 and result["matches"][0]["shots"] == 7
    assert [u["url"] for u in result["unmatched"]] == [
        "https://par30games.net/3/ut/", "https://par30games.net/4/bd/",
    ]
    assert result["processed"] == 4 and result["stopped"] is False
    assert len(progress) == 4
    assert [p["matched"] for p in progress] == [True, True, False, False]
    assert progress[0]["matched_total"] == 1 and progress[1]["unmatched_total"] == 0

    # A post already in the map is reused without calling Steam again.
    calls.clear()
    known = [{"title": "Hollow Knight", "url": "https://par30games.net/1/hk/",
              "appid": 367520, "steam_name": "Hollow Knight", "score": 100}]
    reused = svc.match_posts(
        posts[:1], threshold=85, details=True, matcher=matcher,
        search=search, fetch_details=fetch_details, known=known,
    )
    assert calls == [] and len(reused["matches"]) == 1
    assert reused["matches"][0]["appid"] == 367520 and reused["matches"][0]["source"] == "map"

    # Returning True from on_progress stops the loop early.
    stopped = svc.match_posts(
        posts, threshold=85, details=False, matcher=matcher, search=search,
        on_progress=lambda info: info["index"] == 1,
    )
    assert stopped["stopped"] is True and stopped["processed"] == 1
    assert len(stopped["matches"]) == 1


def test_merge_map_keeps_old_rows_and_dedupes_by_url():
    old = {
        "generated_at": "2026-12-20T10:00:00Z",
        "sources": ["https://par30games.net/pc/compact/"],
        "threshold": 85,
        "matches": [
            {"title": "Old Game", "url": "https://par30games.net/9/old/", "appid": 10,
             "steam_name": "Old Game", "score": 95},
            {"title": "Hollow Knight", "url": "https://par30games.net/1/hk/", "appid": 1,
             "steam_name": "Wrong", "score": 80},
        ],
        "unmatched": [
            {"title": "New Match", "url": "https://par30games.net/2/nm/", "best_score": 60},
            {"title": "Still Unmatched", "url": "https://par30games.net/3/su/", "best_score": 40},
        ],
    }
    fresh = [
        {"title": "Hollow Knight", "url": "https://par30games.net/1/hk/", "appid": 367520,
         "steam_name": "Hollow Knight", "score": 100, "shots": 7},
        {"title": "New Match", "url": "https://par30games.net/2/nm/", "appid": 20,
         "steam_name": "New Match", "score": 98},
        {"title": "Dup", "url": "https://par30games.net/2/nm/", "appid": 21,
         "steam_name": "Dup", "score": 90},
    ]
    merged = svc.merge_map(
        old, fresh,
        fresh_unmatched=[{"title": "Fresh Miss", "url": "https://par30games.net/4/fm/", "best_score": 30}],
        generated_at="2026-12-21T12:00:00Z",
        sources=["https://par30games.net/pc/compact/page/2/"],
        threshold=90,
    )
    assert merged["count"] == 3
    assert merged["generated_at"] == "2026-12-21T12:00:00Z"
    assert merged["threshold"] == 90
    assert merged["sources"][-1] == "https://par30games.net/pc/compact/page/2/"
    assert [m["url"] for m in merged["matches"]] == [
        "https://par30games.net/1/hk/", "https://par30games.net/2/nm/",
        "https://par30games.net/9/old/",
    ]
    # Fresh wins over the old row for the same URL.
    assert merged["matches"][0]["appid"] == 367520 and merged["matches"][0]["steam_name"] == "Hollow Knight"
    # New match removed from unmatched; untouched old unmatched kept; fresh unmatched added.
    assert [u["url"] for u in merged["unmatched"]] == [
        "https://par30games.net/4/fm/", "https://par30games.net/3/su/",
    ]
    assert svc.map_summary(merged)["count"] == 3
    assert len(svc.map_sample(merged, 2)) == 2
    # Garbage input is tolerated.
    assert svc.parse_map_payload("{not json")["count"] == 0
    assert svc.parse_map_payload({"matches": [{"appid": "x", "url": "u"}]})["count"] == 0


def test_state_and_run_history_shapes():
    state = svc.new_state("run1", "full", svc.normalize_options({}), started_at="2026-12-21T12:00:00+00:00")
    assert state["status"] == "running" and state["mode"] == "full"
    assert state["counts"]["created"] == 0 and set(state["counts"]) == set(svc.COUNT_KEYS)
    state["items"] = [{"listing_id": i} for i in range(60)]
    state["errors"] = [f"e{i}" for i in range(20)]
    state["status"] = "done"
    summary = svc.run_summary(state)
    assert summary["running"] is False
    assert len(summary["items"]) == 40 and len(summary["errors"]) == 10
    assert len(state["items"]) == 60  # the live state keeps its full list

    runs = svc.append_run([{"id": "old"}], {"id": "run1"})
    assert [r["id"] for r in runs] == ["run1", "old"]
    runs = svc.append_run(runs, {"id": "run1"})
    assert [r["id"] for r in runs] == ["run1", "old"]
    for i in range(15):
        runs = svc.append_run(runs, {"id": f"r{i}"})
    assert len(runs) == svc.RUN_HISTORY_LIMIT and runs[0]["id"] == "r14"

    parsed = svc.parse_state(json.dumps(state))
    assert parsed["id"] == "run1" and parsed["status"] == "done"
    assert parsed["counts"]["posts"] == 0 and len(parsed["items"]) == 60
    assert svc.parse_state("broken")["status"] == "idle"
    assert svc.parse_runs("[1, {\"id\": \"a\"}]") == [{"id": "a"}]


def test_backend_routes_and_settings_storage():
    api = (ROOT / "app" / "api" / "auto_import.py").read_text(encoding="utf-8")
    for needle in (
        'router = APIRouter(prefix="/api/admin/auto-import"',
        '@router.get("/status")', '@router.post("/match"', '@router.post("/start"',
        '@router.post("/stop")', "admin_user", "auto_import_state", "auto_import_runs",
        "auto_import_map", "threading.Thread", "SessionLocal",
        "crawler_api._create_draft_from_steam", "crawler_api._dedupe_index",
        "duplicate_reason", "par30_steam_map.load_map", "_write_map_file",
        "admin.auto_import_start", "admin.auto_import_match", "admin.auto_import_stop",
    ):
        assert needle in api, needle
    main = (ROOT / "app" / "main.py").read_text(encoding="utf-8")
    assert "auto_import.router" in main and "auto_import," in main
    service = (ROOT / "app" / "services" / "auto_import.py").read_text(encoding="utf-8")
    for needle in ("scripts", "match_par30_steam.py", "merge_map",
                   "collect_posts", "match_posts", "normalize_options"):
        assert needle in service, needle
    # The page and nav entry exist, and the nav item sits under the content group.
    page = (SRC / "routes" / "admin" / "auto-import" / "+page.svelte").read_text(encoding="utf-8")
    for needle in ("/api/admin/auto-import/status", "/api/admin/auto-import/start",
                   "/api/admin/auto-import/match", "/api/admin/auto-import/stop",
                   "کراول خودکار بازی", "فقط مچ / به‌روزرسانی نقشه", "شروع",
                   "section=\"auto-import\""):
        assert needle in page, needle
    nav = (SRC / "lib" / "admin" / "nav.ts").read_text(encoding="utf-8")
    content_group = nav.split("key: 'content'", 1)[1].split("key: 'people'", 1)[0]
    assert "auto-import" in content_group and "/admin/auto-import" in content_group
    assert "کراول خودکار بازی" in content_group
    shell = (SRC / "lib" / "components" / "admin" / "AdminShell.svelte").read_text(encoding="utf-8")
    assert "'auto-import': 'gamepad'" in shell


def test_release_notes_have_zero_zwnj():
    changes = (BUILD / "CHANGES-R109-FA.md").read_text(encoding="utf-8")
    assert "\u200c" not in changes
    assert "کراول خودکار بازی" in changes
    assert "auto_import" in changes


if __name__ == "__main__":
    tests = [value for name, value in sorted(globals().items()) if name.startswith("test_") and callable(value)]
    for fn in tests:
        fn()
        print("ok", fn.__name__)
