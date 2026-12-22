import pytest
from pydantic import ValidationError
from app.api.stickers import STICKERS, TextCommentIn


def test_sticker_catalog_has_unique_codes_and_no_binary_assets():
    codes = [item["code"] for item in STICKERS]
    assert len(codes) == 12
    assert len(codes) == len(set(codes))
    assert all(set(item) == {"code", "label", "emoji", "pack"} for item in STICKERS)


def test_comment_accepts_text_and_known_style_token():
    value = TextCommentIn(body="مود عالیه :ritro_fire:")
    assert value.body == "مود عالیه :ritro_fire:"


@pytest.mark.parametrize("field", ["image", "file", "attachment", "upload", "gif"])
def test_comment_rejects_any_attachment_field(field):
    with pytest.raises(ValidationError):
        TextCommentIn.model_validate({"body": "سلام", field: "payload"})


def test_comment_rejects_blank_or_oversized_text():
    with pytest.raises(ValidationError):
        TextCommentIn(body="   ")
    with pytest.raises(ValidationError):
        TextCommentIn(body="x" * 2001)
