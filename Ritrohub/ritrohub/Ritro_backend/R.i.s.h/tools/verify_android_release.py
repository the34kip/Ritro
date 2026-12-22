#!/usr/bin/env python3
"""Verify an Android external APK locally with Android SDK tools, then persist evidence.

Run from backend/: python tools/verify_android_release.py --release-id 123 --apk /path/app.apk
Requires apksigner and apkanalyzer on PATH (or explicit executable paths).
This utility does not download URLs, publish releases, or approve moderation.
"""
from __future__ import annotations
import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
import stat
import tempfile
from datetime import datetime, timezone
from pathlib import Path

# Make `python tools/verify_android_release.py` work when invoked from backend/.
BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.db.session import SessionLocal
from app.models import Release

MAX_APK_BYTES = 20 * 1024**3

class VerificationError(RuntimeError):
    pass

def run_tool(command: list[str], timeout: int = 90) -> str:
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise VerificationError(f"Could not run verification tool: {exc}") from exc
    output = (result.stdout or "") + "\n" + (result.stderr or "")
    if result.returncode != 0:
        raise VerificationError(f"Verification command failed ({result.returncode}): {output[-1200:].strip()}")
    return output

def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

def _verify_snapshot(release: Release, apk: Path, apksigner: str, apkanalyzer: str) -> dict:
    if release.target_platform != "android" or release.package_type != "apk":
        raise VerificationError("Release is not an Android APK")
    if release.source_type != "external":
        raise VerificationError("Only externally hosted APK releases are supported by this verifier")
    try:
        apk = apk.expanduser().resolve(strict=True)
    except OSError as exc:
        raise VerificationError(f"APK file cannot be opened: {exc}") from exc
    if not apk.is_file() or apk.suffix.lower() != ".apk":
        raise VerificationError("Input must be an existing .apk file")
    try:
        size = apk.stat().st_size
        if size <= 0 or size > MAX_APK_BYTES:
            raise VerificationError("APK size is outside the supported range")
        digest = sha256_file(apk)
    except OSError as exc:
        raise VerificationError(f"APK file cannot be read: {exc}") from exc
    if not release.size_bytes or size != release.size_bytes:
        raise VerificationError(f"Size mismatch: expected {release.size_bytes}, got {size}")
    if digest.lower() != (release.sha256 or "").lower():
        raise VerificationError("APK SHA-256 does not match the release metadata")

    signature_output = run_tool([apksigner, "verify", "--verbose", "--print-certs", str(apk)])
    certs = re.findall(r"certificate SHA-256 digest:\s*([a-fA-F0-9]{64})", signature_output, re.IGNORECASE)
    if not certs:
        raise VerificationError("apksigner did not report a valid signer certificate SHA-256 digest")
    # APK signer rotation can produce multiple signers; the declared current signer must be present.
    expected_cert = (release.signing_cert_sha256 or "").lower()
    normalized_certs = sorted({item.lower() for item in certs})
    if len(normalized_certs) != 1:
        raise VerificationError("APK must have exactly one current signer certificate")
    if expected_cert not in normalized_certs:
        raise VerificationError("APK signing certificate fingerprint does not match the declared fingerprint")

    package_name = run_tool([apkanalyzer, "manifest", "application-id", str(apk)]).strip().splitlines()[-1].strip()
    min_sdk_text = run_tool([apkanalyzer, "manifest", "min-sdk", str(apk)]).strip().splitlines()[-1].strip()
    if package_name != release.package_name:
        raise VerificationError("APK application ID does not match the declared package name")
    try:
        min_sdk = int(min_sdk_text)
    except ValueError as exc:
        raise VerificationError("apkanalyzer returned an invalid minSdk value") from exc
    if release.min_sdk is None or min_sdk != release.min_sdk:
        raise VerificationError("APK minSdk does not match the declared minSdk")
    if min_sdk < 21 or min_sdk > 100:
        raise VerificationError("APK minSdk is outside the supported range")
    return {
        "sha256": digest,
        "size_bytes": size,
        "package_name": package_name,
        "min_sdk": min_sdk,
        "signing_cert_sha256": expected_cert,
        "apksigner": apksigner,
        "apkanalyzer": apkanalyzer,
    }

def verify(release: Release, apk: Path, apksigner: str, apkanalyzer: str) -> dict:
    """Verify one private snapshot so hashing and SDK inspection see identical bytes."""
    try:
        source = apk.expanduser().resolve(strict=True)
        if not stat.S_ISREG(source.stat().st_mode):
            raise VerificationError("APK input must be a regular file")
        with source.open("rb") as stream:
            before = os.fstat(stream.fileno())
            if not stat.S_ISREG(before.st_mode):
                raise VerificationError("APK input must be a regular file")
            if before.st_size <= 0 or before.st_size > MAX_APK_BYTES:
                raise VerificationError("APK size is outside the supported range")
            with tempfile.TemporaryDirectory(prefix="ritro-apk-verify-") as temp_dir:
                snapshot = Path(temp_dir) / "artifact.apk"
                copied = 0
                with snapshot.open("wb") as target:
                    while True:
                        chunk = stream.read(1024 * 1024)
                        if not chunk:
                            break
                        copied += len(chunk)
                        if copied > MAX_APK_BYTES:
                            raise VerificationError("APK size is outside the supported range")
                        target.write(chunk)
                    target.flush()
                after = os.fstat(stream.fileno())
                identity_before = (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns)
                identity_after = (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns)
                if identity_before != identity_after or copied != before.st_size:
                    raise VerificationError("APK changed while the verification snapshot was being created")
                return _verify_snapshot(release, snapshot, apksigner, apkanalyzer)
    except VerificationError:
        raise
    except OSError as exc:
        raise VerificationError(f"APK file cannot be safely snapshotted: {exc}") from exc


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release-id", type=int, required=True)
    parser.add_argument("--apk", type=Path, required=True)
    parser.add_argument("--apksigner", default=shutil.which("apksigner") or "apksigner")
    parser.add_argument("--apkanalyzer", default=shutil.which("apkanalyzer") or "apkanalyzer")
    args = parser.parse_args()

    with SessionLocal() as db:
        release = db.get(Release, args.release_id)
        if release is None:
            print("Release not found", file=sys.stderr)
            return 2
        try:
            evidence = verify(release, args.apk, args.apksigner, args.apkanalyzer)
        except VerificationError as exc:
            release.android_verification_status = "failed"
            release.android_verified_at = None
            release.android_verified_sha256 = ""
            release.android_verified_size_bytes = None
            release.android_verified_package_name = ""
            release.android_verified_min_sdk = None
            release.android_verified_signing_cert_sha256 = ""
            release.android_verification_tool = "apksigner+apkanalyzer"
            release.android_verification_error = str(exc)[:500]
            db.commit()
            print(f"FAILED: {exc}", file=sys.stderr)
            return 1
        release.android_verification_status = "verified"
        release.android_verified_at = datetime.now(timezone.utc)
        release.android_verified_sha256 = evidence["sha256"]
        release.android_verified_size_bytes = evidence["size_bytes"]
        release.android_verified_package_name = evidence["package_name"]
        release.android_verified_min_sdk = evidence["min_sdk"]
        release.android_verified_signing_cert_sha256 = evidence["signing_cert_sha256"]
        release.android_verification_tool = "apksigner+apkanalyzer"
        release.android_verification_error = ""
        db.commit()
        print("VERIFIED: " + ", ".join(f"{key}={value}" for key, value in evidence.items()))
        print("Moderation approval remains a separate manual action.")
        return 0

if __name__ == "__main__":
    raise SystemExit(main())
