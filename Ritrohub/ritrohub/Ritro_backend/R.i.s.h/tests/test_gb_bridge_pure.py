"""Pure-logic tests for the GameBanana bridge (release 54).

Standard library only (unittest), no database, no network, no FastAPI boot: the modules
under test either import nothing from the app or only the pure validation helpers. Run:

    python3 -m unittest tests/test_gb_bridge_pure.py
"""
import io
import json
import os
import sys
import tempfile
import unittest
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services import gb_pipeline, import_mods, launcher_rebrand, translate  # noqa: E402
from app.schemas.import_mods import ImportRunIn, ModImportIn  # noqa: E402


class _Env:
    """Temporarily point the translate cache/state files at a temp folder."""

    def __enter__(self):
        self.temp = tempfile.TemporaryDirectory()
        self.old = {key: os.environ.get(key) for key in
                    ("RITRO_TRANSLATE_CACHE", "RITRO_TRANSLATE_STATE",
                     "GEMINI_API_KEY", "GEMINI_API_KEY_1", "GEMINI_API_KEY_2")}
        base = Path(self.temp.name)
        os.environ["RITRO_TRANSLATE_CACHE"] = str(base / "cache.json")
        os.environ["RITRO_TRANSLATE_STATE"] = str(base / "state.json")
        for key in ("GEMINI_API_KEY", "GEMINI_API_KEY_1", "GEMINI_API_KEY_2"):
            os.environ.pop(key, None)
        return self

    def __exit__(self, *exc):
        for key, value in self.old.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        self.temp.cleanup()


class TranslateProtection(unittest.TestCase):
    def test_technical_words_are_protected_and_restored_with_their_case(self):
        text = "This Mod fixes the HUD and Patch Notes for the Skin; patches too."
        protected, originals = translate.protect_terms(text)
        self.assertNotIn("Mod", protected)
        self.assertNotIn("HUD", protected)
        self.assertNotIn("Patch Notes", protected)
        self.assertNotIn("Skin", protected)
        self.assertIn("ZRITROX", protected)
        restored = translate.restore_terms(protected, originals)
        self.assertEqual(restored, text)

    def test_translate_keeps_terms_english_and_changelog_untouched(self):
        calls = []

        def fake_google(chunk, target="fa"):
            calls.append(chunk)
            return "ترجمه شد: " + chunk

        original = translate.google_translate_chunk
        translate.google_translate_chunk = fake_google
        try:
            with _Env():
                source = ("This Mod adds a new HUD for the game and updates the Map.\n\n"
                          "Changelog:\n- fixed crash\n- new skin")
                result = translate.translate_to_persian(source)
                self.assertIn("Mod", result)
                self.assertIn("HUD", result)
                self.assertIn("Map", result)
                self.assertNotIn("ZRITROX", result)
                self.assertIn("Changelog:\n- fixed crash\n- new skin", result)
                # Only the main part went to the translator, never the changelog text.
                joined = "\n".join(calls)
                self.assertNotIn("fixed crash", joined)
                self.assertIn("ZRITROX", joined)
        finally:
            translate.google_translate_chunk = original

    def test_chunking_respects_limit_on_sentence_boundaries(self):
        sentence = "This is a sentence about the game and its mods. "
        text = sentence * 250
        chunks = translate.split_chunks(text, limit=500)
        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(len(chunk) <= 500 for chunk in chunks))
        self.assertTrue(all(chunk.strip() for chunk in chunks))
        # A single huge word without spaces is still cut at the limit.
        huge = "a" * 1300
        pieces = translate.split_chunks(huge, limit=500)
        self.assertEqual([len(piece) for piece in pieces], [500, 500, 300])

    def test_cache_avoids_translating_twice(self):
        calls = []

        def fake_google(chunk, target="fa"):
            calls.append(chunk)
            return "فارسی:" + chunk

        original = translate.google_translate_chunk
        translate.google_translate_chunk = fake_google
        try:
            with _Env():
                first = translate.translate_to_persian("Hello world of Mods.")
                second = translate.translate_to_persian("Hello world of Mods.")
                self.assertEqual(first, second)
                self.assertEqual(len(calls), 1)
        finally:
            translate.google_translate_chunk = original

    def test_gemini_key_pool_rotates_on_429_and_remembers_exhausted_key(self):
        attempted = []

        def fake_gemini(text, key, **kwargs):
            attempted.append(key)
            if key == "key-one":
                raise HTTPError("https://gemini", 429, "Too Many Requests", {}, None)
            return "جواب " + text

        original_google = translate.google_translate_chunk
        original_gemini = translate.gemini_translate_text
        translate.google_translate_chunk = lambda chunk, target="fa": (_ for _ in ()).throw(RuntimeError("down"))
        translate.gemini_translate_text = fake_gemini
        try:
            with _Env():
                os.environ["GEMINI_API_KEY_1"] = "key-one"
                os.environ["GEMINI_API_KEY_2"] = "key-two"
                result = translate.translate_to_persian("Fresh Mod description")
                self.assertIn("Mod", result)
                self.assertEqual(attempted, ["key-one", "key-two"])
                self.assertIn(translate._key_id("key-one"), translate.exhausted_keys())
                # Next call skips key-one entirely.
                attempted.clear()
                translate.translate_to_persian("Another text here")
                self.assertEqual(attempted, ["key-two"])
                # All keys exhausted raises the Persian error.
                attempted.clear()
                translate.gemini_translate_text = lambda text, key, **kw: (
                    (_ for _ in ()).throw(HTTPError("x", 429, "quota", {}, None)))
                with self.assertRaises(translate.TranslateTextError) as caught:
                    translate.translate_to_persian("Third distinct text")
                self.assertIn("جیمینی", str(caught.exception))
        finally:
            translate.google_translate_chunk = original_google
            translate.gemini_translate_text = original_gemini


class ImportPureLogic(unittest.TestCase):
    def test_normalize_title_and_game_match(self):
        rows = [
            {"id": 1, "title": "دانلود بازی Deadlock برای کامپیوتر", "slug": "deadlock", "kind": "game"},
            {"id": 2, "title": "Counter Strike 2", "slug": "counter-strike-2", "kind": "game"},
        ]
        self.assertEqual(import_mods.normalize_title("دانلود بازی Deadlock برای کامپیوتر"), "deadlock")
        self.assertEqual(import_mods.match_game_row(rows, game_title="Deadlock")["id"], 1)
        self.assertEqual(import_mods.match_game_row(rows, game_slug="counter-strike-2")["id"], 2)
        self.assertIsNone(import_mods.match_game_row(rows, game_title="Unrelated Game"))

    def test_tags_labels_and_sizes(self):
        tags = import_mods.derive_tags("Deadlock Community HUD Lite", "Deadlock", "mod")
        self.assertIn("Community", tags)
        self.assertIn("HUD", tags)
        self.assertIn("Deadlock", tags)
        self.assertIn("مود", tags)
        self.assertLessEqual(len(tags), 12)
        self.assertEqual(import_mods.part_label(1), "فایل اصلی")
        self.assertEqual(import_mods.part_label(2), "فایل اصلی ۲")
        self.assertEqual(import_mods.human_size(12 * 1024 * 1024), "12MB")
        self.assertEqual(import_mods.file_format_from_files([{"name": "a.ZIP", "url": "https://x/a.zip"}]), "ZIP")

    def test_build_listing_fields_passes_the_site_validators(self):
        fields = import_mods.build_listing_fields(
            title="Deadlock HUD Lite",
            body_text="توضیح فارسی کامل دربارهٔ این ماد که به اندازهٔ کافی بلند است.",
            images=["https://example.com/cover.jpg"],
            files=[{"name": "mod.zip", "size": 2048, "url": "https://example.com/files/mod.zip"}],
            game_title="Deadlock", game_row={"title": "Deadlock"},
            author="someone", version="1.2",
        )
        clean = import_mods.validate_listing_payload(fields, require_parts=False)
        self.assertEqual(clean["kind"], "mod")
        self.assertEqual(clean["download_parts"][0]["label"], "فایل اصلی")
        self.assertEqual(clean["version"], "1.2")
        self.assertIn("Deadlock", clean["tags"])

    def test_source_url_hash_ignores_trailing_slash(self):
        a = import_mods.source_url_hash("https://gamebanana.com/mods/123/")
        b = import_mods.source_url_hash("https://gamebanana.com/mods/123")
        self.assertEqual(a, b)
        self.assertEqual(len(a), 64)


class PayloadValidation(unittest.TestCase):
    def valid_payload(self):
        return {
            "title": "Deadlock HUD Lite",
            "description_en": "A lightweight HUD mod.",
            "game_title": "Deadlock",
            "source": "gamebanana",
            "source_url": "https://gamebanana.com/mods/12345",
            "source_id": "12345",
            "author": "modder",
            "images": ["https://example.com/a.jpg"],
            "files": [{"name": "mod.zip", "size": 1234, "url": "https://example.com/mod.zip"}],
            "likes": 10, "downloads": 5000, "updated_at": "2026-12-01",
        }

    def test_valid_payload_defaults_to_draft_and_mod(self):
        model = ModImportIn(**self.valid_payload())
        self.assertEqual(model.kind, "mod")
        self.assertFalse(model.publish)
        self.assertEqual(model.files[0].name, "mod.zip")

    def test_missing_title_and_unknown_field_are_refused(self):
        with self.assertRaises(Exception):
            ModImportIn(**{**self.valid_payload(), "title": "x"})
        with self.assertRaises(Exception):
            ModImportIn(**{**self.valid_payload(), "status": "approved"})
        with self.assertRaises(Exception):
            ModImportIn(**{**self.valid_payload(), "files": [{"url": ""}]})

    def test_run_summary_model(self):
        run = ImportRunIn(total=3, created=2, updated=1, failed=0, note="ok")
        self.assertEqual(run.source, "gamebanana")
        with self.assertRaises(Exception):
            ImportRunIn(total=-1)


class LauncherRebrand(unittest.TestCase):
    def test_licence_gate_and_plan(self):
        self.assertTrue(launcher_rebrand.licence_allows_modification("GPL-3.0"))
        self.assertTrue(launcher_rebrand.licence_allows_modification("MIT"))
        self.assertFalse(launcher_rebrand.licence_allows_modification("proprietary"))
        self.assertFalse(launcher_rebrand.licence_allows_modification(""))
        plan = launcher_rebrand.plan_launcher(launcher_rebrand.DEFAULT_LAUNCHERS[0], "https://ritrohub.ir")
        self.assertEqual(plan["kind"], "rebrand")
        self.assertEqual(plan["new_name"], "ریترو Mod Organizer 2")
        closed = launcher_rebrand.plan_launcher(launcher_rebrand.DEFAULT_LAUNCHERS[2], "https://ritrohub.ir")
        self.assertEqual(closed["kind"], "link")

    def test_rebrand_archive_copies_renames_and_points_to_site(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "src.zip"
            with zipfile.ZipFile(src, "w") as archive:
                archive.writestr("TestManager/TestManager.exe", b"MZ-binary")
                archive.writestr("TestManager/config.json",
                                 json.dumps({"name": "TestManager", "api_base": "https://old.example/api"}))
                archive.writestr("TestManager/readme.txt", "Welcome to TestManager")
            out = Path(tmp) / "out.zip"
            result = launcher_rebrand.rebrand_archive(
                src, out, old_name="TestManager", site_url="https://ritrohub.ir")
            self.assertEqual(result["new_name"], "ریترو TestManager")
            self.assertTrue(out.exists())
            with zipfile.ZipFile(out) as archive:
                names = archive.namelist()
                self.assertTrue(all(name.startswith("ریترو TestManager/") for name in names))
                marker = json.loads(archive.read("ریترو TestManager/ritro_launcher.json"))
                self.assertEqual(marker["site_url"], "https://ritrohub.ir")
                config_name = next(n for n in names if n.endswith("config.json"))
                config = json.loads(archive.read(config_name))
                self.assertEqual(config["api_base"], "https://ritrohub.ir/api")
                self.assertEqual(config["name"], "ریترو TestManager")
            # Source archive is untouched.
            with zipfile.ZipFile(src) as archive:
                self.assertIn("TestManager/TestManager.exe", archive.namelist())


class PipelinePure(unittest.TestCase):
    def test_html_and_detail_extraction(self):
        text = gb_pipeline.html_to_text("<p>Hello<br>World &amp; friends</p>")
        self.assertEqual(text, "Hello\nWorld & friends")
        detail = {
            "_aDescription": [{"_sText": "<p>Line one</p>"}, {"_sText": "<p>Line two</p>"}],
            "_aPreviewMedia": {"_aImages": [
                {"_sBaseUrl": "https://images.example/", "_sFile": "one.jpg"},
                {"_sUrl": "https://images.example/two.jpg"}]},
            "_aFiles": [{"_sFile": "mod.zip", "_nFilesize": 2048, "_sDownloadUrl": "https://gb/dl/1"}],
            "_aSubmitter": {"_sName": "Author"},
        }
        self.assertEqual(gb_pipeline.extract_description(detail), "Line one\n\nLine two")
        self.assertEqual(gb_pipeline.extract_images(detail),
                         ["https://images.example/one.jpg", "https://images.example/two.jpg"])
        self.assertEqual(gb_pipeline.extract_files(detail)[0]["name"], "mod.zip")
        self.assertEqual(gb_pipeline.extract_author(detail), "Author")

    def test_filter_and_fair_spread(self):
        records = [
            {"_idRow": 1, "_sName": "A", "_nDownloadCount": 5000, "_sProfileUrl": "https://gb/m/1"},
            {"_idRow": 2, "_sName": "B", "_nDownloadCount": 10, "_sProfileUrl": "https://gb/m/2"},
            {"_idRow": 3, "_sName": "C", "_nDownloadCount": 3000, "_sProfileUrl": "https://gb/m/3",
             "_bIsObsolete": True},
        ]
        kept = gb_pipeline.filter_mod_records(records, min_downloads=1000, seen_urls=set())
        self.assertEqual([item["_idRow"] for item in kept], [1])
        lists = [[{"_idRow": i} for i in range(3)], [{"_idRow": 10 + i} for i in range(3)]]
        picked = gb_pipeline.interleave_by_game(lists, limit=4, per_game_max=2)
        self.assertEqual([item["_idRow"] for _g, item in picked], [0, 10, 1, 11])

    def test_run_once_full_chain_with_stubs_and_schedule_skip(self):
        posted = []
        runs = []
        now = datetime(2026, 12, 19, 22, 0, tzinfo=timezone.utc)
        originals = {
            "fetch_site_games": gb_pipeline.fetch_site_games,
            "resolve_gb_game": gb_pipeline.resolve_gb_game,
            "fetch_game_mods": gb_pipeline.fetch_game_mods,
            "fetch_mod_detail": gb_pipeline.fetch_mod_detail,
            "post_import": gb_pipeline.post_import,
            "post_run_summary": gb_pipeline.post_run_summary,
            "download_file": gb_pipeline.download_file,
            "upload_file": gb_pipeline.upload_file,
        }
        original_translate = translate.translate_description
        gb_pipeline.fetch_site_games = lambda site_url: [{"title": "Deadlock", "slug": "deadlock", "id": 9}]
        gb_pipeline.resolve_gb_game = lambda query: {"id": 444, "name": "Deadlock"}
        gb_pipeline.fetch_game_mods = lambda game_id, **kw: [{
            "_idRow": 77, "_sName": "Community HUD", "_nDownloadCount": 9000,
            "_sProfileUrl": "https://gamebanana.com/mods/77", "_nLikeCount": 120,
            "_tsDateModified": 1790000000, "_aSubmitter": {"_sName": "creator"},
        }]
        gb_pipeline.fetch_mod_detail = lambda mod_id: {
            "_aDescription": [{"_sText": "<p>A Mod with a HUD.</p>"}],
            "_aPreviewMedia": {"_aImages": [{"_sUrl": "https://img.example/a.jpg"}]},
            "_aFiles": [{"_sFile": "hud.zip", "_nFilesize": 1024, "_sDownloadUrl": "https://gb/dl/77"}],
            "_sVersion": "1.0",
        }
        gb_pipeline.post_import = lambda cfg, payload: posted.append(payload) or {
            "id": 5, "slug": "community-hud", "url": "/Community-HUD/Mod/5",
            "action": "created", "status": "pending"}
        gb_pipeline.post_run_summary = lambda cfg, summary: runs.append(summary) or {"ok": True}
        gb_pipeline.download_file = lambda url, dest, max_bytes=0: Path(dest)
        gb_pipeline.upload_file = lambda local, dest, upload_fn=None: None
        translate.translate_description = lambda text: "ترجمهٔ فارسی: " + text
        try:
            with tempfile.TemporaryDirectory() as tmp:
                cfg = {
                    "site_url": "https://ritrohub.ir", "api_token": "tok",
                    "min_downloads": 1000, "max_mb": 120, "limit": 5,
                    "dest": "user@host:/mods", "public_url_base": "https://dl.example/mods",
                    "state_path": str(Path(tmp) / "state.json"),
                    "download_dir": str(Path(tmp) / "dl"),
                    "include_launchers": False, "delay": 0,
                    "now_fn": lambda: now, "sleep_fn": lambda s: None,
                }
                steps = []
                summary = gb_pipeline.run_once(cfg, lambda step, message: steps.append((step, message)))
                self.assertEqual(summary["created"], 1)
                self.assertEqual(summary["failed"], 0)
                self.assertEqual(len(posted), 1)
                payload = posted[0]
                self.assertEqual(payload["source_url"], "https://gamebanana.com/mods/77")
                self.assertEqual(payload["game_title"], "Deadlock")
                self.assertTrue(payload["description_fa"].startswith("ترجمهٔ فارسی"))
                self.assertEqual(payload["files"][0]["url"], "https://dl.example/mods/77-hud.zip")
                self.assertFalse(payload["publish"])
                self.assertEqual(runs[-1]["total"], 1)
                self.assertTrue(any(step == "done" for step, _ in steps))

                # Same day again: the 3-day clock skips the run.
                skipped = gb_pipeline.run_once(cfg)
                self.assertTrue(skipped["skipped"])
                self.assertEqual(len(posted), 1)
        finally:
            for name, value in originals.items():
                setattr(gb_pipeline, name, value)
            translate.translate_description = original_translate


if __name__ == "__main__":
    unittest.main()
