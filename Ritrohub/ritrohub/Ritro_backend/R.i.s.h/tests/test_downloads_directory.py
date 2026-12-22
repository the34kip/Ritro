"""Unit tests for the downloads directory validation and schema rules.

These are pure-Python checks: they need no database and no network.
"""
import pytest
from pydantic import ValidationError

from app.schemas.downloads import DownloadModerationIn, DownloadPublishIn
from app.services.editions import normalize_editions
from app.services.downloads import (
    DownloadValidationError,
    clean_text,
    is_suspicious_host,
    normalize_kind,
    normalize_parts,
    normalize_tags,
    slugify,
    tag_key,
    validate_image_ref,
    validate_listing_payload,
    validate_url,
)

GOOD_URL = "https://gamebanana.com/mods/123456"


def _payload(**overrides):
    data = {
        "title": "فارسی‌ساز Elden Ring",
        "kind": "localization",
        "summary": "ترجمهٔ کامل متن بازی",
        "description": "ترجمهٔ متن بازی",
        "body": "این بسته متن کامل بازی را به فارسی ترجمه می‌کند و با آخرین نسخه سازگار است.",
        "source_site_name": "GameBanana",
        "source_site_url": "https://gamebanana.com/mods/123456",
        "source_site_logo": "https://cdn.gamebanana.com/logo.png",
        "images": ["https://cdn.example.org/shot1.webp", "/assets/brand/website/Rank.png"],
        "requirements_min": "CPU: i5-8400\nRAM: 8GB",
        "requirements_recommended": "CPU: i7-12700\nRAM: 16GB",
        "companies": [{"name": "FromSoftware", "logo": "https://cdn.example.org/fs.png"}],
        "download_parts": [{"label": "پارت ۱", "url": "https://cdn.example.org/part1.zip"}],
        "archive_password": "ritro",
        "tags": ["Elden Ring#", "فارسی‌ساز"],
        "contributor_name": "کاربر تست",
        "file_size_label": "۱.۴ GB",
    }
    data.update(overrides)
    return data


def test_valid_listing_is_normalized():
    clean = validate_listing_payload(_payload())
    assert clean["kind"] == "localization"
    assert clean["source_site_name"] == "GameBanana"
    assert clean["download_parts"][0]["label"] == "پارت ۱"
    assert clean["companies"][0]["name"] == "FromSoftware"
    assert "Elden Ring#" in clean["tags"]
    assert len(clean["images"]) == 2


@pytest.mark.parametrize("bad", [
    "javascript:alert(1)",
    "data:text/html;base64,AAAA",
    "file:///etc/passwd",
    "ftp://example.com/file.zip",
    "https://",
    "https://user:pass@example.com/file",
    "https://localhost/file",
    "https://127.0.0.1/file",
    "https://10.0.0.5/file",
    "https://192.168.1.10/file",
    "https://intranet/file",
    "https://example.com",
    "https://example.com/setup.exe",
    "https://example.com:8080/file.zip",
    "https://example.com/فایل نهایی.zip",
    "",
])
def test_bad_links_are_rejected(bad):
    with pytest.raises(DownloadValidationError):
        validate_url(bad)


@pytest.mark.parametrize("good", [
    "https://gamebanana.com/mods/123456",
    "http://soulsbaz.ir/download/eldin-ring-fa",
    "https://www.nexusmods.com/eldenring/mods/510?tab=files",
    "https://cdn.example.co.uk/files/patch-1.2.3.zip",
])
def test_good_links_pass(good):
    assert validate_url(good).startswith("http")


def test_url_keeps_query_and_drops_fragment():
    assert validate_url("https://example.com/mod?id=7#comments") == "https://example.com/mod?id=7"


def test_source_site_url_must_be_http():
    with pytest.raises(DownloadValidationError):
        validate_listing_payload(_payload(source_site_url="ftp://gamebanana.com/mods/1"))


def test_every_download_part_url_is_validated():
    with pytest.raises(DownloadValidationError):
        validate_listing_payload(_payload(download_parts=[
            {"label": "پارت ۱", "url": GOOD_URL},
            {"label": "پارت ۲", "url": "javascript:alert(1)"},
        ]))


def test_publication_needs_at_least_one_part():
    with pytest.raises(DownloadValidationError):
        normalize_parts([], required=True)
    assert normalize_parts([], required=False) == []


def test_companies_are_limited_to_three():
    three = [{"name": f"C{i}", "logo": ""} for i in range(3)]
    assert len(validate_listing_payload(_payload(companies=three))["companies"]) == 3
    with pytest.raises(DownloadValidationError):
        validate_listing_payload(_payload(companies=[{"name": f"C{i}", "logo": ""} for i in range(4)]))


def test_gallery_images_accept_assets_paths_only_for_the_site():
    assert validate_image_ref("/assets/brand/website/Rank.png", field="images").startswith("/assets/")
    with pytest.raises(DownloadValidationError):
        validate_image_ref("/etc/passwd", field="images")
    with pytest.raises(DownloadValidationError):
        validate_image_ref("javascript:alert(1)", field="images")


def test_kind_accepts_persian_aliases_and_rejects_unknown():
    assert normalize_kind("مود") == "mod"
    assert normalize_kind("بازی") == "game"
    assert normalize_kind("پیشنهادی") == "featured"
    with pytest.raises(DownloadValidationError):
        normalize_kind("video")


def test_tags_are_trimmed_deduplicated_and_limited():
    assert normalize_tags(["Deadlock#", " deadlock# ", "Shader"]) == ["Deadlock#", "Shader"]
    with pytest.raises(DownloadValidationError):
        normalize_tags([f"t{i}" for i in range(13)])
    with pytest.raises(DownloadValidationError):
        normalize_tags(["bad<script>"])


def test_tag_key_ignores_case_and_hash():
    assert tag_key("Deadlock#") == tag_key(" deadlock ") == "deadlock"


def test_shortener_is_flagged_for_review():
    assert is_suspicious_host("https://bit.ly/abc123") is True
    assert is_suspicious_host(GOOD_URL) is False


def test_text_cleaner_strips_html_and_controls():
    with pytest.raises(DownloadValidationError):
        clean_text("<script>alert(1)</script>", field="title", min_length=3, max_length=120)
    assert clean_text("  مود   جدید ", field="title", min_length=3, max_length=120) == "مود جدید"


@pytest.mark.parametrize("overrides", [
    {"title": "ab"},
    {"title": "x" * 121},
    {"body": "کوتاه"},
    {"source_site_name": ""},
    {"download_parts": []},
])
def test_payload_field_limits(overrides):
    with pytest.raises(DownloadValidationError):
        validate_listing_payload(_payload(**overrides))


def test_slugify_keeps_persian_and_is_url_safe():
    slug = slugify("فارسی‌ساز Elden Ring 2026")
    assert " " not in slug
    assert "elden-ring" in slug


def test_publish_schema_forbids_unknown_fields():
    """The publishing panel writes a listing; nothing may smuggle a field past the schema."""
    with pytest.raises(ValidationError):
        DownloadPublishIn.model_validate({**_payload(), "contributor_id": 7, "made_up": "x"})
    assert DownloadPublishIn.model_validate({**_payload(), "status": "approved"}).status == "approved"


def _edition(**overrides):
    data = {"kind": "edition", "platform": "pc", "title": "نسخهٔ کامپیوتر",
            "size_label": "۲۶ مگابایت", "file_format": "zip",
            "download_parts": [{"label": "پارت ۱", "url": GOOD_URL}]}
    data.update(overrides)
    return data


def test_editions_accept_persian_platform_aliases_and_derive_a_title():
    rows = normalize_editions([_edition(platform="اندروید", title="")])
    assert rows[0]["platform"] == "android"
    assert rows[0]["title"].startswith("نسخهٔ")


def test_editions_refuse_bad_links_and_two_defaults_per_platform():
    with pytest.raises(DownloadValidationError):
        normalize_editions([_edition(download_parts=[{"label": "x", "url": "ftp://example.org/a"}])])
    with pytest.raises(DownloadValidationError):
        normalize_editions([_edition(platform="windows"), _edition(platform="pc")])
    # Two defaults on different platforms are fine: one build per platform.
    rows = normalize_editions([_edition(platform="pc"), _edition(platform="android")])
    assert [row["platform"] for row in rows] == ["pc", "android"]


def test_editions_are_capped_at_twelve():
    with pytest.raises(DownloadValidationError):
        normalize_editions([_edition() for _ in range(13)])


def test_moderation_action_is_limited():
    assert DownloadModerationIn(action="approve").action == "approve"
    with pytest.raises(ValidationError):
        DownloadModerationIn(action="publish")


@pytest.mark.parametrize("bare, expected", [
    ("gamebanana.com/mods/123456", "https://gamebanana.com/mods/123456"),
    ("www.nexusmods.com/eldenring/mods/510?tab=files", "https://www.nexusmods.com/eldenring/mods/510?tab=files"),
    ("cdn.example.org/files/patch.zip", "https://cdn.example.org/files/patch.zip"),
])
def test_schemeless_links_are_read_as_https(bare, expected):
    assert validate_url(bare) == expected


def test_script_schemes_are_still_refused_without_a_scheme_shortcut():
    for bad in ("javascript:alert(1)", "data:text/html;base64,AAAA", "//example.com/file.zip"):
        with pytest.raises(DownloadValidationError):
            validate_url(bad)


def test_the_same_link_may_be_used_more_than_once_in_one_listing():
    parts = normalize_parts([
        {"label": "پارت ۱", "url": GOOD_URL},
        {"label": "پارت ۲", "url": GOOD_URL},
    ])
    assert len(parts) == 2 and parts[0]["url"] == parts[1]["url"]
