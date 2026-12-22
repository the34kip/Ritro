"""Pure tests for release 101 (no database, no network, no pytest required).

Two homepage/footer changes:
1. «بازی‌های برتر» replaces the single most-popular-game hero: /api/feed sends up to 8
   top picks across kinds (games, mods, localizations, tools) and the homepage opens with
   a TopPicks grid in the same 2:3 tile style.
2. The footer social row gets its own pixel Bale logo for the Bale channel link and a new
   pixel bot logo for the bot link (static/assets/icons/pixel/bale.png and bot.png).
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parents[1]
FRONTEND = REPO / "RitroHUB.ir" / "frontend"


def test_feed_sends_top_picks_across_kinds_and_no_single_hero():
    text = (ROOT / "app/services/feed.py").read_text(encoding="utf-8")
    assert "TOP_PICKS_LIMIT = 8" in text
    assert "TOP_PICKS_QUOTAS" in text
    assert "(GAME_KINDS, 4)" in text
    assert "(MOD_KINDS, 2)" in text
    assert '(("localization",), 1)' in text
    assert "(TOOL_KINDS, 1)" in text
    assert "def _top_picks(" in text
    assert "item[\"rank\"] = rank" in text
    assert '"top_picks": top_picks' in text
    assert '"hero":' not in text
    assert "_hero_order" not in text


def test_feed_top_picks_are_capped_and_filled_from_the_overall_ranking():
    text = (ROOT / "app/services/feed.py").read_text(encoding="utf-8")
    assert "def _top_picks(db, registry: dict, favourites: set[int], *, limit: int = TOP_PICKS_LIMIT)" in text
    assert "if len(picked) < limit:" in text
    assert "query.order_by(*_top_order()).limit(limit - len(picked)).all()" in text
    assert "picked[:limit]" in text


def test_homepage_opens_with_top_picks_grid_instead_of_hero():
    # Release 105: the top-picks grid is gone from the homepage; the store rows replace it.
    page = (FRONTEND / "src" / "routes" / "+page.svelte").read_text(encoding="utf-8")
    assert "import SteamRow from '$lib/components/SteamRow.svelte';" in page
    assert "<SteamRow" in page
    assert "TopPicks" not in page
    assert "rh-hero" not in page
    assert "top_picks" not in page
    assert "genre_rows" in page and "kinds" in page
    component = (FRONTEND / "src" / "lib" / "components" / "TopPicks.svelte").read_text(encoding="utf-8")
    tile = (FRONTEND / "src" / "lib" / "components" / "PortraitTile.svelte").read_text(encoding="utf-8")
    css = (FRONTEND / "src" / "app.css").read_text(encoding="utf-8")
    assert "slice(0, 8)" in component and "<PortraitTile" in component
    assert "محتوای +۱۸" in tile and "adultBlurred" in tile
    assert "aspect-ratio:2/3" in css
    assert "grid-template-columns:repeat(4,minmax(0,1fr))" in css
    assert "grid-template-columns:repeat(2,minmax(0,1fr))" in css
    assert "border-radius:0" in css
    assert "box-shadow" not in css and "!important" not in css


def test_feed_type_declares_top_picks():
    api_ts = (FRONTEND / "src" / "lib" / "api.ts").read_text(encoding="utf-8")
    assert "top_picks?: (FeedCard & { rank?: number })[];" in api_ts


def test_footer_bale_and_bot_links_use_their_own_pixel_logos():
    footer = (FRONTEND / "src" / "lib" / "components" / "SiteFooter.svelte").read_text(encoding="utf-8")
    assert 'src="/assets/icons/pixel/bale.png"' in footer
    assert 'src="/assets/icons/pixel/bot.png"' in footer
    assert "/assets/brand/bot-logo.png" not in footer
    assert "BALE_CHANNEL_NAME" not in footer
    assert "image-rendering:pixelated" in footer
    bot_page = (FRONTEND / "src" / "routes" / "bot" / "+page.svelte").read_text(encoding="utf-8")
    assert 'src="/assets/icons/pixel/bot.png"' in bot_page
    assert "/assets/brand/bot-logo.png" not in bot_page


def test_bale_and_bot_pixel_icons_exist_and_are_32px_white_glyphs():
    from PIL import Image

    for name in ("bale.png", "bot.png"):
        path = FRONTEND / "static" / "assets" / "icons" / "pixel" / name
        assert path.is_file(), path
        image = Image.open(path).convert("RGBA")
        assert image.size == (32, 32)
        colors = {pixel for pixel in image.getdata() if pixel[3] > 0}
        assert colors == {(255, 255, 255, 255)}
        opaque = sum(1 for pixel in image.getdata() if pixel[3] > 127)
        assert opaque > 120
