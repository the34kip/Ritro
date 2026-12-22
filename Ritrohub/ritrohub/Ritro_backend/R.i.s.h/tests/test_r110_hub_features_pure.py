"""Pure tests for release 110: hub features (recommender, advanced filters, creators,
public JSON API + RSS, user collections). No database, no network, no pytest required.

Run: ``python tests/test_r110_hub_features_pure.py``
"""
from __future__ import annotations

import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parents[1]
FRONT = REPO / "RitroHUB.ir" / "frontend"
SRC = FRONT / "src"
sys.path.insert(0, str(ROOT))

from app.services import directory_filters as filters  # noqa: E402
from app.services import recommend  # noqa: E402
from app.services import rss_feed  # noqa: E402
from app.services import user_collections as collections  # noqa: E402


# --------------------------------------------------------------- advanced filters
def test_size_parser_reads_persian_and_english_labels():
    assert filters.parse_size_bytes("۲۶ مگابایت") == 26 * 1024 * 1024
    assert filters.parse_size_bytes("۱.۴ GB") == int(round(1.4 * 1024 ** 3))
    assert filters.parse_size_bytes("500 KB") == 500 * 1024
    assert filters.parse_size_bytes("۲ گیگ") == 2 * 1024 ** 3
    assert filters.parse_size_bytes("900") == 900 * 1024 * 1024
    assert filters.parse_size_bytes("") is None
    assert filters.parse_size_bytes("نامعلوم") is None
    assert filters.parse_size_bytes("0 MB") is None


def test_size_range_matches_inclusive_and_skips_unknown_only_when_active():
    assert filters.matches_size("", None, None) is True
    assert filters.matches_size("", 10, None) is False
    assert filters.matches_size("۲۶ مگابایت", 20, 30) is True
    assert filters.matches_size("۲۶ مگابایت", 30, None) is False
    assert filters.matches_size("۱.۴ GB", None, 1024) is False
    assert filters.matches_size("۱.۴ GB", 1000, 2000) is True


def test_platform_default_is_windows_and_unknown_platforms_count_as_pc():
    assert filters.normalize_platform("win") == "pc"
    assert filters.normalize_platform("Windows") == "pc"
    assert filters.normalize_platform("pc") == "pc"
    assert filters.matches_platform([], "win") is True
    assert filters.matches_platform(["pc"], "win") is True
    assert filters.matches_platform(["android"], "win") is False
    assert filters.matches_platform(["android"], "android") is True
    assert filters.normalize_platform("playstation") == ""
    parsed = filters.parse_directory_filters(platform="win", year_from="2024", year_to="2020",
                                             min_rating="6", size_min="10", size_max="200")
    assert parsed == {"platform": "pc", "year_from": 2020, "year_to": 2024,
                      "min_rating": 5.0, "size_min": 10.0, "size_max": 200.0}
    assert filters.year_in_range(datetime(2022, 5, 1, tzinfo=timezone.utc), 2020, 2024) is True
    assert filters.year_in_range(datetime(2019, 5, 1, tzinfo=timezone.utc), 2020, 2024) is False
    assert filters.year_in_range(None, 2020, None) is False
    assert filters.year_in_range(None, None, None) is True
    assert "updated" in filters.sort_options() and "downloads" in filters.sort_options()


# --------------------------------------------------------------- recommender
def test_similar_ranking_prefers_shared_tags_game_relation_and_company():
    target = {"id": 1, "kind": "mod", "tags": ["Elden Ring", "فارسی‌ساز"],
              "game_listing_id": 10, "company": {"id": 5}, "rating_avg": 4.0, "rating_count": 4}
    candidates = [
        {"id": 2, "kind": "mod", "tags": ["elden ring#", "فارسی‌ساز"], "game_listing_id": 10,
         "company": {"id": 5}, "rating_avg": 4.5, "rating_count": 10},
        {"id": 3, "kind": "game", "tags": ["ایندی"], "company": {"id": 9}},
        {"id": 10, "kind": "game", "tags": ["Elden Ring"], "company": {"id": 5}},
        {"id": 4, "kind": "tool", "tags": [], "company": None},
        {"id": 1, "kind": "mod", "tags": ["Elden Ring"]},
    ]
    ranked = recommend.rank_similar(target, candidates, limit=3)
    assert [row["id"] for row in ranked] == [2, 10, 3]
    assert all(row["id"] != 1 for row in ranked)
    assert recommend.score_similar(target, target) < 0


def test_similar_ranking_respects_limit_and_excludes():
    target = {"id": 1, "kind": "game", "tags": ["اکشن"]}
    rows = [{"id": i, "kind": "game", "tags": ["اکشن"]} for i in range(2, 20)]
    assert len(recommend.rank_similar(target, rows, limit=6)) == 6
    picked = recommend.rank_similar(target, rows, limit=6, exclude=[2, 3])
    assert 2 not in [row["id"] for row in picked] and 3 not in [row["id"] for row in picked]


# --------------------------------------------------------------- RSS + public API
def test_rss_feed_is_valid_escaped_rss_with_absolute_links():
    items = [{
        "id": 7, "slug": "deadlock", "title": "Deadlock & <Mod>", "kind_label": "مود",
        "summary": "توضیح کوتاه", "url": "/Deadlock/Mod/7", "cover": "/data/uploads/a.webp",
        "published_at": "2026-12-21T10:00:00+00:00",
    }]
    xml = rss_feed.build_rss(items, limit=50)
    root = ET.fromstring(xml)
    assert root.tag == "rss" and root.attrib["version"] == "2.0"
    channel = root.find("channel")
    assert channel is not None
    item = channel.find("item")
    assert item is not None
    assert item.findtext("link") == "https://ritrohub.ir/Deadlock/Mod/7"
    assert "&amp;" in xml and "&lt;Mod&gt;" in xml
    assert item.findtext("title") == "Deadlock & <Mod> — مود"
    assert item.findtext("pubDate")
    assert len(rss_feed.build_rss([{"id": i, "url": f"/x/{i}"} for i in range(60)], limit=50).split("<item>")) == 51


# --------------------------------------------------------------- collections validation
def test_collection_payload_validation_and_limits():
    clean = collections.normalize_collection_payload({
        "name": "  بهترین   فارسی‌سازها  ", "slug": "best-fa", "description": " لیست من ",
        "listing_ids": [3, "4", 3, 5],
    })
    assert clean == {"name": "بهترین فارسی‌سازها", "slug": "best-fa",
                     "description": "لیست من", "listing_ids": [3, 4, 5]}
    auto = collections.normalize_collection_payload({"name": "My Games", "listing_ids": []})
    assert auto["slug"] == "my-games"
    for bad in ({"name": "ab"}, {"name": "ok name", "slug": "bad slug!"},
                {"name": "ok name", "slug": "https://x"},
                {"name": "ok name", "listing_ids": list(range(1, 52))},
                {"name": "ok name", "listing_ids": ["x"]}):
        try:
            collections.normalize_collection_payload(bad)
        except collections.CollectionError as exc:
            assert exc.message
        else:
            raise AssertionError(f"accepted {bad!r}")


# --------------------------------------------------------------- wiring checks
def test_backend_wiring():
    models = (ROOT / "app/models/models.py").read_text(encoding="utf-8")
    for needle in ("class Collection", "class CollectionListing",
                   '__tablename__ = "collections"', '__tablename__ = "collection_listings"',
                   "uq_collection_listing_pair"):
        assert needle in models, needle
    init = (ROOT / "app/models/__init__.py").read_text(encoding="utf-8")
    assert "Collection" in init and "CollectionListing" in init
    migration = (ROOT / "alembic/versions/0080_collections.py").read_text(encoding="utf-8")
    assert 'revision = "0080_collections"' in migration
    assert 'down_revision = "0079_ai_content_flags"' in migration
    assert "collection_listings" in migration

    downloads = (ROOT / "app/api/downloads.py").read_text(encoding="utf-8")
    for needle in ("platform: str = \"win\"", "year_from: str = \"\"", "min_rating: str = \"\"",
                   "size_min: str = \"\"", "size_max: str = \"\"",
                   '@router.get("/listings/{listing_id}/similar")',
                   "_similar_rows(", "rank_similar", "similar_cards",
                   "contributor_username", '"similar": similar_cards',
                   'sort == "oldest"', 'sort == "updated"', 'sort == "downloads"'):
        assert needle in downloads, needle

    public = (ROOT / "app/api/public.py").read_text(encoding="utf-8")
    for needle in ('@router.get("/public/listings")', '@router.get("/rss.xml")',
                   '@router.get("/creators/{username}")', "build_rss", "cards_for"):
        assert needle in public, needle

    col_api = (ROOT / "app/api/collections.py").read_text(encoding="utf-8")
    for needle in ('@router.get("/collections")', '@router.get("/collections/{slug}")',
                   '@router.post("/collections"', '@router.patch("/collections/{slug}")',
                   '@router.delete("/collections/{slug}")', '@router.get("/account/collections")'):
        assert needle in col_api, needle

    main = (ROOT / "app/main.py").read_text(encoding="utf-8")
    assert "collections_api.router" in main and "public_api.router" in main


def test_frontend_wiring():
    listing = (SRC / "lib/components/ListingPage.svelte").read_text(encoding="utf-8")
    assert "اگه اینو دوست داشتی" in listing
    assert "similarListings" in listing and "PortraitTile" in listing
    assert "creator/" in listing and "contributor_username" in listing
    listing_load = (SRC / "routes/[slug]/[kind]/[id]/+page.ts").read_text(encoding="utf-8")
    assert "similar" in listing_load

    dir_view = (SRC / "lib/components/DirectoryView.svelte").read_text(encoding="utf-8")
    for needle in ("platform = 'win'", 'name="platform"', 'name="year_from"', 'name="year_to"',
                   'name="min_rating"', 'name="size_min"', 'name="size_max"',
                   "advanced-filters", "اعمال فیلترها"):
        assert needle in dir_view, needle
    dl_load = (SRC / "routes/downloads/+page.ts").read_text(encoding="utf-8")
    for needle in ("year_from", "min_rating", "size_min", "platform"):
        assert needle in dl_load, needle

    assert (SRC / "routes/creator/[username]/+page.svelte").exists()
    assert (SRC / "routes/creator/[username]/+page.ts").exists()
    creator_page = (SRC / "routes/creator/[username]/+page.svelte").read_text(encoding="utf-8")
    assert "PortraitTile" in creator_page and "github_projects" in creator_page and "submissions" in creator_page

    assert (SRC / "routes/collections/+page.svelte").exists()
    assert (SRC / "routes/collections/[slug]/+page.svelte").exists()
    col_page = (SRC / "routes/collections/+page.svelte").read_text(encoding="utf-8")
    assert "/api/collections" in col_page and "listing_ids" in col_page
    assert "PortraitTile" in (SRC / "routes/collections/[slug]/+page.svelte").read_text(encoding="utf-8")

    rss_route = SRC / "routes/rss.xml/+server.ts"
    assert rss_route.exists() and "/api/rss.xml" in rss_route.read_text(encoding="utf-8")
    footer = (SRC / "lib/components/SiteFooter.svelte").read_text(encoding="utf-8")
    assert "/collections" in footer and "/rss.xml" in footer


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
    print("ALL PASS")
