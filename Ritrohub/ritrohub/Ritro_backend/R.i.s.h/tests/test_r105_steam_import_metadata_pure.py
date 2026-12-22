"""Pure tests for release 105: Steam import/crawler metadata.

Steam genres become site tags, the developer becomes a company with its Steam CDN logo
URL (never a downloaded image), and missing achievement icon hashes are resolved from
Steam's GetSchemaForGame while only the hash/URL is kept.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parents[1]
FRONT = REPO / "RitroHUB.ir" / "frontend"
sys.path.insert(0, str(ROOT))

from app.services import achievements, companies, steam_import  # noqa: E402


def test_steam_company_entries_developer_gets_steam_logo_url():
    lookup = {
        "developers": ["Valve"],
        "publishers": ["Valve", "Electronic Arts"],
        "logo_url": "https://cdn.cloudflare.steamstatic.com/steam/apps/570/logo.png",
        "header_image": "https://cdn.cloudflare.steamstatic.com/steam/apps/570/header.jpg",
    }
    entries = companies.steam_company_entries(lookup)
    assert [item["name"] for item in entries] == ["Valve", "Electronic Arts"]
    assert entries[0]["role"] == "developer"
    # The 460x215 header wins over the smaller transparent logo (largest art first).
    assert entries[0]["logo"] == "https://cdn.cloudflare.steamstatic.com/steam/apps/570/header.jpg"
    # Publisher keeps the search URL and no borrowed game art.
    assert entries[1]["logo"] == ""
    assert entries[1]["url"] == "https://store.steampowered.com/search/?publisher=Electronic+Arts"


def test_steam_company_logo_falls_back_to_header_and_accepts_media_host():
    header_only = {
        "developers": ["FromSoftware"],
        "header_image": "http://media.steampowered.com/steamcommunity/public/images/apps/1245620/header.jpg",
    }
    entries = companies.steam_company_entries(header_only)
    assert entries[0]["logo"] == ("https://media.steampowered.com/steamcommunity/public/images/"
                                  "apps/1245620/header.jpg")

    explicit = {
        "developers": ["Studio X"],
        "developer_logos": {"Studio X": "https://media.steampowered.com/steamcommunity/public/images/companies/x.png"},
        "logo_url": "https://cdn.cloudflare.steamstatic.com/steam/apps/1/logo.png",
    }
    assert companies.steam_company_entries(explicit)[0]["logo"].endswith("/companies/x.png")

    unsafe = {"developers": ["Bad"], "logo_url": "https://evil.example.com/logo.png"}
    assert companies.steam_company_entries(unsafe)[0]["logo"] == ""


def test_genre_tag_names_clean_dedupe_and_cap():
    names = steam_import.genre_tag_names(
        ["Action", "Free to Play", "Animation & Modeling", "action", "  ", "RPG"])
    assert names == ["Action", "Free to Play", "Animation and Modeling", "RPG"]
    assert steam_import.genre_tag_names([f"Genre {i}" for i in range(20)]) == [
        f"Genre {i}" for i in range(12)]


def test_schema_icon_hashes_and_fill_missing_uses_only_hash():
    payload = {
        "game": {
            "availableGameStats": {
                "achievements": [
                    {"name": "ACH_ONE", "icon": "AABBCCDDEEFF00112233445566778899AABBCCDD"},
                    {"name": "ACH_BAD", "icon": "../../etc/passwd"},
                    {"name": "ACH_TWO", "icon": "deadbeef"},
                ]
            }
        }
    }
    hashes = achievements.schema_icon_hashes(payload)
    assert hashes == {
        "ACH_ONE": "AABBCCDDEEFF00112233445566778899AABBCCDD",
        "ACH_TWO": "deadbeef",
    }

    calls: list[str] = []

    def fake_get(url):
        calls.append(url)
        assert "GetSchemaForGame" in url and "appid=730" in url
        return json.dumps(payload).encode("utf-8")

    items = [
        {"appid": 730, "api_name": "ACH_ONE", "icon_hash": ""},
        {"appid": 730, "api_name": "ACH_MISSING", "icon_hash": ""},
        {"appid": 730, "api_name": "ACH_TWO", "icon_hash": "already"},
    ]
    filled = achievements.apply_schema_icon_hashes(items, get=fake_get, api_key="k")
    assert filled == 1
    assert len(calls) == 1
    assert "key=k" in calls[0]
    assert items[0]["icon_hash"] == "AABBCCDDEEFF00112233445566778899AABBCCDD"
    assert items[1]["icon_hash"] == ""
    # The URL is built from the hash; nothing is downloaded or stored.
    url = achievements.icon_url(730, items[0]["icon_hash"])
    assert url.endswith("/730/AABBCCDDEEFF00112233445566778899AABBCCDD.jpg")
    assert url.startswith("https://cdn.cloudflare.steamstatic.com/")


def test_import_crawler_and_link_paths_are_wired():
    steam_api = (ROOT / "app/api/steam_import.py").read_text(encoding="utf-8")
    crawler = (ROOT / "app/api/steam_crawler.py").read_text(encoding="utf-8")
    link_api = (ROOT / "app/api/link_import.py").read_text(encoding="utf-8")
    link_service = (ROOT / "app/services/link_import.py").read_text(encoding="utf-8")
    assert "companies.steam_company_entries" in steam_api or "company_service.ensure_steam_companies" in steam_api
    assert "company_service.ensure_steam_companies(db, result)" in steam_api
    assert 'steam_import.genre_tag_names(lookup.get("genres") or [])' in crawler
    assert "companies.ensure_steam_companies" in link_api
    assert "_merge_steam_tags" in link_api
    assert "steam.genre_tag_names" in link_service
    assert '"developers":' in link_service and '"publishers":' in link_service
    assert "GetSchemaForGame" in (ROOT / "app/services/achievements.py").read_text(encoding="utf-8")


def test_frontend_shows_company_logo_where_companies_are_listed():
    directory = (FRONT / "src/lib/components/DirectoryView.svelte").read_text(encoding="utf-8")
    panel = (FRONT / "src/lib/components/admin/CompaniesPanel.svelte").read_text(encoding="utf-8")
    listing = (FRONT / "src/lib/components/ListingPage.svelte").read_text(encoding="utf-8")
    assert "chip-logo" in directory and "row.logo" in directory
    assert "logo-prev" in panel and "row.logo" in panel
    assert "company.logo" in listing


if __name__ == "__main__":
    tests = [value for name, value in sorted(globals().items()) if name.startswith("test_") and callable(value)]
    for fn in tests:
        fn()
        print("ok", fn.__name__)
