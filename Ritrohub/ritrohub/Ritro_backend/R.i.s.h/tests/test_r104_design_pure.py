"""Pure checks for release 104: the design clean-up and page merges.

No database, no network, no pytest needed: run ``python tests/test_r104_design_pure.py``.
The checks are source-level facts about the frontend tree and the download filter.
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parents[1]
FRONT = REPO / "RitroHUB.ir" / "frontend"
SRC = FRONT / "src"
COMP = SRC / "lib" / "components"
ROUTES = SRC / "routes"


def test_dead_components_and_merged_routes_are_gone():
    for name in ("ListingRow.svelte", "ListingCard.svelte", "ListingTile.svelte",
                 "RitroBar.svelte", "SupportersBox.svelte", "PxIcon.svelte",
                 "StarToggle.svelte", "CatalogGrid.svelte", "ModMosaic.svelte"):
        assert not (COMP / name).exists(), name
    for route in ("search", "games", "mods", "localizations", "tools", "company",
                  "weblog", "terms", "contact", "feedback", "upload", "community",
                  "admin/community", "admin/drafts", "admin/companies", "admin/groups",
                  "admin/media", "admin/reports", "admin/feedback", "admin/support"):
        route_dir = ROUTES / route
        if route_dir.exists():
            leaves = [p for p in route_dir.rglob("*") if p.is_file()]
            assert not leaves, (route, leaves)


def test_redirects_cover_removed_routes():
    hooks = (SRC / "hooks.server.ts").read_text(encoding="utf-8")
    for needle in ("'/search': '/downloads'", "'/games': '/downloads?kind=game'",
                   "'/mods': '/downloads?kind=mod'", "'/localizations': '/downloads?kind=localization'",
                   "'/tools': '/downloads?kind=tool'", "'/weblog': '/guides'",
                   "'/terms': '/rules#terms'", "'/contact': '/support'",
                   "'/feedback': '/support'", "'/upload': '/submit?tab=upload'",
                   "'/community': '/downloads'", "'/admin/community': '/admin'",
                   "'/admin/drafts': '/admin/downloads?status=draft'",
                   "'/admin/reports': '/admin/inbox?tab=reports'",
                   "status: 301", "/company/", "/weblog/"):
        assert needle in hooks, needle


def test_app_css_is_clean_and_has_the_scale():
    css = (SRC / "app.css").read_text(encoding="utf-8")
    assert "!important" not in css
    assert css.count("--fs-body:") == 2
    assert "--r-s" not in css and "--dl-r" not in css and "--dl-noise" not in css
    for token in ("--paper:#000", "--surface-2:#0b0b0b", "--surface-3:#121212",
                  "--accent:#EAEAEA", "--ink:#fff", "--text:#c9c9c9",
                  "--content:1240px", "--header-h:56px", ".ptile-media", ".lrow"):
        assert token in css, token
    assert "aspect-ratio:2/3" in css
    assert "grid-template-columns:repeat(4,minmax(0,1fr))" in css
    assert "grid-template-columns:repeat(2,minmax(0,1fr))" in css


def test_components_have_no_hex_or_important():
    for path in list(COMP.glob("*.svelte")) + list(COMP.glob("admin/*.svelte")):
        text = path.read_text(encoding="utf-8")
        assert "!important" not in text, path.name
        if "<style" in text:
            style = text[text.index("<style"):]
            assert not re.search(r"#[0-9a-fA-F]{3,6}\b", style), path.name


def test_one_card_component_family():
    tile = (COMP / "PortraitTile.svelte").read_text(encoding="utf-8")
    row = (COMP / "ListRow.svelte").read_text(encoding="utf-8")
    top = (COMP / "TopPicks.svelte").read_text(encoding="utf-8")
    home = (COMP / "HomeRow.svelte").read_text(encoding="utf-8")
    steam = (COMP / "SteamList.svelte").read_text(encoding="utf-8")
    assert "محتوای +۱۸" in tile and "محتوای +۱۸" in row
    assert "<PortraitTile" in top and "<PortraitTile" in home
    assert "import ListRow" in steam
    assert "slice(0, 8)" in top


def test_shell_is_single_source():
    header = (COMP / "SiteHeader.svelte").read_text(encoding="utf-8")
    dock = (COMP / "Dock.svelte").read_text(encoding="utf-8")
    footer = (COMP / "SiteFooter.svelte").read_text(encoding="utf-8")
    assert "header-nav" not in header and "drawer" not in header
    assert "کلاس" not in header
    assert "/downloads?focus=search" in dock and "community" not in dock
    assert dock.count("TILES: Tile[]") == 1
    assert 'href="/admin"' not in footer
    assert "src=\"/assets/icons/pixel/bale.png\"" in footer
    assert "src=\"/assets/icons/pixel/bot.png\"" in footer


def test_merged_pages_take_their_new_shape():
    support = (ROUTES / "support" / "+page.svelte").read_text(encoding="utf-8")
    assert "/api/feedback" in support and "/api/support/tickets" in support
    assert "broken_link" in support and "selected.ticket" in support
    guides = (ROUTES / "guides" / "+page.svelte").read_text(encoding="utf-8")
    assert "from '$lib/weblog'" in guides and "type=notes" in guides
    guide_load = (ROUTES / "guides" / "[slug]" / "+page.ts").read_text(encoding="utf-8")
    assert "findNote" in guide_load
    rules = (ROUTES / "rules" / "+page.svelte").read_text(encoding="utf-8")
    assert 'id="terms"' in rules and "TERMS_FA" in rules
    submit = (ROUTES / "submit" / "+page.svelte").read_text(encoding="utf-8")
    assert "UploadPanel" in submit and "tab === 'upload'" in submit
    bot = (ROUTES / "bot" / "+page.svelte").read_text(encoding="utf-8")
    assert bot.count('class="btn"') == 1 and bot.count("باز کردن بات") == 1
    account = (ROUTES / "account" / "+page.svelte").read_text(encoding="utf-8")
    assert "setShowAdult" not in account
    for tab in ("'library'", "'profile'", "'security'"):
        assert tab in account


def test_admin_sections_and_inbox():
    nav = (SRC / "lib" / "admin" / "nav.ts").read_text(encoding="utf-8")
    for key in ("'home'", "'downloads'", "'publish'", "'tags'", "'bot-files'",
                "'submissions'", "'inbox'", "'users'", "'sources'", "'analytics'",
                "'identity'", "'owner'"):
        assert key in nav, key
    assert "'/admin/inbox'" in nav
    inbox = (ROUTES / "admin" / "inbox" / "+page.svelte").read_text(encoding="utf-8")
    for panel in ("ReportsPanel", "FeedbackPanel", "SupportPanel"):
        assert (COMP / "admin" / f"{panel}.svelte").is_file(), panel
        assert panel in inbox
    for page in ("users", "sources", "identity", "downloads"):
        text = (ROUTES / "admin" / page / "+page.svelte").read_text(encoding="utf-8")
        assert "admin-tabs" in text, page


def test_backend_company_filter_and_seo_surface():
    downloads = (ROOT / "app/api/downloads.py").read_text(encoding="utf-8")
    assert "company: str = \"\"" in downloads
    assert 'wanted_company = (company or "").strip()' in downloads
    assert 'DownloadListing.company_id == int(linked_company.id)' in downloads
    assert '"company": wanted_company' in downloads
    sitemap = (SRC / "routes" / "sitemap.xml" / "+server.ts").read_text(encoding="utf-8")
    assert "add('/games'" not in sitemap and "add('/weblog'" not in sitemap
    robots = (SRC / "routes" / "robots.txt" / "+server.ts").read_text(encoding="utf-8")
    assert "Disallow: /search" not in robots


def test_release_notes_and_persian_rule():
    changes = (ROOT.parents[2] / "CHANGES-R104-FA.md").read_text(encoding="utf-8")
    assert "\u200c" not in changes
    assert "دستاورد" in changes


if __name__ == "__main__":
    tests = [value for name, value in sorted(globals().items()) if name.startswith("test_") and callable(value)]
    for fn in tests:
        fn()
        print("ok", fn.__name__)
