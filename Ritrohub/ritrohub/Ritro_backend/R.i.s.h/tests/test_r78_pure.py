"""Pure tests for release 78 (no database, no network, no pytest required).

Run with the small loader used in this environment: every top-level ``test_*`` function
is called in order. Covers Pro accounts/appearance, the box.ritrohub.ir storage path
helper, the link crawler parser, and the gate block policy (24h first, permanent second).
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import settings  # noqa: E402
from app.services import download_gate as gate  # noqa: E402
from app.services import gate_block  # noqa: E402
from app.services import link_import  # noqa: E402
from app.services import pro  # noqa: E402


def _with_settings(**changes):
    class _Ctx:
        def __enter__(self):
            self.old = {key: getattr(settings, key) for key in changes}
            for key, value in changes.items():
                setattr(settings, key, value)
            return self

        def __exit__(self, *exc):
            for key, value in self.old.items():
                setattr(settings, key, value)
            return False
    return _Ctx()


def test_pro_flag_and_expiry():
    from datetime import datetime, timedelta, timezone
    now = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)
    plain = SimpleNamespace(is_pro=False, pro_expires_at=None)
    assert pro.is_pro(plain, now) is False
    forever = SimpleNamespace(is_pro=True, pro_expires_at=None)
    assert pro.is_pro(forever, now) is True
    later = SimpleNamespace(is_pro=True, pro_expires_at=now + timedelta(days=1))
    assert pro.is_pro(later, now) is True
    expired = SimpleNamespace(is_pro=True, pro_expires_at=now - timedelta(seconds=1))
    assert pro.is_pro(expired, now) is False
    parsed = pro.clean_pro_expiry("2027-01-20")
    assert parsed is not None and parsed.year == 2027 and parsed.month == 1
    assert pro.clean_pro_expiry("") is None
    try:
        pro.clean_pro_expiry("not-a-date")
    except ValueError:
        pass
    else:
        raise AssertionError("bad date accepted")


def test_pro_appearance_validation_and_public_shape():
    assert pro.normalize_appearance(None) is None
    assert pro.normalize_appearance({"hide_logo": False, "accent": "", "background": "",
                                     "background_image": ""}) is None
    cleaned = pro.normalize_appearance({
        "hide_logo": True, "accent": "#abab7c", "background": "#0b0b0b",
        "background_image": "/data/uploads/listings/a.webp",
    })
    assert cleaned == {"hide_logo": True, "accent": "#ABAB7C", "background": "#0b0b0b",
                       "background_image": "/data/uploads/listings/a.webp"}
    for bad in ({"accent": "#00ff00"}, {"background": "#ffffff"},
                {"background_image": "/etc/passwd"}, {"background_image": "../x.png"}):
        try:
            pro.normalize_appearance(bad)
        except ValueError:
            continue
        raise AssertionError(f"appearance should have been refused: {bad}")
    assert pro.public_appearance({"accent": "bogus", "hide_logo": True}) == {"hide_logo": True}


def test_storage_path_mapping_and_signed_url():
    path = gate.storage_public_path(kind="localization", title="Deadlock", version="v13")
    assert path == "Download/Localization/deadlock/v13", path
    mod_path = gate.storage_public_path(kind="mod", title="Some Mod", version="",
                                        filename="pack.zip", game_title="Deadlock")
    assert mod_path == "Download/Mod/deadlock/pack.zip", mod_path
    game_path = gate.storage_path_for_listing(
        SimpleNamespace(kind="game", title="Hollow Knight", version="1.2"))
    assert game_path == "Download/Game/hollow-knight/1.2", game_path
    with _with_settings(secret_key="test-secret-key-for-78-000000000000",
                        download_base_url="https://box.ritrohub.ir/",
                        download_token_ttl_seconds=300):
        url = gate.remote_signed_url("downloads/a.zip", now=1000, path=path)
        assert url.startswith("https://box.ritrohub.ir/Download/Localization/deadlock/v13?exp=1300&sig=")
        old = gate.remote_signed_url("downloads/a.zip", now=1000)
        assert old.startswith("https://box.ritrohub.ir/downloads/a.zip?exp=1300&sig=")
    with _with_settings(download_base_url=""):
        assert gate.remote_signed_url("downloads/a.zip", path=path) == ""


def test_link_import_parse_html_tolerates_partial_pages():
    page = b"""<!doctype html><html><head><title>Test Game | Site</title>
      <meta property="og:title" content="Test Game">
      <meta property="og:description" content="A short summary">
      <meta property="og:image" content="/img/cover.jpg">
      <meta name="keywords" content="Action, RPG, Action">
      </head><body><h1>Test Game</h1><p>First paragraph of the game page.</p>
      <p>Second paragraph.</p><script>var hidden = 1;</script></body></html>"""
    parsed = link_import.parse_html(page, "text/html; charset=utf-8", "https://example.org/game/1")
    assert parsed["title"] == "Test Game"
    assert parsed["summary"] == "A short summary"
    assert parsed["image"] == "https://example.org/img/cover.jpg"
    assert parsed["tags"] == ["Action", "RPG"]
    assert "First paragraph" in parsed["body"] and "hidden" not in parsed["body"]
    empty = link_import.parse_html(b"<html><body></body></html>", "text/html", "https://example.org/")
    assert "عنوان" in empty["unread"] and "کاور" in empty["unread"]
    result = link_import.read_link(
        "https://example.org/game/1", get=lambda url: (page, "text/html", url))
    assert result["ok"] and result["source"] == "generic"
    assert result["title"] == "Test Game"


def test_link_import_recognizes_iranian_download_pages():
    assert link_import.looks_iranian_download("https://example.ir/game/1") is True
    assert link_import.looks_iranian_download("https://p30download.com/fa/entry/1") is True
    assert link_import.looks_iranian_download("https://store.steampowered.com/app/570", "Dota 2", "") is False
    assert link_import.looks_iranian_download(
        "https://example.org/game", "بازی", "این صفحه دانلود بازی است.") is True


def test_link_import_steam_branch_uses_injected_services():
    lookup = lambda url: {
        "ok": True, "appid": 570, "store_url": "https://store.steampowered.com/app/570/",
        "name": "Dota 2", "summary": "MOBA", "description": "MOBA game", "body": "A long body",
        "genres": ["Action", "Strategy"], "requirements_min": "", "requirements_recommended": "",
    }
    cover = lambda appid, data: {"ok": True, "cover_url": "/data/uploads/listings/x.webp"}
    result = link_import.read_link("https://store.steampowered.com/app/570/",
                                   steam_lookup=lookup, steam_cover=cover)
    assert result["source"] == "steam" and result["image_local"] is True
    assert result["tags"] == ["Action", "Strategy"]
    assert result["unread"] == []


def test_gate_block_first_hit_temporary_second_permanent():
    with tempfile.TemporaryDirectory() as tmp:
        state_path = Path(tmp) / "state.json"
        conf_path = Path(tmp) / "blocked-ips.conf"
        first = gate_block.register_decoy_hit(
            "203.0.113.9", state_path=state_path, conf_path=conf_path,
            now=1_000_000, reload=False)
        assert first["action"] == "temporary" and first["strikes"] == 1
        conf = conf_path.read_text(encoding="utf-8")
        assert "deny 203.0.113.9;" in conf
        # After the 24h window the deny line disappears, but the strike is remembered.
        swept = gate_block.sweep(state_path=state_path, conf_path=conf_path,
                                 now=1_000_000 + gate_block.TEMP_BLOCK_SECONDS + 1, reload=False)
        assert swept["active"] == 0
        assert "deny 203.0.113.9;" not in conf_path.read_text(encoding="utf-8")
        second = gate_block.register_decoy_hit(
            "203.0.113.9", state_path=state_path, conf_path=conf_path,
            now=1_000_000 + gate_block.TEMP_BLOCK_SECONDS + 2, reload=False)
        assert second["action"] == "permanent" and second["permanent"] is True
        assert "deny 203.0.113.9;" in conf_path.read_text(encoding="utf-8")
        # Another IP still gets its own first temporary block.
        other = gate_block.register_decoy_hit(
            "198.51.100.7", state_path=state_path, conf_path=conf_path,
            now=1_000_000 + 90, reload=False)
        assert other["action"] == "temporary"
        assert "deny 198.51.100.7;" in conf_path.read_text(encoding="utf-8")


def test_gate_normalize_ip_and_client_ip():
    assert gate_block.normalize_ip("1.2.3.4, 5.6.7.8") == "1.2.3.4"
    assert gate_block.normalize_ip("::1") == "::1"
    request = SimpleNamespace(headers={"x-real-ip": "203.0.113.5"}, client=SimpleNamespace(host="10.0.0.1"))
    assert gate_block.client_ip(request) == "203.0.113.5"
    try:
        gate_block.normalize_ip("not-an-ip")
    except ValueError:
        pass
    else:
        raise AssertionError("bad ip accepted")

def test_steam_match_title_and_gameq_parse():
    from app.services import steam_import as steam
    payload = b'{"total":1,"items":[{"id":570,"name":"Dota 2","type":"app"}]}'
    match = steam.match_title("Dota 2 Repack", get=lambda url: payload)
    assert match.get("appid") == 570, match
    no_match = steam.match_title("Completely Different Game", get=lambda url: payload)
    assert no_match == {}, no_match


def test_gameq_list_page_and_post_categories():
    listing = """<html><body>
      <a href="https://gameq.ir/category/download/download-game/page/2/">2</a>
      <a href="https://gameq.ir/category/download/download-game/">دسته</a>
      <a href="/some-game/"><img src="x.jpg"> Some Game</a>
      <a href="https://gameq.ir/another-game/">Another Game</a>
      <a href="https://gameq.ir/category/farsi-saz-game/">farsi</a>
    </body></html>""".encode("utf-8")
    out = link_import.gameq_list_page(listing, "text/html", "https://gameq.ir/category/download/download-game/")
    urls = [p["url"] for p in out["posts"]]
    assert "https://gameq.ir/some-game/" in urls
    assert "https://gameq.ir/another-game/" in urls
    assert all("/category/" not in u for u in urls)
    assert out["next"] == "https://gameq.ir/category/download/download-game/page/2/"
    post = """<html><head><title>Game X</title>
      <meta property="og:title" content="Game X">
      <meta property="og:description" content="Excerpt here">
      <meta property="og:image" content="https://gameq.ir/img/x.jpg">
      </head><body>
      <a href="https://gameq.ir/category/genre/action/" rel="category tag">اکشن</a>
      <a href="https://gameq.ir/tag/rpg/">نقش آفرینی</a>
      <p>Main body of the post.</p></body></html>""".encode("utf-8")
    fields = link_import.read_gameq_post(post, "text/html", "https://gameq.ir/game-x/")
    assert fields["title"] == "Game X" and fields["image"].endswith("/img/x.jpg")
    assert "اکشن" in fields["tags"] and "نقش آفرینی" in fields["tags"]
