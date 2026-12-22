import pytest
from pydantic import ValidationError
from app.api.site_content import DEFAULT_CONTENT, DraftIn

def content_with_ads(ads=None):
    value = {**DEFAULT_CONTENT}
    value["ads"] = ads if ads is not None else [
        {"image_url": "https://example.com/banner.webp", "url": "https://example.com", "active": True, "published": True}
    ]
    return value

def test_site_content_accepts_three_image_ad_slots():
    ads = [{"image_url": f"https://example{i}.com/banner.webp", "url": f"https://example{i}.com", "active": True, "published": True} for i in range(3)]
    DraftIn(content=content_with_ads(ads))

@pytest.mark.parametrize("image_url", ["http://example.com/banner.webp", "javascript:alert(1)", "//example.com/banner.webp"])
def test_site_content_rejects_non_https_ad_images(image_url):
    with pytest.raises(ValidationError):
        DraftIn(content=content_with_ads([{"image_url": image_url, "url": "https://example.com", "active": True, "published": True}]))

def test_site_content_rejects_more_than_eight_ads():
    # Release 75: up to eight ads share the site-content JSON (three shown, rotated by weight).
    ads = [{"image_url": f"https://example{i}.com/banner.webp", "url": f"https://example{i}.com", "active": True, "published": True} for i in range(8)]
    DraftIn(content=content_with_ads(ads))
    too_many = ads + [{"image_url": "https://example8.com/banner.webp", "url": "https://example8.com", "active": True, "published": True}]
    with pytest.raises(ValidationError):
        DraftIn(content=content_with_ads(too_many))


def test_site_content_ad_accepts_weight_window_and_mirrored_image():
    DraftIn(content=content_with_ads([{
        "image_url": "/data/uploads/mirrored/abc.webp", "url": "https://example.com", "active": True,
        "published": True, "weight": 40, "starts_at": "2026-12-20", "ends_at": "2026-12-31T23:59:00+03:30"
    }]))


@pytest.mark.parametrize("extra", [
    {"weight": 0}, {"weight": 101}, {"weight": True}, {"starts_at": "not-a-date"},
    {"starts_at": "2026-12-31", "ends_at": "2026-12-20"},
])
def test_site_content_ad_rejects_bad_weight_or_window(extra):
    ad = {"image_url": "https://example.com/banner.webp", "url": "https://example.com", "active": True, "published": True, **extra}
    with pytest.raises(ValidationError):
        DraftIn(content=content_with_ads([ad]))


def test_live_ads_filters_by_active_published_and_window():
    from datetime import datetime, timezone
    from app.api.site_content import _live_ads
    now = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)
    content = {"ads": [
        {"image_url": "https://e.com/a.webp", "url": "https://e.com", "active": True, "published": True},
        {"image_url": "https://e.com/b.webp", "url": "https://e.com", "active": False, "published": True},
        {"image_url": "https://e.com/c.webp", "url": "https://e.com", "active": True, "published": True, "ends_at": "2026-12-19"},
        {"image_url": "https://e.com/d.webp", "url": "https://e.com", "active": True, "published": True, "starts_at": "2026-12-25"},
        {"image_url": "", "url": "https://e.com", "active": True, "published": True, "title": "", "text": ""},
    ]}
    live = _live_ads(content, now=now)["ads"]
    assert len(live) == 1 and live[0]["image_url"] == "https://e.com/a.webp"


def test_site_content_accepts_text_only_ad_and_http_link():
    DraftIn(content=content_with_ads([
        {"image_url": "", "url": "http://example.com/offer", "title": "تخفیف", "text": "یک خط", "order": 2, "active": True, "published": True}
    ]))
