"""Headless test for the weekly GitHub backup export (no network, no PostgreSQL).

Run from the backend folder:
    python tests/test_github_backup.py
or with pytest once SQLAlchemy 2 and pytest are installed.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from app.services import github_backup  # noqa: E402


def _create_table(conn, table: str, columns: tuple[str, ...], extra: tuple[str, ...] = ()) -> None:
    defs = []
    for col in columns:
        if col == "id":
            defs.append("id INTEGER PRIMARY KEY")
        else:
            defs.append(f'"{col}" TEXT')
    for col in extra:
        defs.append(f'"{col}" TEXT')
    conn.execute(text(f'CREATE TABLE "{table}" ({", ".join(defs)})'))


class BackupExportTest(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine("sqlite:///:memory:")
        self.Session = sessionmaker(bind=self.engine)
        with self.engine.begin() as conn:
            _create_table(conn, "users", github_backup.TABLE_SPECS["users"],
                          extra=("password_hash", "email", "phone", "token_hash"))
            _create_table(conn, "download_listings", github_backup.TABLE_SPECS["download_listings"])
            _create_table(conn, "download_comments", github_backup.TABLE_SPECS["download_comments"])
            _create_table(conn, "app_settings", ("key", "value", "updated_by", "updated_at"))
            conn.execute(text(
                'INSERT INTO users (id, username, public_id, display_name, role, is_active, '
                'email_verified, xp, level, password_hash, email, phone, token_hash) '
                "VALUES (1, 'ali', '12345678', 'علی', 'member', '1', '1', 120, 2, "
                "'$argon2id$secret-hash', 'secret@example.com', '+989120000000', 'tok_secret_hash_value')"
            ))
            parts = json.dumps([{"label": "پارت ۱", "url": "https://example.com/part1"}], ensure_ascii=False)
            conn.execute(text(
                'INSERT INTO download_listings (id, slug, title, kind, download_parts, '
                'archive_password, requirements_min, version, file_format, latest_version) '
                "VALUES (7, 'demo-game', 'بازی نمونه', 'game', :parts, 'RitroPass123', "
                "'ویندوز ۱۰', 'v1.2', 'RAR', 'v1.2')"
            ), {"parts": parts})
            conn.execute(text(
                'INSERT INTO download_comments (id, listing_id, author_id, body, pinned, star_count) '
                "VALUES (3, 7, 1, 'عالی بود', '1', 5)"
            ))

    def tearDown(self) -> None:
        self.engine.dispose()

    def test_export_manifest_sha_and_no_secrets(self) -> None:
        with self.Session() as db, tempfile.TemporaryDirectory() as tmp:
            manifest = github_backup.export_snapshot(
                db, tmp, date_str="2026-12-18",
                table_names=["users", "download_listings", "download_comments"],
            )
            self.assertEqual(manifest["summary"],
                             {"users": 1, "download_listings": 1, "download_comments": 1})
            self.assertEqual(manifest["total_rows"], 3)
            self.assertEqual(manifest["date"], "2026-12-18")
            self.assertTrue((Path(tmp) / "manifest.json").is_file())

            for table in ("users", "download_listings", "download_comments"):
                meta = manifest["tables"][table]
                payload = (Path(tmp) / meta["file"]).read_bytes()
                self.assertEqual(hashlib.sha256(payload).hexdigest(), meta["sha256"])
                self.assertEqual(len(payload), meta["bytes"])
                self.assertEqual(len(json.loads(payload.decode("utf-8"))), meta["rows"])

            bundle_bytes = (Path(tmp) / "site-backup.json.gz").read_bytes()
            self.assertEqual(hashlib.sha256(bundle_bytes).hexdigest(), manifest["bundle"]["sha256"])
            bundle = json.loads(gzip.decompress(bundle_bytes).decode("utf-8"))
            self.assertEqual(len(bundle["tables"]["download_listings"]), 1)

            all_text = "\n".join(
                (Path(tmp) / name).read_text(encoding="utf-8")
                for name in ("users.json", "download_listings.json", "download_comments.json")
            )
            self.assertNotIn("$argon2id$secret-hash", all_text)
            self.assertNotIn("secret@example.com", all_text)
            self.assertNotIn("tok_secret_hash_value", all_text)
            self.assertNotIn("+989120000000", all_text)

            users = json.loads((Path(tmp) / "users.json").read_text(encoding="utf-8"))
            self.assertEqual(set(users[0].keys()), set(github_backup.TABLE_SPECS["users"]))
            for forbidden in ("password_hash", "email", "phone", "token_hash"):
                self.assertNotIn(forbidden, users[0])
            self.assertIn("level", users[0])

            listings = json.loads((Path(tmp) / "download_listings.json").read_text(encoding="utf-8"))
            self.assertEqual(listings[0]["archive_password"], "RitroPass123")
            self.assertIn("https://example.com/part1", listings[0]["download_parts"])
            self.assertEqual(listings[0]["version"], "v1.2")
            self.assertEqual(listings[0]["file_format"], "RAR")

            comments = json.loads((Path(tmp) / "download_comments.json").read_text(encoding="utf-8"))
            self.assertEqual(comments[0]["pinned"], "1")

            # No forbidden key name in any exported table payload.
            for name in ("users.json", "download_listings.json", "download_comments.json"):
                rows = json.loads((Path(tmp) / name).read_text(encoding="utf-8"))
                for row in rows:
                    self.assertFalse(set(row.keys()) & github_backup.FORBIDDEN_KEYS)

    def test_config_token_is_write_only_and_never_public(self) -> None:
        with self.Session() as db:
            clean = github_backup.validate_inputs(
                enabled=True, repo="the34kip/ritro-backup", branch="main",
                token="ghp_" + "a" * 36, day="fri", time_value="3:00", keep_last=4,
            )
            github_backup.save_config(db, clean, updated_by=1)
            db.commit()
            cfg = github_backup.get_config(db)
            self.assertEqual(cfg["token"], "ghp_" + "a" * 36)
            self.assertEqual(cfg["time"], "03:00")
            public = github_backup.public_config(db)
            self.assertTrue(public["has_token"])
            self.assertNotIn("ghp_" + "a" * 36, json.dumps(public, ensure_ascii=False))
            self.assertNotIn(github_backup.KEY_TOKEN, github_backup.validate_inputs(token=""))

    def test_validation_rejects_bad_values(self) -> None:
        for kwargs in (
            {"repo": "not a repo"},
            {"day": "funday"},
            {"time_value": "25:00"},
            {"keep_last": 0},
            {"token": "short"},
            {"branch": "../main"},
        ):
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(github_backup.BackupConfigError):
                    github_backup.validate_inputs(**kwargs)


if __name__ == "__main__":
    unittest.main()
