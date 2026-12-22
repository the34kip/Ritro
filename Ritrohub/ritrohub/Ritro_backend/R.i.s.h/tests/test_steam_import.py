"""Pure tests for the Steam import service (release 68).

No network, no database: the App Details answer and the Steam CDN images are replaced by
small in-memory fakes, and the cover is built with Pillow from synthetic pictures.
"""
import io
import json
import re
from pathlib import Path

from PIL import Image

from app.services import steam_import as steam


def _image_bytes(size, color, fmt="PNG", mode="RGBA"):
    image = Image.new(mode, size, color)
    buffer = io.BytesIO()
    image.save(buffer, format=fmt)
    return buffer.getvalue()


def _appdetails_payload(appid=570):
    return {
        str(appid): {
            "success": True,
            "data": {
                "name": "Dota 2",
                "short_description": "A <b>great</b> game for five players.",
                "about_the_game": "<p>Line one</p><p>Line two</p>" * 4,
                "pc_requirements": {
                    "minimum": "<strong>OS:</strong> Windows 7<br>RAM: 8 GB",
                    "recommended": "<strong>OS:</strong> Windows 10<br>RAM: 16 GB",
                },
                "genres": [{"id": 1, "description": "Action"},
                           {"id": 2, "description": "Free to Play"}],
                "categories": [{"id": 1, "description": "Multi-player"}],
                "release_date": {"coming_soon": False, "date": "9 Jul, 2013"},
                "developers": ["Valve"],
                "publishers": ["Valve"],
                "header_image": "https://cdn.cloudflare.steamstatic.com/steam/apps/570/header.jpg",
                "capsule_image": "https://cdn.cloudflare.steamstatic.com/steam/apps/570/capsule_231x87.jpg",
                "capsule_imagev5": "https://cdn.cloudflare.steamstatic.com/steam/apps/570/capsule_616x353.jpg",
            },
        }
    }


def test_parse_appid_accepts_number_and_store_link():
    assert steam.parse_appid("570") == 570
    assert steam.parse_appid(570) == 570
    assert steam.parse_appid("https://store.steampowered.com/app/570/") == 570
    assert steam.parse_appid("https://store.steampowered.com/app/570/Dota_2/?snr=1") == 570
    assert steam.parse_appid("https://steamcommunity.com/app/440") == 440


def test_parse_appid_rejects_junk_and_zero():
    assert steam.parse_appid("") is None
    assert steam.parse_appid("dota") is None
    assert steam.parse_appid("0") is None
    assert steam.parse_appid("-5") is None
    assert steam.parse_appid("https://steamcommunity.com/id/someone") is None
    assert steam.parse_appid(True) is None


def test_html_to_text_strips_tags_and_keeps_lines():
    text = steam.html_to_text(
        "<p><strong>CPU</strong>: Intel i5</p><ul><li>RAM: 8 GB</li><li>GPU: GTX 660</li></ul>"
        "<p>&amp; more&nbsp;text</p>")
    assert text.splitlines()[0] == "CPU: Intel i5"
    assert "RAM: 8 GB" in text.splitlines()
    assert "GPU: GTX 660" in text.splitlines()
    assert "& more text" in text
    assert "<" not in text and ">" not in text


def test_lookup_returns_fields_from_appdetails():
    def fake_get(url):
        assert "appids=570" in url and "l=english" in url
        return json.dumps(_appdetails_payload(570)).encode("utf-8")

    result = steam.lookup("https://store.steampowered.com/app/570/", get=fake_get)
    assert result["ok"] is True
    assert result["appid"] == 570
    assert result["name"] == "Dota 2"
    assert result["summary"] == "A great game for five players."
    assert result["genres"] == ["Action", "Free to Play"]
    assert result["requirements_min"].splitlines() == ["OS: Windows 7", "RAM: 8 GB"]
    assert "RAM: 16 GB" in result["requirements_recommended"]
    assert result["release_date"] == "9 Jul, 2013"
    assert result["logo_url"].endswith("/570/logo.png")
    assert "library_600x900" in result["cover_source_url"]
    assert "<" not in result["body"]


def test_lookup_turns_failures_into_persian_errors():
    bad = steam.lookup("not-an-appid")
    assert bad["ok"] is False and bad["code"] == "bad_appid"
    assert re.search(r"[\u0600-\u06FF]", bad["error"])

    def missing(url):
        return json.dumps({"999": {"success": False}}).encode("utf-8")

    gone = steam.lookup("999", get=missing)
    assert gone["ok"] is False and gone["code"] == "not_found"
    assert re.search(r"[\u0600-\u06FF]", gone["error"])

    def broken(url):
        raise OSError("network down")

    down = steam.lookup("570", get=broken)
    assert down["ok"] is False and down["code"] == "network"
    assert re.search(r"[\u0600-\u06FF]", down["error"])


def test_square_cover_is_square_webp_with_logo_at_bottom(tmp_path):
    art = _image_bytes((600, 900), (200, 30, 30, 255), fmt="JPEG", mode="RGB")
    logo = _image_bytes((400, 160), (0, 0, 255, 255))
    cover = steam.square_cover(art, logo)
    with Image.open(io.BytesIO(cover)) as image:
        assert image.format == "WEBP"
        assert image.size[0] == image.size[1] and image.size[0] in (512, 600)
        rgba = image.convert("RGBA")
        side = image.size[0]
        top = rgba.getpixel((side // 2, 20))
        assert top[0] > 150 and top[2] < 80
        bottom = rgba.getpixel((side // 2, side - int(round(side * steam.BOTTOM_PADDING_RATIO)) - 8))
        assert bottom[2] > 150 and bottom[0] < 80
    without_logo = steam.square_cover(art, None)
    with Image.open(io.BytesIO(without_logo)) as image:
        assert image.size[0] == image.size[1] and image.size[0] in (512, 600)


def test_download_cover_falls_back_and_tolerates_missing_logo(tmp_path):
    header = _image_bytes((616, 353), (10, 180, 40, 255), fmt="JPEG", mode="RGB")
    wanted = "https://cdn.cloudflare.steamstatic.com/steam/apps/570/capsule_616x353.jpg"
    data = _appdetails_payload(570)["570"]["data"]

    def fake_get(url):
        if url == wanted:
            return header
        raise RuntimeError("404")

    result = steam.download_cover(570, data, get=fake_get, directory=tmp_path)
    assert result["ok"] is True
    assert result["logo"] is False
    assert result["source_url"] == wanted
    assert result["cover_url"].startswith(steam.COVER_URL_PREFIX)
    stored = tmp_path / Path(result["cover_url"]).name
    assert stored.exists()
    with Image.open(stored) as image:
        assert image.size == (353, 353)


def test_download_cover_without_any_image_returns_persian_error(tmp_path):
    def empty(url):
        raise RuntimeError("404")

    result = steam.download_cover(570, {}, get=empty, directory=tmp_path)
    assert result["ok"] is False and result["code"] == "no_image"
    assert re.search(r"[\u0600-\u06FF]", result["error"])
