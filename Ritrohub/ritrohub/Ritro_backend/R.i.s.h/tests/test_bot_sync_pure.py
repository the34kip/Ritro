"""Pure tests for the bot ↔ site sync (release 103).

Standard library only, no database: the sync client in ``app.services.rit_bot`` and the
pure helpers of ``app.services.bot_sync`` (key hashing, library merge) are checked here.
The network is a fake opener, and the index/library/listing files point into a temp dir.
Run with:

    python3 tests/test_bot_sync_pure.py
"""
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from urllib import error as url_error

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services import archive_search as arch
from app.services import bot_sync
from app.services import rit_bot as bot


class FakeResponse:
    def __init__(self, payload):
        self._body = json.dumps(payload, ensure_ascii=False).encode("utf-8")

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class FakeOpener:
    def __init__(self, payload=None, error=None):
        self.payload = payload
        self.error = error
        self.requests = []

    def open(self, request, timeout=None):
        self.requests.append(request)
        if self.error is not None:
            raise self.error
        return FakeResponse(self.payload)


class TempEnv:
    """Point the bot's files into a temp dir and restore the env after the test."""

    NAMES = (arch.INDEX_FILE_ENV, bot.SYNC_URL_ENV, bot.SYNC_KEY_ENV,
             bot.SYNC_INTERVAL_ENV, bot.SYNC_LISTINGS_FILE_ENV, bot.LIBRARY_FILE_ENV)

    def __init__(self):
        self.dir = tempfile.TemporaryDirectory()
        self.saved = {name: os.environ.get(name) for name in self.NAMES}

    def __enter__(self):
        root = Path(self.dir.name)
        os.environ[arch.INDEX_FILE_ENV] = str(root / "index.json")
        os.environ[bot.SYNC_LISTINGS_FILE_ENV] = str(root / "listings.json")
        os.environ[bot.LIBRARY_FILE_ENV] = str(root / "library.json")
        arch.clear_index_memory()
        bot._synced_listings.clear()
        bot._synced_listings_loaded = False
        return root

    def __exit__(self, *args):
        for name, value in self.saved.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
        arch.clear_index_memory()
        bot._synced_listings.clear()
        bot._synced_listings_loaded = False
        self.dir.cleanup()


class BotSyncServicePure(unittest.TestCase):
    def test_key_hash_is_sha256_and_new_key_is_long(self):
        raw = bot_sync.new_key()
        self.assertGreaterEqual(len(raw), 40)
        self.assertEqual(len(bot_sync.hash_key(raw)), 64)
        self.assertNotEqual(bot_sync.hash_key(raw), raw)

    def test_merge_library_dedupes_by_file_id_and_keeps_newer(self):
        existing = [{"file_id": "A", "file_name": "old.zip", "names": ["GTA V"],
                     "caption": "", "added_at": 10}]
        incoming = [
            {"file_id": "A", "file_name": "new.zip", "names": ["GTA V"], "caption": "x",
             "added_at": 20},
            {"file_id": "B", "file_name": "b.zip", "names": ["Hades"], "caption": "",
             "added_at": 15},
            {"file_id": "", "file_name": "bad.zip", "names": ["x"]},
        ]
        items, changed = bot_sync.merge_library(existing, incoming)
        self.assertEqual(changed, 2)
        self.assertEqual([item["file_id"] for item in items], ["B", "A"])
        by_id = {item["file_id"]: item for item in items}
        self.assertEqual(by_id["A"]["file_name"], "new.zip")

    def test_merge_library_keeps_cap(self):
        incoming = [{"file_id": f"F{i}", "names": ["x"], "added_at": i} for i in range(10)]
        items, _ = bot_sync.merge_library([], incoming, limit=3)
        self.assertEqual([item["file_id"] for item in items], ["F7", "F8", "F9"])


class SyncClientPure(unittest.TestCase):
    def test_sync_enabled_needs_both_env_values(self):
        with TempEnv():
            os.environ.pop(bot.SYNC_URL_ENV, None)
            os.environ.pop(bot.SYNC_KEY_ENV, None)
            self.assertFalse(bot.sync_enabled())
            os.environ[bot.SYNC_URL_ENV] = "https://ritrohub.ir/api/bot/sync"
            self.assertFalse(bot.sync_enabled())
            os.environ[bot.SYNC_KEY_ENV] = "secret"
            self.assertTrue(bot.sync_enabled())
            os.environ[bot.SYNC_INTERVAL_ENV] = "5"
            self.assertEqual(bot.sync_interval(), bot.SYNC_MIN_INTERVAL)
            os.environ.pop(bot.SYNC_INTERVAL_ENV, None)
            self.assertEqual(bot.sync_interval(), bot.SYNC_INTERVAL_DEFAULT)

    def test_build_sync_payload_carries_archive_and_library(self):
        payload = bot.build_sync_payload(
            archive_posts=[{"id": 1, "url": "https://t.me/Archatech_farsisaz/1", "text": "x"}],
            library_items=[{"file_id": "A", "names": ["GTA V"]}])
        self.assertEqual(payload["bot"], "rit")
        self.assertEqual(len(payload["archive"]), 1)
        self.assertEqual(payload["library"][0]["file_id"], "A")

    def test_apply_sync_response_fills_index_library_and_listings(self):
        with TempEnv():
            answer = {
                "ok": True,
                "server_time": 1000.0,
                "archive": {"version": 1, "updated_at": 900.0, "channels": {
                    "Archatech_farsisaz": {"posts": [
                        {"id": 129, "url": "https://t.me/Archatech_farsisaz/129",
                         "text": "بازی Out Last فارسی ساز", "file": True}
                    ]}
                }},
                "library": {"updated_at": 950.0, "items": [
                    {"file_id": "LIB1", "file_name": "Hades-fa.zip", "names": ["Hades"],
                     "added_at": 50}
                ]},
                "listings": [
                    {"id": 5, "title": "فارسی ساز GTA V", "tags": ["Action"],
                     "game": "GTA V", "size": "۲۴ مگابایت",
                     "url": "https://ritrohub.ir/GTA-V/Localization/5"}
                ],
            }
            summary = bot.apply_sync_response(answer)
            self.assertEqual(summary["archive"], 1)
            self.assertEqual(summary["library"], 1)
            self.assertEqual(summary["listings"], 1)
            index = arch.load_index(force=True)
            self.assertEqual(len(arch.index_posts(index)), 1)
            self.assertEqual(bot.library_count() if bot.load_library(force=True) else 0, 1)
            # The synced listing answers a search without a database.
            hits = bot.search_site(None, "gta v")
            self.assertTrue(hits)
            self.assertEqual(hits[0]["url"], "https://ritrohub.ir/GTA-V/Localization/5")

    def test_sync_with_site_sends_bearer_and_applies_answer(self):
        with TempEnv():
            opener = FakeOpener(payload={
                "ok": True, "server_time": 123.0,
                "archive": {"channels": {}},
                "library": {"items": []},
                "listings": [{"id": 1, "title": "فارسی ساز Hades", "tags": [], "url": "https://ritrohub.ir/x"}],
            })
            report = bot.sync_with_site(url="https://ritrohub.ir/api/bot/sync", key="KEY123",
                                        payload={"bot": "rit", "archive": [], "library": []},
                                        opener=opener)
            self.assertTrue(report["ok"], report.get("error"))
            self.assertEqual(report["listings"], 1)
            request = opener.requests[0]
            self.assertEqual(request.get_header("Authorization"), "Bearer KEY123")
            sent = json.loads(request.data.decode("utf-8"))
            self.assertEqual(sent["bot"], "rit")

    def test_bad_key_error_never_echoes_the_key(self):
        with TempEnv():
            body = io.BytesIO(json.dumps({"detail": "bad key KEY123"}).encode("utf-8"))
            opener = FakeOpener(error=url_error.HTTPError(
                "https://ritrohub.ir/api/bot/sync", 401, "Unauthorized", {}, body))
            report = bot.sync_with_site(url="https://ritrohub.ir/api/bot/sync", key="KEY123",
                                        payload={}, opener=opener)
            self.assertFalse(report["ok"])
            self.assertNotIn("KEY123", report["error"])

    def test_missing_env_is_reported_not_raised(self):
        with TempEnv():
            os.environ.pop(bot.SYNC_URL_ENV, None)
            os.environ.pop(bot.SYNC_KEY_ENV, None)
            report = bot.sync_with_site()
            self.assertFalse(report["ok"])
            self.assertIn("RIT_SYNC", report["error"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
