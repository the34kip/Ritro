"""Pure tests for the hosted-download gate (release 77).

No database, no network, no pytest needed: every test is a plain function the loader
can call in order.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import settings  # noqa: E402
from app.services import download_gate as gate  # noqa: E402
from app.services.downloads import (  # noqa: E402
    DownloadValidationError,
    normalize_parts,
    validate_part_url,
)


def _with_settings(**changes):
    """Context helper: temporarily set settings fields and restore them afterwards."""
    class _Ctx:
        def __enter__(self):
            self.old = {key: getattr(settings, key) for key in changes}
            for key, value in changes.items():
                setattr(settings, key, value)
            return self

        def __exit__(self, *exc):
            for key, value in self.old.items():
                setattr(settings, key, value)
            return False
    return _Ctx()


def test_hosted_key_accepts_relative_and_own_absolute_paths():
    with _with_settings(download_base_url="", public_base_url="https://ritrohub.ir"):
        assert gate.hosted_key("/data/downloads/deadlock.zip") == "downloads/deadlock.zip"
        assert gate.hosted_key("https://ritrohub.ir/data/downloads/deadlock.zip") == "downloads/deadlock.zip"
        assert gate.hosted_key("https://www.ritrohub.ir/data/downloads/part-1.rar") == "downloads/part-1.rar"
        assert gate.canonical_part_url("https://ritrohub.ir/data/downloads/x.zip") == "/data/downloads/x.zip"


def test_hosted_key_keeps_external_and_unsafe_links_out():
    with _with_settings(download_base_url="", public_base_url="https://ritrohub.ir"):
        assert gate.hosted_key("https://gamebanana.com/mods/123456") is None
        assert gate.hosted_key("https://cdn.example.org/part1.zip") is None
        assert gate.hosted_key("/data/downloads/../secret.txt") is None
        assert gate.hosted_key("/data/downloads/%2e%2e/secret.txt") is None
        assert gate.hosted_key("/data/uploads/listings/a.webp") is None
        assert gate.hosted_key("") is None
        assert gate.canonical_part_url("https://cdn.example.org/a.zip") == "https://cdn.example.org/a.zip"


def test_hosted_key_accepts_the_download_server_base():
    with _with_settings(download_base_url="https://dl.ritrohub.ir", public_base_url="https://ritrohub.ir"):
        assert gate.hosted_key("https://dl.ritrohub.ir/downloads/mod.zip") == "downloads/mod.zip"
        assert gate.hosted_key("https://dl.ritrohub.ir/other/mod.zip") is None
    with _with_settings(download_base_url="https://cdn.ritrohub.ir/files", public_base_url="https://ritrohub.ir"):
        assert gate.hosted_key("https://cdn.ritrohub.ir/files/downloads/mod.zip") == "downloads/mod.zip"


def test_public_part_hides_hosted_url_and_keeps_external():
    hosted = gate.public_part({"label": "پارت ۱", "url": "/data/downloads/a.zip"})
    assert hosted == {"label": "پارت ۱", "url": "", "hosted": True}
    external = gate.public_part({"label": "پارت ۲", "url": "https://example.org/page"})
    assert external["url"] == "https://example.org/page"
    assert external["hosted"] is False
    url, hosted_flag = gate.public_first_part("/data/downloads/a.zip")
    assert (url, hosted_flag) == ("", True)
    url, hosted_flag = gate.public_first_part("https://example.org/page")
    assert (url, hosted_flag) == ("https://example.org/page", False)


def test_validate_part_url_stores_hosted_paths_and_validates_external():
    with _with_settings(download_base_url="", public_base_url="https://ritrohub.ir"):
        assert validate_part_url("/data/downloads/a.zip") == "/data/downloads/a.zip"
        assert validate_part_url("https://ritrohub.ir/data/downloads/a.zip") == "/data/downloads/a.zip"
        assert validate_part_url("https://cdn.example.org/part1.zip") == "https://cdn.example.org/part1.zip"
        parts = normalize_parts([{"label": "پارت ۱", "url": "/data/downloads/a.zip"}])
        assert parts[0]["url"] == "/data/downloads/a.zip"
        for bad in ("/data/downloads/../x.zip", "/etc/passwd", "javascript:alert(1)"):
            try:
                validate_part_url(bad)
            except DownloadValidationError:
                continue
            raise AssertionError(f"should have refused {bad}")


def test_token_round_trip_and_account_binding():
    with _with_settings(secret_key="test-secret-key-for-77-000000000000", download_token_ttl_seconds=300):
        token = gate.issue_token(user_id=7, listing_id=12, key="downloads/a.zip",
                                 edition_id=3, part=2, filename="a.zip", now=1000)
        payload = gate.verify_token(token, now=1100)
        assert payload["u"] == 7 and payload["l"] == 12 and payload["k"] == "downloads/a.zip"
        assert payload["e"] == 3 and payload["p"] == 2 and payload["f"] == "a.zip"
        # A tampered token is refused.
        tampered = token[:-1] + ("A" if token[-1] != "A" else "B")
        try:
            gate.verify_token(tampered, now=1100)
        except gate.DownloadTokenError as exc:
            assert exc.code == "invalid"
        else:
            raise AssertionError("tampered token accepted")


def test_expired_token_is_refused_with_its_own_code():
    with _with_settings(secret_key="test-secret-key-for-77-111111111111", download_token_ttl_seconds=60):
        token = gate.issue_token(user_id=1, listing_id=2, key="downloads/a.zip",
                                 edition_id=None, part=1, now=1000)
        try:
            gate.verify_token(token, now=1061)
        except gate.DownloadTokenError as exc:
            assert exc.code == "expired"
        else:
            raise AssertionError("expired token accepted")


def test_remote_signed_url_uses_the_base_setting_only():
    with _with_settings(secret_key="test-secret-key-for-77-222222222222", download_base_url="https://dl.example.org", download_token_ttl_seconds=300):
        url = gate.remote_signed_url("downloads/a.zip", now=1000)
        assert url.startswith("https://dl.example.org/downloads/a.zip?exp=1300&sig=")
        assert gate.remote_enabled() is True
    with _with_settings(download_base_url=""):
        assert gate.remote_signed_url("downloads/a.zip", now=1000) == ""


def test_local_readiness_depends_on_the_file_and_remote_mode_on_the_base():
    old = os.environ.get("FRONTEND_DIR")
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["FRONTEND_DIR"] = tmp
        try:
            with _with_settings(download_storage_mode="local", download_base_url=""):
                assert gate.is_ready("downloads/a.zip") is False
                target = Path(tmp) / "data" / "downloads"
                target.mkdir(parents=True)
                (target / "a.zip").write_bytes(b"PK\x03\x04data")
                assert gate.is_ready("downloads/a.zip") is True
                assert gate.local_file("downloads/../../etc/passwd") is None
            with _with_settings(download_storage_mode="remote", download_base_url=""):
                assert gate.is_ready("downloads/a.zip") is False
            with _with_settings(download_storage_mode="remote", download_base_url="https://dl.example.org"):
                assert gate.is_ready("downloads/a.zip") is True
        finally:
            if old is None:
                os.environ.pop("FRONTEND_DIR", None)
            else:
                os.environ["FRONTEND_DIR"] = old


def test_download_filename_is_safe():
    assert gate.download_filename("downloads/a.zip") == "a.zip"
    assert gate.download_filename("downloads/x.zip", "../../etc/passwd") == "passwd"
    assert gate.download_filename("downloads/", "") == "download.bin"
