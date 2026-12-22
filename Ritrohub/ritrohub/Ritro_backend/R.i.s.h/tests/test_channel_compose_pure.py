"""Pure tests for the owner's composed Telegram channel post (release 103).

Standard library only: ``app.services.channel_compose`` touches no database and no network,
so the text limits, the inline buttons (url / callback / copy text), the preview payload
and the photo-to-text fallback are checked here. Run with:

    python3 tests/test_channel_compose_pure.py
"""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services import channel_compose as compose


class TextRules(unittest.TestCase):
    def test_plain_text_is_stripped_and_kept(self):
        self.assertEqual(compose.normalize_text("  سلام دنیا \n"), "سلام دنیا")

    def test_empty_text_without_image_is_refused(self):
        with self.assertRaises(compose.ComposeError):
            compose.normalize_text("   ")

    def test_empty_text_with_image_is_allowed(self):
        self.assertEqual(compose.normalize_text("", has_image=True), "")

    def test_text_limit_without_image_is_4096(self):
        compose.normalize_text("x" * compose.TEXT_LIMIT)
        with self.assertRaises(compose.ComposeError):
            compose.normalize_text("x" * (compose.TEXT_LIMIT + 1))

    def test_caption_limit_with_image_is_1024(self):
        compose.normalize_text("x" * compose.CAPTION_LIMIT, has_image=True)
        with self.assertRaises(compose.ComposeError):
            compose.normalize_text("x" * (compose.CAPTION_LIMIT + 1), has_image=True)

    def test_image_url_must_be_http_or_https(self):
        self.assertEqual(compose.validate_image_url("https://ritrohub.ir/a.webp"),
                         "https://ritrohub.ir/a.webp")
        with self.assertRaises(compose.ComposeError):
            compose.validate_image_url("javascript:alert(1)")
        with self.assertRaises(compose.ComposeError):
            compose.validate_image_url("/assets/local.png")


class ButtonRules(unittest.TestCase):
    def test_url_whatsapp_and_tg_buttons(self):
        rows = compose.normalize_buttons([
            {"text": "واتساپ", "url": "https://wa.me/989121234567"},
            {"text": "کانال", "url": "https://t.me/Ritro_peak"},
        ])
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0][0], {"text": "واتساپ", "url": "https://wa.me/989121234567"})
        self.assertEqual(rows[1][0]["url"], "https://t.me/Ritro_peak")

    def test_callback_and_copy_text_buttons(self):
        rows = compose.normalize_buttons([
            {"text": "کد", "callback_data": "code:1"},
            {"text": "کپی", "copy_text": "Ritro123"},
        ])
        self.assertEqual(rows[0][0]["callback_data"], "code:1")
        self.assertEqual(rows[1][0]["copy_text"], {"text": "Ritro123"})

    def test_same_row_number_sits_side_by_side(self):
        rows = compose.normalize_buttons([
            {"text": "الف", "url": "https://a.example", "row": 0},
            {"text": "ب", "url": "https://b.example", "row": 0},
            {"text": "ج", "url": "https://c.example"},
        ])
        self.assertEqual([len(row) for row in rows], [2, 1])
        self.assertEqual([b["text"] for b in rows[0]], ["الف", "ب"])

    def test_bad_url_scheme_is_refused(self):
        with self.assertRaises(compose.ComposeError):
            compose.normalize_buttons([{"text": "x", "url": "javascript:alert(1)"}])

    def test_button_needs_exactly_one_action(self):
        with self.assertRaises(compose.ComposeError):
            compose.normalize_buttons([{"text": "x"}])
        with self.assertRaises(compose.ComposeError):
            compose.normalize_buttons([{"text": "x", "url": "https://a.example", "callback_data": "y"}])

    def test_empty_label_is_refused(self):
        with self.assertRaises(compose.ComposeError):
            compose.normalize_buttons([{"text": "  ", "url": "https://a.example"}])

    def test_limits_on_count_and_label(self):
        with self.assertRaises(compose.ComposeError):
            compose.normalize_buttons([{"text": "x" * 65, "url": "https://a.example"}])
        many = [{"text": f"b{i}", "url": "https://a.example"} for i in range(compose.MAX_BUTTONS + 1)]
        with self.assertRaises(compose.ComposeError):
            compose.normalize_buttons(many)

    def test_reply_markup_json_shape(self):
        rows = compose.normalize_buttons([{"text": "باز کن", "url": "https://ritrohub.ir"}])
        markup = json.loads(compose.build_reply_markup(rows))
        self.assertEqual(markup, {"inline_keyboard": [[{"text": "باز کن", "url": "https://ritrohub.ir"}]]})
        self.assertEqual(compose.build_reply_markup([]), "")

    def test_keyboard_buttons_keep_rows_for_editing(self):
        rows = compose.normalize_buttons([
            {"text": "الف", "url": "https://a.example", "row": 0},
            {"text": "ب", "callback_data": "cb", "row": 0},
        ])
        flat = compose.keyboard_buttons(rows)
        self.assertEqual([item["row"] for item in flat], [0, 0])
        self.assertEqual(flat[1]["callback_data"], "cb")


class PreviewAndSend(unittest.TestCase):
    def test_preview_uses_the_same_rules(self):
        preview = compose.preview_payload(
            text="سلام", image_url="https://ritrohub.ir/c.webp",
            buttons=[{"text": "سایت", "url": "https://ritrohub.ir"}])
        self.assertEqual(preview["text"], "سلام")
        self.assertEqual(preview["image_url"], "https://ritrohub.ir/c.webp")
        self.assertEqual(preview["buttons"][0][0]["text"], "سایت")

    def test_text_post_goes_as_send_message_with_keyboard(self):
        calls = []

        def caller(method, params):
            calls.append((method, params))
            return {"ok": True, "result": {"message_id": 77}, "error": ""}

        rows = compose.normalize_buttons([{"text": "سایت", "url": "https://ritrohub.ir"}])
        out = compose.send_compose(text="سلام", image="", rows=rows,
                                   channel="@Ritro_peak", caller=caller)
        self.assertTrue(out["ok"])
        self.assertEqual(out["message_id"], 77)
        self.assertEqual(calls[0][0], "sendMessage")
        self.assertEqual(calls[0][1]["chat_id"], "@Ritro_peak")
        self.assertIn("inline_keyboard", calls[0][1]["reply_markup"])

    def test_photo_post_goes_as_send_photo_with_caption(self):
        calls = []

        def caller(method, params):
            calls.append((method, params))
            return {"ok": True, "result": {"message_id": 5}, "error": ""}

        out = compose.send_compose(text="عکس", image="https://ritrohub.ir/c.webp",
                                   rows=[], channel="@Ritro_peak", caller=caller)
        self.assertTrue(out["ok"])
        self.assertEqual(calls[0][0], "sendPhoto")
        self.assertEqual(calls[0][1]["caption"], "عکس")
        self.assertNotIn("reply_markup", calls[0][1])

    def test_broken_photo_falls_back_to_text(self):
        calls = []

        def caller(method, params):
            calls.append(method)
            if method == "sendPhoto":
                return {"ok": False, "error": "Bad Request: wrong type of the web page content"}
            return {"ok": True, "result": {"message_id": 9}, "error": ""}

        out = compose.send_compose(text="متن", image="https://ritrohub.ir/bad.jpg",
                                   rows=[], channel="@Ritro_peak", caller=caller)
        self.assertTrue(out["ok"])
        self.assertEqual(out["message_id"], 9)
        self.assertEqual(calls, ["sendPhoto", "sendMessage"])

    def test_chat_error_is_not_retried(self):
        calls = []

        def caller(method, params):
            calls.append(method)
            return {"ok": False, "error": "Bad Request: chat not found"}

        out = compose.send_compose(text="متن", image="https://ritrohub.ir/c.webp",
                                   rows=[], channel="@Ritro_peak", caller=caller)
        self.assertFalse(out["ok"])
        self.assertEqual(calls, ["sendPhoto"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
