"""Pure tests for release 108: the automatic upload security scanner.

No database, no network, no pytest required. Run ``python tests/test_r108_upload_scan_pure.py``.
Fake zip bytes are built in memory; ClamAV and VirusTotal are injected through their
callables so the rules are tested without a binary or a key.
"""
from __future__ import annotations

import hashlib
import io
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.services import upload_scan  # noqa: E402


def make_zip(entries: dict[str, bytes | str], compression=zipfile.ZIP_DEFLATED) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression) as archive:
        for name, data in entries.items():
            archive.writestr(name, data)
    return buffer.getvalue()


def codes(result: dict) -> list[str]:
    return [item["code"] for item in result["reasons"]]


def test_clean_zip_is_clean_and_hashed():
    payload = make_zip({"readme.txt": "hello", "mod/info.json": "{}"})
    result = upload_scan.scan_bytes("my-mod.zip", payload)
    assert result["verdict"] == upload_scan.VERDICT_CLEAN
    assert result["reasons"] == []
    assert result["sha256"] == hashlib.sha256(payload).hexdigest()
    assert result["size_bytes"] == len(payload)
    assert result["extension"] == ".zip"
    assert result["archive"]["deep_scan"] is True
    assert result["archive"]["entries"] == 2


def test_blocked_extension_inside_archive_is_suspicious():
    result = upload_scan.scan_bytes("mod.zip", make_zip({"run.bat": "echo hi"}))
    assert result["verdict"] == upload_scan.VERDICT_SUSPICIOUS
    assert "blocked_extension" in codes(result)


def test_path_traversal_inside_archive_is_suspicious():
    payload = make_zip({"../evil.txt": "x"})
    result = upload_scan.scan_bytes("mod.zip", payload)
    assert result["verdict"] == upload_scan.VERDICT_SUSPICIOUS
    assert "path_traversal" in codes(result)


def test_executable_inside_archive_is_suspicious():
    payload = make_zip({"setup.exe": b"MZ" + b"\x00" * 32})
    result = upload_scan.scan_bytes("repack.zip", payload)
    assert result["verdict"] == upload_scan.VERDICT_SUSPICIOUS
    assert "executable_inside" in codes(result)


def test_double_extension_name_is_suspicious():
    result = upload_scan.scan_bytes("photo.jpg.exe", b"MZ" + b"\x00" * 32)
    assert result["verdict"] == upload_scan.VERDICT_SUSPICIOUS
    assert "double_extension" in codes(result)
    inside = upload_scan.scan_bytes("mod.zip", make_zip({"screenshot.png.exe": b"MZ"}))
    assert "double_extension" in codes(inside)
    assert inside["verdict"] == upload_scan.VERDICT_SUSPICIOUS


def test_zip_bomb_ratio_is_suspicious():
    payload = make_zip({"big.bin": b"\x00" * (3 * 1024 * 1024)})
    result = upload_scan.scan_bytes("bomb.zip", payload)
    assert result["verdict"] == upload_scan.VERDICT_SUSPICIOUS
    assert "zip_bomb" in codes(result)


def test_magic_mismatch_unsupported_empty_and_too_large():
    mismatch = upload_scan.scan_bytes("game.zip", b"MZ not a zip")
    assert "magic_mismatch" in codes(mismatch) and mismatch["verdict"] == "suspicious"
    unsupported = upload_scan.scan_bytes("game.txt", b"hello")
    assert "unsupported_type" in codes(unsupported)
    empty = upload_scan.scan_bytes("game.zip", b"")
    assert "empty_file" in codes(empty)
    too_large = upload_scan.scan_bytes("game.zip", make_zip({"a.txt": "x"}), max_bytes=4)
    assert "too_large" in codes(too_large)


def test_bare_exe_and_archives_magic_are_accepted():
    exe = upload_scan.scan_bytes("game.exe", b"MZ" + b"\x00" * 64)
    assert exe["verdict"] == upload_scan.VERDICT_CLEAN
    rar = upload_scan.scan_bytes("game.rar", b"Rar!\x1a\x07\x00" + b"\x00" * 32)
    assert rar["verdict"] == upload_scan.VERDICT_CLEAN
    assert rar["archive"]["format"] == "rar" and rar["archive"]["deep_scan"] is False
    seven = upload_scan.scan_bytes("game.7z", b"7z\xbc\xaf\x27\x1c" + b"\x00" * 32)
    assert seven["verdict"] == upload_scan.VERDICT_CLEAN


def test_clamav_parser_and_infected_verdict():
    clean = upload_scan.parse_clamav_output("/tmp/x: OK\n", 0)
    assert clean["infected"] is False and clean["available"] is True
    dirty = upload_scan.parse_clamav_output("/tmp/x: Eicar-Test-Signature FOUND\n", 1)
    assert dirty["infected"] is True and "Eicar" in dirty["signature"]

    def fake_clamav(name):
        return {"available": True, "infected": True, "signature": "Eicar-Test-Signature FOUND"}

    result = upload_scan.scan_bytes(
        "game.zip", make_zip({"a.txt": "x"}), run_clamav=True, clamav_runner=fake_clamav)
    assert result["verdict"] == upload_scan.VERDICT_INFECTED
    assert "antivirus_clamav" in codes(result)


def test_virustotal_lookup_and_infected_verdict():
    payload = {"data": {"attributes": {"last_analysis_stats": {"malicious": 4, "suspicious": 1}}}}

    def found(url, headers):
        assert "/files/" in url and len(url.rsplit("/", 1)[-1]) == 64
        assert headers["x-apikey"] == "test-key"
        return 200, payload

    info = upload_scan.lookup_virustotal("0" * 64, api_key="test-key", fetcher=found)
    assert info["found"] is True and info["malicious"] == 4 and info["suspicious"] == 1

    def not_found(url, headers):
        return 404, None

    missing = upload_scan.lookup_virustotal("0" * 64, api_key="test-key", fetcher=not_found)
    assert missing["found"] is False and missing["malicious"] == 0

    result = upload_scan.scan_bytes(
        "game.zip", make_zip({"a.txt": "x"}), virustotal_key="test-key", virustotal_fetcher=found)
    assert result["verdict"] == upload_scan.VERDICT_INFECTED
    assert "antivirus_virustotal" in codes(result)


def test_release_clean_upload_only_moves_clean_files():
    temp = tempfile.TemporaryDirectory()
    tmp_path = Path(temp.name)
    quarantine = tmp_path / "quarantine"
    downloads = tmp_path / "downloads"
    quarantine.mkdir()
    source = quarantine / "abc123.zip"
    source.write_bytes(b"PK\x03\x04clean")
    digest = upload_scan.sha256_file(source)

    try:
        upload_scan.release_clean_upload(
            stored_name="abc123.zip", original_name="My Game!!.zip", sha256=digest,
            verdict="suspicious", downloads_root=downloads, quarantine_root=quarantine)
    except upload_scan.UploadReleaseError:
        pass
    else:
        raise AssertionError("a suspicious file was released")
    assert not downloads.exists()
    assert source.exists()

    url = upload_scan.release_clean_upload(
        stored_name="abc123.zip", original_name="My Game!!.zip", sha256=digest,
        verdict="clean", downloads_root=downloads, quarantine_root=quarantine)
    assert url == "/data/downloads/" + upload_scan.safe_download_name("My Game!!.zip", digest)
    assert (downloads / url.rsplit("/", 1)[-1]).read_bytes() == b"PK\x03\x04clean"
    assert not source.exists()
    temp.cleanup()


def test_message_fa_is_plain_persian():
    blocked = upload_scan.scan_bytes("mod.zip", make_zip({"run.bat": "echo hi"}))
    text = upload_scan.message_fa(blocked)
    assert "بررسی امنیتی" in text and "قبول نمی" in text
    infected = upload_scan.scan_bytes(
        "x.zip", make_zip({"a.txt": "x"}), run_clamav=True,
        clamav_runner=lambda name: {"available": True, "infected": True, "signature": "X FOUND"})
    assert "آلوده" in upload_scan.message_fa(infected)


def test_quarantine_helpers_and_source_wiring():
    source = (ROOT / "app/services/upload_scan.py").read_text(encoding="utf-8")
    for needle in ("ALLOWED_EXTENSIONS", "BLOCKED_EXTENSIONS", "ZIP_BOMB_RATIO",
                   "def scan_bytes", "def scan_file", "def scan_with_clamav",
                   "def lookup_virustotal", "def release_clean_upload",
                   "frontend_root() / \"quarantine\""):
        assert needle in source, needle
    api = (ROOT / "app/api/uploads.py").read_text(encoding="utf-8")
    for needle in ("upload_scan.scan_file", "quarantine_dir()", "SubmissionUpload",
                   "verdict != upload_scan.VERDICT_CLEAN", "message_fa"):
        assert needle in api, needle
    subs = (ROOT / "app/api/submissions.py").read_text(encoding="utf-8")
    for needle in ("upload_id", "release_clean_upload", "VERDICT_CLEAN",
                   "فایل پیوست این ارسال از بررسی امنیتی نگذشته"):
        assert needle in subs, needle
    main = (ROOT / "app/main.py").read_text(encoding="utf-8")
    assert "uploads.router" in main
    assert "{\"downloads\", \"quarantine\"}" in main
    model = (ROOT / "app/models/models.py").read_text(encoding="utf-8")
    assert "class SubmissionUpload" in model and '__tablename__ = "submission_uploads"' in model
    migration = (ROOT / "alembic/versions/0077_submission_uploads.py").read_text(encoding="utf-8")
    assert "0076_github_projects" in migration and "submission_uploads" in migration


if __name__ == "__main__":
    tests = [value for name, value in sorted(globals().items()) if name.startswith("test_") and callable(value)]
    for fn in tests:
        fn()
        print("ok", fn.__name__)
