"""Pure tests for release 88 (no database, no network, no pytest required).

The homepage hero is automatic again: the game with the most views plus downloads takes it,
ties go to rating and then the newest listing, and the manual pin is removed everywhere.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parents[1]
FRONTEND = REPO / "RitroHUB.ir" / "frontend"


def test_feed_top_order_is_views_plus_downloads_then_rating_then_newest():
    text = (ROOT / "app/services/feed.py").read_text(encoding="utf-8")
    # Release 101: the hero's ranking is now the «بازی‌های برتر» ranking (_top_order).
    assert "def _top_order():" in text
    assert "_engagement().desc()" in text
    assert "rating_avg, 0).desc()" in text
    assert "rating_count, 0).desc()" in text
    assert "DownloadListing.published_at, DownloadListing.created_at).desc()" in text
    assert "TOP_PICKS_LIMIT = 8" in text
    assert "hero_section" not in text
    assert "raw_content" not in text


def test_admin_identity_has_no_hero_picker():
    text = (FRONTEND / "src" / "routes" / "admin" / "identity" / "+page.svelte").read_text(encoding="utf-8")
    assert "heroListings" not in text
    assert "updateHero" not in text
    assert "hero-search" not in text
    assert "قهرمان صفحهٔ اصلی" not in text


def test_site_content_type_and_defaults_have_no_hero_pin():
    api_ts = (FRONTEND / "src" / "lib" / "api.ts").read_text(encoding="utf-8")
    assert "hero?: { listing_id" not in api_ts
    assert "hero: { listing_id: null }" not in api_ts
    backend = (ROOT / "app/api/site_content.py").read_text(encoding="utf-8")
    assert '"hero": {"listing_id"' not in backend
    assert 'value.pop("hero", None)' in backend
    assert 'merged.pop("hero", None)' in backend


def test_homepage_top_picks_come_from_feed_and_are_deduped_from_rows():
    # Release 105: the homepage is the Steam-style store rows; TopPicks is no longer drawn.
    text = (FRONTEND / "src" / "routes" / "+page.svelte").read_text(encoding="utf-8")
    assert "import SteamRow from '$lib/components/SteamRow.svelte';" in text
    assert "<SteamRow" in text
    assert "TopPicks" not in text and "topPicks" not in text
    assert "genre_rows" in text and "collection" in text
