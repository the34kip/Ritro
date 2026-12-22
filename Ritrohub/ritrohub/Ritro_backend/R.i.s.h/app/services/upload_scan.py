"""Automatic security scan for user-uploaded files (release 108).

Every file a signed-in visitor uploads for a submission has to pass this scan before it
can move anywhere near the site's downloads. The checker is pure Python (no database):

* **Type allowlist** — only ``.zip``, ``.rar``, ``.7z`` and ``.exe`` are accepted, and the
  file's first bytes must match its extension (ZIP ``PK\\x03\\x04``, RAR ``Rar!``, 7z
  ``7z\\xbc\\xaf\\x27\\x1c``, EXE ``MZ``). A mismatch, an unknown extension or an empty file
  is suspicious.
* **Size cap** — ``max_bytes`` (512 MB by default from settings) is enforced while the
  file is written and checked again by the scan.
* **Hash** — the file is hashed with sha256 (chunked, never wholly loaded into memory).
* **Archive inspection (zip)** — the central directory is read without extracting a byte:
  entry count cap, path traversal (``..``, absolute paths, drive letters, backslashes),
  executables inside (.exe/.msi/.com/.dll/.scr), a zip-bomb ratio and total size cap, the
  blocked extension list (.bat/.cmd/.vbs/.js/.scr/.pif/.lnk) and double extensions
  (``photo.jpg.exe``). RAR and 7z are magic-checked and left to the antivirus step because
  the standard library cannot list them.
* **Optional ClamAV** — when ``clamscan`` is on the server it runs on the quarantined file;
  a ``FOUND`` line marks the upload infected.
* **Optional VirusTotal** — when ``VIRUSTOTAL_API_KEY`` is set the sha256 is looked up; a
  positive report marks the upload infected (or suspicious when only suspicious engines).

The result is one of ``clean`` / ``suspicious`` / ``infected`` with a JSON-friendly list of
reasons. Only ``clean`` may be attached to a submission and released into
``FRONTEND_DIR/data/downloads``; suspicious and infected files stay in the quarantine
folder and never reach the public downloads folder or the remote download server.

The filesystem helpers at the bottom are the only parts that touch disk.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import unicodedata
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

VERDICT_CLEAN = "clean"
VERDICT_SUSPICIOUS = "suspicious"
VERDICT_INFECTED = "infected"
VERDICTS = (VERDICT_CLEAN, VERDICT_SUSPICIOUS, VERDICT_INFECTED)

MAX_UPLOAD_BYTES = 512 * 1024 * 1024
MAX_ZIP_ENTRIES = 3000
MAX_ZIP_UNCOMPRESSED = 2 * 1024 * 1024 * 1024
ZIP_BOMB_RATIO = 100
ZIP_BOMB_MIN_BYTES = 1 * 1024 * 1024
MAX_REASON_DETAILS = 5

ALLOWED_EXTENSIONS = (".zip", ".rar", ".7z", ".exe")
ARCHIVE_EXTENSIONS = (".zip", ".rar", ".7z")
BLOCKED_EXTENSIONS = frozenset({".bat", ".cmd", ".vbs", ".js", ".scr", ".pif", ".lnk"})
EXECUTABLE_EXTENSIONS = frozenset({".exe", ".msi", ".com", ".dll", ".scr"})
# Extensions that make a second suffix look like a masquerade: a document/media/archive
# extension followed by an executable one ("photo.jpg.exe", "archive.zip.scr").
MASK_EXTENSIONS = frozenset({
    ".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".txt", ".rtf",
    ".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".mp3", ".mp4", ".mkv",
    ".avi", ".mov", ".zip", ".rar", ".7z", ".iso",
})

MAGIC_SIGNATURES = {
    ".zip": (b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08"),
    ".rar": (b"Rar!\x1a\x07\x00", b"Rar!\x1a\x07\x01\x00"),
    ".7z": (b"7z\xbc\xaf\x27\x1c",),
    ".exe": (b"MZ",),
}

REASON_MESSAGES_FA = {
    "empty_file": "فایل خالیه",
    "too_large": "حجم فایل بیشتر از حد مجازه",
    "unsupported_type": "فرمت فایل قبول نیست؛ فقط zip، rar، 7z یا exe",
    "magic_mismatch": "محتویات فایل با پسوندش نمی‌خونه",
    "bad_archive": "فایل آرشیو خراب یا ناخواناست",
    "too_many_entries": "تعداد فایل‌های داخل آرشیو بیشتر از حد مجازه",
    "path_traversal": "داخل آرشیو مسیر ناامن پیدا شد",
    "zip_bomb": "آرشیو مثل بمب فشرده‌سازیه",
    "blocked_extension": "فایل اجرایی یا اسکریپت مسدود داخل آرشیو هست",
    "double_extension": "پسوند دوگانه و مشکوک در اسم فایل هست",
    "executable_inside": "فایل اجرایی داخل آرشیو هست",
    "antivirus_clamav": "اسکن ClamAV این فایل رو آلوده تشخیص داد",
    "antivirus_virustotal": "گزارش VirusTotal این فایل رو آلوده نشون می‌ده",
    "antivirus_virustotal_suspicious": "گزارش VirusTotal این فایل رو مشکوک نشون می‌ده",
}

_SAFE_NAME = re.compile(r"[^A-Za-z0-9._\-\u0600-\u06FF]+")
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


class UploadReleaseError(ValueError):
    """Raised when a file is not allowed to leave quarantine."""


class _Findings:
    """Collects scan reasons keyed by code, keeping a few sample details each."""

    def __init__(self) -> None:
        self._items: dict[str, dict] = {}

    def add(self, code: str, detail: str = "") -> None:
        item = self._items.get(code)
        if item is None:
            item = {
                "code": code,
                "message": REASON_MESSAGES_FA.get(code, code),
                "count": 0,
                "details": [],
            }
            self._items[code] = item
        item["count"] += 1
        clean_detail = str(detail or "")[:200]
        if clean_detail and len(item["details"]) < MAX_REASON_DETAILS and clean_detail not in item["details"]:
            item["details"].append(clean_detail)

    def as_list(self) -> list[dict]:
        return [self._items[key] for key in sorted(self._items)]

    def __bool__(self) -> bool:
        return bool(self._items)


def normalize_name(name: str) -> str:
    """A safe display name for an uploaded file (basename only, no control chars)."""
    text = unicodedata.normalize("NFC", str(name or ""))
    text = text.replace("\\", "/").split("/")[-1]
    text = _CONTROL.sub("", text).strip().lstrip(".")
    return text[:255]


def extension_of(name: str) -> str:
    """Lowercase extension with the dot, or empty string."""
    clean = normalize_name(name).lower()
    if "." not in clean:
        return ""
    return "." + clean.rsplit(".", 1)[-1][:15]


def magic_matches(extension: str, head: bytes) -> bool:
    signatures = MAGIC_SIGNATURES.get(extension)
    if not signatures:
        return False
    return any(head.startswith(sig) for sig in signatures)


def is_double_extension(name: str) -> bool:
    """True for a masquerading name such as ``photo.jpg.exe`` or ``game.zip.scr``."""
    clean = normalize_name(name).lower()
    parts = clean.split(".")
    if len(parts) < 3:
        return False
    last = "." + parts[-1]
    previous = "." + parts[-2]
    if last not in EXECUTABLE_EXTENSIONS and last not in BLOCKED_EXTENSIONS:
        return False
    return previous in MASK_EXTENSIONS or bool(previous.strip("."))


def _unsafe_entry_name(name: str) -> bool:
    text = str(name or "")
    if "\x00" in text:
        return True
    normalized = text.replace("\\", "/")
    if normalized.startswith("/"):
        return True
    if re.match(r"^[A-Za-z]:", normalized):
        return True
    for part in normalized.split("/"):
        if part == "..":
            return True
    return False


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: str | Path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while True:
            chunk = handle.read(chunk_size)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def inspect_zip(source, findings: _Findings) -> dict:
    """Read a zip's central directory without extracting; record findings and counts."""
    summary = {"format": "zip", "entries": 0, "uncompressed_bytes": 0, "compressed_bytes": 0,
               "deep_scan": True}
    try:
        archive = zipfile.ZipFile(source)
    except (zipfile.BadZipFile, OSError, ValueError):
        findings.add("bad_archive")
        return summary
    with archive:
        infos = archive.infolist()
        summary["entries"] = len(infos)
        if len(infos) > MAX_ZIP_ENTRIES:
            findings.add("too_many_entries", f"{len(infos)} entries")
        total_uncompressed = 0
        total_compressed = 0
        for info in infos:
            name = info.filename or ""
            if _unsafe_entry_name(name):
                findings.add("path_traversal", name)
            if info.is_dir():
                continue
            lower = name.lower()
            base = lower.replace("\\", "/").split("/")[-1]
            ext = "." + base.rsplit(".", 1)[-1] if "." in base else ""
            if ext in BLOCKED_EXTENSIONS:
                findings.add("blocked_extension", ext)
            if ext in EXECUTABLE_EXTENSIONS and ext not in BLOCKED_EXTENSIONS:
                findings.add("executable_inside", name)
            if is_double_extension(base):
                findings.add("double_extension", name)
            size = max(0, int(info.file_size or 0))
            compact = max(0, int(info.compress_size or 0))
            total_uncompressed += size
            total_compressed += compact
            if size > MAX_ZIP_UNCOMPRESSED:
                findings.add("zip_bomb", f"{name} ({size} bytes)")
            elif compact > 0 and size >= ZIP_BOMB_MIN_BYTES and (size / compact) > ZIP_BOMB_RATIO:
                findings.add("zip_bomb", f"{name} ({size}/{compact})")
        summary["uncompressed_bytes"] = total_uncompressed
        summary["compressed_bytes"] = total_compressed
        if total_uncompressed > MAX_ZIP_UNCOMPRESSED:
            findings.add("zip_bomb", f"total {total_uncompressed} bytes")
    return summary


def parse_clamav_output(stdout: str, returncode: int) -> dict:
    """Turn one clamscan run into ``{available, infected, signature}``."""
    text = str(stdout or "")
    signature = ""
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.endswith("FOUND"):
            signature = stripped[:200]
            break
    infected = bool(signature) or int(returncode or 0) == 1
    return {"available": True, "infected": infected, "signature": signature}


def scan_with_clamav(path: str | Path, *, runner=None, timeout: int = 120) -> dict:
    """Run clamscan on one file when it exists; never raises on a missing binary."""
    binary = runner if runner is not None else shutil.which("clamscan")
    if not binary:
        return {"available": False, "infected": False, "signature": ""}
    try:
        proc = subprocess.run(
            [str(binary), "--no-summary", "--stdout", str(path)],
            capture_output=True, text=True, timeout=timeout,
        )
    except Exception as exc:  # missing binary, timeout, permission: scan goes on without AV
        return {"available": False, "infected": False, "signature": "", "error": type(exc).__name__}
    return parse_clamav_output(proc.stdout, proc.returncode)


def configured_virustotal_key() -> str:
    """The VirusTotal key from settings (.env) or the environment, empty when off."""
    try:
        from app.core.config import settings
        value = str(getattr(settings, "virustotal_api_key", "") or "").strip()
        if value:
            return value
    except Exception:
        pass
    return os.getenv("VIRUSTOTAL_API_KEY", "").strip()


def lookup_virustotal(sha256: str, *, api_key: str | None = None, fetcher=None) -> dict:
    """Hash lookup on VirusTotal when a key is configured; network never breaks the scan."""
    key = (api_key if api_key is not None else configured_virustotal_key()).strip()
    if not key:
        return {"available": False, "found": False, "malicious": 0, "suspicious": 0}
    url = f"https://www.virustotal.com/api/v3/files/{sha256}"
    headers = {"x-apikey": key, "User-Agent": "RitroHub", "Accept": "application/json"}

    def default_fetch(target: str, head: dict) -> tuple[int, dict | None]:
        request = urllib.request.Request(target, headers=head)
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                raw = response.read(512 * 1024)
                return response.status, json.loads(raw.decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, None
        except Exception:
            return 0, None

    fetch = fetcher or default_fetch
    try:
        status, payload = fetch(url, headers)
    except Exception:
        status, payload = 0, None
    if status == 404:
        return {"available": True, "found": False, "malicious": 0, "suspicious": 0}
    if status != 200 or not isinstance(payload, dict):
        return {"available": True, "found": False, "malicious": 0, "suspicious": 0,
                "error": f"status {status}"}
    attributes = ((payload.get("data") or {}).get("attributes") or {})
    stats = attributes.get("last_analysis_stats") or {}
    malicious = max(0, int(stats.get("malicious") or 0))
    suspicious = max(0, int(stats.get("suspicious") or 0))
    return {"available": True, "found": True, "malicious": malicious, "suspicious": suspicious}


def _scan_stream(name: str, stream, *, size: int, path_for_clamav: Path | None = None,
                 max_bytes: int | None = None, run_clamav: bool = True,
                 clamav_runner=None, virustotal_key: str | None = None,
                 virustotal_fetcher=None) -> dict:
    cap = int(max_bytes if max_bytes is not None else MAX_UPLOAD_BYTES)
    display_name = normalize_name(name)
    extension = extension_of(display_name)
    findings = _Findings()
    report: dict = {"format": "", "entries": 0, "uncompressed_bytes": 0, "compressed_bytes": 0,
                    "deep_scan": False}

    head = stream.read(16) if size > 0 else b""
    stream.seek(0)
    digest = hashlib.sha256()
    while True:
        chunk = stream.read(1024 * 1024)
        if not chunk:
            break
        digest.update(chunk)
    sha256 = digest.hexdigest()

    if size <= 0:
        findings.add("empty_file")
    if size > cap:
        findings.add("too_large", f"{size} bytes")
    if is_double_extension(display_name):
        findings.add("double_extension", display_name)
    if extension not in ALLOWED_EXTENSIONS:
        findings.add("unsupported_type", display_name)
    elif size > 0 and not magic_matches(extension, head):
        findings.add("magic_mismatch", display_name)
    elif size > 0 and extension == ".zip":
        try:
            stream.seek(0)
            report = inspect_zip(stream, findings)
        except Exception:
            findings.add("bad_archive")
    elif size > 0 and extension in (".rar", ".7z"):
        report = {"format": extension.lstrip("."), "entries": 0, "uncompressed_bytes": 0,
                  "compressed_bytes": 0, "deep_scan": False}

    antivirus: dict = {}
    clamav = {"available": False, "infected": False, "signature": ""}
    if run_clamav:
        if path_for_clamav is not None and Path(path_for_clamav).exists():
            clamav = scan_with_clamav(path_for_clamav, runner=clamav_runner)
        elif callable(clamav_runner):
            clamav = clamav_runner(display_name)
            if not isinstance(clamav, dict):
                clamav = {"available": False, "infected": False, "signature": ""}
    if clamav.get("infected"):
        findings.add("antivirus_clamav", str(clamav.get("signature") or ""))
    antivirus["clamav"] = clamav

    vt = {"available": False, "found": False, "malicious": 0, "suspicious": 0}
    vt_key = virustotal_key if virustotal_key is not None else configured_virustotal_key()
    if str(vt_key or "").strip():
        vt = lookup_virustotal(sha256, api_key=vt_key, fetcher=virustotal_fetcher)
        if int(vt.get("malicious") or 0) > 0:
            findings.add("antivirus_virustotal", f"malicious {vt.get('malicious')}")
        elif int(vt.get("suspicious") or 0) > 0:
            findings.add("antivirus_virustotal_suspicious", f"suspicious {vt.get('suspicious')}")
    antivirus["virustotal"] = vt

    if clamav.get("infected") or int(vt.get("malicious") or 0) > 0:
        verdict = VERDICT_INFECTED
    elif findings:
        verdict = VERDICT_SUSPICIOUS
    else:
        verdict = VERDICT_CLEAN
    return {
        "verdict": verdict,
        "reasons": findings.as_list(),
        "sha256": sha256,
        "size_bytes": int(size),
        "extension": extension,
        "file_type": extension.lstrip("."),
        "archive": report,
        "antivirus": antivirus,
    }


def scan_bytes(name: str, data: bytes, *, max_bytes: int | None = None,
               run_clamav: bool = False, clamav_runner=None,
               virustotal_key: str | None = None, virustotal_fetcher=None) -> dict:
    """Scan bytes already in memory (tests, small uploads); no disk, no network unless asked."""
    payload = bytes(data or b"")
    return _scan_stream(
        name, io.BytesIO(payload), size=len(payload), path_for_clamav=None,
        max_bytes=max_bytes, run_clamav=run_clamav, clamav_runner=clamav_runner,
        virustotal_key=virustotal_key, virustotal_fetcher=virustotal_fetcher,
    )


def scan_file(path: str | Path, *, original_name: str | None = None,
              max_bytes: int | None = None, run_clamav: bool = True,
              clamav_runner=None, virustotal_key: str | None = None,
              virustotal_fetcher=None) -> dict:
    """Scan a file on disk (the quarantine copy), including optional ClamAV and VirusTotal."""
    file_path = Path(path)
    size = file_path.stat().st_size if file_path.exists() else 0
    name = original_name or file_path.name
    with open(file_path, "rb") as handle:
        return _scan_stream(
            name, handle, size=size, path_for_clamav=file_path,
            max_bytes=max_bytes, run_clamav=run_clamav, clamav_runner=clamav_runner,
            virustotal_key=virustotal_key, virustotal_fetcher=virustotal_fetcher,
        )


def message_fa(result: dict) -> str:
    """One plain Persian sentence for the uploader when a file was blocked."""
    verdict = str((result or {}).get("verdict") or VERDICT_SUSPICIOUS)
    reasons = list((result or {}).get("reasons") or [])
    if verdict == VERDICT_INFECTED:
        return "فایل از بررسی امنیتی رد شد و آلوده شناخته شد. این فایل قبول نمی‌شه."
    if verdict == VERDICT_SUSPICIOUS:
        first = reasons[0].get("message") if reasons and isinstance(reasons[0], dict) else ""
        tail = f": {first}" if first else ""
        return f"فایل از بررسی امنیتی رد شد{tail}. این فایل قبول نمی‌شه."
    return "فایل بررسی شد و سالم بود."


# --- storage helpers (the only part that touches disk) -------------------------------

def frontend_root() -> Path:
    return Path(os.getenv("FRONTEND_DIR") or "/app/site")


def quarantine_dir() -> Path:
    configured = str(getattr(_settings(), "upload_quarantine_dir", "") or os.getenv("UPLOAD_QUARANTINE_DIR", "")).strip()
    if configured:
        return Path(configured)
    return frontend_root() / "quarantine"


def downloads_dir() -> Path:
    return frontend_root() / "data" / "downloads"


def _settings():
    try:
        from app.core.config import settings
        return settings
    except Exception:  # pragma: no cover - tests that import the scanner alone
        return type("S", (), {"upload_quarantine_dir": ""})()


def max_upload_bytes() -> int:
    try:
        value = int(getattr(_settings(), "upload_max_bytes", MAX_UPLOAD_BYTES) or MAX_UPLOAD_BYTES)
        return max(1, value)
    except Exception:
        return MAX_UPLOAD_BYTES


def safe_download_name(original_name: str, sha256: str) -> str:
    """Stable file name for /data/downloads: hash prefix + cleaned original name."""
    clean = unicodedata.normalize("NFC", str(original_name or "file"))
    clean = clean.replace("\\", "/").split("/")[-1]
    clean = _SAFE_NAME.sub("-", clean).strip(".-") or "file"
    stem, dot, ext = clean.rpartition(".")
    if not dot:
        stem, ext = clean, ""
    stem = stem[:60].strip(".-") or "file"
    extension = ("." + ext[:10]) if ext else ""
    prefix = (str(sha256 or "")[:12] or "upload")
    return f"{prefix}-{stem}{extension}"


def quarantine_file(stored_name: str) -> Path:
    """Absolute path of one quarantined file, refusing any traversal."""
    clean = str(stored_name or "")
    if not clean or "/" in clean or "\\" in clean or clean in (".", "..") or "\x00" in clean:
        raise UploadReleaseError("نام فایل قرنطینه معتبر نیست.")
    return quarantine_dir() / clean


def release_clean_upload(*, stored_name: str, original_name: str, sha256: str, verdict: str,
                         downloads_root: Path | None = None,
                         quarantine_root: Path | None = None) -> str:
    """Copy one clean quarantined file into /data/downloads and return its public URL.

    A suspicious or infected verdict is refused outright: the file never leaves quarantine.
    """
    if str(verdict or "") != VERDICT_CLEAN:
        raise UploadReleaseError("فایل ناسالم به پوشهٔ دانلودها منتقل نمی‌شه.")
    clean_stored = str(stored_name or "")
    if not clean_stored or "/" in clean_stored or "\\" in clean_stored or clean_stored in (".", ".."):
        raise UploadReleaseError("نام فایل قرنطینه معتبر نیست.")
    qdir = Path(quarantine_root) if quarantine_root is not None else quarantine_dir()
    source = qdir / clean_stored
    if not source.exists() or not source.is_file():
        raise UploadReleaseError("فایل پیوست در قرنطینه پیدا نشد؛ دوباره بارگذاری بشه.")
    target_dir = Path(downloads_root) if downloads_root is not None else downloads_dir()
    target_dir.mkdir(parents=True, exist_ok=True)
    name = safe_download_name(original_name, sha256)
    target = target_dir / name
    if not target.exists():
        shutil.copyfile(source, target)
    try:
        source.unlink()
    except OSError:
        pass
    return f"/data/downloads/{name}"
