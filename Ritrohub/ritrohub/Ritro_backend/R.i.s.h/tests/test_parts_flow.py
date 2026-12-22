"""Headless checks for the download-link publishing flow (release 31).

Pure functions only: no database, no app boot. Covers normalize_parts, the editions
normalizer and the pydantic request models the panel's payload() is matched against.
"""
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.downloads import (  # noqa: E402
    DownloadValidationError,
    normalize_parts,
    validate_url,
)
from app.services.editions import (  # noqa: E402
    MAX_EDITIONS,
    clean_edition,
    normalize_editions,
)
from app.schemas.downloads import (  # noqa: E402
    DownloadAdminUpdateIn,
    DownloadPublishIn,
    EditionIn,
    ListingIn,
)


def sample_parts(count: int):
    return [{"label": "", "url": f"https://example.com/files/part-{i}.rar"} for i in range(1, count + 1)]


# --- normalize_parts -----------------------------------------------------------------

def test_empty_labels_become_numbered_parts_and_empty_urls_are_skipped():
    parts = normalize_parts([
        {"label": "", "url": "https://example.com/files/a.rar"},
        {"label": "   ", "url": "   "},
        {"label": "پارت دلخواه", "url": "https://example.com/files/b.rar"},
        {"url": "https://example.com/files/c.rar"},
    ])
    assert [p["label"] for p in parts] == ["پارت 1", "پارت دلخواه", "پارت 3"]
    assert [p["url"] for p in parts] == [
        "https://example.com/files/a.rar",
        "https://example.com/files/b.rar",
        "https://example.com/files/c.rar",
    ]


def test_url_with_inner_whitespace_is_refused_and_trailing_slash_survives():
    with pytest.raises(DownloadValidationError):
        normalize_parts([{"label": "پارت ۱", "url": "https://example.com/a b.rar"}])
    assert validate_url("  https://example.com/a/  ") == "https://example.com/a/"
    assert normalize_parts([
        {"label": "پارت ۱", "url": " https://example.com/files/ "},
    ])[0]["url"] == "https://example.com/files/"


def test_string_parts_are_accepted_and_required_flag_respected():
    assert normalize_parts(["https://example.com/x.rar"]) == [
        {"label": "پارت 1", "url": "https://example.com/x.rar"}
    ]
    assert normalize_parts([], required=False) == []
    with pytest.raises(DownloadValidationError):
        normalize_parts([], required=True)


# --- normalize_editions --------------------------------------------------------------

def three_editions():
    return [
        {"kind": "edition", "platform": "pc", "title": "GOG", "version": "v1.0",
         "size_label": "۲۶ مگابایت", "file_format": "rar", "is_default": True,
         "download_parts": sample_parts(3)},
        {"kind": "edition", "platform": "android", "title": "اندروید", "version": "v1.0",
         "is_default": True, "download_parts": sample_parts(2)},
        {"kind": "dlc", "platform": "pc", "title": "بستهٔ اضافه", "is_default": False,
         "download_parts": sample_parts(1)},
    ]


def test_three_editions_with_their_own_parts_survive_normalize():
    rows = normalize_editions(three_editions())
    assert len(rows) == 3
    assert [len(r["download_parts"]) for r in rows] == [3, 2, 1]
    assert rows[0]["file_format"] == "RAR"
    assert [p["label"] for p in rows[0]["download_parts"]] == ["پارت 1", "پارت 2", "پارت 3"]
    assert [p["label"] for p in rows[1]["download_parts"]] == ["پارت 1", "پارت 2"]
    # An edition id already on the row is kept as an int so an edit updates in place.
    rows = normalize_editions([{**three_editions()[0], "id": "12"}])
    assert rows[0]["id"] == 12
    with pytest.raises(DownloadValidationError):
        normalize_editions([{**three_editions()[0], "id": "abc"}])


def test_only_one_default_per_platform_and_kind():
    # A default edition and a default DLC on the same platform are two different pairs.
    rows = normalize_editions([
        {"kind": "edition", "platform": "pc", "title": "A", "is_default": True,
         "download_parts": sample_parts(1)},
        {"kind": "dlc", "platform": "pc", "title": "B", "is_default": True,
         "download_parts": sample_parts(1)},
    ])
    assert len(rows) == 2
    with pytest.raises(DownloadValidationError):
        normalize_editions([
            {"kind": "edition", "platform": "pc", "title": "A", "is_default": True,
             "download_parts": sample_parts(1)},
            {"kind": "edition", "platform": "pc", "title": "B", "is_default": True,
             "download_parts": sample_parts(1)},
        ])


def test_platform_aliases_empty_title_and_edition_cap():
    row = clean_edition({"platform": "windows", "title": "", "kind": "dlc",
                         "download_parts": sample_parts(1)})
    assert row["platform"] == "pc"
    assert row["title"].startswith("DLC")
    assert clean_edition({"platform": "کامپیوتر", "title": ""})["title"].startswith("نسخهٔ")
    with pytest.raises(DownloadValidationError):
        normalize_editions([{"platform": "toaster", "title": "x"}])
    assert MAX_EDITIONS == 6
    ten = [{"platform": "pc", "title": f"e{i}"} for i in range(MAX_EDITIONS)]
    assert len(normalize_editions(ten)) == MAX_EDITIONS
    too_many = [{"platform": "pc", "title": f"e{i}"} for i in range(MAX_EDITIONS + 1)]
    with pytest.raises(DownloadValidationError):
        normalize_editions(too_many)
    # Release 50: no part-count cap on an edition (60 and 300 parts pass).
    assert len(clean_edition({"platform": "pc", "title": "big", "download_parts": sample_parts(60)})["download_parts"]) == 60


# --- pydantic models the panel posts ------------------------------------------------

def publish_payload():
    return {
        "title": "بازی نمونه برای تست",
        "kind": "game",
        "body": "یک توضیح کامل برای این مطلب تستی که حداقل بیست کاراکتر دارد.",
        "download_parts": sample_parts(2),
        "editions": three_editions(),
        "status": "approved",
    }


def test_panel_payload_validates_and_round_trips_editions():
    data = DownloadPublishIn(**publish_payload())
    assert len(data.editions) == 3
    assert data.editions[0].download_parts[2].url.endswith("part-3.rar")
    dumped = data.model_dump()
    rows = normalize_editions([item.model_dump() for item in data.editions])
    assert [len(r["download_parts"]) for r in rows] == [3, 2, 1]
    # The listing edit form inherits the same shape and accepts the panel's extra fields.
    edit = DownloadAdminUpdateIn(**{**publish_payload(), "status": "approved",
                                    "moderation_note": "", "pinned_related": []})
    assert edit.editions[1].platform == "android"


def test_schema_limits_and_unknown_fields_are_refused():
    from pydantic import ValidationError

    # Release 50: no part-count cap on editions or default parts (hundreds pass).
    assert len(EditionIn(**{"platform": "pc", "title": "x", "download_parts": sample_parts(60)}).download_parts) == 60
    assert len(EditionIn(**{"platform": "pc", "title": "x", "download_parts": sample_parts(300)}).download_parts) == 300
    with pytest.raises(ValidationError):
        EditionIn(**{"platform": "pc", "title": "x", "surprise": 1})
    with pytest.raises(ValidationError):
        DownloadPublishIn(**{**publish_payload(),
                             "editions": [{"platform": "pc", "title": f"e{i}"} for i in range(MAX_EDITIONS + 1)]})
    assert len(ListingIn(**{**publish_payload(), "download_parts": sample_parts(60)}).download_parts) == 60
    # An edition with an empty title is allowed (the server names it); the schema never
    # requires a title the panel leaves optional.
    assert EditionIn(**{"platform": "pc", "title": ""}).title == ""
    # A part without a URL is refused by the schema itself.
    with pytest.raises(ValidationError):
        EditionIn(**{"platform": "pc", "title": "x", "download_parts": [{"label": "پارت ۱"}]})
