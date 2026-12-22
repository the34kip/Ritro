"""Regression tests for the localization kind filter and the Persian share-card text."""
from app.services.downloads import KIND_LABELS_FA, KINDS, kind_filter, normalize_kind
from app.services import sharecards


def test_every_kind_has_a_persian_label():
    assert set(KIND_LABELS_FA) == set(KINDS)
    assert KIND_LABELS_FA["localization"] == "فارسی‌ساز"


def test_kind_filter_accepts_localization_and_aliases():
    assert kind_filter("localization") == "localization"
    assert kind_filter(" Localization ") == "localization"
    assert kind_filter("فارسی‌ساز") == "localization"
    assert kind_filter("فارسیساز") == "localization"
    assert kind_filter("unknown-kind") == ""
    assert normalize_kind("localization") == "localization"


def test_persian_text_is_shaped_and_ordered_for_rtl():
    shown = sharecards._shape_display("بازی")
    # Visual left-to-right order of «بازی»: ی ز ا ب, in their joining forms.
    assert [hex(ord(ch)) for ch in shown] == ["0xfbfc", "0xfeaf", "0xfe8d", "0xfe91"]
    # A ZWNJ breaks joining rather than disappearing.
    assert "\u200c" in sharecards._shape_display("فارسی\u200cساز")


def test_share_card_draws_in_both_shaping_paths(monkeypatch):
    class Row:
        id = 1
        title = "بازی"
        kind = "localization"
        summary = "ترجمه کامل متن بازی"
        description = ""
        version = "v1.0"
        file_format = "ZIP"
        file_size_label = "۲۶ مگابایت"
        companies = []
        images = []
        updated_at = published_at = last_update_at = None

    assert sharecards.draw_card(Row()).size == (1200, 630)
    monkeypatch.setattr(sharecards, "_HAS_RAQM", False)
    assert sharecards.draw_card(Row()).size == (1200, 630)
