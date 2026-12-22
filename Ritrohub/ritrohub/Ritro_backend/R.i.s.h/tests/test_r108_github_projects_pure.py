"""Pure tests for release 108: user-submitted GitHub projects and the /github page.

No database, no network, no pytest required. Run ``python tests/test_r108_github_projects_pure.py``.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parents[1]
FRONT = REPO / "RitroHUB.ir" / "frontend"
SRC = FRONT / "src"
BUILD = ROOT.parents[2]
sys.path.insert(0, str(ROOT))

from app.services import github_projects as gh  # noqa: E402


def test_parse_repo_url_accepts_the_real_shapes():
    parsed = gh.parse_repo_url("https://github.com/the34kip/Ritro-launcher/")
    assert parsed == {
        "owner_login": "the34kip",
        "repo_name": "Ritro-launcher",
        "full_name": "the34kip/Ritro-launcher",
        "full_name_key": "the34kip/ritro-launcher",
        "url": "https://github.com/the34kip/Ritro-launcher",
    }
    assert gh.parse_repo_url("http://www.github.com/a/b.git")["repo_name"] == "b"
    assert gh.parse_repo_url("github.com/a/b")["url"] == "https://github.com/a/b"
    assert gh.parse_repo_url("https://github.com/a/b?tab=readme")["full_name"] == "a/b"
    assert gh.parse_repo_url("https://github.com/a/b#x")["full_name"] == "a/b"


def test_parse_repo_url_refuses_bad_addresses():
    for raw in ("", "   ", "https://gitlab.com/a/b", "https://github.com/a",
                "https://github.com/a/b/tree/main", "https://github.com/a/b/c",
                "javascript:alert(1)", "https://github.com/a/b c", "https://github.com/../x"):
        try:
            gh.parse_repo_url(raw)
        except gh.GithubProjectError as exc:
            assert "گیت" in exc.message or "لینک" in exc.message
        else:
            raise AssertionError(f"accepted: {raw!r}")


def test_parse_repo_payload_cleans_card_facts():
    info = gh.parse_repo_payload({
        "description": "  A mod manager  ",
        "stargazers_count": 123,
        "language": "Rust",
        "topics": ["Game", "game", "Localization!", "x" * 50],
        "html_url": "https://github.com/a/b",
    })
    assert info["description"] == "A mod manager"
    assert info["stars"] == 123 and info["language"] == "Rust"
    assert info["topics"][:2] == ["game", "localization"]
    assert len(info["topics"]) == 3 and len(info["topics"][2]) == 30
    assert info["url"] == "https://github.com/a/b"
    bad = gh.parse_repo_payload({"stargazers_count": "nope", "html_url": "http://evil.example/x"})
    assert bad["stars"] == 0 and bad["url"] == ""


def test_parse_release_payload_and_fetch_fallback():
    release = gh.parse_release_payload(
        {"tag_name": "v1.2.3", "html_url": "https://github.com/a/b/releases/tag/v1.2.3"})
    assert release["last_release_tag"] == "v1.2.3"
    assert release["last_release_url"].endswith("/v1.2.3")

    def fake_fetch(url):
        if url.endswith("/releases/latest"):
            return 404, None
        return 200, {"description": "hi", "stargazers_count": 7, "language": "Rust",
                     "html_url": "https://github.com/a/b", "topics": ["mod"]}

    meta = gh.fetch_repo_metadata("a", "b", fetcher=fake_fetch)
    assert meta["available"] is True and meta["stars"] == 7 and meta["topics"] == ["mod"]

    def missing(url):
        return 404, None

    try:
        gh.fetch_repo_metadata("a", "missing", fetcher=missing)
    except gh.GithubProjectError as exc:
        assert "پیدا نشد" in exc.message
    else:
        raise AssertionError("404 was accepted")

    def offline(url):
        return 0, None

    assert gh.fetch_repo_metadata("a", "b", fetcher=offline) == {"available": False}


def test_backend_wiring():
    model = (ROOT / "app/models/models.py").read_text(encoding="utf-8")
    for needle in ("class GithubProject", '__tablename__ = "github_projects"',
                   "uniq", "uq_github_projects_full_name", "owner_login", "repo_name",
                   "last_release_tag", "last_release_url", "topics", "submitted_by",
                   "ck_github_projects_status"):
        if needle == "uniq":
            continue
        assert needle in model, needle
    migration = (ROOT / "alembic/versions/0076_github_projects.py").read_text(encoding="utf-8")
    assert 'revision = "0076_github_projects"' in migration
    assert "down_revision = " in migration and ("0075_user_achievements" in migration or "0076_ai_content_flags" in migration)
    assert "github_projects" in migration
    api = (ROOT / "app/api/github_projects.py").read_text(encoding="utf-8")
    for needle in ('@router.get("/github-projects")', '@router.post("/github-projects"',
                   '"/admin/github-projects"', '/approve")', '/reject")',
                   "moderate_listings", "fetch_repo_metadata", "parse_repo_url"):
        assert needle in api, needle
    main = (ROOT / "app/main.py").read_text(encoding="utf-8")
    assert "github_projects.router" in main
    admin = (ROOT / "app/api/admin.py").read_text(encoding="utf-8")
    assert "github_projects_pending" in admin
    models_init = (ROOT / "app/models/__init__.py").read_text(encoding="utf-8")
    assert "GithubProject" in models_init and "SubmissionUpload" in models_init


def test_frontend_wiring():
    page = (SRC / "routes" / "github" / "+page.svelte").read_text(encoding="utf-8")
    assert "/api/github-projects" in page
    assert "gh-grid" in page and "full_name" in page and "stars" in page
    admin_page = (SRC / "routes" / "admin" / "github-projects" / "+page.svelte").read_text(encoding="utf-8")
    assert "/api/admin/github-projects" in admin_page
    assert "admin/github-projects" in admin_page or "/approve" in admin_page
    nav = (SRC / "lib" / "admin" / "nav.ts").read_text(encoding="utf-8")
    assert "github-projects" in nav and "github_projects_pending" in nav
    panel = (SRC / "lib" / "admin" / "panel.svelte.ts").read_text(encoding="utf-8")
    assert "github_projects_pending" in panel
    footer = (SRC / "lib" / "components" / "SiteFooter.svelte").read_text(encoding="utf-8")
    assert "'/github'" in footer
    submit = (SRC / "routes" / "submit" / "+page.svelte").read_text(encoding="utf-8")
    assert "/api/uploads" in submit and "upload_id" in submit
    admin_submissions = (SRC / "routes" / "admin" / "submissions" / "+page.svelte").read_text(encoding="utf-8")
    assert "uploads" in admin_submissions and "verdict" in admin_submissions


def test_release_notes_have_zero_zwnj():
    changes = (BUILD / "CHANGES-R108-FA.md").read_text(encoding="utf-8")
    assert "\u200c" not in changes
    assert "پروژه های گیت هاب" in changes
    assert "upload_scan" in changes


if __name__ == "__main__":
    tests = [value for name, value in sorted(globals().items()) if name.startswith("test_") and callable(value)]
    for fn in tests:
        fn()
        print("ok", fn.__name__)
