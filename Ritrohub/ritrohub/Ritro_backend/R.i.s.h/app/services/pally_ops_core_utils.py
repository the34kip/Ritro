"""Shared low-level helpers and file/log utilities for Pally ops."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class OpsError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message = str(message)
        self.status = int(status)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(value) -> str | None:
    if not value:
        return None
    try:
        return value.isoformat()
    except AttributeError:
        return str(value)


def _int(value, default=None, *, name: str = "مقدار", minimum: int | None = None,
         maximum: int | None = None) -> int | None:
    if value is None or value == "":
        return default
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError):
        raise OpsError(f"«{name}» باید عدد باشد.") from None
    if minimum is not None and number < minimum:
        raise OpsError(f"«{name}» نباید کمتر از {minimum} باشد.")
    if maximum is not None and number > maximum:
        raise OpsError(f"«{name}» نباید بیشتر از {maximum} باشد.")
    return number


def as_bool(value, default: bool = False) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in ("1", "true", "yes", "on", "y", "بله", "درست"):
        return True
    if text in ("0", "false", "no", "off", "n", "خیر", "غلط"):
        return False
    return default


def format_bytes(value) -> str:
    size = float(value or 0)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(size) < 1024.0 or unit == "TB":
            if unit == "B":
                return f"{int(size)} {unit}"
            return f"{size:.1f} {unit}"
        size /= 1024.0
    return f"{size:.1f} TB"




def _frontend_root() -> Path:
    return Path(os.getenv("FRONTEND_DIR") or "/app/site")


def safe_data_path(relative: str, root: Path | None = None) -> Path:
    base = ((root or _frontend_root()) / "data").resolve()
    text = str(relative or "").strip().replace("\\", "/")
    if not text or text.startswith("/") or "\x00" in text:
        raise OpsError("مسیر باید نسبی و داخل پوشهٔ data باشد.")
    target = (base / text).resolve()
    if target != base and base not in target.parents:
        raise OpsError("مسیر خارج از پوشهٔ data مجاز نیست.")
    if target == base:
        raise OpsError("مسیر نمی‌تواند خود پوشهٔ data باشد.")
    return target


def _public_data_url(path: Path, root: Path | None = None) -> str:
    base = ((root or _frontend_root()) / "data").resolve()
    try:
        rel = path.resolve().relative_to(base).as_posix()
    except ValueError:
        raise OpsError("فایل داخل پوشهٔ data نیست.")
    return "/data/" + rel


def _walk_files(base: Path, limit: int | None = None):
    if not base.exists():
        return
    count = 0
    for root, dirs, files in os.walk(base, followlinks=False):
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        for name in sorted(files):
            if name.startswith("."):
                continue
            path = Path(root) / name
            if path.is_symlink() or not path.is_file():
                continue
            yield path
            count += 1
            if limit is not None and count >= limit:
                return


def _dir_summary(path: Path) -> dict:
    files = 0
    total = 0
    for file in _walk_files(path):
        files += 1
        try:
            total += file.stat().st_size
        except OSError:
            continue
    return {"files": files, "bytes": total, "size": format_bytes(total)}


ERROR_PATTERN = re.compile(r"error|traceback|exception|critical|fatal|failed", re.IGNORECASE)


def _tail_file(path: Path, lines: int, grep: str = "") -> list[str]:
    chunk_size = 256 * 1024
    with open(path, "rb") as handle:
        handle.seek(0, os.SEEK_END)
        size = handle.tell()
        handle.seek(max(0, size - chunk_size))
        raw = handle.read()
    text = raw.decode("utf-8", errors="replace")
    rows = text.splitlines()
    if grep:
        try:
            pattern = re.compile(grep, re.IGNORECASE)
        except re.error:
            pattern = None
        needle = grep.lower()
        rows = [line for line in rows if (pattern.search(line) if pattern else needle in line.lower())]
    return rows[-max(1, lines):]


def _find_log_file(params) -> Path | None:
    explicit = str(params.get("file") or os.getenv("RITRO_LOG_FILE") or os.getenv("API_LOG_FILE") or "").strip()
    if explicit:
        path = Path(explicit)
        if path.is_file():
            return path
        raise OpsError("فایل لاگ پیدا نشد.", status=404)
    for pattern in ("/app/logs/*.log", "/app/*.log", "/var/log/ritro*.log"):
        matches = sorted(Path("/").glob(pattern.lstrip("/")))
        if matches:
            return matches[-1]
    return None


def _docker_logs(lines: int, since: str = "") -> list[str] | None:
    docker = shutil.which("docker")
    if not docker:
        return None
    container = os.getenv("MANAGE_OPS_API_CONTAINER", "ritro1-api-1")
    cmd = [docker, "logs", "--tail", str(max(1, lines)), container]
    if since:
        cmd = [docker, "logs", "--since", since, "--tail", str(max(1, lines)), container]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    return (proc.stdout + "\n" + proc.stderr).splitlines()


def _replace_in_value(value, old: str, new: str) -> tuple[Any, int]:
    if isinstance(value, str):
        return (new, 1) if value == old else (value, 0)
    if isinstance(value, list):
        changed = 0
        out = []
        for item in value:
            item2, count = _replace_in_value(item, old, new)
            changed += count
            out.append(item2)
        return out, changed
    if isinstance(value, dict):
        changed = 0
        out = {}
        for key, item in value.items():
            item2, count = _replace_in_value(item, old, new)
            changed += count
            out[key] = item2
        return out, changed
    return value, 0


def _count_in_value(value, old: str) -> int:
    if isinstance(value, str):
        return 1 if value == old else 0
    if isinstance(value, list):
        return sum(_count_in_value(item, old) for item in value)
    if isinstance(value, dict):
        return sum(_count_in_value(item, old) for item in value.values())
    return 0


def _reference_columns():
    from app.models import (Company, ContentSubmission, DownloadListing, ListingEdition,
                            SiteContentVersion, SourceSite, SubmissionUpload, UploadGroup, User)
    return [
        ("DownloadListing", lambda db: db.query(DownloadListing).all()),
        ("ListingEdition", lambda db: db.query(ListingEdition).all()),
        ("ContentSubmission", lambda db: db.query(ContentSubmission).all()),
        ("SubmissionUpload", lambda db: db.query(SubmissionUpload).all()),
        ("Company", lambda db: db.query(Company).all()),
        ("SourceSite", lambda db: db.query(SourceSite).all()),
        ("SiteContentVersion", lambda db: db.query(SiteContentVersion).all()),
        ("UploadGroup", lambda db: db.query(UploadGroup).all()),
        ("User", lambda db: db.query(User).all()),
    ]


def _column_values(model_name: str, row):
    if model_name == "DownloadListing":
        return [("images", row.images), ("gallery_media", row.gallery_media),
                ("source_site_logo", row.source_site_logo), ("companies", row.companies),
                ("pro_appearance", row.pro_appearance), ("download_parts", row.download_parts)]
    if model_name == "ListingEdition":
        return [("download_parts", row.download_parts)]
    if model_name == "ContentSubmission":
        return [("images", row.images), ("download_parts", row.download_parts)]
    if model_name == "SubmissionUpload":
        return [("released_path", row.released_path)]
    if model_name in ("Company", "SourceSite"):
        return [("logo", row.logo)]
    if model_name == "SiteContentVersion":
        return [("content", row.content)]
    if model_name == "UploadGroup":
        return [("profile_appearance", row.profile_appearance)]
    if model_name == "User":
        return [("profile_appearance", row.profile_appearance),
                ("steam_avatar_url", row.steam_avatar_url),
                ("google_avatar_url", row.google_avatar_url),
                ("github_avatar_url", row.github_avatar_url)]
    return []


def count_file_references(db, public_url: str) -> int:
    total = 0
    for model_name, query_fn in _reference_columns():
        for row in query_fn(db):
            for _column, value in _column_values(model_name, row):
                total += _count_in_value(value, public_url)
    return total


def replace_file_references(db, old_url: str, new_url: str) -> int:
    changed = 0
    for model_name, query_fn in _reference_columns():
        for row in query_fn(db):
            touched = False
            for column, value in _column_values(model_name, row):
                if isinstance(value, str):
                    new_value, count = _replace_in_value(value, old_url, new_url)
                else:
                    new_value, count = _replace_in_value(value, old_url, new_url)
                if count:
                    setattr(row, column, new_value)
                    changed += count
                    touched = True
            if touched and hasattr(row, "updated_at"):
                try:
                    row.updated_at = _now()
                except Exception:
                    pass
    return changed
