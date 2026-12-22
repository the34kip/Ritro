"""Pure tests for release 111: bulk JSON importer for Par30Games extraction files.

No database, no network, no pytest required. Run
``python tests/test_r111_par30_json_import_pure.py`` or ``pytest tests/test_r111_par30_json_import_pure.py``.
Covers the record -> listing payload mapping (title, description/body, requirements text,
gallery images + orientation tags, movies as gallery videos, versioned download parts,
Steam App ID, cover WebP hook, tags), duplicate planning by App ID / URL / title,
--update planning, partial updates, and the wiring of the CLI script and admin API route.
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT.parents[1]
sys.path.insert(0, str(ROOT))

from app.services import par30_json_import as svc  # noqa: E402


def _full_record() -> dict:
    return {
        "name": "Rayman Legends Retold",
        "url": "https://par30games.net/486344/download-rayman-legends-retold-for-pc/",
        "description": "دانلود بازی Rayman Legends Retold برای کامپیوتر\nنسخه کرک شده ElAmigos",
        "minimum_requirements": {
            "os": "Windows 10",
            "processor": "i3-8100",
            "memory": "8 GB RAM",
            "graphics": "GTX 1660",
            "directx": "Version 12",
            "storage": "33 GB available space",
        },
        "recommended_requirements": {"os": "Windows 11", "memory": "16 GB RAM"},
        "metadata": {
            "last_update": "6 دسامبر 2026",
            "release_date": "12 آذر 1405",
            "file_size": "25.61 گیگابایت",
            "source": "پارسی گیم",
            "rating": "5.0",
            "steam_appid": 4084710,
            "steam_name": "Rayman Legends Retold",
        },
        "genres": ["Platformer", "Action-Adventure", "platformer"],
        "main_image": (
            "https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/"
            "4084710/abc/header.jpg?t=1796401127"
        ),
        "gallery_images": [
            "https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/"
            "4084710/ss_one.1920x1080.jpg?t=1",
            "https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/"
            "4084710/ss_two.1920x1080.jpg?t=2",
            "https://cdn.example.org/poster.600x900.jpg",
            "not-a-url",
        ],
        "movies": [
            "https://video.akamai.steamstatic.com/store_trailers/4084710/movie_max.mp4",
            {"url": "https://cdn.example.org/trailer.webm", "name": "Trailer 2",
             "thumbnail": "https://cdn.example.org/thumb.jpg"},
        ],
        "download_links": [
            {"version": "ElAmigos (v1.0)", "urls": [
                "https://dl.example.org/rayman-part1.rar",
                "https://dl.example.org/rayman-part2.rar",
                "https://dl.example.org/setup.exe",
                "https://dl.example.org/trailer.mp4",
            ]},
            {"version": "FitGirl", "urls": [
                "https://dl.example.org/rayman-fitgirl.zip",
            ]},
        ],
        "steam_appid": 4084710,
        "status": "ok",
    }


def _minimal_record() -> dict:
    return {
        "name": "Tiny Game",
        "url": "https://par30games.net/1/tiny-game/",
        "description": "بازی کوچک برای تست",
        "minimum_requirements": {},
        "recommended_requirements": {},
        "metadata": {"steam_match": "not_found"},
        "main_image": None,
        "gallery_images": [],
        "status": "no_steam",
    }


def _existing_rows() -> list[dict]:
    return [
        {"id": 7, "steam_appid": 111, "title": "Alpha Game",
         "urls": ["https://par30games.net/1/alpha/"]},
        {"id": 8, "steam_appid": None, "title": "Beta Game",
         "urls": ["https://par30games.net/2/beta/"]},
    ]


def test_load_records_shapes():
    rows = [{"name": "A"}]
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "records.json"
        p.write_text(json.dumps(rows), encoding="utf-8-sig")
        assert svc.load_records(p) == rows
        p.write_text(json.dumps({"items": rows + ["junk"]}), encoding="utf-8")
        assert svc.load_records(p) == rows
        p.write_text(json.dumps({"results": rows}), encoding="utf-8")
        assert svc.load_records(p) == rows
        p.write_text("not json", encoding="utf-8")
        try:
            svc.load_records(p)
        except ValueError as exc:
            assert "JSON" in str(exc)
        else:
            raise AssertionError("bad JSON accepted")
        try:
            svc.load_records(Path(tmp) / "missing.json")
        except ValueError as exc:
            assert "پیدا نشد" in str(exc)
        else:
            raise AssertionError("missing file accepted")
    try:
        svc.records_from_data({"nope": 1})
    except ValueError:
        pass
    else:
        raise AssertionError("bad shape accepted")
    assert svc.records_from_data({"games": [{"name": "B"}]}) == [{"name": "B"}]


def test_normalize_full_record_maps_every_field():
    rec = _full_record()
    result = svc.normalize_record(rec)
    assert result["ok"] is True, result["error"]
    payload = result["payload"]
    meta = result["meta"]

    assert payload["title"] == "Rayman Legends Retold"
    assert payload["kind"] == "game"
    assert payload["source_site_name"] == "Par30Games"
    assert payload["source_site_url"] == rec["url"]
    assert payload["steam_appid"] == 4084710
    assert meta["steam_appid"] == 4084710 and meta["status"] == "ok"
    assert payload["summary"] == "دانلود بازی Rayman Legends Retold برای کامپیوتر"
    assert "نسخه کرک شده ElAmigos" in payload["body"]
    assert payload["file_size_label"] == "25.61 گیگابایت"

    # Requirements text comes out as labelled lines, ready for the panel field.
    assert "سیستم عامل: Windows 10" in payload["requirements_min"]
    assert "کارت گرافیک: GTX 1660" in payload["requirements_min"]
    assert "فضای ذخیره‌سازی: 33 GB available space" in payload["requirements_min"]
    assert "حافظه: 16 GB RAM" in payload["requirements_recommended"]
    assert meta["has_requirements"] is True

    # Cover is main_image first; gallery takes max 6 valid images; orientation tagged.
    assert payload["images"][0] == rec["main_image"]
    assert len(payload["images"]) == 4  # main + 2 shots + poster; "not-a-url" skipped
    assert payload["images"][-1] == "https://cdn.example.org/poster.600x900.jpg"
    media = payload["gallery_media"]
    assert media[0]["url"] == rec["main_image"] and media[0]["type"] == "image"
    assert media[0]["orientation"] == "landscape"  # header.jpg -> 460x215
    shots = [m for m in media if m["url"].endswith("ss_one.1920x1080.jpg?t=1")]
    assert shots and shots[0]["orientation"] == "landscape"
    assert shots[0]["width"] == 1920 and shots[0]["height"] == 1080
    videos = [m for m in media if m["type"] == "video"]
    assert len(videos) == 2
    assert videos[0]["url"].endswith("movie_max.mp4") and videos[0]["video_kind"] == "mp4"
    assert videos[1]["video_kind"] == "webm" and videos[1]["name"] == "Trailer 2"
    assert videos[1]["thumbnail"] == "https://cdn.example.org/thumb.jpg"
    assert meta["image_count"] == 4 and meta["video_count"] == 2
    assert meta["skipped_media"] >= 1

    # Versioned parts from download_links; the .exe link is refused and counted.
    parts = payload["download_parts"]
    assert [p["url"] for p in parts] == [
        "https://dl.example.org/rayman-part1.rar",
        "https://dl.example.org/rayman-part2.rar",
        "https://dl.example.org/rayman-fitgirl.zip",
    ]
    assert parts[0]["label"] == "v1.0 - ElAmigos - پارت 1"
    assert parts[1]["label"] == "v1.0 - ElAmigos - پارت 2"
    assert parts[2]["label"] == "FitGirl"
    assert meta["parts_source"] == "download_links"
    assert meta["skipped_part_urls"] == 2
    assert payload["version"] == "v1.0 - ElAmigos"

    # Tags only when a record carries genres/tags; duplicates dropped, cap respected.
    assert payload["tags"] == ["Platformer", "Action-Adventure"]


def test_cover_webp_hook_and_fallbacks():
    rec = _full_record()
    stored_url = "https://dl.ritrohub.ir/Images/steam/4084710/header.webp"
    called = []

    def fake_store(url):
        called.append(url)
        return {"url": stored_url, "width": 460, "height": 215}

    result = svc.normalize_record(rec, store_artwork=fake_store)
    assert result["ok"] is True
    assert called == [rec["main_image"]]
    payload = result["payload"]
    assert payload["images"][0] == stored_url
    assert payload["gallery_media"][0]["url"] == stored_url
    assert payload["gallery_media"][0]["orientation"] == "landscape"
    assert payload["gallery_media"][0]["width"] == 460

    # A failing cover storage falls back to the external main_image link.
    def broken_store(url):
        raise RuntimeError("boom")

    fallback = svc.normalize_record(rec, store_artwork=broken_store)
    assert fallback["ok"] is True
    assert fallback["payload"]["images"][0] == rec["main_image"]

    # store_artwork=None skips the hook entirely (pure default is tested via remote off).
    skipped = svc.normalize_record(rec, store_artwork=None)
    assert skipped["payload"]["images"][0] == rec["main_image"]


def test_minimal_record_and_invalid_records():
    result = svc.normalize_record(_minimal_record())
    assert result["ok"] is True, result["error"]
    payload, meta = result["payload"], result["meta"]
    assert payload["title"] == "Tiny Game"
    assert payload["steam_appid"] is None
    assert payload["images"] == [] and payload["gallery_media"] == []
    assert payload["requirements_min"] == "" and payload["requirements_recommended"] == ""
    assert meta["has_gallery"] is False and meta["parts_source"] == "page"
    assert payload["download_parts"] == [
        {"label": "دانلود از Par30Games",
         "url": "https://par30games.net/1/tiny-game/"}
    ]
    assert len(payload["body"]) >= 20
    assert meta["status"] == "no_steam"

    # Record without a name is rejected cleanly instead of raising.
    assert svc.normalize_record({"url": "https://par30games.net/x/"})["ok"] is False
    assert svc.normalize_record("junk")["ok"] is False
    # A missing url still imports with no parts at all (robust to missing fields).
    no_url = svc.normalize_record({"name": "No URL Game", "description": ""})
    assert no_url["ok"] is True
    assert no_url["payload"]["download_parts"] == []
    # HTML in text is refused by the shared validator and reported, not raised.
    html = svc.normalize_record({"name": "Bad Game", "description": "<b>hi</b> there friend",
                                 "url": "https://par30games.net/3/bad/"})
    assert html["ok"] is False


def test_plan_dedupe_by_appid_url_title_and_update():
    existing = _existing_rows()
    rec_appid = {"name": "Alpha Game Remake", "url": "https://par30games.net/9/other/",
                 "steam_appid": 111, "description": "توضیح تازه برای آلفا"}
    rec_url = {"name": "Beta Remake", "url": "https://par30games.net/2/beta/",
               "description": "توضیح بتا"}
    rec_title = {"name": "Alpha Game", "url": "https://par30games.net/10/new/",
                 "description": "توضیح با عنوان تکراری"}
    rec_new = {"name": "Gamma Game", "url": "https://par30games.net/3/gamma/",
               "description": "بازی گاما برای تست", "steam_appid": 333}
    rec_dup_in_batch = {"name": "Gamma Game", "url": "https://par30games.net/4/gamma-2/",
                        "description": "تکرار گاما در همان دسته", "steam_appid": 333}
    rec_bad = {"url": "https://par30games.net/5/noname/"}
    # A record that cannot be imported at all (HTML) also counts as failed.
    plan = svc.plan_records(
        [rec_appid, rec_url, rec_title, rec_new, rec_dup_in_batch, rec_bad],
        existing,
    )
    summary = plan["summary"]
    assert summary["total"] == 6 and summary["processed"] == 6
    assert summary["created"] == 1 and summary["updated"] == 0
    assert summary["skipped"] == 4 and summary["failed"] == 1
    assert summary["skipped_reasons"] == {"appid": 2, "url": 1, "title": 1}
    assert len(plan["actions"]) == 1
    action = plan["actions"][0]
    assert action["action"] == "create"
    assert action["payload"]["title"] == "Gamma Game"
    assert action["meta"]["steam_appid"] == 333
    assert summary["errors"] and "رکورد" in summary["errors"][0]

    # With update=True the existing matches become update actions pointing at their ids.
    plan = svc.plan_records([rec_appid, rec_url, rec_title, rec_new], existing, update=True)
    summary = plan["summary"]
    assert summary["updated"] == 3 and summary["created"] == 1 and summary["skipped"] == 0
    updates = [a for a in plan["actions"] if a["action"] == "update"]
    assert [a["listing_id"] for a in updates] == [7, 8, 7]
    assert updates[0]["payload"]["steam_appid"] == 111
    assert updates[1]["payload"]["title"] == "Beta Remake"
    assert updates[2]["payload"]["title"] == "Alpha Game"

    # Limit only considers the first N records.
    limited = svc.plan_records([rec_new, rec_appid], existing, limit=1)["summary"]
    assert limited["total"] == 1 and limited["created"] == 1
    # Same record twice in one batch: the second is skipped as duplicate_in_batch on update.
    batch = svc.plan_records([rec_new, rec_new], existing, update=True)["summary"]
    assert batch["created"] == 1 and batch["skipped"] == 1
    assert batch["skipped_reasons"] == {"duplicate_in_batch": 1}


def test_index_existing_and_apply_update_is_partial():
    state = svc.index_existing(_existing_rows())
    assert 111 in state["by_appid"]
    assert "par30games.net/1/alpha" in state["by_url"]
    assert state["by_title"]

    payload = {
        "summary": "new summary", "description": "new desc",
        "body": "new body text that is long enough",
        "requirements_min": "رم: 4", "requirements_recommended": "",
        "images": ["https://cdn.example.org/new.jpg"],
        "gallery_media": [{"url": "https://cdn.example.org/new.jpg", "type": "image"}],
        "download_parts": [{"label": "v2", "url": "https://dl.example.org/new.zip"}],
        "file_size_label": "2 GB", "version": "v2", "steam_appid": 555,
        "tags": ["Racing"],
    }
    row = SimpleNamespace(
        summary="old summary", description="old desc", body="old body text",
        requirements_min="old req", requirements_recommended="old rec",
        images=["https://cdn.example.org/old.jpg"], gallery_media=[],
        download_parts=[{"label": "old", "url": "https://dl.example.org/old.zip"}],
        file_size_label="1 GB", version="v1", steam_appid=None, tags=[],
    )
    meta = {"has_description": True, "has_requirements": True, "has_gallery": True,
            "parts_source": "page"}
    svc.apply_update(row, payload, meta)
    assert row.summary == "new summary" and row.body == "new body text that is long enough"
    assert row.requirements_min == "رم: 4" and row.images == payload["images"]
    # Page-URL fallback never overwrites existing download parts.
    assert row.download_parts[0]["url"] == "https://dl.example.org/old.zip"
    assert row.file_size_label == "2 GB" and row.version == "v2"
    assert row.steam_appid == 555 and row.tags == ["Racing"]

    # A record with missing fields keeps the existing values untouched.
    sparse_meta = {"has_description": False, "has_requirements": False,
                   "has_gallery": False, "parts_source": "page"}
    sparse = {"summary": "s", "description": "", "body": "x" * 30,
              "requirements_min": "", "requirements_recommended": "",
              "images": [], "gallery_media": [], "download_parts": [],
              "file_size_label": "", "version": "", "steam_appid": None, "tags": []}
    svc.apply_update(row, sparse, sparse_meta)
    assert row.summary == "new summary" and row.version == "v2"
    assert row.download_parts[0]["url"] == "https://dl.example.org/old.zip"
    # download_links parts do replace the row's parts.
    fresh_meta = dict(sparse_meta, parts_source="download_links")
    fresh = dict(sparse, download_parts=[{"label": "v3", "url": "https://dl.example.org/v3.zip"}])
    svc.apply_update(row, fresh, fresh_meta)
    assert row.download_parts == [{"label": "v3", "url": "https://dl.example.org/v3.zip"}]


def test_cli_and_admin_route_wiring():
    api = (ROOT / "app" / "api" / "auto_import.py").read_text(encoding="utf-8")
    for needle in (
        '@router.post("/import-file")', "ImportFileIn", "par30_json_import.run_import",
        "par30_json_import.load_records", "admin.par30_json_import", "dry_run", "update",
        "_resolve_import_path", "admin_user", "limiter.check",
    ):
        assert needle in api, needle
    main = (ROOT / "app" / "main.py").read_text(encoding="utf-8")
    assert "auto_import.router" in main
    script = (ROOT / "scripts" / "import_par30_json.py").read_text(encoding="utf-8")
    for needle in ("--limit", "--dry-run", "--update", "par30_json_import", "run_import",
                   "load_records", "SessionLocal"):
        assert needle in script, needle
    service = (ROOT / "app" / "services" / "par30_json_import.py").read_text(encoding="utf-8")
    for needle in ("status=DRAFT_STATUS", '"pending"', "duplicate_reason", "gallery_media",
                   "download_links", "steam_appid", "store_artwork", "main_image"):
        assert needle in service, needle


if __name__ == "__main__":
    tests = [value for name, value in sorted(globals().items())
             if name.startswith("test_") and callable(value)]
    for fn in tests:
        fn()
        print("ok", fn.__name__)


def test_long_titles_and_part_labels_are_clamped():
    """Titles up to 120 pass without the old 60-char failure; part labels clamp to 60."""
    from app.services import downloads as dl

    long_name = ("Plants vs. Zombies Replanted Super Deluxe Edition "
                 "with Extra Levels and Bonus Content Pack")
    assert 60 < len(long_name) <= 120
    rec = {
        "name": long_name + " (Steam 4084710)",
        "url": "https://par30games.net/486345/download-plants-vs-zombies/",
        "description": "توضیح تست برای بازی که باید بیشتر از بیست کاراکتر باشد تا معتبر باشد.",
        "steam_appid": 4084710,
        "download_links": [{
            "version": "نسخه کامل بازی همراه با تمام الحاقات و بسته‌های اضافه و کرک نهایی",
            "urls": ["https://dl.example.org/part1.rar", "https://dl.example.org/part2.rar"],
        }],
    }
    result = svc.normalize_record(rec, store_artwork=False)
    assert result["ok"] is True, result["error"]
    payload = result["payload"]
    assert "(Steam 4084710)" not in payload["title"]
    assert payload["title"] == long_name
    assert payload["steam_appid"] == 4084710
    assert payload["download_parts"]
    for part in payload["download_parts"]:
        assert 0 < len(part["label"]) <= 60

    # A >120 title is clamped at a word boundary, not rejected.
    huge = " ".join(["VeryLongGameTitleWord"] * 10)
    out = dl.validate_listing_payload({
        "title": huge, "kind": "game", "summary": "x", "description": "y",
        "body": "توضیح کامل برای این مطلب تستی که بیش از بیست کاراکتر دارد.",
        "source_site_name": "Par30Games", "download_parts": [{
            "label": "پارت " + "خیلی طولانی " * 12,
            "url": "https://dl.example.org/a.rar",
        }], "tags": [],
    }, require_parts=True)
    assert len(out["title"]) <= 120 and len(out["title"]) > 60
    assert out["title"].endswith("VeryLongGameTitleWord")
    assert len(out["download_parts"][0]["label"]) <= 60

    # The admin submission create path validates title up to 120, not 60.
    submissions_src = (ROOT / "app/api/submissions.py").read_text(encoding="utf-8")
    assert "max_length=120" in submissions_src
    assert "title: str = Field(default=\"\", max_length=120)" in submissions_src
