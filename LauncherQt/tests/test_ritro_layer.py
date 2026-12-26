"""Unit tests for the Ritro layer module (Goldberg + Persian slot + فارسیساز)."""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ritro_launcher import achievements, ritro_layer  # noqa: E402


class _FakeApi:
    def __init__(self):
        self.payload = None

    def sync_achievements(self, body):
        self.payload = body
        return {"ok": True}


class RitroLayerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="ritro-layer-test-"))
        self._env = {k: os.environ.get(k) for k in ("RITRO_LAUNCHER_HOME", "APPDATA", "RITRO_GOLDBERG_DIR")}
        os.environ["RITRO_LAUNCHER_HOME"] = str(self.tmp / "appdata")
        os.environ["APPDATA"] = str(self.tmp / "roaming")
        os.environ.pop("RITRO_GOLDBERG_DIR", None)
        self.game = self.tmp / "games" / "Deadlock"
        (self.game / "data").mkdir(parents=True)

    def tearDown(self):
        for key, val in self._env.items():
            if val is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = val
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_apply_layer_writes_goldberg_identity_and_russian_slot(self):
        (self.game / "steam_settings").mkdir()
        (self.game / "steam_settings" / "configs.user.ini").write_text("[user::general]\nlanguage=english\n", encoding="utf-8")
        profile = ritro_layer.LayerProfile(name="Ali", account_id="42", steam_id="76561198000000001")
        res = ritro_layer.apply_ritro_layer(
            self.game,
            appid=570,
            slug="deadlock",
            title="Deadlock",
            profile=profile,
            source="launcher",
        )
        self.assertEqual(res.appid, 570)
        self.assertEqual(res.language_slot, "russian")
        self.assertEqual(res.language_label, "پارسی")
        self.assertEqual(res.emulator, "goldberg-configured")
        ss = self.game / "steam_settings"
        self.assertEqual((ss / "force_language.txt").read_text(encoding="utf-8").strip(), "russian")
        self.assertEqual((ss / "language.txt").read_text(encoding="utf-8").strip(), "russian")
        self.assertEqual((ss / "account_name.txt").read_text(encoding="utf-8").strip(), "Ali")
        self.assertEqual((ss / "force_account_name.txt").read_text(encoding="utf-8").strip(), "Ali")
        self.assertEqual((ss / "user_steam_id.txt").read_text(encoding="utf-8").strip(), "76561198000000001")
        self.assertEqual((self.game / "steam_appid.txt").read_text(encoding="utf-8").strip(), "570")
        self.assertEqual((ss / "steam_appid.txt").read_text(encoding="utf-8").strip(), "570")
        ini = (ss / "configs.user.ini").read_text(encoding="utf-8")
        self.assertIn("AccountName=Ali", ini)
        self.assertIn("[user::general]", ini)
        self.assertIn("language=russian", ini)
        self.assertIn("account_name=Ali", ini)
        manifest = ritro_layer.load_manifest(self.game)
        self.assertEqual(manifest["appid"], 570)
        self.assertEqual(manifest["language_label"], "پارسی")
        self.assertEqual(manifest["emulator"], "goldberg-configured")

    def test_steam_source_is_never_touched(self):
        (self.game / "steam_api.dll").write_bytes(b"real-steam")
        before = sorted(p.relative_to(self.game).as_posix() for p in self.game.rglob("*"))
        res = ritro_layer.apply_ritro_layer(
            self.game, appid=570, slug="dota", title="Dota", source="steam"
        )
        self.assertEqual(res.emulator, "skipped-steam")
        after = sorted(p.relative_to(self.game).as_posix() for p in self.game.rglob("*"))
        self.assertEqual(before, after)
        self.assertFalse((self.game / ritro_layer.LAYER_DIR_NAME).exists())

    def test_bundle_copy_and_revert_restores_original_files(self):
        bundle = self.tmp / "goldberg-bundle"
        bundle.mkdir()
        (bundle / "steam_api.dll").write_bytes(b"goldberg-32")
        (bundle / "steam_api64.dll").write_bytes(b"goldberg-64")
        (self.game / "steam_api.dll").write_bytes(b"original-steam")
        res = ritro_layer.apply_ritro_layer(
            self.game, appid=570, slug="g", title="G", source="folder", goldberg_dir=bundle
        )
        self.assertEqual(res.emulator, "goldberg-installed")
        self.assertIn("steam_api.dll", res.goldberg_files)
        self.assertIn("steam_api64.dll", res.goldberg_files)
        self.assertEqual((self.game / "steam_api.dll").read_bytes(), b"goldberg-32")
        self.assertEqual((self.game / "steam_api64.dll").read_bytes(), b"goldberg-64")
        backup = self.game / ritro_layer.LAYER_DIR_NAME / ritro_layer.BACKUP_DIR_NAME / "steam_api.dll"
        self.assertEqual(backup.read_bytes(), b"original-steam")
        out = ritro_layer.revert_ritro_layer(self.game)
        self.assertGreaterEqual(out["restored"], 1)
        self.assertEqual((self.game / "steam_api.dll").read_bytes(), b"original-steam")
        self.assertFalse((self.game / "steam_api64.dll").exists())
        self.assertFalse((self.game / "steam_settings").exists())
        self.assertFalse((self.game / ritro_layer.LAYER_DIR_NAME).exists())

    def test_farsi_saz_zip_install_with_backup_and_revert(self):
        (self.game / "data" / "loc.pak").write_text("original", encoding="utf-8")
        zpath = self.tmp / "farsi.zip"
        with zipfile.ZipFile(zpath, "w") as zf:
            zf.writestr("فارسیساز/data/loc.pak", "فارسی")
            zf.writestr("فارسیساز/data/new.pak", "new")
        n = ritro_layer.install_farsi_saz(self.game, zpath, title="فارسیساز Deadlock", slug="deadlock-fa")
        self.assertEqual(n, 2)
        self.assertEqual((self.game / "data" / "loc.pak").read_text(encoding="utf-8"), "فارسی")
        self.assertEqual((self.game / "data" / "new.pak").read_text(encoding="utf-8"), "new")
        self.assertEqual((self.game / "steam_settings" / "force_language.txt").read_text(encoding="utf-8").strip(), "russian")
        manifest = ritro_layer.load_manifest(self.game)
        self.assertEqual(manifest["farsi_saz"]["slug"], "deadlock-fa")
        self.assertEqual(manifest["language_label"], "پارسی")
        ritro_layer.revert_ritro_layer(self.game)
        self.assertEqual((self.game / "data" / "loc.pak").read_text(encoding="utf-8"), "original")
        self.assertFalse((self.game / "data" / "new.pak").exists())

    def test_match_and_pick_farsi_saz_listings(self):
        self.assertEqual(ritro_layer.match_score("Deadlock", "فارسیساز Deadlock"), 100)
        self.assertEqual(ritro_layer.match_score("Deadlock", "Deadlock Persian"), 100)
        self.assertEqual(ritro_layer.match_score("Deadlock", "فارسی ساز DEADLOCK Update 2"), 85)
        self.assertEqual(ritro_layer.match_score("Ori", "فارسیساز Victoria 3"), 0)
        self.assertEqual(ritro_layer.match_score("Ori", "فارسیساز Ori and the Blind Forest"), 85)
        cards = [
            {"id": 1, "title": "فارسیساز Victoria 3", "kind": "localization"},
            {"id": 2, "title": "فارسیساز Deadlock", "kind": "localization"},
            {"id": 3, "title": "Deadlock", "kind": "game"},
        ]
        self.assertEqual(ritro_layer.pick_farsi_saz_listing("Deadlock", cards)["id"], 2)
        self.assertIsNone(ritro_layer.pick_farsi_saz_listing("Something Else", cards))

    def test_prepare_for_launch_uses_detected_appid(self):
        (self.game / "steam_appid.txt").write_text("1234", encoding="utf-8")
        res = ritro_layer.prepare_for_launch(
            {"path": str(self.game), "slug": "g", "title": "G", "source": "folder"}
        )
        self.assertTrue(res.ok)
        self.assertEqual(res.appid, 1234)
        self.assertEqual((self.game / "steam_settings" / "force_language.txt").read_text(encoding="utf-8").strip(), "russian")

    def test_achievements_sync_from_goldberg_saves(self):
        save_dir = Path(os.environ["APPDATA"]) / "Goldberg SteamEmu Saves" / "570"
        save_dir.mkdir(parents=True)
        (save_dir / "achievements.json").write_text(
            json.dumps({"ACH_WIN": {"earned": True, "earned_time": 1700000000}}), encoding="utf-8"
        )
        api = _FakeApi()
        count, line = ritro_layer.sync_achievements_for(api, self.game, 570, "Deadlock")
        self.assertEqual(count, 1)
        self.assertIsNotNone(api.payload)
        rows = api.payload["achievements"]
        self.assertEqual(rows[0]["api_name"], "ACH_WIN")
        self.assertTrue(rows[0]["unlocked"])
        self.assertIn("فرستاده شد", line)

    def test_apply_after_install_auto_farsi_saz_hook(self):
        original = ritro_layer.find_and_install_farsi_saz
        calls = []

        def fake_find(api, game_dir, title, **kw):
            calls.append((title, kw.get("slug")))
            return {"installed": True, "title": "فارسیساز Deadlock", "slug": "deadlock-fa", "files": 3, "listing_id": 9}

        ritro_layer.find_and_install_farsi_saz = fake_find
        try:
            res = ritro_layer.apply_after_install(
                {"path": str(self.game), "slug": "deadlock", "title": "Deadlock", "source": "launcher", "steam_appid": 570},
                api=object(),
                auto_farsi_saz=True,
            )
        finally:
            ritro_layer.find_and_install_farsi_saz = original
        self.assertEqual(res.farsi_saz, "فارسیساز Deadlock")
        self.assertEqual(res.farsi_saz_files, 3)
        self.assertEqual(calls, [("Deadlock", "deadlock")])


if __name__ == "__main__":
    unittest.main()
