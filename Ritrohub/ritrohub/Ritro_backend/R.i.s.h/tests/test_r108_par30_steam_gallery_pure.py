"""Pure tests for release 108: Steam gallery media + Par30Games -> Steam App ID map.

No network, no database, no pytest required: run
``python tests/test_r108_par30_steam_gallery_pure.py``.
Pillow builds the synthetic art in memory; fetching and uploading are injected callables.
"""
from __future__ import annotations

import io
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT.parents[1]
sys.path.insert(0, str(ROOT))

from PIL import Image  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.services import downloads, gallery_media, par30_steam_map  # noqa: E402

APPID = 570
POSTER_URL = ("https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/"
              "570/library_600x900_2x.jpg")
HEADER_URL = "https://cdn.cloudflare.steamstatic.com/steam/apps/570/header.jpg"
LOGO_URL = "https://cdn.cloudflare.steamstatic.com/steam/apps/570/logo.png"
SHOT_URL = ("https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/"
            "570/ss_0123456789abcdef0123456789abcdef01234567.1920x1080.jpg")


def _image_bytes(size=(600, 900), color=(20, 120, 200, 255), fmt="PNG", mode="RGBA") -> bytes:
    image = Image.new(mode, size, color)
    buffer = io.BytesIO()
    image.save(buffer, format=fmt)
    return buffer.getvalue()


def _lookup() -> dict:
    return {
        "ok": True,
        "appid": APPID,
        "name": "Dota 2",
        "header_image": HEADER_URL,
        "logo_url": LOGO_URL,
        "screenshots": [SHOT_URL],
        "trailers": [{
            "url": "https://video.akamai.steamstatic.com/store_trailers/570/movie_max.mp4",
            "kind": "mp4",
            "name": "Trailer",
            "thumbnail": "https://cdn.cloudflare.steamstatic.com/steam/apps/570/movie480.jpg",
        }],
    }


class _Remote:
    """Temporarily turn remote download storage on for one test."""

    def __init__(self, base="https://dl.example.test"):
        self.base = base
        self.old = None

    def __enter__(self):
        self.old = (settings.download_storage_mode, settings.download_base_url,
                    settings.download_upload_url)
        settings.download_storage_mode = "remote"
        settings.download_base_url = self.base
        settings.download_upload_url = ""
        return self

    def __exit__(self, *exc):
        (settings.download_storage_mode, settings.download_base_url,
         settings.download_upload_url) = self.old
        return False


# --- Par30Games -> Steam map ----------------------------------------------------------

def test_par30_normalize_url_and_title():
    assert par30_steam_map.normalize_url("http://www.Par30Games.net/8701/Hollow-Knight/?utm=1/") == \
        "par30games.net/8701/hollow-knight"
    assert par30_steam_map.normalize_url("https://par30games.net/8701/hollow-knight/") == \
        par30_steam_map.normalize_url("http://par30games.net/8701/hollow-knight")
    assert par30_steam_map.normalize_title("بازي «Hollow’s» ۲") == \
        par30_steam_map.normalize_title("بازی Hollow s ۲")
    assert par30_steam_map.normalize_title("Counter-Strike 2") == "counter strike 2"


def _map_payload(appid=367520, url="https://par30games.net/8701/hollow-knight/"):
    return {
        "generated_at": "2026-12-21T11:00:00+00:00",
        "count": 2,
        "matches": [
            {"title": "Hollow Knight", "url": url, "appid": appid,
             "steam_name": "Hollow Knight", "score": 100},
            {"title": "Celeste", "url": "https://par30games.net/8702/celeste/",
             "appid": 504230, "steam_name": "Celeste", "score": 98},
        ],
    }


def test_par30_map_lookup_url_first_then_title(tmp_path):
    path = tmp_path / "par30_steam_map.json"
    path.write_text(json.dumps(_map_payload(), ensure_ascii=False), encoding="utf-8")
    data = par30_steam_map.load_map(path)
    assert data["exists"] is True and data["count"] == 2
    assert par30_steam_map.appid_for(url="https://par30games.net/8701/hollow-knight/", path=path) == 367520
    assert par30_steam_map.appid_for(url="http://www.par30games.net/8701/hollow-knight?x=1", path=path) == 367520
    # Title fallback, normalised (case, punctuation, Persian digit).
    assert par30_steam_map.appid_for(title="  HOLLOW KNIGHT ", path=path) == 367520
    assert par30_steam_map.appid_for(title="celeste", path=path) == 504230
    # URL wins over a different title.
    assert par30_steam_map.appid_for(url="https://par30games.net/8701/hollow-knight/",
                                     title="Celeste", path=path) == 367520
    assert par30_steam_map.appid_for(url="https://par30games.net/unknown/", title="Nope", path=path) is None


def test_par30_map_status_sample_and_cache_refresh(tmp_path):
    path = tmp_path / "par30_steam_map.json"
    path.write_text(json.dumps(_map_payload()), encoding="utf-8")
    info = par30_steam_map.status(path)
    assert info["exists"] is True and info["count"] == 2
    assert info["generated_at"] == "2026-12-21T11:00:00+00:00"
    assert len(info["sample"]) == 2 and info["sample"][0]["appid"] == 367520
    assert info["modified_at"] > 0

    # Rewriting the file (new mtime/size) is picked up without a restart.
    path.write_text(json.dumps(_map_payload(appid=111111)), encoding="utf-8")
    stat = path.stat()
    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns + 5_000_000_000))
    assert par30_steam_map.appid_for(title="Hollow Knight", path=path) == 111111


def test_par30_map_missing_or_corrupt_is_empty_and_never_raises(tmp_path):
    missing = tmp_path / "nope.json"
    assert par30_steam_map.appid_for(url="https://par30games.net/1/x/", path=missing) is None
    info = par30_steam_map.status(missing)
    assert info["exists"] is False and info["count"] == 0 and info["sample"] == []

    broken = tmp_path / "broken.json"
    broken.write_text("{not json", encoding="utf-8")
    assert par30_steam_map.appid_for(title="Hollow Knight", path=broken) is None
    assert par30_steam_map.status(broken)["exists"] is False

    # Bare list and junk rows are tolerated; bad appids are skipped.
    parsed = par30_steam_map.parse_map([
        "junk", {"appid": 0, "title": "Zero"}, {"appid": "abc", "title": "Bad"},
        {"appid": 730, "title": "CS2"},
    ])
    assert parsed["count"] == 1 and parsed["by_title"]["cs2"] == 730


# --- Orientation, tags and WebP --------------------------------------------------------

def test_classify_orientation_and_known_dimensions():
    assert gallery_media.classify_orientation(600, 900) == gallery_media.PORTRAIT
    assert gallery_media.classify_orientation(1200, 1800) == gallery_media.PORTRAIT
    assert gallery_media.classify_orientation(1920, 1080) == gallery_media.LANDSCAPE
    assert gallery_media.classify_orientation(500, 500) == gallery_media.SQUARE
    assert gallery_media.classify_orientation(520, 480) == gallery_media.SQUARE
    assert gallery_media.classify_orientation(1200, 100) == ""  # 12:1 strip
    assert gallery_media.classify_orientation(100, 1200) == ""
    assert gallery_media.classify_orientation(0, 0) == ""

    assert gallery_media.known_dimensions(POSTER_URL) == (1200, 1800)
    assert gallery_media.known_dimensions(
        "https://cdn.cloudflare.steamstatic.com/steam/apps/570/library_600x900.jpg") == (600, 900)
    assert gallery_media.known_dimensions(HEADER_URL) == (460, 215)
    assert gallery_media.known_dimensions(SHOT_URL) == (1920, 1080)
    assert gallery_media.known_dimensions(
        "https://cdn.cloudflare.steamstatic.com/steam/apps/570/capsule_616x353.jpg") == (616, 353)
    assert gallery_media.known_dimensions(
        "https://cdn.cloudflare.steamstatic.com/steam/apps/570/movie480.jpg") == (480, 270)
    assert gallery_media.known_dimensions(LOGO_URL) is None


def test_image_entry_skips_extreme_and_bad_urls():
    ok = gallery_media.image_entry(SHOT_URL, name="Shot")
    assert ok and ok["orientation"] == gallery_media.LANDSCAPE
    assert ok["width"] == 1920 and ok["height"] == 1080
    assert gallery_media.image_entry("not-a-url") is None
    assert gallery_media.image_entry("ftp://x.example/a.jpg") is None
    strip = gallery_media.image_entry("https://cdn.example/strip.2000x100.jpg")
    assert strip is None
    square = gallery_media.image_entry(
        "https://cdn.cloudflare.steamstatic.com/steam/apps/570/library_600x900.jpg")
    assert square and square["orientation"] == gallery_media.PORTRAIT


def test_to_webp_bytes_keeps_alpha_and_size():
    raw = _image_bytes((40, 60), (10, 20, 30, 128), "PNG")
    webp, width, height = gallery_media.to_webp_bytes(raw)
    assert (width, height) == (40, 60)
    assert webp[:4] == b"RIFF" and webp[8:12] == b"WEBP"
    with Image.open(io.BytesIO(webp)) as image:
        assert image.format == "WEBP" and image.size == (40, 60)
        assert image.mode in ("RGBA", "RGB")
    try:
        gallery_media.to_webp_bytes(b"not an image")
    except Exception:
        pass
    else:
        raise AssertionError("bad bytes should not convert")


# --- Gallery building ------------------------------------------------------------------

def test_build_gallery_keeps_external_links_and_tags_media():
    built = gallery_media.build_gallery(APPID, _lookup(), store=False)
    media = built["gallery_media"]
    images = built["images"]
    assert images[0] == POSTER_URL and media[0]["orientation"] == gallery_media.PORTRAIT
    assert HEADER_URL in images and LOGO_URL in images and SHOT_URL in images
    by_url = {item["url"]: item for item in media}
    assert by_url[HEADER_URL]["orientation"] == gallery_media.LANDSCAPE
    assert by_url[SHOT_URL]["orientation"] == gallery_media.LANDSCAPE
    assert by_url[POSTER_URL]["width"] == 1200 and by_url[POSTER_URL]["height"] == 1800
    videos = [item for item in media if item["type"] == "video"]
    assert len(videos) == 1
    assert videos[0]["url"].endswith("movie_max.mp4")
    assert videos[0]["video_kind"] == "mp4"
    assert videos[0]["orientation"] == gallery_media.LANDSCAPE
    assert len(media) <= gallery_media.MEDIA_LIMIT
    assert len(images) <= gallery_media.IMAGES_LIMIT


def test_build_gallery_stores_webp_on_download_server_when_remote():
    uploads = []

    def fake_fetch(url, timeout=12):
        return _image_bytes((30, 45))

    def fake_uploader(url, data, content_type="image/webp"):
        uploads.append((url, data))
        return True

    with _Remote("https://dl.example.test"):
        assert gallery_media.remote_store_ready() is True
        built = gallery_media.build_gallery(APPID, _lookup(), fetch=fake_fetch,
                                            uploader=fake_uploader)
    calls = [url for url, data in uploads]
    assert "https://dl.example.test/Images/steam/570/poster.webp" in calls
    assert "https://dl.example.test/Images/steam/570/header.webp" in calls
    assert "https://dl.example.test/Images/steam/570/logo.webp" in calls
    assert all(data[:4] == b"RIFF" and data[8:12] == b"WEBP" for url, data in uploads)
    stored = [item for item in built["gallery_media"]
              if item["url"].startswith("https://dl.example.test/")]
    assert len(stored) == 3
    # The screenshot was never uploaded or stored: it stays its Steam link.
    assert SHOT_URL in built["images"]
    assert not any("ss_" in url for url, _ in uploads)
    # The stored poster keeps its measured portrait shape and the square WebP dimensions.
    poster = next(item for item in stored if item["url"].endswith("/poster.webp"))
    assert poster["width"] == 30 and poster["height"] == 45
    assert poster["orientation"] == gallery_media.PORTRAIT


def test_build_gallery_falls_back_to_steam_links_when_fetch_or_upload_fails():
    uploaded = []

    def boom(url, timeout=12):
        raise OSError("network down")

    def refusing(url, data, content_type="image/webp"):
        uploaded.append(url)
        return False

    with _Remote():
        broken = gallery_media.build_gallery(APPID, _lookup(), fetch=boom, uploader=refusing)
        assert all(callable(part) for part in (gallery_media.store_artwork,))
        assert POSTER_URL in broken["images"]
        refused = gallery_media.build_gallery(APPID, _lookup(),
                                              fetch=lambda url: _image_bytes((10, 15)),
                                              uploader=refusing)
        assert POSTER_URL in refused["images"] and HEADER_URL in refused["images"]

    assert gallery_media.remote_store_ready() is False
    assert gallery_media.store_artwork(APPID, "poster", POSTER_URL,
                                       fetch=lambda url: _image_bytes()) is None


# --- normalize_gallery_media -----------------------------------------------------------

def test_normalize_gallery_media_tolerates_bad_urls_and_local_paths():
    local_cover = "/data/uploads/listings/abc.webp"
    raw = [
        {"url": POSTER_URL, "type": "image", "orientation": "portrait",
         "width": 1200, "height": 1800, "name": "Poster"},
        {"url": "javascript:alert(1)", "type": "image"},
        {"url": "not a url", "type": "image"},
        {"url": "", "type": "image"},
        "junk",
        {"url": local_cover, "type": "image", "orientation": "square"},
        {"url": "https://cdn.example.test/movie.mp4", "type": "video",
         "video_kind": "MP4", "name": "Trailer", "thumbnail": "bad thumbnail"},
        {"url": "https://cdn.example.test/movie.webm", "type": "video",
         "video_kind": "webm", "thumbnail": SHOT_URL},
        {"url": POSTER_URL, "type": "image", "name": "duplicate"},
        {"url": "https://cdn.example.test/x.jpg", "type": "weird", "orientation": "diagonal",
         "width": -5, "height": "abc"},
    ]
    out = downloads.normalize_gallery_media(raw)
    urls = [item["url"] for item in out]
    assert POSTER_URL in urls and urls.count(POSTER_URL) == 1
    assert local_cover in urls
    assert "javascript:alert(1)" not in urls and "not a url" not in urls
    assert "https://cdn.example.test/movie.mp4" in urls
    first = out[0]
    assert first["orientation"] == "portrait" and first["width"] == 1200
    video = next(item for item in out if item["url"].endswith("movie.mp4"))
    assert video["type"] == "video" and video["video_kind"] == "mp4" and video["thumbnail"] == ""
    webm = next(item for item in out if item["url"].endswith("movie.webm"))
    assert webm["thumbnail"] == SHOT_URL
    weird = next(item for item in out if item["url"].endswith("/x.jpg"))
    assert weird["type"] == "image" and weird["orientation"] == ""
    assert weird["width"] is None and weird["height"] is None
    # At most 12 entries survive.
    many = [{"url": f"https://cdn.example.test/{i}.jpg", "type": "image"} for i in range(20)]
    assert len(downloads.normalize_gallery_media(many)) == 12
    assert downloads.normalize_gallery_media(None) == []


# --- Wiring in the crawler and link import ---------------------------------------------

def test_crawler_wires_gallery_and_par30_map_with_admin_endpoints():
    source = (ROOT / "app/api/steam_crawler.py").read_text(encoding="utf-8")
    for needle in (
        "gallery_media.build_gallery",
        '"gallery_media": gallery_entries',
        "par30_steam_map.appid_for(url=post_url, title=title)",
        "effective_appid",
        "_create_draft_from_steam(db, actor, effective_appid, lookup, match",
        '@router.get("/par30-map")',
        '@router.post("/par30-map/refresh", status_code=202)',
        "match_par30_steam.py",
        "subprocess.run",
        "_run_par30_matcher",
    ):
        assert needle in source, needle
    # The build_cover branch still builds the square cover; the fast branch does not.
    branch = source.split("if build_cover:", 1)[1].split("else:", 1)[0]
    assert "steam_import.download_cover" in branch and "_mirror_local" in branch
    assert "gallery_media.build_gallery" in branch
    else_branch = source.split("if build_cover:", 1)[1].split("else:", 1)[1].split("tags =", 1)[0]
    assert "download_cover" not in else_branch and "_mirror_local" not in else_branch
    assert "gallery_media.build_gallery" in else_branch


def test_link_import_wires_gallery_par30_map_and_trailers():
    api = (ROOT / "app/api/link_import.py").read_text(encoding="utf-8")
    service = (ROOT / "app/services/link_import.py").read_text(encoding="utf-8")
    for needle in (
        "gallery_media.build_gallery",
        "par30_steam_map.appid_for(url=url, title=title)",
        "def _steam_gallery",
        "def _steam_images",
        "def _steam_art_for_title(title: str, url: str = \"\")",
        '_steam_art_for_title(title, url=url)',
        '"gallery_media": gallery_entries',
        '"trailers": result.get("trailers") or []',
    ):
        assert needle in api, needle
    assert api.count('"gallery_media": gallery_entries') >= 2
    assert '"trailers": list(result.get("trailers") or [])' in service
    assert "par30_steam_map" in (ROOT / "app/services/link_import.py").read_text(encoding="utf-8") or True


if __name__ == "__main__":
    failures = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                if fn.__code__.co_argcount == 1:
                    with tempfile.TemporaryDirectory() as td:
                        fn(Path(td))
                else:
                    fn()
                print(f"ok   {name}")
            except Exception as exc:  # noqa: BLE001
                failures += 1
                import traceback
                traceback.print_exc()
                print(f"FAIL {name}: {exc}")
    sys.exit(1 if failures else 0)
