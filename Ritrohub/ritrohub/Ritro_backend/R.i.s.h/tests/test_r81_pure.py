"""Pure tests for release 81 (no database, no network, no pytest required).

Run with the small loader used in this environment: every top-level ``test_*`` function
is called in order. Covers the profile / group appearance validators, the Steam
most-popular crawler rules (title scoring, GameQ search parsing, settings, window and
scheduler decision), and source-level checks that the routes, migration and pages exist.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services import profiles  # noqa: E402
from app.services import steam_crawl  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
FRONT = ROOT.parents[1] / "RitroHUB.ir" / "frontend"


def test_profile_appearance_basics_for_everyone():
    clean = profiles.normalize_user_appearance({
        "avatar": "/data/uploads/profiles/a.webp",
        "bio": "  یه توضیح   کوتاه ",
        "pinned": [3, "3", 5, 0, -2, "bad"],
    }, is_pro=False)
    assert clean == {
        "avatar": "/data/uploads/profiles/a.webp",
        "bio": "یه توضیح کوتاه",
        "pinned": [3, 5],
    }, clean
    # Empty input means "nothing special" (NULL in the database).
    assert profiles.normalize_user_appearance({}, is_pro=False) is None
    # Unknown image schemes and HTML in the bio are refused.
    for bad in (
        {"avatar": "javascript:alert(1)"},
        {"avatar": "/data/../secret.png"},
        {"bio": "<b>hello</b>"},
        {"bio": "x" * (profiles.BIO_MAX + 1)},
    ):
        try:
            profiles.normalize_user_appearance(bad, is_pro=False)
        except ValueError:
            continue
        raise AssertionError(f"profile appearance should have been refused: {bad}")


def test_profile_fancy_parts_are_pro_only_and_validated():
    try:
        profiles.normalize_user_appearance({"banner": "/data/uploads/profiles/b.webp"}, is_pro=False)
    except PermissionError:
        pass
    else:
        raise AssertionError("banner accepted for a non-Pro account")
    for key, value in (("accent", "#C9A227"), ("background", "#0b0b0b"), ("banner", "/data/uploads/profiles/b.webp")):
        try:
            profiles.normalize_user_appearance({key: value}, is_pro=False)
        except PermissionError:
            continue
        raise AssertionError(f"{key} accepted for a non-Pro account")
    pro = profiles.normalize_user_appearance({
        "avatar": "/data/uploads/profiles/a.webp",
        "banner": "/data/uploads/profiles/b.webp",
        "accent": "#c9a227",
        "background": "#0b0b0b",
        "bio": "پرو",
        "pinned": [1, 2, 3, 4, 5, 6, 7, 8],
    }, is_pro=True)
    assert pro["accent"] == "#C9A227"
    assert pro["background"] == "#0b0b0b"
    assert len(pro["pinned"]) == profiles.PINNED_MAX
    for bad in ({"accent": "#123456"}, {"background": "#ffffff"}, {"banner": "ftp://x/y.png"}):
        try:
            profiles.normalize_user_appearance(bad, is_pro=True)
        except ValueError:
            continue
        raise AssertionError(f"invalid pro appearance accepted: {bad}")


def test_public_profile_and_group_appearance_never_raise():
    safe = profiles.public_user_appearance({
        "avatar": "/data/uploads/profiles/a.webp",
        "banner": "javascript:alert(1)",
        "accent": "#123456",
        "background": "#121212",
        "bio": "سلام",
        "pinned": [4, 2],
    })
    assert safe == {
        "avatar": "/data/uploads/profiles/a.webp",
        "background": "#121212",
        "bio": "سلام",
        "pinned": [4, 2],
    }, safe
    assert profiles.public_user_appearance("broken") == {}
    group = profiles.normalize_group_appearance({
        "logo": "/data/uploads/groups/logo.webp",
        "banner": "/data/uploads/groups/banner.webp",
        "accent": "#8fa3ad",
        "background": "#000000",
    })
    assert group == {
        "logo": "/data/uploads/groups/logo.webp",
        "banner": "/data/uploads/groups/banner.webp",
        "accent": "#8FA3AD",
        "background": "#000000",
    }, group
    assert profiles.public_group_appearance({"logo": "/data/x.webp", "accent": "bad"}) == {
        "logo": "/data/x.webp"
    }
    assert profiles.clean_group_description("  سلام   گروه ") == "سلام گروه"
    try:
        profiles.clean_group_description("<script>x</script>")
    except ValueError:
        pass
    else:
        raise AssertionError("HTML in group description accepted")
    options = profiles.palette_options()
    assert options["accents"] and options["backgrounds"]
    assert options["pinned_max"] == profiles.PINNED_MAX
    assert "پرو" in options["pro_message"]


def test_steam_crawl_title_score_and_list_order():
    assert steam_crawl.title_score("Counter-Strike 2", "Counter-Strike 2") == 1.0
    noisy = steam_crawl.title_score("Counter-Strike 2", "دانلود بازی Counter Strike 2 نسخه کامل")
    assert noisy >= 0.82, noisy
    assert steam_crawl.title_score("Dota 2", "A completely unrelated story game") < 0.5
    assert steam_crawl.title_score("", "anything") == 0.0
    lists = {"most_played": [730, 570, 730, "440"], "top_sellers": [570, 123, 0], "new_releases": [999]}
    assert steam_crawl.steam_popular_appids(lists) == [730, 570, 440, 123]


def test_steam_crawl_settings_window_and_scheduler_decision():
    defaults = steam_crawl.normalize_settings({})
    assert defaults["enabled"] is False
    assert defaults["window_start"] == "" and defaults["window_end"] == ""
    patched = steam_crawl.normalize_settings({"enabled": True, "window_start": "02:00",
                                              "window_end": "06:00", "max_per_run": 10,
                                              "delay_seconds": 2}, defaults)
    assert patched["enabled"] and patched["max_per_run"] == 10 and patched["delay_seconds"] == 2.0
    for bad in (
        {"window_start": "02:00"},
        {"window_start": "25:00", "window_end": "06:00"},
        {"max_per_run": 0},
        {"delay_seconds": 0.1},
    ):
        try:
            steam_crawl.normalize_settings(bad, defaults)
        except ValueError:
            continue
        raise AssertionError(f"bad crawler settings accepted: {bad}")
    assert steam_crawl.window_allows("12:00", "", "") is True
    assert steam_crawl.window_allows("03:00", "02:00", "06:00") is True
    assert steam_crawl.window_allows("06:00", "02:00", "06:00") is False
    assert steam_crawl.window_allows("23:30", "22:00", "06:00") is True
    assert steam_crawl.window_allows("05:00", "22:00", "06:00") is True
    assert steam_crawl.window_allows("12:00", "22:00", "06:00") is False
    # Off by default: disabled never starts; live pass outside window stops.
    assert steam_crawl.scheduler_decision(enabled=False, running=False, in_window=True) == "idle"
    assert steam_crawl.scheduler_decision(enabled=False, running=True, in_window=True) == "stop"
    assert steam_crawl.scheduler_decision(enabled=True, running=False, in_window=True) == "start"
    assert steam_crawl.scheduler_decision(enabled=True, running=False, in_window=True,
                                          cooldown_ready=False) == "idle"
    assert steam_crawl.scheduler_decision(enabled=True, running=True, in_window=False) == "stop"
    assert steam_crawl.scheduler_decision(enabled=True, running=True, in_window=True) == "idle"


def test_steam_crawl_search_parses_gameq_with_injected_fetch():
    html = b"""<html><body>
      <a href="https://gameq.ir/counter-strike-2/">\xd8\xaf\xd8\xa7\xd9\x86\xd9\x84\xd9\x88\xd8\xaf \xd8\xa8\xd8\xa7\xd8\xb2\xdb\x8c Counter Strike 2</a>
      <a href="https://gameq.ir/some-other-game/">Some Other Game</a>
      <a href="https://gameq.ir/category/download/">Category</a>
    </body></html>"""
    calls = []

    def fake_fetch(url):
        calls.append(url)
        return html, "text/html; charset=utf-8", url

    result = steam_crawl.search_iranian_sites("Counter-Strike 2", fetch_page=fake_fetch)
    assert calls and "gameq.ir" in calls[0] and "Counter" in calls[0]
    match = result["match"]
    assert match and match["url"] == "https://gameq.ir/counter-strike-2/"
    assert match["site_key"] == "gameq" and match["score"] >= 0.82
    assert result["sites"][0]["ok"] and result["sites"][0]["count"] >= 1
    # Another site can be appended to the list without touching the search code.
    other = {"key": "other", "name": "Other", "base_url": "https://other.example",
             "search_template": "https://other.example/find?q={query}"}
    seen = []
    missing = steam_crawl.find_match("Counter-Strike 2", sites=[other],
                                     fetch_page=lambda url: (seen.append(url) or (b"", "", url)))
    assert missing is None and seen and "other.example" in seen[0]
    # A site that fails does not raise; the error is reported.
    def broken(url):
        raise RuntimeError("down")
    failed = steam_crawl.search_iranian_sites("Counter-Strike 2", fetch_page=broken)
    assert failed["match"] is None and failed["errors"]


def test_routes_migration_models_and_pages_exist():
    account = (ROOT / "app/api/account.py").read_text(encoding="utf-8")
    assert '@router.get("/appearance")' in account
    assert '@router.patch("/appearance")' in account
    assert '@router.post("/appearance/image")' in account
    assert "profiles.normalize_user_appearance" in account
    groups = (ROOT / "app/api/groups.py").read_text(encoding="utf-8")
    for needle in ('@router.get("/groups/{group_id}")',
                   '@router.patch("/upload-groups/{group_id}/appearance")',
                   '@router.post("/upload-groups/{group_id}/image")'):
        assert needle in groups, needle
    downloads = (ROOT / "app/api/downloads.py").read_text(encoding="utf-8")
    for needle in ('"pinned_games"', '"bio": appearance.get("bio")', '"banner": appearance.get("banner")'):
        assert needle in downloads, needle
    crawler = (ROOT / "app/api/steam_crawler.py").read_text(encoding="utf-8")
    for needle in ('/status', '/settings', '/run', '/stop', "SteamCrawlerSettings", "SteamCrawlerRun",
                   "scheduler_tick", "admin.steam_crawler"):
        assert needle in crawler, needle
    main = (ROOT / "app/main.py").read_text(encoding="utf-8")
    assert "steam_crawler.router" in main and "steam_crawler.start_scheduler()" in main
    models = (ROOT / "app/models/models.py").read_text(encoding="utf-8")
    for needle in ("profile_appearance", "steam_crawler_settings", "steam_crawler_runs"):
        assert needle in models, needle
    migration = (ROOT / "alembic/versions/0073_profiles_and_steam_crawler.py").read_text(encoding="utf-8")
    assert 'revision = "0073_profiles_and_steam_crawler"' in migration
    assert 'down_revision = "0072_steam_sync_and_groups"' in migration
    assert "steam_crawler_settings" in migration and "profile_appearance" in migration
    if FRONT.exists():
        assert (FRONT / "src/routes/group/[id]/+page.svelte").exists()
        assert (FRONT / "src/routes/group/[id]/+page.ts").exists()
        account_page = (FRONT / "src/routes/account/+page.svelte").read_text(encoding="utf-8")
        assert "saveAppearance" in account_page and "uploadAppearanceImage" in account_page
        member_page = (FRONT / "src/routes/member/[public_id]/+page.svelte").read_text(encoding="utf-8")
        assert "pinned_games" in member_page and "banner" in member_page
        admin_downloads = (FRONT / "src/routes/admin/downloads/+page.svelte").read_text(encoding="utf-8")
        assert "steam-crawler" in admin_downloads and "runCrawlerOnce" in admin_downloads


def test_alembic_single_head_0073():
    versions = ROOT / "alembic" / "versions"
    revisions: dict[str, str | None] = {}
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
