"""Release 101 — clean up stored files nothing on the site references any more.

The owner's ask: delete extra/useless stored files under ``data/uploads`` (and ``tmp``)
that no database record points at — listing covers/gallery, avatars, group/profile
images, brand logos, ad banners, site-content images, mirrored images and promo
pictures — safely:

* only files older than ``min_age_hours`` (default 24h) are touched, so a picture just
  uploaded and not yet saved to its listing is never deleted;
* a file whose public path (``/data/uploads/...`` or ``/data/ads/...``) appears anywhere
  in the database — listing images, source/company logos, pro appearance, site content,
  submissions, user/group appearances, avatars — is never deleted;
* files inside a ``tmp`` folder are temporary by definition and go once older than the
  age limit;
* only regular files are removed; folders and symlinks are left alone.

Pure Python so the sweep can be tested without a database (``extra_keep`` stands in for
the referenced paths a fake or real ``db`` provides).
"""
from __future__ import annotations

import os
import time
from pathlib import Path

UPLOAD_PREFIX = "/data/uploads/"
ADS_PREFIX = "/data/ads/"
MIN_AGE_HOURS = 24.0
# Public URL prefixes scanned, mapped to the folder under FRONTEND_DIR/data.
SCAN_DIRS = ("uploads", "ads")
# Temp folders under FRONTEND_DIR: every file older than the age limit goes.
TEMP_SUBDIRS = (("data", "tmp"), ("data", "uploads", "tmp"), ("tmp",))
REPORT_LIMIT = 500


def frontend_root() -> Path:
    return Path(os.getenv("FRONTEND_DIR") or "/app/site")


def _collect_paths(value, keep: set[str]) -> None:
    """Add every local /data/... path found in a stored value (string, list or dict)."""
    if isinstance(value, str):
        text = value.strip()
        if text.startswith("/data/"):
            keep.add(text.split("?", 1)[0].split("#", 1)[0])
        return
    if isinstance(value, (list, tuple, set)):
        for item in value:
            _collect_paths(item, keep)
        return
    if isinstance(value, dict):
        for item in value.values():
            _collect_paths(item, keep)


def referenced_paths(db) -> set[str]:
    """Every stored local path the database still points at (empty set on a read error)."""
    from app.models import (Company, ContentSubmission, DownloadListing, SiteContentVersion,
                            SourceSite, UploadGroup, User)

    keep: set[str] = set()
    try:
        for (images, logo, companies, appearance) in db.query(
                DownloadListing.images, DownloadListing.source_site_logo,
                DownloadListing.companies, DownloadListing.pro_appearance).all():
            _collect_paths(images, keep)
            _collect_paths(logo, keep)
            _collect_paths(companies, keep)
            _collect_paths(appearance, keep)
        for (logo,) in db.query(Company.logo).all():
            _collect_paths(logo, keep)
        for (logo,) in db.query(SourceSite.logo).all():
            _collect_paths(logo, keep)
        for (content,) in db.query(SiteContentVersion.content).all():
            _collect_paths(content, keep)
        for (images,) in db.query(ContentSubmission.images).all():
            _collect_paths(images, keep)
        for (appearance, steam, google, github) in db.query(
                User.profile_appearance, User.steam_avatar_url,
                User.google_avatar_url, User.github_avatar_url).all():
            _collect_paths(appearance, keep)
            _collect_paths(steam, keep)
            _collect_paths(google, keep)
            _collect_paths(github, keep)
        for (appearance,) in db.query(UploadGroup.profile_appearance).all():
            _collect_paths(appearance, keep)
    except Exception:
        # A read problem must never delete a file that is actually in use.
        return set()
    return keep


def _iter_files(base: Path):
    """Every regular file under base, without following symlinks and skipping dotfiles."""
    if not base.is_dir():
        return
    for root, dirs, files in os.walk(base, followlinks=False):
        dirs[:] = sorted(name for name in dirs if not name.startswith("."))
        for name in sorted(files):
            if name.startswith("."):
                continue
            path = Path(root) / name
            if path.is_symlink() or not path.is_file():
                continue
            yield path


def _bucket(stats: dict, key: str) -> dict:
    return stats["by_dir"].setdefault(key, {"checked": 0, "orphans": 0, "deleted": 0, "bytes": 0})


def scan_orphans(db, *, dry_run: bool = True, min_age_hours: float = MIN_AGE_HOURS,
                 now: float | None = None, extra_keep=()) -> dict:
    """Find (and unless ``dry_run`` delete) files no database record references.

    Returns counts and a capped list of orphan paths, so the panel can preview before
    deleting. Safe to call again: a second run finds nothing new.
    """
    root = frontend_root()
    keep = set(extra_keep or ())
    try:
        keep |= referenced_paths(db)
    except Exception:
        keep = set(extra_keep or ())
    now_ts = time.time() if now is None else float(now)
    age_hours = max(0.0, float(min_age_hours))
    min_age_seconds = age_hours * 3600.0
    stats = {
        "dry_run": bool(dry_run),
        "min_age_hours": age_hours,
        "checked": 0,
        "kept_referenced": 0,
        "kept_recent": 0,
        "orphan_count": 0,
        "orphan_bytes": 0,
        "deleted_count": 0,
        "deleted_bytes": 0,
        "failed": 0,
        "orphans": [],
        "by_dir": {},
    }

    candidates: list[tuple[Path, str, int, float, str]] = []  # path, url, bytes, age, bucket
    for name in SCAN_DIRS:
        base = root / "data" / name
        prefix = f"/data/{name}/"
        for path in _iter_files(base):
            stats["checked"] += 1
            rel_dir = path.parent.relative_to(base).as_posix()
            key = f"{name}/{rel_dir}" if rel_dir != "." else name
            bucket = _bucket(stats, key)
            bucket["checked"] += 1
            public_url = prefix + path.relative_to(base).as_posix()
            try:
                stat = path.stat()
            except OSError:
                continue
            age = max(0.0, now_ts - stat.st_mtime)
            if public_url in keep:
                stats["kept_referenced"] += 1
                continue
            if age < min_age_seconds:
                stats["kept_recent"] += 1
                continue
            candidates.append((path, public_url, int(stat.st_size), age, key))
            bucket["orphans"] += 1

    for parts in TEMP_SUBDIRS:
        base = root.joinpath(*parts)
        if not base.is_dir():
            continue
        key = "/".join(parts)
        bucket = _bucket(stats, key)
        for path in _iter_files(base):
            stats["checked"] += 1
            bucket["checked"] += 1
            try:
                stat = path.stat()
            except OSError:
                continue
            age = max(0.0, now_ts - stat.st_mtime)
            if age < min_age_seconds:
                stats["kept_recent"] += 1
                continue
            public_url = "/" + "/".join(parts) + "/" + path.relative_to(base).as_posix()
            candidates.append((path, public_url, int(stat.st_size), age, key))
            bucket["orphans"] += 1

    stats["orphan_count"] = len(candidates)
    stats["orphan_bytes"] = sum(size for _, _, size, _, _ in candidates)
    for path, public_url, size, age, key in candidates:
        if len(stats["orphans"]) < REPORT_LIMIT:
            stats["orphans"].append({"path": public_url, "bytes": size,
                                     "age_hours": round(age / 3600.0, 1)})
        if dry_run:
            continue
        try:
            path.unlink()
        except OSError:
            stats["failed"] += 1
            continue
        stats["deleted_count"] += 1
        stats["deleted_bytes"] += size
        bucket = _bucket(stats, key)
        bucket["deleted"] += 1
        bucket["bytes"] += size
    return stats


def cleanup_orphan_files(db, *, dry_run: bool = True, min_age_hours: float = MIN_AGE_HOURS,
                         now: float | None = None, extra_keep=()) -> dict:
    """Short name for the sweep; ``dry_run=False`` actually deletes the orphan files."""
    return scan_orphans(db, dry_run=dry_run, min_age_hours=min_age_hours, now=now,
                        extra_keep=extra_keep)


__all__ = [
    "ADS_PREFIX", "MIN_AGE_HOURS", "SCAN_DIRS", "TEMP_SUBDIRS", "UPLOAD_PREFIX",
    "cleanup_orphan_files", "frontend_root", "referenced_paths", "scan_orphans",
]
