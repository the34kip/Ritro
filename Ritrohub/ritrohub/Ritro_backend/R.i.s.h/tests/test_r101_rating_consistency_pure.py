"""Pure tests for release 101 (no database, no network, no pytest required).

The star rating shown on the homepage (feed cards and hero) must be the same star and the
same average the game's own page shows. The feed endpoint and the detail endpoint already
send the same rounded value from the same denormalised columns; the mismatch was in the
display: the homepage drew a plain «★» text glyph with its own one-decimal formatter, and
the detail page's five stars filled with the signed-in account's own vote instead of the
average. Both now share StarRating and lib/rating.ts and always fill from the average.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parents[1]
FRONTEND = REPO / "RitroHUB.ir" / "frontend"


def test_backend_feed_and_detail_send_the_same_rating_fields():
    feed = (ROOT / "app/services/feed.py").read_text(encoding="utf-8")
    downloads = (ROOT / "app/api/downloads.py").read_text(encoding="utf-8")
    expected = '"rating_avg": round(float(row.rating_avg or 0), 2),'
    assert feed.count(expected) == 1
    # _payload (cards and the detail listing) plus the detail response's own repeated copy.
    assert downloads.count(expected) >= 2
    assert '"rating_count": int(row.rating_count or 0),' in feed
    rating_writes = (ROOT / "app/services/ratings.py").read_text(encoding="utf-8")
    assert "listing.rating_avg = round(float(average or 0.0), 2)" in rating_writes


def test_homepage_uses_the_same_star_component_not_a_text_glyph():
    # Release 104: the portrait tile and the list row are the only card components, and
    # both draw the shared StarRating; the old duplicate cards are gone.
    tile = (FRONTEND / "src" / "lib" / "components" / "PortraitTile.svelte").read_text(encoding="utf-8")
    row = (FRONTEND / "src" / "lib" / "components" / "ListRow.svelte").read_text(encoding="utf-8")
    home_row = (FRONTEND / "src" / "lib" / "components" / "HomeRow.svelte").read_text(encoding="utf-8")
    assert "import StarRating from '$lib/components/StarRating.svelte';" in tile
    assert "import StarRating from '$lib/components/StarRating.svelte';" in row
    assert "★" not in home_row and "★" not in tile and "★" not in row
    assert tile.count("<StarRating") == 1
    assert row.count("<StarRating") == 1
    assert "<PortraitTile" in home_row


def test_one_shared_rounding_helper():
    helper = (FRONTEND / "src" / "lib" / "rating.ts").read_text(encoding="utf-8")
    star = (FRONTEND / "src" / "lib" / "components" / "StarRating.svelte").read_text(encoding="utf-8")
    listing_page = (FRONTEND / "src" / "lib" / "components" / "ListingPage.svelte").read_text(encoding="utf-8")
    assert "Math.round(ratingValue(value) * 10) / 10" in helper
    assert "minimumFractionDigits: 1" in helper
    assert "maximumFractionDigits: 1" in helper
    assert "ratingLabel" in star and "ratingCardLabel" in star and "ratingFilled" in star
    assert "ratingLabel(ratingAvg)" in listing_page


def test_detail_stars_fill_from_average_not_the_accounts_own_vote():
    star = (FRONTEND / "src" / "lib" / "components" / "StarRating.svelte").read_text(encoding="utf-8")
    assert "let shownFill = $derived(variant === 'stars' && hover ? hover : filled);" in star
    assert "(hover || mine) ? (hover || mine)" not in star
    # The account's own vote still has its own text line under the stars.
    assert "rating-mine" in star
