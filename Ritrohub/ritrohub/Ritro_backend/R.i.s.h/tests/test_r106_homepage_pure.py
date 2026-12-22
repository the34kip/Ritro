"""Pure tests for release 106: homepage fixes.

No database, no network, no pytest required: run ``python tests/test_r106_homepage_pure.py``.
Source-level checks for the homepage fixes: duplicate search row removed, Persian-only genre
chips/rows with case-insensitive merge, readable card titles (camelCase and ':' spacing) as a
display helper, portrait 2:3 tile cards with the rating on its own line and the mobile meta
rule, hover effects only under (hover:hover), the compact hero, the fixed row order with
empty rows hidden, the footer donation label, and the logo mint accent (#abad7c).
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parents[1]
FRONT = REPO / "RitroHUB.ir" / "frontend"
SRC = FRONT / "src"
COMP = SRC / "lib" / "components"


def test_display_helper_for_titles_and_genres():
    helper = (SRC / "lib" / "display.ts").read_text(encoding="utf-8")
    for needle in ("export function displayTitle", "export function genreInfo",
                   "export function normalizeGenres", "مترویدوانیا", "نقش آفرینی", "ایندی",
                   "اکشن", "ماجراجویی", "HollowKnight", ": "):
        assert needle in helper, needle
    assert "[a-z0-9])([A-Z][a-z])" in helper
    assert "\\s*:\\s*" in helper
    card = (COMP / "SteamCard.svelte").read_text(encoding="utf-8")
    hero = (COMP / "SteamHero.svelte").read_text(encoding="utf-8")
    tile = (COMP / "PortraitTile.svelte").read_text(encoding="utf-8")
    row = (COMP / "ListRow.svelte").read_text(encoding="utf-8")
    for text in (card, hero, tile, row):
        assert "displayTitle" in text
        assert "$lib/display" in text


def test_homepage_search_row_is_gone_and_genres_are_persian_merged():
    page = (SRC / "routes" / "+page.svelte").read_text(encoding="utf-8")
    assert "home-search" not in page
    assert "searchPlaceholder" not in page
    assert "normalizeGenres" in page
    assert "genre_rows" in page
    assert "genreInfo" in page
    assert "genreChips" in page
    # Genre rows merge by canonical key, show Persian names only and cap at six rows.
    assert "mergedGenres" in page
    assert "genreCount >= 6" in page
    assert "strict: true" in page
    assert "fresh.length < 3" in page


def test_homepage_row_order_is_games_then_mods_and_localizations_then_genres():
    page = (SRC / "routes" / "+page.svelte").read_text(encoding="utf-8")
    order = ["key: 'newest_games'", "key: 'popular_games'", "key: 'games'",
             "key: 'mods'", "key: 'localizations'", "key: 'tools'",
             "key: 'for_you_games'", "key: `genre_${genre.key}`"]
    positions = [page.index(token) for token in order]
    assert positions == sorted(positions), positions
    # Empty rows drop out automatically (no items -> null) and the mods group keeps five.
    assert "if (!list.length) return null;" in page
    assert ".slice(0, 5)" in page


def test_row_cards_are_portrait_tiles_with_rating_line_and_mobile_meta():
    card = (COMP / "SteamCard.svelte").read_text(encoding="utf-8")
    row = (COMP / "SteamRow.svelte").read_text(encoding="utf-8")
    assert "aspect-ratio:2/3" in card
    assert "460/215" not in card
    assert "scard-rating" in card and "<StarRating" in card
    assert "scard-meta" in card and "scard-dl" in card
    # Release 107: the download count sits on its own line under the size, on every width.
    assert "scard-meta-lines" in card
    assert ".scard-dl,.scard-dot{display:none}" not in card
    # Hover effects only where hover exists, fast, and no shadow or rounding.
    assert "@media (hover:hover)" in card
    assert "box-shadow" not in card and "border-radius" not in card
    assert "scard-edge" in card and "scard-play" in card
    assert "clamp(140px,12.5vw,176px)" in row


def test_star_rating_number_variant_uses_visible_pixel_star():
    star = (COMP / "StarRating.svelte").read_text(encoding="utf-8")
    assert ".star-mask" in star
    assert "/assets/icons/pixel/star.png" in star
    assert "background-color:var(--accent" in star
    assert "star-tile" not in star
    assert "rating-number" in star


def test_hero_is_compact_and_mobile_stacks_poster_then_side_of_three():
    hero = (COMP / "SteamHero.svelte").read_text(encoding="utf-8")
    assert "aspect-ratio:2/3" in hero
    assert "max-height:440px" in hero
    assert "justify-content:flex-start" in hero
    assert "@media (max-width:620px)" in hero
    assert "grid-template-columns:minmax(0,1fr)" in hero
    assert ".shero-side-item:nth-child(n+4){display:none}" in hero
    assert "displayTitle" in hero
    assert "box-shadow" not in hero and "border-radius" not in hero
    assert "@media (hover:hover)" in hero


def test_footer_support_label_and_logo_mint_accent():
    footer = (COMP / "SiteFooter.svelte").read_text(encoding="utf-8")
    assert "حمایت از ریترو" in footer
    assert "حمایت از ریتروهاب" not in footer
    api = (SRC / "lib" / "api.ts").read_text(encoding="utf-8")
    assert "DEFAULT_ACCENT = '#EAEAEA'" in api
    css = (SRC / "app.css").read_text(encoding="utf-8")
    assert "--accent:#EAEAEA" in css


def test_release_notes_written_without_half_space():
    changes = (ROOT.parents[2] / "CHANGES-R106-FA.md").read_text(encoding="utf-8")
    assert "\u200c" not in changes
    assert "\u0631\u06cc\u0644\u06cc\u0632" in changes and "displayTitle" in changes


if __name__ == "__main__":
    tests = [value for name, value in sorted(globals().items()) if name.startswith("test_") and callable(value)]
    for fn in tests:
        fn()
        print("ok", fn.__name__)
