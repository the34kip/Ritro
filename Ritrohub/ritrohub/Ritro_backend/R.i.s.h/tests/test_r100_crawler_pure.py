"""Pure tests for release 100 — Steam crawler on Par30Games and P30Day, title matching,
duplicate checks and the skipped cover build. No database, no network: fixture HTML pages
under tests/fixtures mirror the real search pages' link structure.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services import steam_crawl  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).resolve().parent / "fixtures"


def _fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def test_sites_list_has_the_three_iranian_sites():
    keys = [site["key"] for site in steam_crawl.IRANIAN_SITES]
    assert keys == ["gameq", "par30games", "p30day"], keys
    assert steam_crawl.SEARCH_SITE_KEYS == ("gameq", "par30games", "p30day")
    assert set(steam_crawl.SEARCH_PARSERS) == set(steam_crawl.SEARCH_SITE_KEYS)
    by_key = {site["key"]: site for site in steam_crawl.IRANIAN_SITES}
    assert by_key["par30games"]["base_url"] == "https://par30games.net"
    assert by_key["p30day"]["base_url"] == "https://p30day.com"
    assert steam_crawl.search_url_for(by_key["par30games"], "Dota 2") == \
        "https://par30games.net/?s=Dota%202"
    assert steam_crawl.search_url_for(by_key["p30day"], "Dota 2") == \
        "https://p30day.com/?s=Dota%202"
    public = steam_crawl.site_public()
    assert [row["name"] for row in public] == ["GameQ", "Par30Games", "P30Day"]


def test_par30games_search_parser_reads_real_fixture():
    raw = _fixture("par30games_search.html")
    posts = steam_crawl.parse_par30games_search(raw, "text/html; charset=utf-8",
                                                "https://par30games.net/?s=Counter-Strike+2")
    urls = [post["url"] for post in posts]
    assert urls == [
        "https://par30games.net/225236/download-counter-strike-2-steam-backup/",
        "https://par30games.net/495968/hints-before-buying-cs2-skins/",
        "https://par30games.net/484783/counter-strike-2-update-brings-back-cobblestone/",
    ], urls
    first = posts[0]
    # Duplicate thumbnail anchor (empty text) never replaces the real title.
    assert first["title"] == "دانلود بک آپ بازی Counter-Strike 2 برای PC"
    assert steam_crawl.title_score("Counter-Strike 2", first["title"]) >= 0.82
    # Category, tag, pagination, feed and off-site links never become posts.
    assert all("category" not in u and "/tag/" not in u and "/page/" not in u for u in urls)
    assert all("xgamesstore" not in u and "feed" not in u for u in urls)


def test_p30day_search_parser_reads_real_fixture():
    raw = _fixture("p30day_search.html")
    posts = steam_crawl.parse_p30day_search(raw, "text/html; charset=utf-8",
                                            "https://www.p30day.ir/?s=Euro+Truck+Simulator+2")
    urls = [post["url"] for post in posts]
    assert "https://www.p30day.ir/euro-truck-simulator-2-93493.html" in urls
    assert "https://www.p30day.ir/american-truck-simulator-for-pc-125462.html" in urls
    # Percent-encoded Persian slug is kept as the real URL, canonical www host.
    assert ("https://www.p30day.ir/%d8%a8%d8%a7%d8%b2%db%8c-last-epoch-pc-240240.html"
            in urls)
    # The duplicate "#more" anchor keeps the longest title for that URL.
    truck = [post for post in posts if post["url"].endswith("euro-truck-simulator-2-93493.html")]
    assert len(truck) == 1
    assert truck[0]["title"].startswith("دانلود بازی یورو تراک")
    # Categories, pagination, feed, DMCA and ads are skipped.
    assert all("/game/" not in u and "/tag/" not in u and "/page/" not in u for u in urls)
    assert all("psnex.ir" not in u and "/feed" not in u and "/dmca" not in u for u in urls)
    # The root-level article is a real page URL; the title matcher filters non-games.
    assert steam_crawl.title_score("Euro Truck Simulator 2", truck[0]["title"]) >= 0.82


def test_title_score_handles_actual_iranian_site_title_wrappers():
    cases = [
        ("Counter-Strike 2", "دانلود بک آپ بازی Counter-Strike 2 برای PC"),
        ("Counter-Strike 2", "دانلود بازی Counter-Strike 2 کامپیوتر + آپدیت v1.0.0"),
        ("Dota 2", "دانلود بازی Dota 2 کامپیوتر + آپدیت v1.2"),
        ("Euro Truck Simulator 2", "دانلود بازی یورو تراک Euro Truck Simulator 2 کامپیوتر + آپدیت v1.62.4.2"),
        ("ELDEN RING", "دانلود بازی الدن رینگ ELDEN RING کامپیوتر + آپدیت v1.17.2"),
    ]
    for steam_title, site_title in cases:
        score = steam_crawl.title_score(steam_title, site_title)
        assert score >= steam_crawl.MATCH_THRESHOLD, (steam_title, site_title, score)
    # Whole-phrase containment only: "Dota 2" must not match "Dota 20".
    assert steam_crawl.title_score("Dota 2", "Dota 20 something") < steam_crawl.MATCH_THRESHOLD
    assert steam_crawl.title_score("Dota 2", "A completely unrelated story game") < 0.5
    assert steam_crawl.title_score("", "Dota 2") == 0.0


def test_search_iranian_sites_parses_par30games_and_p30day_with_injected_fetch():
    fixture_pages = {
        "par30games.net": _fixture("par30games_search.html"),
        "p30day.com": _fixture("p30day_search.html"),
        "gameq.ir": b"<html><body><a href='https://gameq.ir/other-game-xyz/'>Other Game XYZ</a></body></html>",
    }
    calls = []

    def fake_fetch(url):
        calls.append(url)
        for host, body in fixture_pages.items():
            if host in url:
                return body, "text/html; charset=utf-8", url
        return b"", "text/html", url

    result = steam_crawl.search_iranian_sites("Euro Truck Simulator 2", fetch_page=fake_fetch)
    assert len(calls) == 3
    assert any("par30games.net" in url for url in calls)
    assert any("p30day.com" in url for url in calls)
    match = result["match"]
    assert match and match["url"] == "https://www.p30day.ir/euro-truck-simulator-2-93493.html"
    assert match["site_key"] == "p30day" and match["score"] >= 0.82
    reports = {row["key"]: row for row in result["sites"]}
    assert reports["par30games"]["ok"] and reports["par30games"]["count"] >= 1
    assert reports["p30day"]["ok"] and reports["p30day"]["count"] >= 2
    # A site with a bad search template or a failing fetch never kills the other sites.
    broken_site = {"key": "par30games", "name": "Par30Games", "base_url": "https://par30games.net",
                   "search_template": "https://par30games.net/?s={bad_key}"}
    other_fixture = _fixture("par30games_search.html")

    def partial_fetch(url):
        if "par30games" in url:
            return other_fixture, "text/html; charset=utf-8", url
        raise RuntimeError("down")

    partial = steam_crawl.search_iranian_sites("Counter-Strike 2", sites=[broken_site],
                                               fetch_page=partial_fetch)
    assert partial["match"] is None and partial["errors"]
    assert partial["sites"][0]["ok"] is False


def test_dedupe_index_covers_appid_title_and_site_url_variants():
    assert steam_crawl.normalize_site_url("https://www.Par30Games.net/225236/foo/?x=1#a") == \
        steam_crawl.normalize_site_url("http://par30games.net/225236/foo")
    index = steam_crawl.build_dedupe_index([
        {"steam_appid": 730, "title": "Counter-Strike 2", "urls": []},
        {"steam_appid": None, "title": "دانلود بازی Dota 2", "urls": [
            "https://gameq.ir/dota-2/",
            "https://p30day.com/dota-2-123.html",
        ]},
        {"steam_appid": None, "title": "Euro Truck Simulator 2", "source_site_url":
            "https://www.p30day.ir/euro-truck-simulator-2-93493.html"},
    ])
    # Same Steam App ID (any status is in the index).
    assert steam_crawl.duplicate_reason(index, appid=730) == "appid"
    # Same normalized title, punctuation/case differences.
    assert steam_crawl.duplicate_reason(index, appid=999, title="counter strike 2") == "title"
    # Cleaned title matches the site-wrapped title stored in a draft.
    assert steam_crawl.duplicate_reason(index, appid=570, title="Dota 2") == "title"
    # Same site URL regardless of scheme/www/query/trailing slash.
    assert steam_crawl.duplicate_reason(index, title="Something Else",
                                        url="http://www.gameq.ir/dota-2/?utm=1") == "url"
    assert steam_crawl.duplicate_reason(index, title="Something Else 2",
                                        url="https://p30day.com/dota-2-123.html/") == "url"
    assert steam_crawl.duplicate_reason(index, title="Something Else 3",
                                        url="https://www.p30day.ir/euro-truck-simulator-2-93493.html") == "url"
    # A brand-new game/URL is not a duplicate, and adding it blocks the next check.
    assert steam_crawl.duplicate_reason(index, appid=440, title="Team Fortress 2",
                                        url="https://par30games.net/1/team-fortress-2/") == ""
    steam_crawl.add_to_dedupe_index(index, appid=440, title="Team Fortress 2",
                                    urls=["https://par30games.net/1/team-fortress-2/"])
    assert steam_crawl.duplicate_reason(index, appid=440, title="Team Fortress 2") == "appid"
    assert steam_crawl.duplicate_reason(index, title="Team Fortress 2") == "title"
    assert steam_crawl.duplicate_reason(index, title="Other",
                                        url="https://par30games.net/1/team-fortress-2") == "url"
    assert steam_crawl.duplicate_reason(index, appid=0, title="", url="") == ""


def test_crawler_skips_cover_build_by_default_and_checks_every_listing():
    assert steam_crawl.BUILD_COVER_DEFAULT is False
    source = (ROOT / "app/api/steam_crawler.py").read_text(encoding="utf-8")
    for needle in ("def _dedupe_index", "steam_crawl.build_dedupe_index",
                   "DownloadListing.steam_appid, DownloadListing.title",
                   "DownloadListing.download_parts", "steam_crawl.duplicate_reason",
                   "build_cover: bool = False", "build_cover=build_cover",
                   "steam_crawl.BUILD_COVER_DEFAULT", "_worker"):
        assert needle in source, needle
    assert "def _gameq_exists" not in source
    # The cover build / mirroring only runs inside the build_cover branch.
    branch = source.split("if build_cover:", 1)[1].split("else:", 1)[0]
    assert "steam_import.download_cover" in branch and "_mirror_local" in branch
    else_branch = source.split("if build_cover:", 1)[1].split("else:", 1)[1].split("tags =", 1)[0]
    assert "download_cover" not in else_branch and "_mirror_local" not in else_branch
    assert "artwork_urls" in else_branch
