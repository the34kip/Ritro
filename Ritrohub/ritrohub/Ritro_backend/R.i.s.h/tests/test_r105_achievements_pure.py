"""Pure tests for release 105: user achievements (identifier-only storage, percent math)
and the homepage/store-front redesign plus the single-path listing page.

No database, no network, no pytest required: run ``python tests/test_r105_achievements_pure.py``.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parents[1]
FRONT = REPO / "RitroHUB.ir" / "frontend"
LAUNCHER = REPO.parent / "ritro-launcher"
sys.path.insert(0, str(ROOT))

from app.services import achievements  # noqa: E402


def test_normalize_rows_dedupes_and_keeps_unlock_and_cleans_icon_hash():
    rows = [
        {"appid": 730, "api_name": "ACH_A", "unlocked": False, "game_title": "CS2"},
        {"appid": 730, "api_name": "ACH_A", "unlocked": True, "unlocked_at": "1700000000",
         "icon_hash": "AABBCCDDEEFF00112233445566778899AABBCCDD"},
        {"appid": "bad", "api_name": "SKIP"},
        {"appid": 730, "api_name": "", "unlocked": True},
        {"appid": 570, "api_name": "DOTA_B", "unlocked": True, "icon_hash": "../../etc/passwd"},
    ]
    cleaned = achievements.normalize_rows(rows)
    assert [(row["appid"], row["api_name"]) for row in cleaned] == [(570, "DOTA_B"), (730, "ACH_A")]
    a = cleaned[1]
    assert a["unlocked"] is True and a["unlocked_at"] is not None
    assert a["game_title"] == "CS2"
    assert a["icon_hash"] == "AABBCCDDEEFF00112233445566778899AABBCCDD"
    # A path-like icon value is dropped, never stored.
    assert cleaned[0]["icon_hash"] == ""


def test_icon_url_uses_steam_cdn_and_never_stores_an_image():
    url = achievements.icon_url(730, "AABBCCDDEEFF00112233445566778899AABBCCDD")
    assert url == ("https://cdn.cloudflare.steamstatic.com/steamcommunity/public/images/apps/"
                   "730/AABBCCDDEEFF00112233445566778899AABBCCDD.jpg")
    assert achievements.icon_url(730, "") == ""
    assert achievements.icon_url(730, "not a hash") == ""
    service = (ROOT / "app/services/achievements.py").read_text(encoding="utf-8")
    api = (ROOT / "app/api/achievements.py").read_text(encoding="utf-8")
    model = (ROOT / "app/models/models.py").read_text(encoding="utf-8")
    assert "icon_hash" in model and "icon_url" in service
    assert "UploadFile" not in api and "base64" not in api and "icon_url" not in api


def test_summarize_groups_per_game_with_percent_and_counts():
    summary = achievements.summarize([
        {"appid": 730, "api_name": "B", "unlocked": True, "unlocked_at": "2026-01-01T00:00:00+00:00",
         "game_title": "CS2", "icon_hash": "aa"},
        {"appid": 730, "api_name": "A", "unlocked": False, "game_title": "CS2"},
        {"appid": 570, "api_name": "C", "unlocked": True, "game_title": "Dota"},
        {"appid": 570, "api_name": "D", "unlocked": True, "game_title": "Dota"},
        {"appid": 570, "api_name": "E", "unlocked": False, "game_title": "Dota"},
    ])
    assert summary["total"] == 5 and summary["unlocked"] == 3
    assert summary["percent"] == 60 and summary["games_count"] == 2
    games = {game["appid"]: game for game in summary["games"]}
    assert games[730]["percent"] == 50 and games[730]["total"] == 2
    assert games[570]["percent"] == 67 and games[570]["unlocked"] == 2
    # Unlocked achievements sort before locked ones; empty hash keeps icon_url empty.
    names = [item["api_name"] for item in games[730]["achievements"]]
    assert names == ["B", "A"]
    assert games[730]["achievements"][0]["icon_url"].endswith("/730/aa.jpg")


def test_migration_model_api_and_public_profile_are_wired():
    migration = (ROOT / "alembic/versions/0075_user_achievements.py").read_text(encoding="utf-8")
    assert 'revision = "0075_user_achievements"' in migration
    assert 'down_revision = "0074_listing_adult_flag"' in migration
    assert "user_achievements" in migration and "uq_user_achievement" in migration
    models = (ROOT / "app/models/models.py").read_text(encoding="utf-8")
    assert '__tablename__ = "user_achievements"' in models
    assert 'UniqueConstraint("user_id", "appid", "api_name"' in models
    main = (ROOT / "app/main.py").read_text(encoding="utf-8")
    assert "achievements.router" in main
    api = (ROOT / "app/api/achievements.py").read_text(encoding="utf-8")
    assert '@router.post("/sync")' in api and "token_user" in api
    downloads = (ROOT / "app/api/downloads.py").read_text(encoding="utf-8")
    assert '"achievements": achievement_service.profile_block(db, row.id)' in downloads


def test_frontend_account_and_member_show_achievements_with_steam_hotlinks():
    account = (FRONT / "src/routes/account/+page.svelte").read_text(encoding="utf-8")
    member = (FRONT / "src/routes/member/[public_id]/+page.svelte").read_text(encoding="utf-8")
    for page in (account, member):
        assert "اچیومنت‌ها" in page
        assert "item.icon_url" in page
        assert "ach-bar" in page and "ach-item" in page
    assert "/api/account/achievements" in account
    css = (FRONT / "src/app.css").read_text(encoding="utf-8")
    assert "--accent:#EAEAEA" in css
    assert "--steam" not in css and "a4d007" not in css
    assert "var(--accent)" in account and "var(--accent)" in member


def test_homepage_is_store_rows_with_steam_cards_and_site_accent():
    page = (FRONT / "src/routes/+page.svelte").read_text(encoding="utf-8")
    card = (FRONT / "src/lib/components/SteamCard.svelte").read_text(encoding="utf-8")
    row = (FRONT / "src/lib/components/SteamRow.svelte").read_text(encoding="utf-8")
    hero_path = FRONT / "src/lib/components/SteamHero.svelte"
    hero = hero_path.read_text(encoding="utf-8")
    css = (FRONT / "src/app.css").read_text(encoding="utf-8")
    assert "TopPicks" not in page and "<TopPicks" not in page
    assert "import SteamHero from '$lib/components/SteamHero.svelte';" in page
    assert "<SteamHero" in page
    assert "import SteamRow from '$lib/components/SteamRow.svelte';" in page
    assert "<SteamRow" in page
    assert "genre_rows" in page and "collections" in page and "kinds" in page and "genres" in page
    assert "مشاهده همه" in page
    assert "aspect-ratio:2/3" in card
    assert "var(--accent)" in card and "var(--accent)" in row
    assert "box-shadow" not in card and "box-shadow" not in row and "box-shadow" not in hero
    assert "--steam" not in css and "a4d007" not in css
    assert "a4d007" not in card and "a4d007" not in hero
    assert "var(--accent)" in hero
    assert "aspect-ratio:2/3" in hero
    assert "border-radius" not in hero and "border-radius" not in card
    assert "مشاهده همه" in row
    feed = (ROOT / "app/services/feed.py").read_text(encoding="utf-8")
    assert '"genre_rows": genre_rows_payload' in feed
    assert '"kinds": kinds_payload' in feed and '"genres": genres_payload' in feed
    assert '"collections": collections' in feed
    assert "group_by(DownloadListing.kind)" in feed


def test_listing_page_has_one_download_block_and_review_order():
    page = (FRONT / "src/lib/components/ListingPage.svelte").read_text(encoding="utf-8")
    tpl = page[:page.index("<style>")]
    assert tpl.count('id="downloads"') == 1
    assert "نسخه‌ها و DLCها" in tpl
    assert tpl.index('class="crumb"') < tpl.index('class="dl-hero')
    assert tpl.index('class="dl-hero') < tpl.index('class="dl-actions')
    assert tpl.index('class="dl-actions') < tpl.index('class="dl-sources"')
    assert tpl.index('class="dl-sources"') < tpl.index('class="downloads')
    assert tpl.index('class="downloads') < tpl.index('class="info dsk-box"')
    assert tpl.index('class="info dsk-box"') < tpl.index('class="updates dsk-box"')
    assert tpl.index('class="updates dsk-box"') < tpl.index('class="related dsk-box"')
    assert tpl.index('class="related dsk-box"') < tpl.index('class="comments dsk-box"')
    assert "kind-row" not in page and "source-row" not in page and "dl-promo" not in page
    assert "<PortraitTile" in tpl and "relatedRows" in tpl and "related-track" in tpl
    assert "dl-action-download" in tpl
    assert "!important" not in page


def test_launcher_scans_achievement_sources_and_uploads_with_token():
    rs = LAUNCHER / "src/achievements.rs"
    assert rs.is_file()
    text = rs.read_text(encoding="utf-8")
    for needle in ("Goldberg SteamEmu Saves", "Achievement Watcher Next",
                   "Achievement Watcher", "achievements.ini", "CODEX", "RUNE",
                   "OnlineFix.ini", "steam_appid.txt", "achievements.json"):
        assert needle in text, needle
    api = (LAUNCHER / "src/api.rs").read_text(encoding="utf-8")
    assert "/api/account/achievements/sync" in api
    main = (LAUNCHER / "src/main.rs").read_text(encoding="utf-8")
    assert "mod achievements;" in main and "achievements::scan" in main
    assert "فرستادن اچیومنت‌ها" in main
    readme = (LAUNCHER / "README-RS-FA.md").read_text(encoding="utf-8")
    for needle in ("Goldberg SteamEmu Saves", "Achievement Watcher Next", "CODEX", "RUNE", "OnlineFix.ini"):
        assert needle in readme, needle


if __name__ == "__main__":
    tests = [value for name, value in sorted(globals().items()) if name.startswith("test_") and callable(value)]
    for fn in tests:
        fn()
        print("ok", fn.__name__)
