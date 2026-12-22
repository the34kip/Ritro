"""Pure tests for the Telegram channel post text (release 100).

Standard library only: ``app.services.channel_caption`` touches no database and no network,
so the caption wording, trimming and the photo-to-text fallback are checked here. Run with:

    python3 tests/test_channel_caption_pure.py
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services import channel_caption as cap


class Listing:
    """A listing row, duck-typed: only the fields the caption reads."""

    def __init__(self, **values):
        self.id = values.get("id", 1)
        self.title = values.get("title", "فارسی ساز GTA V")
        self.kind = values.get("kind", "localization")
        self.version = values.get("version", "1.2")
        self.latest_version = values.get("latest_version", "")
        self.summary = values.get("summary", "ترجمه فارسی کامل بازی با زیرنویس روان")
        self.description = values.get("description", "توضیح بلندتر")
        self.tags = values.get("tags", ["Action#", "Open World"])
        self.file_size_label = values.get("file_size_label", "۲۴ مگابایت")
        self.file_format = values.get("file_format", "zip")
        self.images = values.get("images", ["/assets/cover.webp"])
        self.status = values.get("status", "approved")


class Patch:
    def __init__(self, **values):
        self.id = values.get("id", 7)
        self.version = values.get("version", "1.3")
        self.title = values.get("title", "رفع چند باگ متن")
        self.body = values.get("body", "متن تغییرات این نسخه")


URL = "https://ritrohub.ir/%D9%81%D8%A7%D8%B1%D8%B3%DB%8C-%D8%B3%D8%A7%D8%B2-GTA-V/Localization/1"


class ListingCaption(unittest.TestCase):
    def test_default_caption_has_the_clean_fields_in_order(self):
        text = cap.build_caption_text(Listing(), URL)
        lines = text.split("\n")
        self.assertEqual(lines[0], "«فارسی ساز GTA V»")
        self.assertEqual(lines[1], "فارسی ساز · نسخه 1.2")
        self.assertEqual(lines[2], "برچسب ها: Action، Open World")
        self.assertEqual(lines[3], "حجم: ZIP · ۲۴ مگابایت")
        self.assertIn("ترجمه فارسی کامل بازی", text)
        self.assertTrue(text.endswith(URL))
        self.assertLessEqual(len(text), cap.CAPTION_LIMIT)

    def test_fixed_wording_has_no_half_space(self):
        fixed = ("\n".join(cap.KIND_LABELS_FA.values()) + cap.BUTTON_TEXT
                 + cap.build_caption_text(Listing(), URL)
                 + cap.build_patch_caption_text(Listing(), Patch(), URL))
        # The listing's own data is kept as written; every word we author is plain.
        for word in ("فارسی‌ساز", "به‌روزرسانی", "نسخهٔ", "برچسب‌ها"):
            self.assertNotIn(word, fixed)
        self.assertIn("بروزرسانی «فارسی ساز GTA V»", cap.build_patch_caption_text(Listing(), Patch(), URL))

    def test_missing_fields_leave_clean_lines(self):
        bare = Listing(version="", summary="", description="", tags=[],
                       file_size_label="", file_format="")
        text = cap.build_caption_text(bare, URL)
        self.assertEqual(text, "«فارسی ساز GTA V»\nفارسی ساز\n\n" + URL)
        self.assertNotIn("\n\n\n", text)

    def test_summary_falls_back_to_description(self):
        row = Listing(summary="", description="توضیح جایگزین")
        self.assertIn("توضیح جایگزین", cap.build_caption_text(row, URL))

    def test_long_summary_is_cut_before_the_link(self):
        row = Listing(summary="کلمه " * 400)
        text = cap.build_caption_text(row, URL)
        self.assertLessEqual(len(text), cap.CAPTION_LIMIT)
        self.assertTrue(text.endswith(URL))
        self.assertIn("…", text)
        self.assertIn("«فارسی ساز GTA V»", text)

    def test_very_long_title_still_keeps_the_link(self):
        row = Listing(title="عنوان " * 400, summary="خلاصه")
        text = cap.build_caption_text(row, URL)
        self.assertLessEqual(len(text), cap.CAPTION_LIMIT)
        self.assertTrue(text.endswith(URL))

    def test_custom_template_has_size_tags_and_genre(self):
        template = "{kind} «{title}» — {version}\n{genre}\nحجم: {size} ({format})\n{url}"
        text = cap.build_caption_text(Listing(), URL, template)
        self.assertIn("فارسی ساز «فارسی ساز GTA V» — 1.2", text)
        self.assertIn("Action، Open World", text)
        self.assertIn("۲۴ مگابایت (zip)", text)
        self.assertTrue(text.endswith(URL))

    def test_bad_template_falls_back_to_the_default(self):
        text = cap.build_caption_text(Listing(), URL, "{unknown} {nope}")
        self.assertTrue(text.startswith("«فارسی ساز GTA V»"))

    def test_patch_caption_keeps_the_link_when_body_is_long(self):
        patch = Patch(body="خط " * 900)
        text = cap.build_patch_caption_text(Listing(), patch, URL)
        self.assertLessEqual(len(text), cap.CAPTION_LIMIT)
        self.assertTrue(text.endswith(URL))
        self.assertTrue(text.startswith("بروزرسانی «فارسی ساز GTA V»"))


class SendPost(unittest.TestCase):
    def test_cover_post_uses_send_photo(self):
        calls = []
        out = cap.send_post("متن", URL, "https://ritrohub.ir/cover.webp", "@Ritro_peak",
                            caller=lambda method, params: calls.append((method, params)) or {"ok": True})
        self.assertTrue(out["ok"])
        self.assertEqual(calls[0][0], "sendPhoto")
        self.assertEqual(calls[0][1]["photo"], "https://ritrohub.ir/cover.webp")

    def test_missing_cover_goes_as_text_with_the_link(self):
        calls = []
        out = cap.send_post("متن", URL, "", "@Ritro_peak",
                            caller=lambda method, params: calls.append((method, params)) or {"ok": True})
        self.assertTrue(out["ok"])
        self.assertEqual(calls[0][0], "sendMessage")
        self.assertEqual(calls[0][1]["text"], "متن")
        self.assertNotIn("disable_web_page_preview", calls[0][1])

    def test_broken_cover_falls_back_to_a_text_post(self):
        calls = []

        def caller(method, params):
            calls.append((method, params))
            if method == "sendPhoto":
                return {"ok": False, "error": "Bad Request: wrong type of the web page content"}
            return {"ok": True}

        out = cap.send_post("متن", URL, "https://ritrohub.ir/broken.jpg", "@Ritro_peak",
                            caller=caller)
        self.assertTrue(out["ok"])
        self.assertEqual([call[0] for call in calls], ["sendPhoto", "sendMessage"])

    def test_a_chat_error_is_not_retried_as_text(self):
        calls = []

        def caller(method, params):
            calls.append(method)
            return {"ok": False, "error": "Bad Request: chat not found"}

        out = cap.send_post("متن", URL, "https://ritrohub.ir/cover.webp", "@Ritro_peak",
                            caller=caller)
        self.assertFalse(out["ok"])
        self.assertEqual(calls, ["sendPhoto"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
