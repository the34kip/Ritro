"""Pure tests for release 79 (no database, no network, no pytest required).

Run with the small loader used in this environment: every top-level ``test_*`` function
is called in order. Covers the Steam list parsers, rank map, App ID link extraction,
injected-get collectors/profile fetcher, upload group validation, the step state helper
and the single-head Alembic chain.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services import groups as group_service  # noqa: E402
from app.services import steam_sync  # noqa: E402


def test_most_played_and_featured_parsers():
    payload = {"response": {"ranks": [
        {"rank": 2, "appid": 570, "concurrent_in_game": 500000, "peak_in_game": 900000},
        {"rank": 1, "appid": 730, "concurrent_in_game": 1000000, "peak_in_game": 1200000},
        {"rank": 0, "appid": 999},
        {"rank": 3, "appid": 730},
    ]}}
    ranks = steam_sync.parse_most_played(payload)
    assert [row["appid"] for row in ranks] == [730, 570], ranks
    assert ranks[0]["rank"] == 1 and ranks[0]["concurrent"] == 1000000
    featured = steam_sync.parse_featuredcategories({
        "top_sellers": {"items": [{"id": 10}, {"id": 20}, {"id": 10}]},
        "new_releases": {"items": [{"id": 30}]},
    })
    assert featured["top_sellers"] == [10, 20]
    assert featured["new_releases"] == [30]
    html = b'<a href="https://store.steampowered.com/app/440/">TF2</a>'
    assert steam_sync.parse_topsellers_html({"results_html": html.decode()}) == [440]


def test_rank_map_and_appid_from_links():
    rank_map = steam_sync.build_rank_map([730, 570, 440], [440, 730, 123])
    assert rank_map[730] == 1
    assert rank_map[440] == 1  # top seller #1 beats most-played #3
    assert rank_map[570] == 2
    assert rank_map[123] == 3
    assert steam_sync.appid_from_links([
        "https://example.org/game",
        "https://store.steampowered.com/app/570/Dota_2/?snr=1",
    ]) == 570
    assert steam_sync.appid_from_links([]) is None


def test_collect_lists_tolerates_one_failed_source():
    def fake_get(url):
        if "GetMostPlayedGames" in url:
            return json.dumps({"response": {"ranks": [{"rank": 1, "appid": 730}]}}).encode()
        if "featuredcategories" in url:
            return json.dumps({"top_sellers": {"items": [{"id": 440}]},
                               "new_releases": {"items": []}}).encode()
        raise RuntimeError("offline")

    result = steam_sync.collect_steam_lists(get=fake_get)
    assert result["lists"]["most_played"] == [730]
    assert result["lists"]["top_sellers"] == [440]
    assert result["lists"]["new_releases"] == []
    keys = {row["key"]: row for row in result["sources"]}
    assert keys["most_played"]["ok"] and keys["top_sellers"]["ok"]
    assert keys["new_releases"]["ok"] is False
    assert result["errors"]


def test_fetch_profile_with_injected_get():
    details = {
        "570": {"success": True, "data": {
            "name": "Dota 2",
            "release_date": {"date": "9 Jul, 2013", "coming_soon": False},
            "developers": ["Valve"], "publishers": ["Valve"],
            "genres": [{"description": "Action"}, {"description": "Strategy"}],
            "categories": [{"description": "Multi-player"}],
            "metacritic": {"score": 90, "url": "https://www.metacritic.com/game/dota-2"},
            "is_free": True,
        }},
    }

    def fake_get(url):
        if "appdetails" in url:
            return json.dumps(details).encode()
        if "appreviews" in url:
            return json.dumps({"query_summary": {
                "review_score_desc": "Very Positive", "total_reviews": 100,
                "total_positive": 90, "total_negative": 10,
            }}).encode()
        raise RuntimeError("unexpected url")

    result = steam_sync.fetch_profile(570, get=fake_get)
    assert result["ok"] is True, result
    payload = result["payload"]
    assert payload["name"] == "Dota 2"
    assert payload["release_date"] == "9 Jul, 2013"
    assert payload["genres"] == ["Action", "Strategy"]
    assert payload["metacritic"]["score"] == 90
    assert payload["review"]["percent"] == 90
    failed = steam_sync.fetch_profile(570, get=lambda url: (_ for _ in ()).throw(RuntimeError("down")))
    assert failed["ok"] is False and failed["error"]


def test_group_validation_and_steps():
    clean = group_service.normalize_group_payload({
        "name": "  تیم تست  ", "description": "توضیح", "link": "https://t.me/team",
    })
    assert clean == {"name": "تیم تست", "description": "توضیح", "link": "https://t.me/team"}
    for bad in ({"name": "ا"}, {"name": "ok name", "link": "javascript:alert(1)"},
                {"name": "<b>bad</b>"}):
        try:
            group_service.normalize_group_payload(bad)
        except ValueError:
            continue
        raise AssertionError(f"group payload should have been refused: {bad}")
    steps = group_service._steps(2)
    assert steps[0]["done"] is True and steps[1]["active"] is True
    assert steps[2]["done"] is False


def test_alembic_single_head():
    versions = Path(__file__).resolve().parents[1] / "alembic" / "versions"
    revisions: dict[str, str | None] = {}
    import re
    for path in versions.glob("*.py"):
        text = path.read_text(encoding="utf-8")
        rev = re.search(r'^revision\s*=\s*"([^"]+)"', text, re.M)
        down = re.search(r'^down_revision\s*=\s*"([^"]+)"', text, re.M)
        if rev:
            revisions[rev.group(1)] = down.group(1) if down else None
    referenced = {value for value in revisions.values() if value}
    heads = [rev for rev in revisions if rev not in referenced]
    assert len(heads) == 1 and heads[0] == "0080_collections", heads
    assert revisions["0073_profiles_and_steam_crawler"] == "0072_steam_sync_and_groups"
    assert revisions["0072_steam_sync_and_groups"] == "0071_pro_and_appearance"
