"""Pure tests for release 101: public profile favourites and linked Steam stats.

No database, no network, no pytest: only standard library and the stdlib-only
``app.services.steam_stats`` module (HTTP is injected).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FRONT = ROOT.parents[1] / "RitroHUB.ir" / "frontend"
sys.path.insert(0, str(ROOT))

from app.services import steam_stats  # noqa: E402

STEAM_ID = "76561198000000001"


def _json_bytes(payload) -> bytes:
    return json.dumps(payload).encode("utf-8")


def _owned_payload(games, count=None) -> bytes:
    response = {"game_count": len(games) if count is None else count, "games": games}
    return _json_bytes({"response": response})


def test_parse_owned_games_ok_private_and_garbage():
    parsed = steam_stats.parse_owned_games(json.loads(_owned_payload([
        {"appid": 730, "playtime_forever": 120, "has_community_visible_stats": True},
        {"appid": 570, "playtime_forever": 600, "has_community_visible_stats": False},
        {"appid": 440, "playtime_forever": 300, "has_community_visible_stats": True},
    ]).decode()))
    assert parsed["status"] == "ok"
    assert parsed["games_count"] == 3
    assert parsed["playtime_minutes"] == 1020
    assert parsed["playtime_hours"] == 17.0
    # Only games that track community-visible stats, most played first.
    assert parsed["appids"] == [440, 730]

    private = steam_stats.parse_owned_games({"response": {}})
    assert private["status"] == "private"
    assert private["games_count"] is None

    zero = steam_stats.parse_owned_games({"response": {"game_count": 0}})
    assert zero["status"] == "ok" and zero["games_count"] == 0

    assert steam_stats.parse_owned_games(None)["status"] == "unavailable"
    assert steam_stats.parse_owned_games({"unexpected": 1})["status"] == "unavailable"
    # Malformed entries never raise.
    weird = steam_stats.parse_owned_games({"response": {"games": [
        "not-a-dict", {"appid": "bad", "playtime_forever": "x"},
        {"appid": True, "has_community_visible_stats": True},
    ]}})
    assert weird["status"] == "ok" and weird["games_count"] == 3


def test_count_achievements_reads_successful_replies_only():
    payload = {"playerstats": {"success": 1, "achievements": [
        {"name": "A", "achieved": 1}, {"name": "B", "achieved": 0}, {"name": "C", "achieved": 1},
    ]}}
    assert steam_stats.count_achievements(payload) == 2
    assert steam_stats.count_achievements({"playerstats": {"success": 0, "error": "Requested app has no stats"}}) is None
    assert steam_stats.count_achievements({"playerstats": {"success": 1}}) is None
    assert steam_stats.count_achievements(None) is None
    assert steam_stats.count_achievements({"playerstats": {"success": 1, "achievements": []}}) == 0


def test_fetch_stats_with_injected_http_reports_games_playtime_achievements():
    calls: list[str] = []

    def fake_get(url: str) -> bytes:
        calls.append(url)
        if "GetOwnedGames" in url:
            return _owned_payload([
                {"appid": 10, "playtime_forever": 300, "has_community_visible_stats": True},
                {"appid": 20, "playtime_forever": 120, "has_community_visible_stats": True},
                {"appid": 30, "playtime_forever": 600, "has_community_visible_stats": False},
            ])
        if "appid=10&" in url:
            return _json_bytes({"playerstats": {"success": 1, "achievements": [
                {"achieved": 1}, {"achieved": 1}, {"achieved": 0}]}})
        if "appid=20&" in url:
            return _json_bytes({"playerstats": {"success": 1, "achievements": [{"achieved": 1}]}})
        raise AssertionError(f"unexpected url {url}")

    stats = steam_stats.fetch_stats(STEAM_ID, "KEY", get=fake_get)
    assert stats["status"] == "ok"
    assert stats["games_count"] == 3
    assert stats["playtime_minutes"] == 1020
    assert stats["playtime_hours"] == 17.0
    assert stats["achievements"] == 3
    assert "achievements_partial" not in stats
    owned = [url for url in calls if "GetOwnedGames" in url][0]
    assert STEAM_ID in owned and "key=KEY" in owned
    # The non-trackable game (30) is never queried for achievements.
    assert not any("appid=30&" in url for url in calls)
    assert len(calls) == 3


def test_fetch_stats_private_bad_input_and_network_failure():
    def private_get(url: str) -> bytes:
        return _json_bytes({"response": {}})

    private = steam_stats.fetch_stats(STEAM_ID, "KEY", get=private_get)
    assert private["status"] == "private"
    assert private["achievements"] is None and private["games_count"] is None
    assert "خصوصی" in steam_stats.MESSAGE_PRIVATE_FA

    # Missing key or a bad SteamID64 is never a request.
    seen: list[str] = []
    assert steam_stats.fetch_stats(STEAM_ID, "", get=lambda url: seen.append(url) or b"{}")["status"] == "unavailable"
    assert steam_stats.fetch_stats("not-a-steamid", "KEY", get=lambda url: seen.append(url) or b"{}")["status"] == "unavailable"
    assert not seen

    def broken_get(url: str) -> bytes:
        raise OSError("down")

    down = steam_stats.fetch_stats(STEAM_ID, "KEY", get=broken_get)
    assert down["status"] == "unavailable"
    assert "در دسترس نیست" in steam_stats.MESSAGE_UNAVAILABLE_FA

    # Achievements limit: only the top games by playtime are queried and the reply is flagged partial.
    queried: list[str] = []

    def many_get(url: str) -> bytes:
        queried.append(url)
        if "GetOwnedGames" in url:
            return _owned_payload([
                {"appid": 1, "playtime_forever": 500, "has_community_visible_stats": True},
                {"appid": 2, "playtime_forever": 400, "has_community_visible_stats": True},
                {"appid": 3, "playtime_forever": 300, "has_community_visible_stats": True},
            ])
        return _json_bytes({"playerstats": {"success": 1, "achievements": [{"achieved": 1}]}})

    limited = steam_stats.fetch_stats(STEAM_ID, "KEY", get=many_get, achievement_limit=2)
    assert limited["achievements"] == 2
    assert limited.get("achievements_partial") is True
    achievement_urls = [url for url in queried if "GetPlayerAchievements" in url]
    assert len(achievement_urls) == 2
    assert all("appid=3&" not in url for url in achievement_urls)


def test_linked_stats_cache_ttl_and_block():
    steam_stats.reset_cache()
    calls = 0

    def fake_get(url: str) -> bytes:
        nonlocal calls
        calls += 1
        if "GetOwnedGames" in url:
            return _owned_payload([{"appid": 10, "playtime_forever": 60,
                                    "has_community_visible_stats": False}])
        raise AssertionError(url)

    first = steam_stats.linked_stats(STEAM_ID, "KEY", get=fake_get, now=1000.0)
    assert first["status"] == "ok" and first["games_count"] == 1 and first["achievements"] == 0
    assert calls == 1
    again = steam_stats.linked_stats(STEAM_ID, "KEY", get=fake_get, now=1000.0 + 60)
    assert again == first and calls == 1
    steam_stats.linked_stats(STEAM_ID, "KEY", get=fake_get, now=1000.0 + steam_stats.CACHE_SECONDS + 1)
    assert calls == 2

    # A private profile is cached too, for the shorter private window.
    steam_stats.reset_cache()
    private_calls = 0

    def private_get(url: str) -> bytes:
        nonlocal private_calls
        private_calls += 1
        return _json_bytes({"response": {}})

    hidden = steam_stats.linked_stats(STEAM_ID, "KEY", get=private_get, now=5000.0)
    assert hidden["status"] == "private"
    steam_stats.linked_stats(STEAM_ID, "KEY", get=private_get, now=5000.0 + 600)
    assert private_calls == 1
    steam_stats.linked_stats(STEAM_ID, "KEY", get=private_get,
                             now=5000.0 + steam_stats.PRIVATE_CACHE_SECONDS + 1)
    assert private_calls == 2

    # A bad SteamID64 never reaches the network and stays unavailable.
    assert steam_stats.linked_stats("bad", "KEY", get=private_get)["status"] == "unavailable"
    assert steam_stats.linked_stats("", "KEY", get=private_get)["status"] == "not_linked"

    block = steam_stats.linked_block(None, "KEY")
    assert block == {"linked": False, "persona": "", "profile_url": "", "stats": None}
    steam_stats.reset_cache()
    linked = steam_stats.linked_block(STEAM_ID, "KEY", persona="p", profile_url="https://steamcommunity.com/id/x/",
                                      get=fake_get, now=10.0)
    assert linked["linked"] is True and linked["stats"]["status"] == "ok"
    steam_stats.reset_cache()


def test_public_member_backend_and_pages_expose_favourites_and_steam_stats():
    downloads = (ROOT / "app/api/downloads.py").read_text(encoding="utf-8")
    for needle in ("MEMBER_FAVOURITES_LIMIT", '"favourites": favourites', '"favourites_total"',
                   '"steam": steam_block', "steam_stats_service.linked_block",
                   "ListingFavourite.user_id == row.id", "DownloadListing.status == PUBLIC_STATUS"):
        assert needle in downloads, needle
    assert "steam_stats" in (ROOT / "app/api/downloads.py").read_text(encoding="utf-8")
    assert "def public_member(" in downloads
    accounts = (ROOT / "app/services/accounts.py").read_text(encoding="utf-8")
    assert "site_urls.member_path(user.public_id)" in accounts
    assert "/ritroprofile/" not in accounts

    if FRONT.exists():
        member_page = (FRONT / "src/routes/member/[public_id]/+page.svelte").read_text(encoding="utf-8")
        for needle in ("member.favourites", "favourites_total", "بازی‌های محبوب", "پین‌شده",
                       "steamStats.status === 'ok'", "steamStats.status === 'private'",
                       "بازی‌ها:", "اچیومنت‌ها:", "پلی‌تایم:", "ساعت",
                       "پروفایل استیم این حساب خصوصیه", "آمار استیم الان در دسترس نیست",
                       "pinned_games"):
            assert needle in member_page, needle
        account_page = (FRONT / "src/routes/account/+page.svelte").read_text(encoding="utf-8")
        assert "پروفایل من" in account_page
        assert "/member/${user.public_id}" in account_page
