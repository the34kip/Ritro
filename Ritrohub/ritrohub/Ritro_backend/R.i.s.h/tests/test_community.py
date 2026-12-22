"""Headless tests for the community helpers that need no database or FastAPI app."""
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.community_text import (  # noqa: E402
    IMAGE_FAILED_FA,
    build_author_card,
    resolve_image_url,
    sanitize_community_body,
    slugify_title,
    validate_title,
)


def test_youtube_and_aparat_links_stay_and_first_becomes_player():
    body = "این ویدیو رو ببین https://youtu.be/dQw4w9WgXcQ و بعدش https://www.aparat.com/v/abcd1234"
    shown = sanitize_community_body(body)
    assert shown["video"] is not None
    assert shown["video"].provider == "youtube"
    assert shown["video"].embed == "https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ"
    assert "youtu.be/dQw4w9WgXcQ" in shown["text"]
    assert shown["removed"] == 0
    assert shown["images"] == []


def test_other_video_provider_is_stripped_from_shown_text():
    raw = "این لینک رو نگاه کن https://vimeo.com/123456789 و متن خودم"
    shown = sanitize_community_body(raw)
    assert "[لینک حذف شد]" in shown["text"]
    assert "vimeo.com" not in shown["text"]
    assert shown["video"] is None
    assert shown["removed"] == 1
    assert raw == "این لینک رو نگاه کن https://vimeo.com/123456789 و متن خودم"


def test_image_url_becomes_image_and_is_removed_from_text():
    shown = sanitize_community_body("عکس این مود https://cdn.example.com/pics/shot.JPG?a=1 رو ببین")
    assert shown["images"] == ["https://cdn.example.com/pics/shot.JPG?a=1"]
    assert "cdn.example.com" not in shown["text"]
    assert "عکس این مود" in shown["text"]


def test_unsafe_or_non_image_links_stay_plain_text():
    assert resolve_image_url("javascript:alert(1)") is None
    assert resolve_image_url("data:image/png;base64,AAAA") is None
    assert resolve_image_url("http://127.0.0.1/a.jpg") is None
    assert resolve_image_url("https://example.com/page") is None
    shown = sanitize_community_body("صفحه https://example.com/wiki/game رو بخون")
    assert shown["images"] == []
    assert "https://example.com/wiki/game" in shown["text"]


def test_at_most_three_images_are_kept():
    links = " ".join(f"https://img{index}.example.com/a.png" for index in range(4))
    shown = sanitize_community_body("تصاویر " + links)
    assert len(shown["images"]) == 3
    # The fourth stays as plain text rather than vanishing.
    assert "img3.example.com/a.png" in shown["text"]


def test_slugify_title_and_title_validation():
    assert slugify_title("کمک برای نصب مود!") == "کمک-برای-نصب-مود"
    assert slugify_title("   ") == "topic"
    assert len(slugify_title("x" * 200)) <= 70
    assert validate_title("  یک   عنوان   تازه ") == "یک عنوان تازه"
    try:
        validate_title("ا")
        assert False, "short title should raise"
    except ValueError as exc:
        assert "کوتاه" in str(exc)


def test_author_card_hides_level_when_switched_off_and_drops_unsafe_avatar():
    joined = datetime(2026, 12, 1, tzinfo=timezone.utc)
    last = datetime(2026, 12, 17, tzinfo=timezone.utc)
    user = SimpleNamespace(
        username="ali", display_name="علی", public_id="12345678",
        steam_avatar_url="javascript:alert(1)", google_avatar_url="", github_avatar_url="",
        created_at=joined, last_login_at=last, show_level=False, level=7,
        achievements_count=12, role="admin", email="secret@example.com",
    )
    card = build_author_card(user, topics_count=2, posts_count=5)
    assert card["display_name"] == "علی"
    assert card["avatar_url"] == ""
    assert card["monogram"] == "ع"
    assert card["profile_url"] == "/member/12345678"
    assert card["joined_month"] == 12 and card["joined_year"] == 2026
    assert card["last_seen_month"] == 12 and card["last_seen_year"] == 2026
    assert card["topics_count"] == 2 and card["posts_count"] == 5
    assert "level" not in card and "achievements" not in card
    assert "role" not in card and "email" not in card


def test_author_card_shows_level_and_achievements_when_shared():
    joined = datetime(2026, 11, 3, tzinfo=timezone.utc)
    user = SimpleNamespace(
        username="sara", display_name="سارا", public_id="87654321",
        steam_avatar_url="https://avatars.example.com/sara.png", google_avatar_url="",
        github_avatar_url="", created_at=joined, last_login_at=None,
        show_level=True, level=4, achievements_count=9,
    )
    card = build_author_card(user, topics_count=1, posts_count=0)
    assert card["level"] == 4 and card["achievements"] == 9
    assert card["avatar_url"] == "https://avatars.example.com/sara.png"
    assert "last_seen_month" in card and card["last_seen_month"] is None
    assert IMAGE_FAILED_FA


def test_comment_sanitize_lists_images_and_keeps_links_in_text():
    from app.services.video import sanitize_comment
    body = ("این گیف رو ببین https://media.tenor.com/abc/tenor.gif?x=1 "
            "و این عکس https://media.giphy.com/media/x/giphy.gif")
    shown = sanitize_comment(body)
    assert shown["images"] == [
        "https://media.tenor.com/abc/tenor.gif?x=1",
        "https://media.giphy.com/media/x/giphy.gif",
    ]
    # Unlike the community body, the comment keeps the address in the shown text.
    assert "media.tenor.com" in shown["text"]
    assert "media.giphy.com" in shown["text"]
    assert shown["video"] is None


def test_comment_sanitize_caps_images_at_three():
    body = " ".join(f"https://img{index}.example.com/a.png" for index in range(5))
    from app.services.video import sanitize_comment
    shown = sanitize_comment(body)
    assert len(shown["images"]) == 3
    assert len(shown["text"].split()) == 5


def test_community_guard_attributes_and_xp_kinds_exist():
    """Regression: a reply returned 500 because comment_guard.DUPLICATE_RATIO was missing."""
    import re
    from pathlib import Path
    from app.services import comment_guard, community, xp

    root = Path(__file__).resolve().parents[1]
    for path in (Path(community.__file__), root / "app" / "api" / "community.py"):
        text = path.read_text(encoding="utf-8")
        for name in set(re.findall(r"comment_guard\.([A-Za-z_][A-Za-z0-9_]*)", text)):
            assert hasattr(comment_guard, name), f"comment_guard.{name} missing ({path.name})"
    assert 0.8 <= comment_guard.DUPLICATE_RATIO <= 1.0
    assert community.DUPLICATE_WINDOW_SECONDS == comment_guard.DUPLICATE_WINDOW_SECONDS
    assert comment_guard.PER_HOUR >= 500 and comment_guard.PER_DAY >= 2500
    assert xp.RULES.get("community_reply") == 8
    assert xp.RULES.get("community_topic") == 15
