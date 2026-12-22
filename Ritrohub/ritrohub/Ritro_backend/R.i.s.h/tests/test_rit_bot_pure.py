"""Pure-logic tests for the ریت bot (release 53).

Standard library only, and no database: `app.services.rit_bot` imports nothing from the app
at import time, so everything the bot decides by reading text is checked here without a
FastAPI app, SQLAlchemy or a network. Run with:

    python -m unittest tests/test_rit_bot_pure.py
    python -m pytest tests/test_rit_bot_pure.py
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services import archive_search as arch
from app.services import rit_bot as bot


# --- fixtures ---------------------------------------------------------------------------

TME_PAGE = """
<html><body><section class="tgme_channel_history">
<div class="tgme_widget_message_wrap js-widget_message_wrap">
  <div class="tgme_widget_message text_not_supported js-widget_message" data-post="Archatech_farsisaz/129" data-view="x">
    <div class="tgme_widget_message_text js-message_text" dir="auto">
      <b>🎮</b> Out Last 1<br/><b>📦</b> فارسی‌ساز: v2.0<br/><b>🛠</b> سازنده: ArchaZernevis
    </div>
    <a class="tgme_widget_message_document_wrap" href="https://t.me/Archatech_farsisaz/129">
      <div class="tgme_widget_message_document_title">OutLast-1-v2.0.zip</div>
      <div class="tgme_widget_message_document_extra">120 MB</div>
    </a>
    <a class="tgme_widget_message_date" href="https://t.me/Archatech_farsisaz/129"><time>10:54</time></a>
  </div>
</div>
<div class="tgme_widget_message_wrap js-widget_message_wrap">
  <div class="tgme_widget_message text_not_supported js-widget_message" data-post="Archatech_farsisaz/131" data-view="x">
    <div class="tgme_widget_message_text js-message_text" dir="auto">
      <b>🎮</b> Death Stranding 2<br/><b>🔑</b> رمز: archatech &amp; more
      <div class="tgme_widget_message_link_preview"><a href="https://example.com">داخل پیش‌نمایش</a></div>
    </div>
    <a class="tgme_widget_message_document_wrap" href="https://t.me/Archatech_farsisaz/131">
      <div class="tgme_widget_message_document_title">DeathStranding2-fa.zip</div>
    </a>
  </div>
</div>
<div class="tgme_widget_message_wrap js-widget_message_wrap">
  <div class="tgme_widget_message text_not_supported js-widget_message" data-post="SomeOtherChannel/77">
    <div class="tgme_widget_message_text js-message_text">پست کانال دیگر</div>
  </div>
</div>
<div class="tgme_widget_message_wrap js-widget_message_wrap">
  <div class="tgme_widget_message js-widget_message" data-post="Archatech_farsisaz/132">
    <div class="tgme_widget_message_photo_wrap"></div>
  </div>
</div>
<div class="tgme_widget_message_wrap js-widget_message_wrap">
  <div class="tgme_widget_message js-widget_message" data-post="Archatech_farsisaz/133">
    <div class="tgme_widget_message_text js-message_text" dir="auto">
      <b>🎮</b> Text Only Game<br/><b>📦</b> فقط متن بدون فایل
    </div>
  </div>
</div>
</section></body></html>
"""


# Release 96: NexusGamesIR publishes a فارسی‌ساز announcement as text + bot link, with no
# attached document (post 9419 is the real Angel Engine post).
NEXUS_PAGE = """
<html><body><section class="tgme_channel_history">
<div class="tgme_widget_message_wrap js-widget_message_wrap">
  <div class="tgme_widget_message js-widget_message" data-post="NexusGamesIR/9419">
    <div class="tgme_widget_message_text js-message_text" dir="auto">
      ⁺₊ بازی کاملاً فارسی‌شده ⊰ Angel Engine ⊱<br/>
      🎮 یه تجربه‌ی عجیب و قشنگ<br/>
      📥 دانلود فارسی‌ساز از ربات (<a href="https://t.me/nexusgameir_bot?start=9419">لینک</a>)
    </div>
    <a class="tgme_widget_message_date" href="https://t.me/NexusGamesIR/9419"><time>12:00</time></a>
  </div>
</div>
<div class="tgme_widget_message_wrap js-widget_message_wrap">
  <div class="tgme_widget_message js-widget_message" data-post="NexusGamesIR/9420">
    <div class="tgme_widget_message_text js-message_text" dir="auto">
      ⁺₊ بازی کاملاً فارسی‌شده ⊰ DISPATCH ⊱<br/>
      📥 دانلود فارسی‌ساز از ربات (<a href="https://t.me/nexusgameir_bot?start=9420">لینک</a>)
      یا <a href="https://mega.nz/file/abc123">مگا</a>
    </div>
    <a class="tgme_widget_message_date" href="https://t.me/NexusGamesIR/9420"><time>12:05</time></a>
  </div>
</div>
<div class="tgme_widget_message_wrap js-widget_message_wrap">
  <div class="tgme_widget_message js-widget_message" data-post="NexusGamesIR/9421">
    <div class="tgme_widget_message_text js-message_text" dir="auto">
      ⁺₊ بازی کاملاً فارسی‌شده ⊰ ULTRAKILL ⊱<br/>
      <a href="https://t.me/nexusgameir_bot?start=9421">لینک</a>
    </div>
    <a class="tgme_widget_message_video_player" href="https://t.me/NexusGamesIR/9421"></a>
  </div>
</div>
<div class="tgme_widget_message_wrap js-widget_message_wrap">
  <div class="tgme_widget_message js-widget_message" data-post="NexusGamesIR/9422">
    <div class="tgme_widget_message_text js-message_text" dir="auto">
      ⁺₊ بازی کاملاً فارسی‌شده ⊰ Hades ⊱<br/>
      <a href="https://t.me/nexusgameir_bot?start=9422">لینک</a>
    </div>
    <div class="tgme_widget_message_poll"></div>
  </div>
</div>
<div class="tgme_widget_message_wrap js-widget_message_wrap">
  <div class="tgme_widget_message js-widget_message" data-post="NexusGamesIR/9423">
    <div class="tgme_widget_message_text js-message_text" dir="auto">
      اخبار امروز بازی‌ها: <a href="https://example.com/news">ادامه خبر</a>
    </div>
  </div>
</div>
<div class="tgme_widget_message_wrap js-widget_message_wrap">
  <div class="tgme_widget_message js-widget_message" data-post="NexusGamesIR/9424">
    <div class="tgme_widget_message_photo_wrap"></div>
    <a class="tgme_widget_message_date" href="https://t.me/NexusGamesIR/9424"><time>12:10</time></a>
  </div>
</div>
</section></body></html>
"""


class Row:
    """A listing row, duck-typed: the bot only reads these attributes."""

    def __init__(self, id, title, size="", tags=None, published=None, kind="localization"):
        self.id = id
        self.title = title
        self.file_size_label = size
        self.tags = tags or []
        self.published_at = published
        self.kind = kind


class FakeAPI:
    def __init__(self):
        self.sent = []
        self.fail = False

    def send_message(self, chat_id, text, *, reply_to=None, disable_preview=True,
                     preview_url="", timeout=None):
        self.sent.append({"chat_id": chat_id, "text": text, "reply_to": reply_to,
                          "preview_url": preview_url})
        return {"ok": not self.fail, "error": "boom" if self.fail else ""}


def group_update(text, *, chat_id=-1001234, message_id=10, is_bot=False, long_text=False,
                 reply_to_bot=False):
    message = {
        "message_id": message_id,
        "from": {"id": 555, "is_bot": is_bot},
        "chat": {"id": chat_id, "type": "supergroup"},
        "text": (text * 200) if long_text else text,
    }
    if reply_to_bot:
        message["reply_to_message"] = {
            "message_id": 9,
            "from": {"id": 999, "is_bot": True, "username": bot.BOT_USERNAME},
            "chat": {"id": chat_id, "type": "supergroup"},
            "text": "چند تا جا پیدا کردم",
        }
    return {"update_id": 1, "message": message}


def private_update(text, *, chat_id=777, message_id=20):
    return {"update_id": 2, "message": {
        "message_id": message_id,
        "from": {"id": 777, "is_bot": False},
        "chat": {"id": chat_id, "type": "private"},
        "text": text,
    }}


# --- text -------------------------------------------------------------------------------

class Normalize(unittest.TestCase):
    def test_unifies_the_persian_variants(self):
        self.assertEqual(bot.normalize("فارسی‌ساز"), "فارسی ساز")
        self.assertEqual(bot.normalize("فارسي‌ساز"), "فارسی ساز")     # Arabic ي
        self.assertEqual(bot.normalize("فارسيساز"), "فارسیساز")
        self.assertEqual(bot.compact("فارسیساز"), bot.compact("فارسی ساز"))
        self.assertEqual(bot.normalize("كتاب"), "کتاب")               # Arabic ك
        self.assertEqual(bot.normalize("GTA   V"), "gta v")
        self.assertEqual(bot.normalize("رد‌دد"), "رد دد")

    def test_persian_digits_become_ascii(self):
        self.assertEqual(bot.normalize("رد دد ۲"), "رد دد 2")
        self.assertEqual(bot.normalize("v۱.۵"), "v1.5")

    def test_compact_ignores_spacing_and_punctuation(self):
        for spelling in ("فارسی ساز", "فارسی‌ساز", "فارسیساز", "فارسی-ساز", "فارسی.ساز"):
            self.assertEqual(bot.compact(spelling), bot.compact("فارسی ساز"), spelling)

    def test_fa_digits(self):
        self.assertEqual(bot.fa_digits("26 MB"), "۲۶ MB")
        self.assertEqual(bot.fa_digits(""), "")


class Similarity(unittest.TestCase):
    def test_same_text(self):
        self.assertEqual(bot.similarity("GTA V", "gta v"), 1.0)

    def test_query_inside_the_title(self):
        self.assertGreaterEqual(bot.similarity("gta v", "فارسی‌ساز GTA V"), 0.9)

    def test_unrelated_is_below_the_threshold(self):
        self.assertLess(bot.similarity("gta v", "فارسی‌ساز سایلنت هیل"), bot.MATCH_THRESHOLD)
        self.assertLess(bot.similarity("gta v", "فارسی‌ساز GTA IV"), bot.MATCH_THRESHOLD)

    def test_persian_and_empty(self):
        self.assertGreaterEqual(bot.similarity("سایبرپانک", "فارسی‌ساز سایبرپانک ۲۰۷۷"), 0.9)
        self.assertEqual(bot.similarity("", "هرچی"), 0.0)

    def test_repo_spellings_and_alias(self):
        needle = "🎮 R.E.P.O"
        for query in ("R.E.P.O", "REPO", "Repo", "repo", "رپو"):
            self.assertGreaterEqual(bot.similarity(query, needle), bot.MATCH_THRESHOLD, query)
            self.assertGreaterEqual(bot.similarity(query, "فارسی‌ساز R.E.P.O"), bot.MATCH_THRESHOLD, query)

    def test_dots_and_punctuation_are_stripped(self):
        self.assertEqual(bot.normalize("R.E.P.O"), "repo")
        self.assertEqual(bot.normalize("R.E.P.O?"), "repo")
        self.assertEqual(bot.normalize("v۱.۵"), "v1.5")

    def test_persian_aliases_numbers_and_roman_numerals(self):
        for query in ("جی تی ای شیش", "gta6", "gta Vi", "GTA VI", "شیش"):
            self.assertGreaterEqual(bot.similarity(query, "فارسی‌ساز GTA 6"), bot.MATCH_THRESHOLD, query)
            self.assertGreaterEqual(bot.similarity(query, "فارسی‌ساز GTA VI"), bot.MATCH_THRESHOLD, query)
        self.assertGreaterEqual(bot.similarity("جی تی ای", "فارسی‌ساز GTA V"), bot.MATCH_THRESHOLD)
        self.assertLess(bot.similarity("gta6", "فارسی‌ساز GTA V"), bot.MATCH_THRESHOLD)

    def test_persian_hollow_knight_spellings(self):
        # Release 86: the owner asked for «فارسی ساز هالونایت رو کسی داره ؟».
        for query in ("هالونایت", "هالو نایت"):
            self.assertGreaterEqual(bot.similarity(query, "Hollow Knight"), bot.MATCH_THRESHOLD, query)
            self.assertGreaterEqual(bot.similarity(query, "فارسی‌ساز Hollow Knight"), bot.MATCH_THRESHOLD, query)
            self.assertGreaterEqual(bot.similarity(query, "🎮 Hollow Knight"), bot.MATCH_THRESHOLD, query)
        self.assertLess(bot.similarity("هالونایت", "فارسی‌ساز Lies Of P"), bot.MATCH_THRESHOLD)
        self.assertLess(bot.similarity("red dead redemption", "Lies Of P"), bot.MATCH_THRESHOLD)
        self.assertLess(bot.similarity("red dead redemption", "فارسی‌ساز Lies Of P"), bot.MATCH_THRESHOLD)

    def test_consonant_skeleton_loose_match(self):
        self.assertGreaterEqual(bot.similarity("سایبرپانک", "Cyberpunk 2077"), bot.MATCH_THRESHOLD)
        self.assertGreaterEqual(bot.similarity("رد دد", "Red Dead Redemption 2"), bot.MATCH_THRESHOLD)
        self.assertLess(bot.similarity("رد دد", "فارسی‌ساز Hollow Knight"), bot.MATCH_THRESHOLD)

    def test_partial_names_match(self):
        # Release 92: a partial name is enough for the game it points at.
        self.assertGreaterEqual(bot.similarity("gta", "GTA V"), bot.MATCH_THRESHOLD)
        self.assertGreaterEqual(bot.similarity("gta", "فارسی‌ساز GTA V"), bot.MATCH_THRESHOLD)
        self.assertGreaterEqual(bot.similarity("gta", "GTA 6"), bot.MATCH_THRESHOLD)
        self.assertGreaterEqual(bot.similarity("رد دد", "Red Dead Redemption 2"), bot.MATCH_THRESHOLD)
        self.assertLess(bot.similarity("gta", "Red Dead Redemption 2"), bot.MATCH_THRESHOLD)

    def test_edition_and_remaster_words_are_ignored(self):
        for candidate in ("GTA V Definitive Edition", "GTA V Remastered", "فارسی‌ساز GTA V"):
            self.assertGreaterEqual(bot.similarity("GTA V", candidate), bot.MATCH_THRESHOLD, candidate)
        self.assertGreaterEqual(bot.similarity("hollow knight", "Hollow Knight Remastered"),
                                bot.MATCH_THRESHOLD)
        self.assertGreaterEqual(bot.similarity("سایبرپانک", "Cyberpunk 2077 Ultimate Edition"),
                                bot.MATCH_THRESHOLD)

    def test_diacritics_and_persian_transliterations(self):
        self.assertEqual(bot.normalize("سَایبِرپانک"), "سایبرپانک")
        self.assertEqual(bot.normalize("رد دَد ۲"), "رد دد 2")
        for query in ("جی تی ای ۵", "جی تی ای پنج", "gta v", "gta 5"):
            self.assertGreaterEqual(bot.similarity(query, "فارسی‌ساز GTA V"),
                                    bot.MATCH_THRESHOLD, query)
        for query in ("هالونایت", "هالو نایت"):
            self.assertGreaterEqual(bot.similarity(query, "Hollow Knight"),
                                    bot.MATCH_THRESHOLD, query)
        self.assertLess(bot.similarity("gta 6", "GTA V"), bot.MATCH_THRESHOLD)


class Triggers(unittest.TestCase):
    def yes(self, text, game):
        self.assertEqual(bot.analyse_message(text), (True, game), text)

    def no(self, text):
        self.assertEqual(bot.analyse_message(text), (False, ""), text)

    def test_farsisaz_spellings(self):
        self.yes("کسی فارسی ساز GTA V رو داره؟", "gta v")
        self.yes("کسی فارسی‌ساز رد دد ۲ داره؟", "رد دد 2")
        self.yes("فارسیساز سکیرو هست؟", "سکیرو")

    def test_question_without_the_word(self):
        self.yes("کسی Red Dead Redemption 2 رو داره؟", "red dead redemption 2")
        self.yes("کسی cyberpunk رو داره؟", "cyberpunk")

    def test_game_before_the_word(self):
        self.yes("بازی فارسساز برای resident evil 4 داشته باشه؟", "resident evil 4")

    def test_fillers_are_not_a_game(self):
        self.no("کسی هست؟")
        self.no("فارسی ساز")
        self.no("کسی چی داره؟")
        self.no("فارسی‌ساز‌ها کجان؟")

    def test_unrelated_chat_is_left_alone(self):
        self.no("قوانین گروه رو کی نوشته؟")
        self.no("دوتا ۲ بلدین؟")
        self.no("")
        self.no("سلام بچه‌ها")

    def test_an_unfinished_request_gets_no_game(self):
        self.no("فارسی ساز به‌روز شد")
        self.no("فارسی‌ساز چیه؟")
        self.no("قوانین فارسی ساز رو کی نوشته؟")

    def test_extract_game_cuts_the_tail(self):
        self.assertEqual(bot.extract_game("فارسی‌ساز سایبرپانک ۲۰۷۷ رو می‌خوام"), "سایبرپانک 2077")
        self.assertEqual(bot.extract_game("کسی فارسی ساز gta v رو داره؟ لطفا"), "gta v")
        self.assertEqual(bot.extract_game("فارسی‌ساز بازی Transport Fever 3 وجود داره؟"),
                         "transport fever 3")

    def test_extract_game_strips_leading_and_trailing_fillers(self):
        # Release 86 live example: «از» must not leak into the game name.
        self.assertEqual(bot.extract_game("فارسی ساز از Hollow knight رو کسی داره ؟"), "hollow knight")
        self.assertEqual(bot.extract_game("فارسی ساز توی Hollow knight رو کسی داره ؟"), "hollow knight")
        self.assertEqual(bot.extract_game("فارسی ساز برای Hollow knight رو کسی داره ؟"), "hollow knight")
        self.assertEqual(bot.extract_game("فارسی ساز با Hollow knight رو کسی داره ؟"), "hollow knight")
        self.assertEqual(bot.extract_game("فارسی ساز هالونایت رو کسی داره ؟"), "هالونایت")
        self.yes("فارسی ساز هالونایت رو کسی داره ؟", "هالونایت")
        self.yes("فارسی ساز از Hollow knight رو کسی داره ؟", "hollow knight")

    def test_extract_game_strips_fillers_and_command(self):
        self.assertEqual(bot.extract_game("فارسی ساز رپو"), "رپو")
        self.assertEqual(bot.extract_game("فارسی ساز رپو رو کسی داره ؟"), "رپو")
        self.assertEqual(bot.extract_game("کسی فارسی ساز فلان بازی رو داره"), "فلان")
        self.assertEqual(bot.extract_game("/rit Repo"), "repo")
        self.assertEqual(bot.extract_game("/rit R.E.P.O"), "repo")
        self.yes("فارسی ساز رپو رو کسی داره ؟", "رپو")
        self.yes("/rit R.E.P.O", "repo")

    def test_chatter_about_the_bot_is_left_alone(self):
        self.no("هنوز خیلی ایراد داره")
        self.no("باید درست شه")
        self.no("فارسی سازی از «هنوز خیلی ایراد»")
        self.no("فارسی ساز GTA V خیلی خوبه")


class Commands(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(bot.parse_command("/rit"), ("rit", ""))
        self.assertEqual(bot.parse_command("/rit gta v"), ("rit", "gta v"))
        self.assertEqual(bot.parse_command("/rit@Ritro_peak_bot gta v"), ("rit", "gta v"))
        self.assertEqual(bot.parse_command(" /start"), ("start", ""))
        self.assertEqual(bot.parse_command("سلام"), ("", ""))
        self.assertEqual(bot.parse_command(""), ("", ""))

    def test_question_phrase(self):
        for text in ("کسی داره؟", "کسی GTA رو داره", "وجود داره؟", "داشته باشه؟"):
            self.assertTrue(bot.has_question_phrase(text), text)
        for text in ("سلام", "قوانین گروه", "دوتا ۲ بلدین؟"):
            self.assertFalse(bot.has_question_phrase(text), text)


# --- archive ----------------------------------------------------------------------------

class ArchiveParse(unittest.TestCase):
    def test_posts_id_url_text(self):
        posts = arch.parse_posts(TME_PAGE)
        self.assertEqual([post["id"] for post in posts], [129, 131])
        self.assertEqual(posts[0]["url"], "https://t.me/Archatech_farsisaz/129")
        self.assertIn("Out Last 1", posts[0]["text"])
        self.assertIn("فارسی‌ساز", posts[0]["text"])

    def test_other_channels_and_empty_posts_are_skipped(self):
        texts = " ".join(post["text"] for post in arch.parse_posts(TME_PAGE))
        self.assertNotIn("پست کانال دیگر", texts)
        self.assertEqual(len(arch.parse_posts(TME_PAGE)), 2)

    def test_entities_and_line_breaks(self):
        posts = arch.parse_posts(TME_PAGE)
        self.assertIn("& more", posts[1]["text"])
        self.assertIn("\n", posts[1]["text"])
        self.assertNotIn("<br", posts[1]["text"])

    def test_nested_div_does_not_cut_the_text(self):
        # The preview div inside the text div must not end the text early.
        self.assertIn("رمز", arch.parse_posts(TME_PAGE)[1]["text"])

    def test_text_only_posts_are_skipped(self):
        posts = arch.parse_posts(TME_PAGE)
        self.assertNotIn(133, [post["id"] for post in posts])
        self.assertNotIn("Text Only Game", " ".join(post["text"] for post in posts))

    def test_document_post_without_caption_uses_file_name(self):
        page = """
        <div class="tgme_widget_message" data-post="Archatech_farsisaz/200">
          <a class="tgme_widget_message_document_wrap" href="https://t.me/Archatech_farsisaz/200">
            <div class="tgme_widget_message_document_title">Stray-fa.zip</div>
          </a>
        </div>
        """
        posts = arch.parse_posts(page)
        self.assertEqual([post["id"] for post in posts], [200])
        self.assertIn("Stray-fa.zip", posts[0]["text"])
        self.assertTrue(arch.has_document(page))

    def test_zip_link_counts_as_a_file_post(self):
        page = """
        <div class="tgme_widget_message" data-post="Archatech_farsisaz/201">
          <div class="tgme_widget_message_text js-message_text">🎮 Stray<br/>دانلود از <a href="https://example.com/Stray.zip">اینجا</a></div>
        </div>
        """
        self.assertEqual([post["id"] for post in arch.parse_posts(page)], [201])

    def test_near_file_post_and_file_mention_are_kept(self):
        page = """
        <div class="tgme_widget_message" data-post="Archatech_farsisaz/301">
          <div class="tgme_widget_message_text js-message_text">🎮 Stray<br/>فایل فارسی ساز: Stray-fa.zip</div>
        </div>
        <div class="tgme_widget_message" data-post="Archatech_farsisaz/302">
          <div class="tgme_widget_message_text js-message_text">🎮 Hades<br/>فایل رو اینجا گذاشتم: <a href="https://t.me/Archatech_farsisaz/301">پست</a></div>
        </div>
        """
        self.assertEqual([post["id"] for post in arch.parse_posts(page)], [301, 302])

    def test_link_collection_post_is_skipped(self):
        links = "".join(
            f'<a href="https://example.com/file{i}.zip">لینک {i}</a><br/>' for i in range(10)
        )
        page = f"""
        <div class="tgme_widget_message" data-post="Archatech_farsisaz/310">
          <div class="tgme_widget_message_text js-message_text">{links}</div>
        </div>
        """
        self.assertEqual(arch.parse_posts(page), [])
        self.assertTrue(arch.is_link_collection(page))

    def test_edit_video_and_audio_posts_are_skipped(self):
        page = """
        <div class="tgme_widget_message" data-post="Archatech_farsisaz/401">
          <div class="tgme_widget_message_text js-message_text">🎬ادیت از red dead redemption</div>
          <a class="tgme_widget_message_video_player" href="https://t.me/Archatech_farsisaz/401"></a>
          <div class="tgme_widget_message_text js-message_text">لینک پست: https://t.me/Archatech_farsisaz/400</div>
        </div>
        <div class="tgme_widget_message" data-post="Archatech_farsisaz/402">
          <div class="tgme_widget_message_text js-message_text">🎮 Red Dead Redemption 2</div>
          <a class="tgme_widget_message_document_wrap" href="https://t.me/Archatech_farsisaz/402">
            <div class="tgme_widget_message_document_title">RDR2-fa.zip</div>
          </a>
        </div>
        <div class="tgme_widget_message" data-post="Archatech_farsisaz/403">
          <div class="tgme_widget_message_text js-message_text">🎮 Stray<br/>موزیک بازی: <a href="https://t.me/Archatech_farsisaz/402">پست</a></div>
        </div>
        """
        ids = [post["id"] for post in arch.parse_posts(page)]
        self.assertEqual(ids, [402])
        self.assertTrue(arch.is_media_only(page.split('data-post="Archatech_farsisaz/402"')[0]))

    def test_empty_page(self):
        self.assertEqual(arch.parse_posts(""), [])
        self.assertEqual(arch.parse_posts("<html></html>"), [])

    def test_strip_tags(self):
        self.assertEqual(arch.strip_tags("<b>یک</b><br/>دو &amp; سه"), "یک\nدو & سه")

    def test_nexus_games_link_announcement_without_document_is_kept(self):
        # Release 96: text + download link, no attached document.
        posts = arch.parse_posts(NEXUS_PAGE, channel="NexusGamesIR")
        ids = [post["id"] for post in posts]
        self.assertIn(9419, ids)
        self.assertIn(9420, ids)
        angel = next(post for post in posts if post["id"] == 9419)
        self.assertEqual(angel["url"], "https://t.me/NexusGamesIR/9419")
        self.assertIn("Angel Engine", angel["text"])

    def test_nexus_games_noise_posts_are_skipped(self):
        ids = [post["id"] for post in arch.parse_posts(NEXUS_PAGE, channel="NexusGamesIR")]
        self.assertNotIn(9421, ids)  # video-only edit
        self.assertNotIn(9422, ids)  # poll
        self.assertNotIn(9423, ids)  # news post with a link, no فارسی‌ساز title
        self.assertNotIn(9424, ids)  # photo-only

    def test_date_link_alone_is_not_a_download_link(self):
        page = """
        <div class="tgme_widget_message" data-post="NexusGamesIR/9500">
          <div class="tgme_widget_message_text js-message_text">⁺₊ بازی کاملاً فارسی‌شده ⊰ Stray ⊱</div>
          <a class="tgme_widget_message_date" href="https://t.me/NexusGamesIR/9500"><time>12:00</time></a>
        </div>
        """
        self.assertEqual(arch.parse_posts(page, channel="NexusGamesIR"), [])


class ArchiveCache(unittest.TestCase):
    def setUp(self):
        arch.reset_cache()

    def tearDown(self):
        arch.reset_cache()

    def test_ten_minute_cache(self):
        calls = []

        def fetch(url):
            calls.append(url)
            channel = url.rstrip("/").split("/")[-1]
            return TME_PAGE.replace("Archatech_farsisaz", channel)

        first = arch.cached_posts(now=1000, fetch=fetch)
        second = arch.cached_posts(now=1000 + arch.CACHE_SECONDS - 1, fetch=fetch)
        channels = len(arch.archive_channels())
        self.assertTrue(first["ok"] and second["ok"])
        self.assertEqual(len(calls), channels)
        arch.cached_posts(now=1000 + arch.CACHE_SECONDS + 1, fetch=fetch)
        self.assertEqual(len(calls), channels * 2)

    def test_failure_is_harmless_and_serves_the_last_good_list(self):
        arch.cached_posts(now=1000, fetch=lambda url: TME_PAGE)

        def broken(url):
            raise arch.ArchiveError("blocked")

        result = arch.cached_posts(now=2000, fetch=broken)
        self.assertFalse(result["ok"])
        self.assertTrue(result["stale"])
        self.assertEqual(len(result["posts"]), 2)
        self.assertIn("blocked", result["error"])

    def test_failure_with_nothing_cached(self):
        def broken(url):
            raise arch.ArchiveError("timeout")

        result = arch.cached_posts(now=1000, fetch=broken)
        self.assertEqual((result["ok"], result["posts"]), (False, []))

    def test_a_page_without_posts_is_a_failure(self):
        result = arch.cached_posts(now=1000, fetch=lambda url: "<html></html>")
        self.assertFalse(result["ok"])
        self.assertEqual(result["posts"], [])

    def test_all_public_channels_are_searched(self):
        names = arch.archive_channels()
        for channel in ("RitroPeakArchive", "Archatech_farsisaz", "FarsiSazWorld",
                        "farsisazgap", "bazi_pars"):
            self.assertIn(channel, names)

    def test_one_broken_channel_does_not_hide_the_others(self):
        def fetch(url):
            channel = url.rstrip("/").split("/")[-1]
            if channel == "FarsiSazWorld":
                raise arch.ArchiveError("blocked")
            return TME_PAGE.replace("Archatech_farsisaz", channel)

        result = arch.cached_posts(now=1000, fetch=fetch)
        self.assertTrue(result["ok"])
        self.assertIn("FarsiSazWorld", result["failed_channels"])
        self.assertEqual(result["error"], "")
        urls = [post["url"] for post in result["posts"]]
        self.assertTrue(any("Archatech_farsisaz/129" in url for url in urls))
        self.assertTrue(any("RitroPeakArchive/129" in url for url in urls))
        self.assertTrue(any("bazi_pars/129" in url for url in urls))


class ArchiveMatch(unittest.TestCase):
    def setUp(self):
        self.posts = arch.parse_posts(TME_PAGE)

    def test_finds_the_right_post(self):
        result = bot.search_archive("out last", posts=self.posts)
        self.assertEqual([post["id"] for post in result["posts"]], [129])
        self.assertEqual(result["posts"][0]["game"], "Out Last 1")

    def test_persian_digits(self):
        result = bot.search_archive("death stranding ۲", posts=self.posts)
        self.assertEqual([post["id"] for post in result["posts"]], [131])

    def test_nothing_found(self):
        self.assertEqual(bot.search_archive("doom eternal", posts=self.posts)["posts"], [])

    def test_edit_posts_and_weak_matches_are_dropped(self):
        posts = [
            {"id": 1, "url": "u1", "text": "🎬ادیت از red dead redemption"},
            {"id": 2, "url": "u2", "text": "🧧 Lies Of P — Archatech_farsisaz/143"},
            {"id": 3, "url": "u3", "text": "🎮 Red Dead Redemption 2\n📦 فارسی ساز v1"},
            {"id": 4, "url": "u4", "text": "🎮 Hollow Knight\n📦 فارسی ساز"},
        ]
        result = bot.search_archive("red dead redemption", posts=posts)
        self.assertEqual([post["id"] for post in result["posts"]], [3])
        result = bot.search_archive("هالونایت", posts=posts)
        self.assertEqual([post["id"] for post in result["posts"]], [4])

    def test_archive_keeps_only_the_best_three(self):
        posts = [{"id": index, "url": f"u{index}", "text": f"🎮 Hollow Knight {index}"}
                 for index in range(1, 7)]
        result = bot.search_archive("hollow knight", posts=posts)
        self.assertEqual(len(result["posts"]), 3)
        self.assertEqual(len(bot.search_archive("hollow knight", posts=posts, limit=5)["posts"]), 3)

    def test_private_source_archive_post_is_searched(self):
        for query in ("رپو", "REPO", "R.E.P.O", "Repo"):
            result = bot.search_archive(query, posts=[])
            urls = [post["url"] for post in result["posts"]]
            self.assertIn("https://t.me/c/4463316472/13", urls, query)
            self.assertEqual(result["posts"][0]["game"], "R.E.P.O")

    def test_archive_ranks_strong_first_and_drops_weak(self):
        posts = [
            {"id": 1, "url": "https://t.me/Archatech_farsisaz/1",
             "text": "🎮 GTA V Something Extra Long Edition"},
            {"id": 2, "url": "https://t.me/Archatech_farsisaz/2", "text": "🎮 GTA V"},
            {"id": 3, "url": "https://t.me/Archatech_farsisaz/3", "text": "🎮 Hollow Knight"},
        ]
        result = bot.search_archive("gta v", posts=posts)
        self.assertEqual([post["id"] for post in result["posts"]], [2, 1])

    def test_archive_dedupes_the_same_game_across_channels(self):
        posts = [
            {"id": 1, "url": "https://t.me/Archatech_farsisaz/10",
             "text": "🎮 GTA V\n📦 فارسی ساز"},
            {"id": 2, "url": "https://t.me/RitroPeakArchive/20",
             "text": "🎮 GTA V Definitive Edition\n📦 فارسی ساز"},
            {"id": 3, "url": "https://t.me/FarsiSazWorld/30",
             "text": "🎮 Red Dead Redemption 2"},
            {"id": 4, "url": "https://t.me/bazi_pars/40", "text": "🎮 Hollow Knight"},
        ]
        result = bot.search_archive("gta", posts=posts)
        self.assertEqual(len(result["posts"]), 1)
        self.assertIn(result["posts"][0]["channel"],
                      {"Archatech_farsisaz", "RitroPeakArchive"})
        result = bot.search_archive("رد دد", posts=posts)
        self.assertEqual([post["url"] for post in result["posts"]],
                         ["https://t.me/FarsiSazWorld/30"])
        self.assertEqual(result["posts"][0]["channel"], "FarsiSazWorld")

    def test_archive_result_carries_its_channel_username(self):
        posts = [{"id": 9, "url": "https://t.me/RitroPeakArchive/99",
                  "text": "🎮 Hollow Knight"}]
        result = bot.search_archive("hollow knight", posts=posts)
        self.assertEqual(result["posts"][0]["channel"], "RitroPeakArchive")

    def test_nexus_games_angel_engine_post_is_found(self):
        # Release 96 fixture: the real NexusGamesIR Angel Engine post (9419).
        posts = arch.parse_posts(NEXUS_PAGE, channel="NexusGamesIR")
        result = bot.search_archive("angel engine", posts=posts)
        urls = [post["url"] for post in result["posts"]]
        self.assertEqual(urls, ["https://t.me/NexusGamesIR/9419"])
        self.assertEqual(result["posts"][0]["game"], "Angel Engine")
        self.assertEqual(result["posts"][0]["channel"], "NexusGamesIR")

    def test_nexus_games_dispatch_and_ultrakill(self):
        posts = arch.parse_posts(NEXUS_PAGE, channel="NexusGamesIR")
        self.assertEqual([post["url"] for post in bot.search_archive("dispatch", posts=posts)["posts"]],
                         ["https://t.me/NexusGamesIR/9420"])
        self.assertEqual(bot.search_archive("ultrakill", posts=posts)["posts"], [])


# --- replies ----------------------------------------------------------------------------

class ListingText(unittest.TestCase):
    def test_list_shape(self):
        rows = [Row(1, "فارسی‌ساز GTA V", "۲٫۱ گیگابایت"), Row(2, "فارسی‌ساز Stray", "")]
        text = bot.format_localization_list(rows, base_url="https://ritrohub.ir")
        self.assertIn("(۲ مورد)", text)
        self.assertIn("• فارسی‌ساز GTA V — ۲٫۱ گیگابایت — https://ritrohub.ir/", text)
        self.assertEqual(text.count("•"), 2)

    def test_a_row_without_a_size_keeps_two_parts(self):
        text = bot.format_localization_list([Row(2, "فارسی‌ساز Stray")], base_url="https://x.ir")
        self.assertIn("• فارسی‌ساز Stray — https://x.ir/", text)
        self.assertNotIn("— —", text)

    def test_links_are_absolute_by_default(self):
        text = bot.format_localization_list([Row(2, "فارسی‌ساز Stray")])
        self.assertIn("https://", text)

    def test_empty_list(self):
        self.assertEqual(bot.format_localization_list([]), bot.NO_LISTINGS_FA)

    def test_search_reply_with_both_sources(self):
        site = [{"title": "فارسی‌ساز Death Stranding 2", "size": "۲ مگابایت", "url": "https://ritrohub.ir/x"}]
        text = bot.format_search_reply(None, "death stranding", posts=arch.parse_posts(TME_PAGE), hits=site)
        self.assertTrue(text.startswith("[بات فارسی ساز یاب](https://ritrohub.ir/bot)\n"))
        self.assertNotIn("@ritrohub.ir", text)
        self.assertIn("چند تا جا پیدا کردم ببین کدوم به کارت میاد:", text)
        self.assertIn("Archatech (@Archatech_farsisaz):", text)
        self.assertIn("RitroHub:", text)
        self.assertNotIn("از ارچاتک:", text)
        self.assertNotIn("از دیتابیس ریترو:", text)
        self.assertIn("🍗 چیز دیگه ای میخوای ؟", text)
        self.assertIn("• جای یک\nhttps://t.me/Archatech_farsisaz/131", text)
        self.assertIn("• [جای یک](https://ritrohub.ir/x)", text)
        self.assertNotIn("Death Stranding", text)

    def test_search_reply_says_why_it_is_empty(self):
        text = bot.format_search_reply(None, "doom eternal", posts=[])
        self.assertIn("چیزی پیدا نشد", text)
        self.assertIn("/rit Red Dead Redemption 2", text)

    def test_group_answer_links(self):
        site = [{"title": "فارسی‌ساز GTA V", "size": "۲ مگابایت", "url": "https://ritrohub.ir/x"}]
        posts = [{"url": "https://t.me/Archatech_farsisaz/151", "game": "GTA 6 (Grand Theft Auto VI)"}]
        text = bot.format_group_answer("gta v", site, posts)
        self.assertTrue(text.startswith("[بات فارسی ساز یاب](https://ritrohub.ir/bot)\n"))
        self.assertNotIn("@ritrohub.ir", text)
        self.assertIn("Archatech (@Archatech_farsisaz):", text)
        self.assertIn("RitroHub:", text)
        self.assertLess(text.index("Archatech (@Archatech_farsisaz):"), text.index("RitroHub:"))
        self.assertIn("🍗 چیز دیگه ای میخوای ؟", text)
        self.assertIn("• جای یک\nhttps://t.me/Archatech_farsisaz/151", text)
        self.assertIn("• [جای یک](https://ritrohub.ir/x)", text)
        self.assertNotIn("GTA 6", text)
        self.assertNotIn("فارسی‌ساز GTA V", text)

    def test_placeholders_count_up_and_group_by_channel(self):
        site = [
            {"title": "A", "size": "۱", "url": "https://ritrohub.ir/a"},
            {"title": "B", "size": "۲", "url": "https://ritrohub.ir/b"},
        ]
        posts = [
            {"url": "https://t.me/Archatech_farsisaz/151", "game": "GTA 6"},
            {"url": "https://t.me/Archatech_farsisaz/152", "game": "GTA 7"},
            {"url": "https://t.me/OtherArchive/9", "game": "GTA 8"},
        ]
        text = bot.format_group_answer("gta", site, posts)
        self.assertIn("Archatech (@Archatech_farsisaz):\n• جای یک\nhttps://t.me/Archatech_farsisaz/151\n• جای دو\nhttps://t.me/Archatech_farsisaz/152", text)
        self.assertIn("OtherArchive (@OtherArchive):\n• جای یک\nhttps://t.me/OtherArchive/9", text)
        self.assertIn("RitroHub:\n• [جای یک](https://ritrohub.ir/a)\n• [جای دو](https://ritrohub.ir/b)", text)

    def test_every_channel_group_shows_its_username(self):
        posts = [
            {"url": "https://t.me/RitroPeakArchive/20", "game": "GTA V"},
            {"url": "https://t.me/Archatech_farsisaz/10", "game": "GTA V"},
            {"url": "https://t.me/c/4463316472/13", "game": "R.E.P.O"},
        ]
        text = bot.format_group_answer("gta v", [], posts)
        first_line = text.splitlines()[0]
        self.assertIn("بات فارسی ساز یاب", first_line)
        self.assertIn("https://ritrohub.ir/bot", first_line)
        self.assertIn("RitroPeakArchive (@RitroPeakArchive):", text)
        self.assertIn("Archatech (@Archatech_farsisaz):", text)
        self.assertNotIn("ritrohub.ir\n", text.splitlines()[0])

    def test_group_answer_not_found(self):
        self.assertIn("پیدا کردم", bot.format_group_answer("doom", [], []))
        self.assertIn("در دسترس نیست", bot.format_group_answer("doom", [], [], archive_error="x"))

    def test_nexus_games_reply_has_placeholder_and_plain_post_link(self):
        posts = bot.search_archive("angel engine",
                                   posts=arch.parse_posts(NEXUS_PAGE, channel="NexusGamesIR"))["posts"]
        text = bot.format_group_answer("angel engine", [], posts)
        self.assertIn("Nexus Games (@NexusGamesIR):", text)
        # «جای یک» placeholder kept, and the post URL alone on its own line for the preview.
        self.assertIn("• جای یک\nhttps://t.me/NexusGamesIR/9419", text)
        self.assertNotIn("[جای یک](", text)
        self.assertNotIn("Angel Engine", text)


class RateLimit(unittest.TestCase):
    def setUp(self):
        bot.reset_state()

    def tearDown(self):
        bot.reset_state()

    def test_one_reply_per_chat_per_25_seconds(self):
        self.assertTrue(bot.allow_reply(-100, 1, now=1000))
        self.assertFalse(bot.allow_reply(-100, 2, now=1010))
        self.assertTrue(bot.allow_reply(-100, 3, now=1026))
        self.assertTrue(bot.allow_reply(-200, 4, now=1026))

    def test_same_message_is_answered_once(self):
        self.assertTrue(bot.allow_reply(-100, 7, now=1000))
        self.assertFalse(bot.allow_reply(-100, 7, now=1100))


# --- updates ----------------------------------------------------------------------------

class HandleUpdate(unittest.TestCase):
    def setUp(self):
        bot.reset_state()
        self.api = FakeAPI()
        self.posts = arch.parse_posts(TME_PAGE)

    def tearDown(self):
        bot.reset_state()

    def test_group_question_gets_one_reply(self):
        record = bot.handle_update(None, group_update("کسی فارسی ساز GTA V رو داره؟"),
                                   self.api, posts=self.posts, now=1000)
        self.assertEqual(record["action"], "group_reply")
        self.assertEqual(record["game"], "gta v")
        self.assertEqual(len(self.api.sent), 1)
        self.assertEqual(self.api.sent[0]["reply_to"], 10)
        self.assertTrue(record["ok"])

    def test_second_identical_update_is_not_answered_twice(self):
        bot.handle_update(None, group_update("کسی فارسی ساز GTA V رو داره؟", message_id=10),
                          self.api, posts=self.posts, now=1000)
        again = bot.handle_update(None, group_update("کسی فارسی ساز GTA V رو داره؟", message_id=10),
                                  self.api, posts=self.posts, now=1000)
        self.assertEqual(again["reason"], "rate_limited")
        self.assertEqual(len(self.api.sent), 1)

    def test_unrelated_group_message(self):
        record = bot.handle_update(None, group_update("سلام بچه‌ها امروز چی بازی کنیم"),
                                   self.api, posts=self.posts, now=1000)
        self.assertEqual(record["action"], "ignored")
        self.assertEqual(self.api.sent, [])

    def test_bot_sender_long_message_and_unknown_command(self):
        self.assertEqual(bot.handle_update(None, group_update("فارسی ساز GTA V", is_bot=True),
                                           self.api, posts=self.posts, now=1000)["reason"], "from_bot")
        self.assertEqual(bot.handle_update(None, group_update("فارسی ساز GTA V", long_text=True),
                                           self.api, posts=self.posts, now=1000)["reason"], "too_long")
        self.assertEqual(bot.handle_update(None, private_update("/promo"), self.api)["reason"],
                         "unknown_command")
        self.assertEqual(self.api.sent, [])

    def test_start_and_help(self):
        bot.handle_update(None, private_update("/start"), self.api)
        bot.handle_update(None, private_update("/help", message_id=21), self.api)
        self.assertEqual(len(self.api.sent), 2)
        self.assertIn("ریت", self.api.sent[0]["text"])
        self.assertIn("/rit", self.api.sent[1]["text"])

    def test_rit_list_and_search(self):
        listed = bot.handle_update(None, private_update("/rit"), self.api, posts=[])
        self.assertEqual(listed["action"], "command_rit")
        self.assertIn(bot.NO_LISTINGS_FA, self.api.sent[0]["text"])
        self.assertIn("https://t.me/c/4463316472/13", self.api.sent[0]["text"])
        bot.handle_update(None, private_update("/rit death stranding ۲", message_id=22), self.api,
                          posts=self.posts)
        private_reply_text = self.api.sent[1]["text"]
        self.assertTrue(private_reply_text.startswith("📢 تبلیغ:"))
        self.assertIn("[بات فارسی ساز یاب](https://ritrohub.ir/bot)\n", private_reply_text)
        self.assertNotIn("@ritrohub.ir", private_reply_text)
        self.assertIn("Archatech (@Archatech_farsisaz):", self.api.sent[1]["text"])
        self.assertIn("https://t.me/Archatech_farsisaz/131", self.api.sent[1]["text"])
        self.assertNotIn("Death Stranding 2", self.api.sent[1]["text"])
        self.assertIn("جای یک", self.api.sent[1]["text"])
        self.assertIn("https://t.me/Archatech_farsisaz/131", self.api.sent[1]["text"])

    def test_private_random_text_is_ignored(self):
        for text in ("سلام", "فارسی ساز gta 6 هست؟", "هنوز خیلی ایراد داره", "بات مشکل داره"):
            record = bot.handle_update(None, private_update(text), self.api, posts=self.posts)
            self.assertEqual(record["action"], "ignored", text)
            self.assertEqual(record["reason"], "private_not_command", text)
        self.assertEqual(self.api.sent, [])

    def test_private_commands_still_answer(self):
        record = bot.handle_update(None, private_update("/rit R.E.P.O"), self.api, posts=[])
        self.assertEqual(record["action"], "command_rit")
        self.assertIn("https://t.me/c/4463316472/13", self.api.sent[0]["text"])
        bot.handle_update(None, private_update("/start", message_id=31), self.api)
        bot.handle_update(None, private_update("/help", message_id=32), self.api)
        self.assertEqual(len(self.api.sent), 3)

    def test_private_video_is_not_captured_to_library(self):
        saved = bot._library[:]
        bot._library[:] = []
        bot._library_loaded = True
        try:
            update = {"update_id": 10, "message": {
                "message_id": 41,
                "from": {"id": 777, "is_bot": False},
                "chat": {"id": 777, "type": "private"},
                "video": {"file_id": "video-1", "file_name": "clip.mp4"},
                "caption": "فارسی ساز R.E.P.O",
            }}
            record = bot.handle_update(None, update, self.api)
            self.assertEqual(record["action"], "ignored")
            self.assertEqual(bot.library_count(), 0)
        finally:
            bot._library[:] = saved

    def test_private_document_is_captured_to_library(self):
        saved = bot._library[:]
        bot._library[:] = []
        bot._library_loaded = True
        try:
            update = {"update_id": 9, "message": {
                "message_id": 40,
                "from": {"id": 777, "is_bot": False},
                "chat": {"id": 777, "type": "private"},
                "document": {"file_id": "file-repo-1", "file_name": "R.E.P.O-v1.0-farsi.zip",
                             "mime_type": "application/zip"},
                "caption": "فارسی ساز R.E.P.O",
            }}
            record = bot.handle_update(None, update, self.api)
            self.assertEqual(record["action"], "library_indexed")
            self.assertEqual(record["file_id"], "file-repo-1")
            self.assertEqual(bot.library_count(), 1)
            self.assertEqual(len(self.api.sent), 1)
            self.assertIn("کتابخانه", self.api.sent[0]["text"])
        finally:
            bot._library[:] = saved

    def test_group_repo_question_finds_private_source(self):
        record = bot.handle_update(None, group_update("فارسی ساز رپو رو کسی داره ؟"),
                                   self.api, posts=[], now=1000)
        self.assertEqual(record["action"], "group_reply")
        self.assertEqual(record["game"], "رپو")
        self.assertIn("https://t.me/c/4463316472/13", self.api.sent[0]["text"])

    def test_group_chatter_is_ignored(self):
        for text in ("هنوز خیلی ایراد داره", "باید درست شه", "یکم کار", "بات مشکل داره"):
            record = bot.handle_update(None, group_update(text), self.api, posts=self.posts, now=1000)
            self.assertEqual(record["action"], "ignored", text)
        self.assertEqual(self.api.sent, [])

    def test_group_rit_command_works(self):
        record = bot.handle_update(None, group_update("/rit R.E.P.O"), self.api,
                                   posts=[], now=1000)
        self.assertEqual(record["action"], "command_rit")
        self.assertIn("https://t.me/c/4463316472/13", self.api.sent[0]["text"])

    def test_a_failed_send_is_reported_not_raised(self):
        self.api.fail = True
        record = bot.handle_update(None, group_update("کسی فارسی ساز GTA V رو داره؟"),
                                   self.api, posts=self.posts, now=1000)
        self.assertFalse(record["ok"])
        self.assertEqual(record["error"], "boom")

    def test_no_api_still_decides(self):
        record = bot.handle_update(None, group_update("کسی فارسی ساز Stray رو داره؟"),
                                   None, posts=self.posts, now=1000)
        self.assertEqual(record["action"], "group_reply")
        self.assertFalse(record["ok"])

    def test_group_letter_answer_asks_telegram_to_preview_the_post_link(self):
        posts = arch.parse_posts(NEXUS_PAGE, channel="NexusGamesIR")
        record = bot.handle_update(None, group_update("کسی فارسی ساز Angel Engine رو داره؟"),
                                   self.api, posts=posts, now=1000)
        self.assertEqual(record["action"], "group_reply")
        self.assertEqual(self.api.sent[0]["preview_url"], "https://t.me/NexusGamesIR/9419")
        self.assertIn("• جای یک\nhttps://t.me/NexusGamesIR/9419", self.api.sent[0]["text"])

    def test_private_rit_search_previews_the_matched_post(self):
        posts = arch.parse_posts(NEXUS_PAGE, channel="NexusGamesIR")
        record = bot.handle_update(None, private_update("/rit angel engine"), self.api,
                                   posts=posts)
        self.assertEqual(record["action"], "command_rit")
        self.assertEqual(self.api.sent[0]["preview_url"], "https://t.me/NexusGamesIR/9419")
        self.assertIn("https://t.me/NexusGamesIR/9419", self.api.sent[0]["text"])

    def test_archive_failure_is_one_friendly_line(self):
        def broken(url):
            raise arch.ArchiveError("blocked")
        text = bot.format_command_overview(None, fetch=broken, now=1000)
        self.assertIn("آرشیو", text)
        self.assertIn("در دسترس نیست", text)


class SmallTalk(unittest.TestCase):
    """Release 92 (owner): ordinary chatter gets no bot reply; only commands and فارسی‌ساز
    requests are answered. The small-talk answer function stays empty."""

    def setUp(self):
        bot.reset_state()
        self.api = FakeAPI()

    def tearDown(self):
        bot.reset_state()

    def test_small_talk_is_off(self):
        for text in ("اسمت چیه", "تو چی هستی؟", "منابعت چیان"):
            self.assertEqual(bot.small_talk_answer(text), "", text)

    def test_small_talk_sources_lists_the_channels_and_site(self):
        text = bot.small_talk_sources()
        for channel in ("@RitroPeakArchive", "@Archatech_farsisaz", "@FarsiSazWorld",
                        "@farsisazgap", "@NexusGamesIR", "@bazi_pars"):
            self.assertIn(channel, text)
        self.assertIn("ritrohub.ir", text)

    def test_private_chatter_is_ignored(self):
        record = bot.handle_update(None, private_update("اسمت چیه"), self.api, posts=[])
        self.assertEqual(record["action"], "ignored")
        self.assertEqual(record["reason"], "private_not_command")
        self.assertEqual(self.api.sent, [])

    def test_group_small_talk_is_ignored_without_reply_to_bot(self):
        record = bot.handle_update(None, group_update("اسمت چیه"), self.api, posts=[], now=1000)
        self.assertEqual(record["action"], "ignored")
        self.assertEqual(record["reason"], "not_a_request")
        self.assertEqual(self.api.sent, [])

    def test_group_reply_to_the_bot_is_ignored(self):
        record = bot.handle_update(None, group_update("اسمت چیه", reply_to_bot=True),
                                   self.api, posts=[], now=1000)
        self.assertEqual(record["action"], "ignored")
        self.assertEqual(self.api.sent, [])

    def test_group_mention_of_the_bot_is_ignored(self):
        record = bot.handle_update(None, group_update("@Ritro_peak_bot منابعت چیان"),
                                   self.api, posts=[], now=1000)
        self.assertEqual(record["action"], "ignored")
        self.assertEqual(self.api.sent, [])

    def test_existing_farsisaz_request_trigger_still_works(self):
        record = bot.handle_update(None, group_update("کسی فارسی ساز GTA V رو داره؟"),
                                   self.api, posts=[], now=1000)
        self.assertEqual(record["action"], "group_reply")
        self.assertEqual(record["game"], "gta v")

    def test_private_replies_carry_one_site_ad_on_top(self):
        for text in ("/start", "/help"):
            self.api.sent.clear()
            bot.handle_update(None, private_update(text), self.api, posts=[])
            lines = self.api.sent[0]["text"].splitlines()
            self.assertEqual(lines[0], "📢 تبلیغ: فارسی‌سازهای بیشتر در https://ritrohub.ir", text)
            self.assertEqual(self.api.sent[0]["text"].count("📢 تبلیغ:"), 1, text)

    def test_group_replies_have_no_ad(self):
        record = bot.handle_update(None, group_update("کسی فارسی ساز GTA V رو داره؟"),
                                   self.api, posts=[], now=1000)
        self.assertEqual(record["action"], "group_reply")
        self.assertNotIn("تبلیغ", self.api.sent[0]["text"])


class Configuration(unittest.TestCase):
    def test_token_and_flag_come_from_the_environment(self):
        import os
        saved = {key: os.environ.get(key) for key in (*bot.TOKEN_ENVS, bot.ENABLE_ENV)}
        try:
            for key in (*bot.TOKEN_ENVS, bot.ENABLE_ENV):
                os.environ.pop(key, None)
            self.assertFalse(bot.bot_enabled())
            os.environ["RIT_TELEGRAM_TOKEN"] = "123:abc"
            self.assertTrue(bot.bot_enabled())
            os.environ["RIT_BOT_ENABLED"] = "0"
            self.assertFalse(bot.bot_enabled())
        finally:
            for key, value in saved.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value

    def test_error_text_never_carries_the_token(self):
        api = bot.BotAPI("123456:secret-token-value")
        self.assertNotIn("secret-token-value", api._safe("failed for 123456:secret-token-value"))
        self.assertIn("***", api._safe("failed for 123456:secret-token-value"))

    def test_no_token_sends_nothing(self):
        self.assertEqual(bot.BotAPI("").call("getMe")["ok"], False)

    def test_send_message_preview_url_uses_link_preview_options(self):
        api = bot.BotAPI("123456:secret-token-value")
        calls = []
        api.call = lambda method, params=None, timeout=None: calls.append((method, params)) or {"ok": True}
        api.send_message(1, "سلام", preview_url="https://t.me/NexusGamesIR/9419")
        params = calls[0][1]
        self.assertIn("link_preview_options", params)
        self.assertNotIn("disable_web_page_preview", params)
        self.assertEqual(
            json.loads(params["link_preview_options"])["url"],
            "https://t.me/NexusGamesIR/9419")
        api.send_message(1, "سلام")
        self.assertEqual(calls[1][1].get("disable_web_page_preview"), "true")



# --- release 99: Archatech posts and channel search -------------------------------------

# Real Archatech_farsisaz post 56 (Hollow Knight): a document post with five footer links.
ARCHATECH_HOLLOW_PAGE = """
<html><body><section class="tgme_channel_history">
<div class="tgme_widget_message_wrap js-widget_message_wrap">
  <div class="tgme_widget_message text_not_supported_wrap js-widget_message" data-post="Archatech_farsisaz/56">
    <div class="tgme_widget_message_text js-message_text" dir="auto"><b>🎮</b> Hollow Knight <br/>
      <b>📦</b> فارسی‌ساز: V1.0 <br/><b>🛠</b> سازنده: -- <br/>
      <b>💾</b> حجم: 24.7 MB | فرمت: zip <br/><b>🔑</b> رمز: archatech <br/><br/>
      <b>📥</b> راهنمای نصب: <br/><b>◀️</b> فایل با فرمت Rar را استخراج کنید و در محل نصب بازی کپی کنید <br/><br/>
      <a href="http://t.me/archa_tech">تلگرام</a> 🔗 <a href="http://archatech.ir/">سایت</a> 🔗
      <a href="https://youtube.com/@archatech1">یوتیوب</a> 🔗 <a href="http://aparat.com/archatech">آپارات</a> 🔗
      <a href="http://ble.ir/archatech">بله</a></div>
    <a class="tgme_widget_message_document_wrap" href="https://t.me/Archatech_farsisaz/56">
      <div class="tgme_widget_message_document">
        <div class="tgme_widget_message_document_title">Hollow-Knight-ArchaZernevis.zip</div>
        <div class="tgme_widget_message_document_extra">24.7 MB</div>
      </div>
    </a>
    <a class="tgme_widget_message_date" href="https://t.me/Archatech_farsisaz/56"><time>09:46</time></a>
  </div>
</div>
</section></body></html>
"""

# Real Archatech_farsisaz post 141: the A-Z index post, a link collection to the archive.
ARCHATECH_INDEX_PAGE = """
<html><body><section class="tgme_channel_history">
<div class="tgme_widget_message_wrap js-widget_message_wrap">
  <div class="tgme_widget_message js-widget_message" data-post="Archatech_farsisaz/141">
    <div class="tgme_widget_message_text js-message_text" dir="auto"><b>🎫</b> لیست فارسی ساز (زیرنویس) های موجود برای بازی های PC در کانال ما بر حسب الفبا(A-Z): <br/>
      <b>🧧</b> <a href="https://t.me/c/4463316472/127">Alien Isolation</a> <br/>
      <b>🧧</b> <a href="https://t.me/c/4463316472/80">Red Dead Redemption 2 (آپولوآرکید)</a> <br/>
      <b>🧧</b> <a href="https://t.me/c/4463316472/56">Hollow Knight</a> <br/>
      <b>🧧</b> <a href="https://t.me/c/4463316472/69">Hollow Knight Silksong</a> <br/>
      <b>🧧</b> <a href="https://t.me/c/4463316472/13">R.E.P.O</a> <br/>
      <b>🧧</b> <a href="https://t.me/c/4463316472/94">Grand Theft Auto V</a></div>
    <a class="tgme_widget_message_date" href="https://t.me/Archatech_farsisaz/141"><time>11:10</time></a>
  </div>
</div>
</section></body></html>
"""

# A FarsiSazWorld link-only فارسی‌ساز post (no attached file, a bot link in the text) whose
# description also says «تریلر» — the edit-word filter must not drop it.
FARSISAZ_DS2_PAGE = """
<html><body><section class="tgme_channel_history">
<div class="tgme_widget_message_wrap js-widget_message_wrap">
  <div class="tgme_widget_message js-widget_message" data-post="FarsiSazWorld/9400">
    <div class="tgme_widget_message_text js-message_text" dir="auto">⁺₊ فارسی ساز ⊰ Dark Souls 2 ⊱ <br/>
      تریلر بازی هم توی کانال هست. <br/>
      📥 دانلود فارسی ساز از <a href="https://t.me/farsisazworld_bot?start=9400">ربات</a></div>
    <a class="tgme_widget_message_date" href="https://t.me/FarsiSazWorld/9400"><time>12:00</time></a>
  </div>
</div>
<div class="tgme_widget_message_wrap js-widget_message_wrap">
  <div class="tgme_widget_message js-widget_message" data-post="FarsiSazWorld/929">
    <div class="tgme_widget_message_text js-message_text" dir="auto">فارسی ساز Dark Souls Remastered <br/>
      💠 حجم: 30 مگابایت <br/>
      <a href="https://t.me/FarsiSazWorld">@FarsiSazWorld</a></div>
    <a class="tgme_widget_message_date" href="https://t.me/FarsiSazWorld/929"><time>09:00</time></a>
  </div>
</div>
</section></body></html>
"""


class ArchatechRegression(unittest.TestCase):
    def setUp(self):
        arch.reset_cache()

    def tearDown(self):
        arch.reset_cache()

    def test_archatech_document_post_is_parsed_and_found(self):
        posts = arch.parse_posts(ARCHATECH_HOLLOW_PAGE, channel="Archatech_farsisaz")
        self.assertEqual([post["id"] for post in posts], [56])
        for query in ("hollow knight", "هالونایت", "Hollow Knight"):
            result = bot.search_archive(query, posts=posts)
            self.assertEqual([post["url"] for post in result["posts"]],
                             ["https://t.me/Archatech_farsisaz/56"], query)
            self.assertEqual(result["posts"][0]["game"], "Hollow Knight")
            self.assertEqual(result["posts"][0]["channel"], "Archatech_farsisaz")

    def test_date_anchor_alone_is_not_a_file_reference_but_other_post_links_are(self):
        date_only = """
        <div class="tgme_widget_message" data-post="Archatech_farsisaz/900">
          <div class="tgme_widget_message_text js-message_text">🎮 Text Only</div>
          <a class="tgme_widget_message_date" href="https://t.me/Archatech_farsisaz/900"><time>1</time></a>
        </div>"""
        reply_post = """
        <div class="tgme_widget_message" data-post="Archatech_farsisaz/901">
          <div class="tgme_widget_message_text js-message_text">🎮 Stray</div>
          <a class="tgme_widget_message_reply" href="https://t.me/Archatech_farsisaz/899">پست فایل</a>
          <a class="tgme_widget_message_date" href="https://t.me/Archatech_farsisaz/901"><time>1</time></a>
        </div>"""
        self.assertFalse(arch.has_file_reference(date_only))
        self.assertTrue(arch.has_file_reference(reply_post))
        self.assertEqual([post["id"] for post in arch.parse_posts(reply_post)][0], 901)

    def test_archatech_index_post_entries_are_searched(self):
        posts = arch.parse_posts(ARCHATECH_INDEX_PAGE, channel="Archatech_farsisaz")
        self.assertEqual([post["id"] for post in posts], [141])
        self.assertEqual(len(posts[0]["entries"]), 6)
        result = bot.search_archive("hollow knight", posts=posts)
        self.assertEqual(result["posts"][0]["url"], "https://t.me/c/4463316472/56")
        self.assertEqual(result["posts"][0]["game"], "Hollow Knight")
        result = bot.search_archive("رد دد", posts=posts)
        self.assertEqual(result["posts"][0]["url"], "https://t.me/c/4463316472/80")

    def test_public_post_outranks_private_link_for_the_same_game(self):
        public = arch.parse_posts(ARCHATECH_HOLLOW_PAGE, channel="Archatech_farsisaz")
        index = arch.parse_posts(ARCHATECH_INDEX_PAGE, channel="Archatech_farsisaz")
        result = bot.search_archive("hollow knight", posts=public + index)
        self.assertEqual(result["posts"][0]["url"],
                         "https://t.me/Archatech_farsisaz/56")

    def test_link_only_post_with_trailor_word_is_kept_and_found(self):
        posts = arch.parse_posts(FARSISAZ_DS2_PAGE, channel="FarsiSazWorld")
        self.assertEqual(sorted(post["id"] for post in posts), [929, 9400])
        result = bot.search_archive("دارک سولز ۲", posts=posts)
        self.assertEqual([post["url"] for post in result["posts"]],
                         ["https://t.me/FarsiSazWorld/9400"])
        self.assertEqual(result["posts"][0]["game"], "Dark Souls 2")
        self.assertEqual(result["posts"][0]["channel"], "FarsiSazWorld")
        # «Dark Souls Remastered» is a different title, not Dark Souls 2.
        self.assertEqual(bot.search_archive("دارک سولز", posts=posts)["posts"][0]["url"],
                         "https://t.me/FarsiSazWorld/929")

    def test_channel_search_finds_an_old_post_missing_from_the_latest_page(self):
        requested = []

        def fetch(url):
            requested.append(url)
            if "q=" in url:
                return ARCHATECH_HOLLOW_PAGE if "Archatech_farsisaz" in url else "<html></html>"
            return "<html></html>"

        result = bot.search_archive("هالونایت", fetch=fetch, now=1000)
        self.assertEqual([post["url"] for post in result["posts"]],
                         ["https://t.me/Archatech_farsisaz/56"])
        self.assertTrue(any("Archatech_farsisaz?q=hollow+knight" in url for url in requested),
                        requested)
        # The query page answer is cached: a second search at the same moment asks no
        # channel search page again.
        before = sum(1 for url in requested if "q=" in url)
        bot.search_archive("هالونایت", fetch=fetch, now=1000 + 60)
        self.assertEqual(sum(1 for url in requested if "q=" in url), before)

    def test_channel_search_for_dark_souls_2_uses_the_latin_spelling(self):
        requested = []

        def fetch(url):
            requested.append(url)
            if "q=" in url and "FarsiSazWorld" in url and "dark+souls+2" in url:
                return FARSISAZ_DS2_PAGE
            return "<html></html>"

        result = bot.search_archive("دارک سولز ۲", fetch=fetch, now=1000)
        self.assertEqual([post["url"] for post in result["posts"]],
                         ["https://t.me/FarsiSazWorld/9400"])
        self.assertTrue(any("FarsiSazWorld?q=dark+souls+2" in url for url in requested))

    def test_empty_channel_search_page_is_a_normal_answer(self):
        def fetch(url):
            return "<html></html>"

        self.assertEqual(arch.query_posts("nothing at all", fetch=fetch, now=1000), [])
        calls = []

        def counting(url):
            calls.append(url)
            return "<html></html>"

        arch.query_posts("still nothing here", fetch=counting, now=1000)
        arch.query_posts("still nothing here", fetch=counting, now=1010)
        self.assertEqual(len(calls), len(arch.archive_channels()))

    def test_archive_search_term_is_the_canonical_latin_name(self):
        self.assertEqual(bot._archive_search_term("فارسی ساز Angel Engine"), "angel engine")
        self.assertEqual(bot._archive_search_term("هالونایت"), "hollow knight")
        self.assertEqual(bot._archive_search_term("دارک سولز ۲"), "dark souls 2")
        self.assertEqual(bot._archive_search_term("جی تی ای شیش"), "grand theft auto 6")


class PreviewAndMarkdown(unittest.TestCase):
    def setUp(self):
        bot.reset_state()

    def tearDown(self):
        bot.reset_state()

    def test_preview_skips_private_links_and_prefers_the_first_public_post(self):
        body = ("Archatech (@Archatech_farsisaz):\n• جای یک\nhttps://t.me/c/4463316472/13\n"
                "Nexus Games (@NexusGamesIR):\n• جای یک\nhttps://t.me/NexusGamesIR/9419")
        self.assertEqual(bot._preview_url_from_body(body), "https://t.me/NexusGamesIR/9419")

    def test_preview_falls_back_to_the_first_site_result(self):
        body = "RitroHub:\n• [جای یک](https://ritrohub.ir/Deadlock/Localization/5)"
        self.assertEqual(bot._preview_url_from_body(body, [{"url": "https://ritrohub.ir/Deadlock/Localization/5"}]),
                         "https://ritrohub.ir/Deadlock/Localization/5")
        self.assertEqual(bot._preview_url_from_body(body), "")

    def test_private_rit_search_with_only_a_private_archive_link_has_no_preview_url(self):
        api = FakeAPI()
        record = bot.handle_update(None, private_update("/rit R.E.P.O"), api, posts=[], now=1000)
        self.assertEqual(record["action"], "command_rit")
        self.assertEqual(api.sent[0]["preview_url"], "")
        self.assertIn("https://t.me/c/4463316472/13", api.sent[0]["text"])

    def test_rit_reload_clears_the_archive_cache(self):
        arch.cached_posts(now=1000, fetch=lambda url: TME_PAGE)
        self.assertTrue(arch._cache)
        api = FakeAPI()
        bot.handle_update(None, private_update("/rit reload"), api)
        self.assertEqual(arch._cache, {})

    def test_send_message_uses_markdown_and_retries_plain_on_parse_error(self):
        api = bot.BotAPI("123456:secret-token-value")
        calls = []

        def call(method, params=None, timeout=None):
            calls.append((method, dict(params or {})))
            if len(calls) == 1:
                return {"ok": False, "error": "Bad Request: can't parse entities: ...", "retry_after": 0}
            return {"ok": True, "result": {}, "error": "", "retry_after": 0}

        api.call = call
        outcome = api.send_message(1, "• [جای یک](https://ritrohub.ir/x)")
        self.assertTrue(outcome["ok"])
        self.assertEqual(calls[0][1].get("parse_mode"), "Markdown")
        self.assertNotIn("parse_mode", calls[1][1])
        self.assertEqual(calls[1][1]["text"], "• [جای یک](https://ritrohub.ir/x)")

    def test_send_message_parse_error_only_retries_for_entity_errors(self):
        api = bot.BotAPI("123456:secret-token-value")
        calls = []

        def call(method, params=None, timeout=None):
            calls.append((method, dict(params or {})))
            return {"ok": False, "error": "Bad Request: chat not found", "retry_after": 0}

        api.call = call
        outcome = api.send_message(1, "سلام")
        self.assertFalse(outcome["ok"])
        self.assertEqual(len(calls), 1)



# --- release 103: transliteration, the archive index, ranking and speed -----------------

class TransliterationEngine(unittest.TestCase):
    """Any Persian spelling of a Latin game title matches, letter by letter + fuzzy."""

    def test_letter_by_letter_transliteration_to_latin(self):
        self.assertEqual(bot.transliterate_fa("هالونایت"), "halvnayt")
        self.assertEqual(bot.transliterate_fa("سکیرو"), "skyrv")
        self.assertEqual(bot.transliterate_fa("Cyberpunk"), "cyberpunk")
        # consonant skeletons: هالو نایت and Hollow Knight fold to the same shape
        self.assertIn("hlvnt", bot.phonetic_skeletons("هالو نایت"))
        self.assertIn("hlvnt", bot.phonetic_skeletons("هالونایت"))
        self.assertIn("hlvnt", bot.phonetic_skeletons("Hollow Knight"))
        self.assertIn("hlnt", bot.phonetic_skeletons("هالونایت"))

    def test_hollow_knight_any_persian_spelling(self):
        for query in ("هالو نایت", "هالونایت", "هلو نایت", "هلونایت", "هالو نایگت", "هالونایگت"):
            self.assertGreaterEqual(bot.similarity(query, "Hollow Knight"),
                                    bot.MATCH_THRESHOLD, query)
            self.assertGreaterEqual(bot.similarity(query, "فارسی‌ساز Hollow Knight"),
                                    bot.MATCH_THRESHOLD, query)
            self.assertGreaterEqual(bot.similarity(query, "🎮 Hollow Knight"),
                                    bot.MATCH_THRESHOLD, query)

    def test_extra_words_around_the_name_still_find_it(self):
        # The owner's example: «هالو نایت انجین» is still Hollow Knight.
        self.assertGreaterEqual(bot.similarity("هالو نایت انجین", "Hollow Knight"),
                                bot.MATCH_THRESHOLD)
        self.assertGreaterEqual(bot.similarity("بازی هالو نایت رو کسی داره", "Hollow Knight"),
                                bot.MATCH_THRESHOLD)

    def test_titles_outside_the_alias_dictionary_match_phonetically(self):
        # None of these are in _NAME_ALIASES: the transliteration itself has to match.
        cases = [
            ("سکیرو", "Sekiro"),
            ("سیکیرو", "Sekiro"),
            ("هورایزن", "Horizon Zero Dawn"),
            ("ای‌پکس", "Apex Legends"),
            ("لیز اف پی", "Lies of P"),
            ("دث استرندینگ ۲", "Death Stranding 2"),
            ("بلودبورن", "Bloodborne"),
            ("دیسکو الیسیوم", "Disco Elysium"),
            ("استاردیو ولی", "Stardew Valley"),
            ("کانتر استرایک", "Counter-Strike"),
            ("سیمز", "The Sims 4"),
            ("فایفا", "FIFA 23"),
            ("داینگ لایت", "Dying Light 2"),
            ("لیمبوس", "Limbus Company"),
            ("گانگ بیست", "Gang Beasts"),
            ("ترنسفورمرز", "Transformers"),
            ("رزیدنت ایول", "Resident Evil Village"),
            ("هورنت", "Hollow Knight"),
        ]
        for query, title in cases:
            self.assertGreaterEqual(bot.similarity(query, title), bot.MATCH_THRESHOLD,
                                    (query, title))
            self.assertGreaterEqual(bot.similarity(query, f"فارسی‌ساز {title}"),
                                    bot.MATCH_THRESHOLD, (query, title))

    def test_partial_persian_word_finds_the_longer_title(self):
        self.assertGreaterEqual(bot.similarity("سیلکسونگ", "Hollow Knight Silksong"),
                                bot.MATCH_THRESHOLD)
        self.assertGreaterEqual(bot.similarity("ویچر", "The Witcher 3 Wild Hunt"),
                                bot.MATCH_THRESHOLD)

    def test_unrelated_titles_stay_below_the_threshold(self):
        pairs = [
            ("هالو نایت", "Lies of P"),
            ("هالونایت", "Lies of P"),
            ("سایبرپانک", "Hollow Knight"),
            ("سکیرو", "Dark Souls 3"),
            ("دارک سولز", "Sekiro"),
            ("ماینکرفت", "Terraria"),
            ("ویچر", "Skyrim"),
            ("رد دد", "Hollow Knight"),
            ("هورایزن", "Hollow Knight"),
            ("ای‌پکس", "Lies of P"),
            ("رپو", "Red Dead Redemption 2"),
            ("دث استرندینگ", "Hollow Knight"),
            ("ترنینگ", "Terraria"),
            ("فیفا", "Farming Simulator 22"),
            ("بهار", "Hollow Knight"),
            ("جنگل", "The Forest"),
            ("هورایزن", "Sekiro"),
        ]
        for query, candidate in pairs:
            self.assertLess(bot.similarity(query, candidate), bot.MATCH_THRESHOLD,
                            (query, candidate))

    def test_numbers_and_sequels_do_not_cross(self):
        self.assertLess(bot.similarity("gta 6", "GTA V"), bot.MATCH_THRESHOLD)
        self.assertLess(bot.similarity("ویچر ۴", "The Witcher 3"), bot.MATCH_THRESHOLD)
        self.assertLess(bot.similarity("دارک سولز ۳", "Dark Souls 2"), bot.MATCH_THRESHOLD)
        self.assertGreaterEqual(bot.similarity("دارک سولز ۲", "Dark Souls 2"),
                                bot.MATCH_THRESHOLD)
        self.assertGreaterEqual(bot.similarity("دث استرندینگ ۲", "Death Stranding 2"),
                                bot.MATCH_THRESHOLD)
        self.assertLess(bot.similarity("دث استرندینگ ۲", "Death Stranding"),
                        bot.MATCH_THRESHOLD)

    def test_persian_aliases_and_roman_numerals_still_work(self):
        for query, title in [("جی تی ای ۵", "GTA V"), ("جی تی ای شیش", "GTA 6"),
                             ("gta Vi", "GTA VI"), ("ویچر ۳", "The Witcher 3"),
                             ("مورتال کمبت ۱", "Mortal Kombat 1"), ("رپو", "R.E.P.O")]:
            self.assertGreaterEqual(bot.similarity(query, title), bot.MATCH_THRESHOLD, query)

    def test_arabic_spelling_diacritics_and_zwnj(self):
        # Arabic ي/ك, harakat, ZWNJ and Persian digits all fold to the same query.
        for query in ("هالو نايت", "هَالو نَايْت", "هالو‌نایت", "هالو نایت"):
            self.assertGreaterEqual(bot.similarity(query, "Hollow Knight"),
                                    bot.MATCH_THRESHOLD, query)
        self.assertGreaterEqual(bot.similarity("سایبر پانک ۲۰۷۷", "Cyberpunk 2077"),
                                bot.MATCH_THRESHOLD)

    def test_persian_title_indexed_as_persian_matches_latin_query(self):
        # An archive post whose title is the Persian spelling still matches the Latin query.
        self.assertGreaterEqual(bot.similarity("Hollow Knight", "هالونایت"),
                                bot.MATCH_THRESHOLD)
        self.assertGreaterEqual(bot.similarity("Sekiro", "سکیرو"), bot.MATCH_THRESHOLD)


class ArchivePersianQueries(unittest.TestCase):
    POSTS = [
        {"id": 1, "url": "https://t.me/Archatech_farsisaz/1",
         "text": "🎮 Sekiro\n📦 فارسی‌ساز v1.0", "file": True},
        {"id": 2, "url": "https://t.me/Archatech_farsisaz/2",
         "text": "🎮 Horizon Zero Dawn\n📦 فارسی‌ساز", "file": True},
        {"id": 3, "url": "https://t.me/Archatech_farsisaz/3",
         "text": "🎮 Hollow Knight\n📦 فارسی‌ساز", "file": True},
        {"id": 4, "url": "https://t.me/Archatech_farsisaz/4",
         "text": "🎮 Lies of P\n📦 فارسی‌ساز", "file": True},
    ]

    def test_persian_spellings_find_the_latin_posts(self):
        expected = {"سکیرو": "Sekiro", "سیکیرو": "Sekiro",
                    "هالو نایت": "Hollow Knight", "هالونایت": "Hollow Knight",
                    "هورایزن": "Horizon Zero Dawn", "لیز اف پی": "Lies of P"}
        for query, game in expected.items():
            result = bot.search_archive(query, posts=self.POSTS)
            self.assertEqual([post["game"] for post in result["posts"]], [game], query)

    def test_group_question_in_persian_gets_the_post_link(self):
        bot.reset_state()
        api = FakeAPI()
        record = bot.handle_update(None, group_update("کسی فارسی ساز هالونایت رو داره؟"),
                                   api, posts=self.POSTS, now=1000)
        self.assertEqual(record["action"], "group_reply")
        self.assertEqual(record["game"], "هالونایت")
        text = api.sent[0]["text"]
        self.assertIn("https://t.me/Archatech_farsisaz/3", text)
        self.assertIn("Archatech (@Archatech_farsisaz):", text)
        self.assertEqual(api.sent[0]["preview_url"], "https://t.me/Archatech_farsisaz/3")

    def test_reply_to_the_bot_with_a_game_is_a_request(self):
        bot.reset_state()
        api = FakeAPI()
        record = bot.handle_update(None, group_update("هالونایت رو داری؟", reply_to_bot=True),
                                   api, posts=self.POSTS, now=1000)
        self.assertEqual(record["action"], "group_reply")
        self.assertEqual(record["game"], "هالونایت")
        self.assertIn("https://t.me/Archatech_farsisaz/3", api.sent[0]["text"])

    def test_group_reply_that_is_not_a_request_still_gets_nothing(self):
        bot.reset_state()
        api = FakeAPI()
        record = bot.handle_update(None, group_update("دمت گرم", reply_to_bot=True),
                                   api, posts=self.POSTS, now=1000)
        self.assertEqual(record["action"], "ignored")
        self.assertEqual(api.sent, [])


TITLE_PAGE = """
<html><body><section class="tgme_channel_history">
<div class="tgme_widget_message" data-post="Archatech_farsisaz/56">
  <div class="tgme_widget_message_text js-message_text"><b>🎮</b> Hollow Knight<br/><b>📦</b> فارسی‌ساز</div>
  <a class="tgme_widget_message_document_wrap" href="https://t.me/Archatech_farsisaz/56">
    <div class="tgme_widget_message_document_title">Hollow-Knight-fa.zip</div>
  </a>
</div>
<div class="tgme_widget_message" data-post="Archatech_farsisaz/57">
  <div class="tgme_widget_message_text js-message_text">🎮 Hollow Knight<br/>فارسی‌ساز</div>
</div>
<div class="tgme_widget_message" data-post="Archatech_farsisaz/58">
  <div class="tgme_widget_message_text js-message_text">دانلود بازی Stardew Valley برای PC<br/>فارسی ساز از <a href="https://t.me/sv_bot?start=58">ربات</a></div>
</div>
<div class="tgme_widget_message" data-post="Ritro_peak/5">
  <div class="tgme_widget_message_text js-message_text">⁺₊ بازی کاملاً فارسی‌شده ⊰ Cyberpunk 2077 ⊱<br/>📥 دانلود از <a href="https://t.me/rp_bot?start=5">ربات</a></div>
</div>
</section></body></html>
"""


def _page_for_channel(fetch_url):
    """The fixture page posted under whichever channel the URL names."""
    channel = fetch_url.split("t.me/s/", 1)[-1].split("?", 1)[0].strip("/")
    page = TITLE_PAGE
    for known in ("Archatech_farsisaz", "Ritro_peak"):
        page = page.replace(f'data-post="{known}/', f'data-post="{channel}/')
        page = page.replace(f'href="https://t.me/{known}/', f'href="https://t.me/{channel}/')
    return page


class ArchiveTitleShapes(unittest.TestCase):
    def test_parse_posts_marks_document_and_link_posts(self):
        posts = arch.parse_posts(TITLE_PAGE, channel="Archatech_farsisaz")
        by_id = {post["id"]: post for post in posts}
        self.assertTrue(by_id[56].get("file"))
        self.assertTrue(by_id[58].get("link"))
        self.assertFalse(by_id[58].get("file"))

    def test_hint_from_bracket_download_and_farsi_saz_lines(self):
        self.assertEqual(bot._post_game_hint("⁺₊ بازی کاملاً فارسی‌شده ⊰ Angel Engine ⊱\n📥 دانلود"), "Angel Engine")
        self.assertEqual(bot._post_game_hint("دانلود بازی Hollow Knight برای PC\n📦 فارسی‌ساز"), "Hollow Knight")
        self.assertEqual(bot._post_game_hint("دانلود بازی Sekiro برای کامپیوتر"), "Sekiro")
        self.assertEqual(bot._post_game_hint("فارسی ساز Dark Souls Remastered\n💠 حجم: 30 مگابایت"), "Dark Souls Remastered")
        self.assertEqual(bot._post_game_hint("🎮 Hollow Knight \n📦 فارسی‌ساز"), "Hollow Knight")
        self.assertEqual(bot._post_game_hint("رابط کاربری فارسی ساز شد"), "")

    def test_download_post_outranks_link_only_post(self):
        posts = arch.parse_posts(TITLE_PAGE, channel="Archatech_farsisaz")
        result = bot.search_archive("hollow knight", posts=posts)
        self.assertEqual(result["posts"][0]["url"], "https://t.me/Archatech_farsisaz/56")

    def test_exact_title_outranks_a_longer_title_containing_it(self):
        posts = [
            {"id": 1, "url": "https://t.me/Archatech_farsisaz/1",
             "text": "🎮 Hollow Knight Silksong\n📦 فارسی‌ساز"},
            {"id": 2, "url": "https://t.me/Archatech_farsisaz/2",
             "text": "🎮 Hollow Knight\n📦 فارسی‌ساز"},
        ]
        result = bot.search_archive("Hollow Knight", posts=posts)
        self.assertEqual([post["id"] for post in result["posts"]], [2, 1])
        # From the Persian spelling the exact title still wins: it matches as an alias
        # (tier 3), the sequel only phonetically (tier 1).
        result = bot.search_archive("هالونایت", posts=posts)
        self.assertEqual([post["id"] for post in result["posts"]], [2, 1])

    def test_ritro_peak_channel_is_in_the_default_archive(self):
        names = arch.archive_channels()
        self.assertIn("Ritro_peak", names)
        self.assertIn("Ritro_peak", arch.PUBLIC_CHANNELS)
        label = bot._archive_source_label("https://t.me/Ritro_peak/12")
        self.assertEqual(label, "Ritro Peak (@Ritro_peak)")


class ArchiveIndexTests(unittest.TestCase):
    def setUp(self):
        arch.reset_cache()
        arch.clear_index_memory()
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "rit_bot_index.json"

    def tearDown(self):
        arch.reset_cache()
        arch.clear_index_memory()
        self.tmp.cleanup()

    def fetcher(self, calls, *, empty=False, q_page=""):
        def fetch(url):
            calls.append(url)
            if "?q=" in url:
                return q_page
            if empty:
                return "<html></html>"
            return _page_for_channel(url)
        return fetch

    def test_first_search_builds_the_index_and_the_next_reads_it(self):
        calls = []
        result = bot.search_archive("هالونایت", use_index=True, index_path=self.path,
                                    fetch=self.fetcher(calls), now=1000)
        self.assertEqual(result["source"], "index")
        self.assertEqual([post["game"] for post in result["posts"]], ["Hollow Knight"])
        self.assertTrue(self.path.exists())
        self.assertEqual(len(calls), len(arch.archive_channels()))
        saved = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(saved["version"], arch.INDEX_VERSION)
        self.assertIn("Archatech_farsisaz", saved["channels"])
        before = len(calls)
        # Within INDEX_TTL the index answers: no channel page is fetched again.
        again = bot.search_archive("سایبرپانک", use_index=True, index_path=self.path,
                                   fetch=self.fetcher(calls), now=1000 + 60)
        self.assertEqual(len(calls), before)
        self.assertEqual([post["game"] for post in again["posts"]], ["Cyberpunk 2077"])
        # The download-announcement shape («دانلود بازی X برای PC») is indexed too.
        third = bot.search_archive("استاردیو ولی", use_index=True, index_path=self.path,
                                   fetch=self.fetcher(calls), now=1000 + 61)
        self.assertEqual([post["game"] for post in third["posts"]], ["Stardew Valley"])

    def test_index_supplies_titles_parsed_from_document_posts(self):
        bot.search_archive("هالونایت", use_index=True, index_path=self.path,
                           fetch=self.fetcher([]), now=1000)
        index = arch.load_index(path=self.path)
        posts = arch.index_posts(index)
        arch_post = next(p for p in posts if p["url"].endswith("Archatech_farsisaz/56"))
        self.assertTrue(arch_post.get("file"))
        self.assertEqual(arch_post["channel"], "Archatech_farsisaz")

    def test_channel_query_finds_an_old_post_and_keeps_it_in_the_index(self):
        calls = []
        old_page = TITLE_PAGE.replace("Archatech_farsisaz/56", "Archatech_farsisaz/56")
        fetch = self.fetcher(calls, empty=True, q_page=old_page)
        result = bot.search_archive("هالونایت", use_index=True, index_path=self.path,
                                    fetch=fetch, now=1000)
        self.assertTrue(any("?q=hollow+knight" in url for url in calls), calls)
        self.assertEqual([post["url"] for post in result["posts"]],
                         ["https://t.me/Archatech_farsisaz/56"])
        self.assertEqual(result["error"], "")
        # The ?q= result was merged into the index and saved.
        index = arch.load_index(path=self.path)
        self.assertTrue(any(p["url"].endswith("/56") for p in arch.index_posts(index)))
        self.assertIn("hollow knight", index["searches"])
        # A second search of the same game needs no channel search at all.
        before = len(calls)
        again = bot.search_archive("هالونایت", use_index=True, index_path=self.path,
                                   fetch=fetch, now=1000 + 30)
        self.assertEqual(len(calls), before)
        self.assertEqual([post["url"] for post in again["posts"]],
                         ["https://t.me/Archatech_farsisaz/56"])

    def test_stale_index_answers_a_strong_hit_without_fetching(self):
        calls = []
        fetch = self.fetcher(calls)
        bot.search_archive("هالونایت", use_index=True, index_path=self.path, fetch=fetch, now=1000)
        before = len(calls)
        stale_now = 1000 + arch.INDEX_TTL + 5
        result = bot.search_archive("هالونایت", use_index=True, index_path=self.path,
                                    fetch=fetch, now=stale_now)
        self.assertEqual(len(calls), before)
        self.assertTrue(result["stale"])
        self.assertEqual([post["game"] for post in result["posts"]], ["Hollow Knight"])

    def test_stale_index_without_a_hit_refetches_the_channels(self):
        calls = []
        fetch = self.fetcher(calls)
        bot.search_archive("هالونایت", use_index=True, index_path=self.path, fetch=fetch, now=1000)
        before = len(calls)
        stale_now = 1000 + arch.INDEX_TTL + 5
        bot.search_archive("minecraft", use_index=True, index_path=self.path,
                           fetch=fetch, now=stale_now)
        self.assertGreater(len(calls), before)

    def test_a_dead_archive_keeps_the_indexed_posts(self):
        calls = []
        bot.search_archive("هالونایت", use_index=True, index_path=self.path,
                           fetch=self.fetcher(calls), now=1000)

        def broken(url):
            raise arch.ArchiveError("blocked")

        stale_now = 1000 + arch.INDEX_TTL + 5
        result = bot.search_archive("هالونایت", use_index=True, index_path=self.path,
                                    fetch=broken, now=stale_now)
        self.assertEqual([post["game"] for post in result["posts"]], ["Hollow Knight"])
        self.assertEqual(result["error"], "")
        # The failure is remembered per channel and the index keeps its posts.
        index = arch.load_index(path=self.path)
        self.assertTrue(arch.index_posts(index))

    def test_nothing_found_with_nothing_indexed_reports_the_error(self):
        def broken(url):
            raise arch.ArchiveError("blocked")

        result = bot.search_archive("minecraft", use_index=True, index_path=self.path,
                                    fetch=broken, now=1000)
        self.assertEqual(result["posts"], [])
        self.assertIn("blocked", result["error"])

    def test_rit_reload_marks_the_index_for_a_fresh_read(self):
        calls = []
        fetch = self.fetcher(calls)
        bot.search_archive("هالونایت", use_index=True, index_path=self.path, fetch=fetch, now=1000)
        arch.request_index_refresh(path=self.path)
        before = len(calls)
        bot.search_archive("سایبرپانک", use_index=True, index_path=self.path,
                           fetch=fetch, now=1000 + 10)
        self.assertGreater(len(calls), before)
        index = arch.load_index(path=self.path)
        self.assertFalse(index.get("refresh_requested"))

    def test_index_file_roundtrip_and_corrupt_file_is_ignored(self):
        index = arch.empty_index()
        arch.index_merge(index, "Archatech_farsisaz", [
            {"id": 5, "url": "https://t.me/Archatech_farsisaz/5", "text": "🎮 Stray", "file": True}])
        index["updated_at"] = 123.0
        self.assertTrue(arch.save_index(index, path=self.path))
        arch.clear_index_memory()
        loaded = arch.load_index(path=self.path)
        self.assertEqual(arch.index_posts(loaded)[0]["text"], "🎮 Stray")
        self.assertTrue(arch.index_posts(loaded)[0]["file"])
        self.path.write_text("{not json", encoding="utf-8")
        arch.clear_index_memory()
        self.assertEqual(arch.index_posts(arch.load_index(path=self.path)), [])

    def test_index_merge_dedupes_and_caps(self):
        index = arch.empty_index()
        arch.index_merge(index, "Archatech_farsisaz", [
            {"id": 1, "url": "https://t.me/Archatech_farsisaz/1", "text": "🎮 A"}])
        arch.index_merge(index, "Archatech_farsisaz", [
            {"id": 1, "url": "https://t.me/Archatech_farsisaz/1", "text": "🎮 A", "file": True},
            {"id": 2, "url": "https://t.me/Archatech_farsisaz/2", "text": "🎮 B"}])
        posts = index["channels"]["Archatech_farsisaz"]["posts"]
        self.assertEqual([p["id"] for p in posts], [1, 2])
        self.assertTrue(posts[0].get("file"))
        saved_cap = arch.INDEX_MAX_POSTS_PER_CHANNEL
        try:
            arch.INDEX_MAX_POSTS_PER_CHANNEL = 3
            arch.index_merge(index, "Archatech_farsisaz", [
                {"id": n, "url": f"https://t.me/Archatech_farsisaz/{n}", "text": f"🎮 G{n}"}
                for n in range(3, 8)])
            self.assertEqual([p["id"] for p in index["channels"]["Archatech_farsisaz"]["posts"]],
                             [5, 6, 7])
        finally:
            arch.INDEX_MAX_POSTS_PER_CHANNEL = saved_cap

    def test_channel_search_terms_are_not_repeated(self):
        index = arch.empty_index()
        self.assertTrue(arch.index_should_query(index, "dark souls", now=1000))
        arch.index_mark_search(index, "dark souls", now=1000, found=False)
        self.assertFalse(arch.index_should_query(index, "dark souls", now=1000 + 60))
        self.assertTrue(arch.index_should_query(index, "dark souls",
                                                now=1000 + arch.INDEX_QUERY_TTL + 1))

    def test_failure_marks_a_channel_cooling_down(self):
        calls = []
        page = _page_for_channel("https://t.me/s/Archatech_farsisaz")

        def flaky(url):
            calls.append(url)
            return page if "Archatech" in url else _page_for_channel(url)

        arch.cached_posts(now=1000, fetch=flaky)
        url = "https://t.me/s/Archatech_farsisaz"
        calls.clear()

        def broken(target):
            calls.append(target)
            if "Archatech" in target:
                raise arch.ArchiveError("blocked")
            return _page_for_channel(target)

        first = arch.cached_posts(now=1000 + arch.CACHE_SECONDS + 1, fetch=broken)
        self.assertIn("Archatech_farsisaz", first["failed_channels"])
        self.assertEqual([u for u in calls if "Archatech" in u], [url])
        calls.clear()
        # Inside FAIL_COOLDOWN the dead channel is not tried again; its last good page is served.
        again = arch.cached_posts(now=1000 + arch.CACHE_SECONDS + 30, fetch=broken)
        self.assertEqual([u for u in calls if "Archatech" in u], [])
        self.assertTrue(again["posts"])
        # After the cooldown it is tried again.
        arch.cached_posts(now=1000 + arch.CACHE_SECONDS + 30 + arch.FAIL_COOLDOWN + 1, fetch=broken)
        self.assertEqual(len([u for u in calls if "Archatech" in u]), 1)

    def test_fetch_deadline_returns_healthy_channels_without_waiting(self):
        import time as _time
        from unittest import mock
        slow = "https://t.me/s/FarsiSazWorld"

        def fake_fetch(url, timeout=None, proxy="", opener=None):
            if url == slow:
                _time.sleep(0.4)
            return _page_for_channel(url)

        arch.reset_cache()
        try:
            with mock.patch.object(arch, "fetch_page_with_fallback", fake_fetch):
                started = _time.time()
                results = arch._fetch_all(
                    [(name, f"https://t.me/s/{name}") for name in arch.archive_channels()],
                    stamp=1000, fetch=None, ttl=300, force=True, timeout=1, proxy="",
                    deadline=0.15)
                elapsed = _time.time() - started
            self.assertLess(elapsed, 0.35)
            by_channel = {item["channel"]: item for item in results}
            self.assertFalse(by_channel["FarsiSazWorld"]["ok"])
            self.assertIn("deadline", by_channel["FarsiSazWorld"]["error"])
            self.assertTrue(by_channel["Ritro_peak"]["ok"])
            self.assertTrue(by_channel["Archatech_farsisaz"]["ok"])
        finally:
            _time.sleep(0.3)
            arch.reset_cache()

    def test_refresh_index_survives_a_broken_channel(self):
        index = arch.empty_index()

        def fetch(url):
            if "FarsiSazWorld" in url:
                raise arch.ArchiveError("blocked")
            return _page_for_channel(url)

        summary = arch.refresh_index(index, now=1000, fetch=fetch, save=False)
        self.assertTrue(summary["ok"])
        self.assertIn("FarsiSazWorld", summary["failed"])
        self.assertTrue(arch.index_posts(index))
        self.assertFalse(arch.index_stale(index, now=1000 + 60))
        self.assertTrue(arch.index_stale(index, now=1000 + arch.INDEX_TTL + 1))

    def test_index_disabled_env_turns_the_index_off(self):
        import os as _os
        saved = _os.environ.get(arch.INDEX_OFF_ENV)
        try:
            _os.environ[arch.INDEX_OFF_ENV] = "0"
            self.assertTrue(arch.index_disabled())
        finally:
            if saved is None:
                _os.environ.pop(arch.INDEX_OFF_ENV, None)
            else:
                _os.environ[arch.INDEX_OFF_ENV] = saved
        self.assertFalse(arch.index_disabled())



if __name__ == "__main__":
    unittest.main(verbosity=2)
