"""Pure tests for scripts/match_par30_steam.py (Par30Games -> Steam title matcher).

No network, no database, no pytest required: run ``python tests/test_par30_match_pure.py``.
Covers the title clean-up («دانلود بازی X برای کامپیوتر» -> «X»), Persian digit and
camelCase normalisation, token/difflib scoring, the candidate picker with its 85 threshold
and token-match rule, the listing-page anchor parser, and a full run() pass with injected
fake fetchers that writes the JSON map.
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "match_par30_steam.py"


def _load():
    spec = importlib.util.spec_from_file_location("match_par30_steam", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


m = _load()


def test_digits_and_normalisation():
    assert m.normalize_digits("نسخه ۲") == "نسخه 2"
    assert m.normalize_digits("بازي ٣") == "بازی 3"
    assert m.normalize_title("Counter-Strike 2") == "counter strike 2"
    assert m.normalize_title("Plants vs. Zombies") == "plants vs zombies"
    assert m.normalize_title("RaymanLegends") == "rayman legends"
    assert m.normalize_title("REANIMAL") == "reanimal"
    assert m.normalize_title("TheLastOfUs") == "the last of us"
    assert m.normalize_title("بازی‌های کم‌حجم") == "بازی های کم حجم"


def test_extract_game_title_strips_site_wrappers():
    cases = {
        "دانلود بازی Rayman Legends Retold برای کامپیوتر": "Rayman Legends Retold",
        "دانلود بازی Apartment 327 برای PC": "Apartment 327",
        "دانلود بک آپ بازی Counter-Strike 2 برای PC": "Counter-Strike 2",
        "دانلود بازی WARSHIFT 2 برای PC": "WARSHIFT 2",
        "دانلود بازی Plants vs Zombies Replanted برای کامپیوتر": "Plants vs Zombies Replanted",
        "دانلود بازی Little Nightmares III برای کامپیوتر": "Little Nightmares III",
        "دانلود بازی Hollow Knight برای کامپیوتر": "Hollow Knight",
        "دانلود بازی Hyss برای PC": "Hyss",
        "دانلود بازی Solarpunk برای PC": "Solarpunk",
        "دانلود بازی PC Building Simulator برای کامپیوتر": "PC Building Simulator",
        "دانلود بازی Solarpunk کامپیوتر + آپدیت 1.4.2 نسخه TENOKE": "Solarpunk",
        "دانلود بازی Hollow Knight (آپدیت 1.2) برای PC": "Hollow Knight",
        "دانلود بازی جنگ و صلح برای کامپیوتر": "جنگ و صلح",
    }
    for raw, expected in cases.items():
        assert m.extract_game_title(raw) == expected, (raw, m.extract_game_title(raw))


def test_score_match_exact_and_edition_variants():
    assert m.score_match("دانلود بازی Hollow Knight برای کامپیوتر", "Hollow Knight") == 100
    assert m.score_match("دانلود بازی REANIMAL برای کامپیوتر", "Reanimal") == 100
    assert m.score_match("دانلود بازی Counter Strike 2 برای PC", "Counter-Strike 2") == 100
    # Persian digits in the site title
    assert m.score_match("دانلود بازی Portal ۲", "Portal 2") == 100
    # Extra edition words on the site side still count as the same game
    assert m.score_match("دانلود بازی Hollow Knight نسخه Deluxe برای PC",
                         "Hollow Knight") >= 95
    assert m.score_match("Hollow Knight Definitive Edition", "Hollow Knight") >= 95


def test_score_match_rejects_lookalikes_and_sequels():
    assert m.score_match("دانلود بازی Plants vs Zombies Replanted برای کامپیوتر",
                         "Plants vs. Zombies: Game of the Year") < 85
    assert m.score_match("دانلود بازی WARSHIFT 2 برای PC", "WARSHIFT") < 85
    assert m.score_match("دانلود بازی Little Nightmares III برای کامپیوتر",
                         "Little Nightmares") < 85
    assert m.score_match("دانلود بازی Rayman Legends Retold برای کامپیوتر",
                         "Rayman Legends") < 85
    assert m.score_match("دانلود بازی Hyss برای PC", "Hades") < 40
    # A longer Steam name that merely contains the site name gets no containment bonus
    assert m.score_match("دانلود بازی Hollow Knight برای کامپیوتر",
                         "Hollow Knight: Silksong") < 85
    # Different game, no shared token -> zero
    assert m.score_match("Hollow Knight", "Hades") == 0


def test_has_token_match_requires_a_real_shared_token():
    assert m.has_token_match("دانلود بازی Hollow Knight برای PC", "Hollow Knight")
    assert m.has_token_match("دانلود بازی Portal 2 برای PC", "Portal 2")
    assert m.has_token_match("Portal", "The Portal")
    assert not m.has_token_match("Hyss", "Hades")
    # «the» alone is a stopword and must never count as a token match
    assert not m.has_token_match("The", "The Room")


def test_pick_best_threshold_and_token_rule():
    items = [
        {"id": 100, "name": "Hollow Knight: Silksong", "type": "app"},
        {"id": 367520, "name": "Hollow Knight", "type": "app"},
        {"id": 500, "name": "Hollow Knight Soundtrack", "type": "music"},
    ]
    best = m.pick_best("دانلود بازی Hollow Knight برای کامپیوتر", items, 85)
    assert best == {"appid": 367520, "steam_name": "Hollow Knight", "score": 100}
    # Below threshold -> nothing
    assert m.pick_best("دانلود بازی Rayman Legends Retold برای کامپیوتر",
                       [{"id": 10, "name": "Rayman Legends", "type": "app"}], 85) is None
    # Non-app candidates and soundtracks are ignored
    assert m.pick_best("Hollow Knight", [{"id": 500, "name": "Hollow Knight",
                                          "type": "music"}], 85) is None
    assert m.pick_best("Hollow Knight", [
        {"id": 598190, "name": "Hollow Knight - Official Soundtrack", "type": "app"},
        {"id": 3928720, "name": "Hollow Knight: Silksong - Official Soundtrack",
         "type": "app"},
    ], 85) is None
    # Empty / bad input is harmless
    assert m.pick_best("Hollow Knight", [], 85) is None
    assert m.pick_best("Hollow Knight", [{"id": "x", "name": "Hollow Knight"}], 85) is None


def test_parse_post_links_from_listing_html():
    html = """
    <html><body>
      <a href="https://par30games.net/pc/">دانلود بازی</a>
      <a href="/adv/">پارسی گیم</a>
      <div class="post">
        <a href="https://par30games.net/486344/download-rayman-legends-retold-for-pc/"
           title="دانلود بازی Rayman Legends Retold برای کامپیوتر">
          <img src="x.jpg" alt="">
        </a>
        <h2><a href="https://par30games.net/486344/download-rayman-legends-retold-for-pc/">
          دانلود بازی Rayman Legends Retold برای کامپیوتر</a></h2>
      </div>
      <a href="https://par30games.net/496219/download-apartment-327-for-pc/">
        دانلود بازی Apartment 327 برای PC</a>
      <a href="https://par30games.net/category/pc/">دسته</a>
      <a href="https://example.com/123/other/">بیرونی</a>
    </body></html>
    """
    posts = m.parse_post_links(html, "https://par30games.net/pc/compact/")
    assert [p["url"] for p in posts] == [
        "https://par30games.net/486344/download-rayman-legends-retold-for-pc/",
        "https://par30games.net/496219/download-apartment-327-for-pc/",
    ], posts
    assert posts[0]["title"] == "دانلود بازی Rayman Legends Retold برای کامپیوتر"
    assert posts[1]["title"] == "دانلود بازی Apartment 327 برای PC"
    # Relative post links resolve against the listing page
    rel = m.parse_post_links('<a href="/55/some-game/">دانلود بازی Some Game</a>',
                             "https://par30games.net/pc/compact/")
    assert rel == [{"title": "دانلود بازی Some Game",
                    "url": "https://par30games.net/55/some-game/"}]


def test_page_url_builds_pagination():
    assert m.page_url("https://par30games.net/pc/compact/", 1) == \
        "https://par30games.net/pc/compact/"
    assert m.page_url("https://par30games.net/pc/compact", 2) == \
        "https://par30games.net/pc/compact/page/2/"


def test_run_writes_json_map_with_injected_fetchers(tmp_path):
    listing = """
    <a href="https://par30games.net/1/hollow-knight/">دانلود بازی Hollow Knight برای کامپیوتر</a>
    <a href="https://par30games.net/2/mystery-game/">دانلود بازی Mystery Game برای PC</a>
    """
    calls = {"detail": []}

    def fake_get(url, params=None, timeout=20):
        assert url == "https://par30games.net/pc/compact/"
        return listing.encode("utf-8")

    def fake_search(term):
        if term == "Hollow Knight":
            return [{"id": 367520, "name": "Hollow Knight", "type": "app"}]
        return [{"id": 999, "name": "Totally Other", "type": "app"}]

    def fake_details(appid):
        calls["detail"].append(appid)
        assert appid == 367520
        return {"name": "Hollow Knight", "shots": 7}

    out = tmp_path / "map.json"
    payload = m.run(["https://par30games.net/pc/compact/"], limit=10, out_path=out,
                    delay=0, fetch=fake_search, details_fetch=fake_details, get=fake_get)
    assert payload["count"] == 1
    assert payload["matches"] == [{
        "title": "Hollow Knight",
        "url": "https://par30games.net/1/hollow-knight/",
        "appid": 367520,
        "steam_name": "Hollow Knight",
        "score": 100,
        "shots": 7,
    }]
    assert [u["title"] for u in payload["unmatched"]] == ["Mystery Game"]
    assert calls["detail"] == [367520]
    saved = json.loads(out.read_text(encoding="utf-8"))
    assert saved["count"] == 1
    assert saved["matches"][0]["appid"] == 367520
    assert saved["threshold"] == 85
    assert saved["sources"] == ["https://par30games.net/pc/compact/"]


def test_run_skips_match_when_details_cannot_verify(tmp_path):
    listing = ('<a href="https://par30games.net/1/hollow-knight/">'
               'دانلود بازی Hollow Knight برای کامپیوتر</a>')

    def fake_get(url, params=None, timeout=20):
        return listing.encode("utf-8")

    def fake_search(term):
        return [{"id": 367520, "name": "Hollow Knight", "type": "app"}]

    payload = m.run(["https://par30games.net/pc/compact/"], limit=10, out_path=None,
                    delay=0, fetch=fake_search, details_fetch=lambda appid: None,
                    get=fake_get)
    assert payload["count"] == 0
    assert payload["matches"] == []
    assert payload["unmatched"][0]["title"] == "Hollow Knight"

    # --no-details keeps the search hit with shots=null
    payload = m.run(["https://par30games.net/pc/compact/"], limit=10, out_path=None,
                    delay=0, details=False, fetch=fake_search, get=fake_get)
    assert payload["count"] == 1
    assert payload["matches"][0]["shots"] is None


if __name__ == "__main__":
    failures = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                if fn.__code__.co_argcount == 1:
                    import tempfile
                    with tempfile.TemporaryDirectory() as td:
                        fn(Path(td))
                else:
                    fn()
                print(f"ok   {name}")
            except AssertionError as exc:
                failures += 1
                print(f"FAIL {name}: {exc}")
    sys.exit(1 if failures else 0)
