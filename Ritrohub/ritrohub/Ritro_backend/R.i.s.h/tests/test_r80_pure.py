"""Pure tests for release 80 (no database, no network, no pytest required).

Covers the source-page promo extractor and its cache/negative path, plus the release 80
site-content defaults and validators read as source (import is unavailable here because
the installed SQLAlchemy is 1.4 while the app targets 2.x).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services import source_promo  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def test_extract_promo_image_prefers_og_then_twitter_then_banner_img():
    page = '''<html><head>
      <meta property="og:image" content="https://cdn.example.org/promo.webp" />
      <meta name="twitter:image" content="https://cdn.example.org/tw.png" />
      </head><body><img src="/banner-hero.jpg"></body></html>'''
    assert source_promo.extract_promo_image(page, "https://source.example.org/post/1") == "https://cdn.example.org/promo.webp"
    twitter = '<meta name="twitter:image" content="/img/card.png">'
    assert source_promo.extract_promo_image(twitter, "https://source.example.org/a") == "https://source.example.org/img/card.png"
    banner = '<img class="post" src="/x/thumb.jpg"><img src="/x/promo-banner.jpg">'
    assert source_promo.extract_promo_image(banner, "https://source.example.org/a") == "https://source.example.org/x/promo-banner.jpg"
    plain = '<img src="/x/only.jpg">'
    assert source_promo.extract_promo_image(plain, "https://source.example.org/a") == "https://source.example.org/x/only.jpg"
    assert source_promo.extract_promo_image("", "https://source.example.org/") == ""
    assert source_promo.extract_promo_image('<img src="data:image/png;base64,xx">', "https://x.test/") == ""


def test_public_promo_caches_result_and_hides_when_nothing_usable():
    source_promo.clear_cache()
    calls = {"html": 0, "img": 0}

    def fake_html(url):
        calls["html"] += 1
        return '<meta property="og:image" content="https://cdn.example.org/big.png">'

    def fake_img(url):
        calls["img"] += 1
        assert url == "https://cdn.example.org/big.png"
        return "/data/uploads/promos/abc.webp"

    first = source_promo.public_promo("https://source.example.org/post", fetch_html=fake_html,
                                      download=fake_img, now=1000)
    second = source_promo.public_promo("https://source.example.org/post", fetch_html=fake_html,
                                       download=fake_img, now=1100)
    assert first == {"image": "/data/uploads/promos/abc.webp", "url": "https://source.example.org/post", "label": "تبلیغ"}
    assert second == first
    assert calls == {"html": 1, "img": 1}

    broken = source_promo.public_promo("https://source.example.org/empty",
                                       fetch_html=lambda url: "<html></html>",
                                       download=lambda url: "/data/uploads/promos/never.webp", now=1000)
    assert broken is None
    assert source_promo.public_promo("not a url") is None


def test_site_content_declares_accent_and_no_manual_hero():
    text = (ROOT / "app/api/site_content.py").read_text(encoding="utf-8")
    assert '"accent": "#EAEAEA"' in text
    # Release 88: the manual hero pin is gone; old stored pins are dropped.
    assert '"hero": {"listing_id": None}' not in text
    assert 'value.pop("hero", None)' in text
    assert '"gatto": {' not in text
    assert "GATTO_BLOCK_TYPES" not in text
    assert "appearance[" + '"accent"' + "]" in text


def test_feed_caps_home_rows_at_eight_with_top_picks():
    text = (ROOT / "app/services/feed.py").read_text(encoding="utf-8")
    assert "MAX_HOME_ROWS = 8" in text
    # Release 101: the single hero is replaced by the «بازی‌های برتر» top-picks list.
    assert '"top_picks": top_picks' in text
    assert "SiteContentVersion" not in text
    assert "_top_order()" in text
    order = ["steam_popular", "steam_top_sellers", "steam_new_releases", "top_games", "top_mods", "localizations", "own", "tools"]
    positions = [text.index(f'_add("{name}"') for name in order]
    assert positions == sorted(positions), positions
