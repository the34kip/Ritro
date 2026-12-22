"""Headless tests for the canonical listing address comparison and company slug builder."""
from urllib.parse import quote

from app.services.urls import (
    listing_address_matches,
    listing_path_for,
    title_token,
)
from app.services.companies import company_slug


def test_canonical_address_accepts_own_slug_and_kind():
    path = listing_path_for("Hollow knight", "game", 2)
    assert path == "/Hollow-knight/Game/2"
    assert listing_address_matches(path, "Hollow-knight", "Game", 2)
    # kind is compared case-insensitively (the canonical check never 404s on a lowercase kind)
    assert listing_address_matches(path, "Hollow-knight", "game", 2)


def test_lower_case_slug_is_not_canonical_and_redirects():
    path = listing_path_for("Hollow knight", "game", 2)
    assert not listing_address_matches(path, "hollow-knight", "game", 2)
    assert not listing_address_matches(path, "Hollow-knight", "Game", "02")


def test_persian_slug_percent_encoded_matches_decoded_params():
    slug = title_token("فارسی‌ساز بازی")
    path = listing_path_for("فارسی‌ساز بازی", "localization", 12)
    encoded = quote(slug, safe="")
    assert encoded in path
    # SvelteKit has already decoded params.slug; the API path is percent-encoded.
    assert listing_address_matches(path, slug, "Localization", 12)


def test_slug_with_spaces_is_not_canonical():
    path = listing_path_for("Hollow knight", "game", 2)
    assert not listing_address_matches(path, "Hollow Knight", "Game", 2)


def test_nfc_and_nfd_spellings_match_on_slug():
    path = listing_path_for("Café", "game", 7)
    nfd_slug = "Cafe\u0301"
    assert listing_address_matches(path, nfd_slug, "game", 7)


def test_company_slug_builder():
    assert company_slug("Electronic Arts") == "electronic-arts"
    assert company_slug("Valve") == "valve"
    assert company_slug("یوبی‌سافت") == "یوبی-سافت"
    assert company_slug("  Rockstar   Games!! ") == "rockstar-games"
    assert company_slug("") == "company"
    assert len(company_slug("A" * 200)) <= 80
