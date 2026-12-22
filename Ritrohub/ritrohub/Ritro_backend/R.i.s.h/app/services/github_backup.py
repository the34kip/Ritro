"""Weekly JSON backup of the site's data to a private GitHub repository.

The owner asked for the site's own data to leave the small server once a week and live in
a private GitHub repo (RitroHub-1.0-release3).  This module is the whole mechanism:

* ``export_snapshot`` writes one JSON file per content table under
  ``data/state/backups/YYYY-MM-DD/`` plus ``manifest.json`` (row counts, byte size and
  sha256 of every file) and one gzipped bundle ``site-backup.json.gz``;
* the table allowlists in ``TABLE_SPECS`` deliberately leave out every credential and
  session table (``sessions``, ``auth_flows``, ``email_action_tokens``, ``phone_otps``,
  ``api_tokens``, ``app_settings``, ``telegram_outbox``) and never select
  ``password_hash``/``token_hash``/``code_hash``/``state_hash`` or a user's private
  sign-in identifiers.  ``download_listings`` keeps its content: download parts, archive
  password, requirements, version, format, tags and all;
* settings live in ``app_settings`` (same table the Telegram card uses).  The GitHub token
  is write-only over the API: only ``has_token`` goes out, and no log line, error string
  or audit row ever carries it (``_safe`` strips it before anything is stored/returned);
* uploading uses the GitHub REST contents API with stdlib ``urllib`` (matching the rest of
  the backend, no extra dependency): one ``PUT`` per file with the existing file's ``sha``
  when updating, branch and a Persian commit message «بکاپ هفتگی <date>»;
* after a successful upload the local folder keeps only the newest ``keep_last`` snapshots
  (default 4); the folder is ``data/state/backups``, outside the repository tree;
* a lazy "older than 7 days" check can run one backup from an owner-panel visit when the
  systemd timer is not installed; it is guarded by a lock and a one-hour cooldown.
"""
from __future__ import annotations

import base64
import gzip
import hashlib
import json
import logging
import re
import shutil
import tempfile
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib import error as urlerror
from urllib import parse as urlparse
from urllib import request as urlrequest
from zoneinfo import ZoneInfo

from sqlalchemy import inspect, text

log = logging.getLogger("ritro.backup")

APP_VERSION = "1.0.0-r1-lite"
TEHRAN = ZoneInfo("Asia/Tehran")
DEFAULT_BACKUP_DIR = Path("data/state/backups")
DATE_DIR_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
BRANCH_RE = re.compile(r"^[A-Za-z0-9._/-]{1,100}$")
TIME_RE = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)$")
DAYS = ("sat", "sun", "mon", "tue", "wed", "thu", "fri")
DEFAULT_DAY = "fri"
DEFAULT_TIME = "03:00"
DEFAULT_KEEP_LAST = 4
LAZY_MAX_AGE_DAYS = 7
LAZY_COOLDOWN_SECONDS = 3600
GITHUB_API = "https://api.github.com"
COMMIT_MESSAGE_FA = "بکاپ هفتگی {date}"

KEY_ENABLED = "backup_github_enabled"
KEY_REPO = "backup_github_repo"
KEY_BRANCH = "backup_github_branch"
KEY_TOKEN = "backup_github_token"
KEY_DAY = "backup_github_day"
KEY_TIME = "backup_github_time"
KEY_KEEP = "backup_github_keep_last"
KEY_LAST_AT = "backup_github_last_at"
KEY_LAST_STATUS = "backup_github_last_status"
KEY_LAST_MESSAGE = "backup_github_last_message"
KEY_LAST_DATE = "backup_github_last_date"
KEY_LAST_ROWS = "backup_github_last_rows"

ALL_KEYS = (
    KEY_ENABLED, KEY_REPO, KEY_BRANCH, KEY_TOKEN, KEY_DAY, KEY_TIME, KEY_KEEP,
    KEY_LAST_AT, KEY_LAST_STATUS, KEY_LAST_MESSAGE, KEY_LAST_DATE, KEY_LAST_ROWS,
)

# --- table allowlists -------------------------------------------------------------------
# One entry per table exported.  Columns are explicit (never SELECT *): adding a secret
# column to a model later cannot silently leak into the backup.
TABLE_SPECS: dict[str, tuple[str, ...]] = {
    "users": (
        "id", "username", "public_id", "display_name", "role", "is_active",
        "email_verified", "created_at", "steam_persona", "steam_avatar_url",
        "steam_profile_url", "google_avatar_url", "github_username",
        "github_avatar_url", "github_profile_url", "is_trusted", "comment_muted",
        "last_login_at", "xp", "level", "achievements_count", "games_count",
        "level_updated_at", "show_level", "is_pro", "pro_expires_at",
        "profile_appearance",
    ),
    "download_listings": (
        "id", "slug", "title", "kind", "summary", "description", "body", "source_id",
        "source_site_name", "source_site_url", "source_site_logo", "images",
        "requirements_min", "requirements_recommended", "companies", "company_id", "download_parts",
        "archive_password", "tags", "tags_pending", "pinned_related", "game_listing_id",
        "steam_appid", "pro_appearance",
        "video_url", "video_provider", "video_embed", "file_size_label", "file_format",
        "version", "patch_count", "last_update_at", "latest_version", "contributor_id",
        "contributor_name", "status", "moderation_note", "reviewed_by_id",
        "download_count", "view_count", "rating_avg", "rating_count", "created_at",
        "updated_at", "published_at", "is_adult", "adult_source", "adult_score",
        "adult_checked_at",
    ),
    "listing_editions": (
        "id", "listing_id", "kind", "platform", "title", "version", "size_label",
        "file_format", "notes", "download_parts", "archive_password", "is_default",
        "sort_order", "created_at",
    ),
    "companies": ("id", "slug", "name", "name_en", "logo", "url", "created_at"),
    "listing_sources": ("id", "listing_id", "source_id", "sort_order"),
    "listing_clients": ("id", "listing_id", "source_id", "sort_order"),
    "source_sites": (
        "id", "kind", "platform", "name", "url", "logo", "sort_order", "is_active",
        "created_at", "updated_at",
    ),
    "tags": (
        "id", "name", "slug", "aliases", "usage_count", "approved", "created_by",
        "created_at", "updated_at",
    ),
    "listing_patches": (
        "id", "listing_id", "version", "title", "body", "released_at", "created_by",
        "created_at", "updated_at",
    ),
    "download_comments": (
        "id", "listing_id", "author_id", "parent_id", "body", "created_at",
        "star_count", "kept", "pinned", "pinned_at", "age_anchor_at",
        "visible_to_user_id",
    ),
    "comment_stars": ("id", "comment_id", "user_id", "created_at"),
    "listing_ratings": ("id", "user_id", "listing_id", "value", "created_at", "updated_at"),
    "xp_events": ("id", "user_id", "kind", "ref_type", "ref_id", "points", "created_at"),
    "download_favourites": ("id", "user_id", "listing_id", "created_at"),
    "listing_reports": (
        "id", "listing_id", "part_index", "reason", "note", "reporter_id", "status",
        "resolved_by_id", "resolved_at", "created_at",
    ),
    "feedback": (
        "id", "user_id", "contact", "kind", "listing_id", "item_label", "page_url",
        "message", "status", "note", "handled_by_id", "source_key", "created_at",
        "updated_at",
    ),
    "site_content_versions": (
        "id", "status", "content", "created_by", "restored_from_id", "created_at",
        "published_at",
    ),
    "community_categories": ("id", "slug", "title", "description", "sort", "created_at"),
    "community_topics": (
        "id", "category_id", "author_user_id", "title", "slug", "body", "pinned",
        "locked", "reply_count", "last_activity_at", "created_at", "deleted_at",
    ),
    "community_posts": (
        "id", "topic_id", "author_user_id", "body", "created_at", "edited_at", "deleted_at",
    ),
    "support_tickets": (
        "id", "name", "email", "topic", "subject", "message", "status", "user_id",
        "assigned_admin_id", "updated_at", "created_at",
    ),
    "support_ticket_messages": (
        "id", "ticket_id", "author_id", "body", "is_staff", "created_at",
    ),
    "admin_capabilities": (
        "id", "user_id", "role", "capability", "enabled", "updated_at", "updated_by",
    ),
}

# Safety net checked on every exported row key.  Tables excluded on purpose are listed in
# EXCLUDED_TABLES for the docs and the tests.
FORBIDDEN_KEYS = {
    "password", "password_hash", "token", "token_hash", "code_hash", "state_hash",
    "secret", "secret_key", "session_token", "bot_token", "api_key", "client_secret",
}
EXCLUDED_TABLES = (
    "sessions", "auth_flows", "email_action_tokens", "phone_otps", "api_tokens",
    "app_settings", "telegram_outbox", "audit_log", "admin_email_allowlist",
    "download_views",
)


class BackupConfigError(ValueError):
    """A setting the owner typed is not usable; the message is shown in the panel."""


class BackupUploadError(RuntimeError):
    """The GitHub API refused or failed; text is already stripped of the token."""


# --- helpers ----------------------------------------------------------------------------

def _now() -> datetime:
    return datetime.now(timezone.utc)


def _safe(text_value: object, token: str = "") -> str:
    out = str(text_value or "")
    if token:
        out = out.replace(token, "***")
        out = out.replace(urlparse.quote(token, safe=""), "***")
    return out[:2000]


def backup_dir() -> Path:
    import os
    return Path(os.getenv("RITRO_BACKUP_DIR", str(DEFAULT_BACKUP_DIR)))


def _json_default(value):
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, (bytes, bytearray)):
        return base64.b64encode(bytes(value)).decode("ascii")
    return str(value)


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


# --- settings (app_settings table via plain SQL so this module stays importable) --------

def _read_settings(db, keys: tuple[str, ...]) -> dict[str, str]:
    binds = {f"k{i}": key for i, key in enumerate(keys)}
    placeholders = ", ".join(f":k{i}" for i in range(len(keys)))
    sql = f"SELECT key, value FROM app_settings WHERE key IN ({placeholders})"
    try:
        rows = db.execute(text(sql), binds).mappings().all()
    except Exception:
        return {}
    return {str(row["key"]): ("" if row["value"] is None else str(row["value"])) for row in rows}


def _put_setting(db, key: str, value: str, updated_by: int | None = None) -> None:
    now = _now()
    result = db.execute(
        text("UPDATE app_settings SET value = :v, updated_by = :u, updated_at = :t WHERE key = :k"),
        {"v": value, "u": updated_by, "t": now, "k": key},
    )
    if getattr(result, "rowcount", 0) == 0:
        db.execute(
            text("INSERT INTO app_settings (key, value, updated_by, updated_at) "
                 "VALUES (:k, :v, :u, :t)"),
            {"k": key, "v": value, "u": updated_by, "t": now},
        )


def get_config(db) -> dict:
    """Full config, token included. Backend-only: never return this dict from an API."""
    values = _read_settings(db, ALL_KEYS)
    def flag(key: str) -> bool:
        return values.get(key, "").strip().lower() in {"1", "true", "yes", "on"}
    def number(key: str, fallback: int) -> int:
        try:
            return int(values.get(key, "") or fallback)
        except ValueError:
            return fallback
    return {
        "enabled": flag(KEY_ENABLED),
        "repo": values.get(KEY_REPO, "").strip(),
        "branch": values.get(KEY_BRANCH, "").strip() or "main",
        "token": values.get(KEY_TOKEN, "").strip(),
        "day": values.get(KEY_DAY, "").strip() or DEFAULT_DAY,
        "time": values.get(KEY_TIME, "").strip() or DEFAULT_TIME,
        "keep_last": max(1, min(52, number(KEY_KEEP, DEFAULT_KEEP_LAST))),
        "last_at": values.get(KEY_LAST_AT, "").strip() or None,
        "last_status": values.get(KEY_LAST_STATUS, "").strip(),
        "last_message": values.get(KEY_LAST_MESSAGE, "").strip(),
        "last_date": values.get(KEY_LAST_DATE, "").strip() or None,
        "last_rows": number(KEY_LAST_ROWS, 0),
    }


def public_config(db) -> dict:
    """What the owner panel sees: never the token. Last run result and local copies included."""
    cfg = get_config(db)
    copies = []
    root = backup_dir()
    if root.is_dir():
        for entry in sorted(root.iterdir(), key=lambda p: p.name, reverse=True):
            if entry.is_dir() and DATE_DIR_RE.match(entry.name):
                copies.append(entry.name)
            if len(copies) >= max(1, cfg["keep_last"]):
                break
    return {
        "enabled": cfg["enabled"],
        "repo": cfg["repo"],
        "branch": cfg["branch"],
        "has_token": bool(cfg["token"]),
        "day": cfg["day"],
        "time": cfg["time"],
        "keep_last": cfg["keep_last"],
        "last_run": {
            "at": cfg["last_at"],
            "status": cfg["last_status"],
            "message": cfg["last_message"],
            "date": cfg["last_date"],
            "rows": cfg["last_rows"],
        },
        "local_copies": copies,
        "backup_dir": str(root),
    }


def validate_inputs(*, enabled: bool | None = None, repo: str | None = None,
                    branch: str | None = None, token: str | None = None,
                    day: str | None = None, time_value: str | None = None,
                    keep_last: int | None = None) -> dict:
    """Normalize and check what the panel sends. Raises BackupConfigError."""
    clean: dict = {}
    if enabled is not None:
        clean[KEY_ENABLED] = "true" if enabled else "false"
    if repo is not None:
        value = repo.strip()
        if value and not REPO_RE.match(value):
            raise BackupConfigError("نام مخزن باید به شکل owner/name باشد؛ مثلاً the34kip/ritro-backup.")
        clean[KEY_REPO] = value[:120]
    if branch is not None:
        value = branch.strip() or "main"
        if (not BRANCH_RE.match(value) or value.startswith("/") or value.endswith("/")
                or ".." in value or "//" in value):
            raise BackupConfigError("نام شاخه درست نیست؛ مثل main یا backup.")
        clean[KEY_BRANCH] = value
    if token is not None:
        value = token.strip()
        if value:
            if len(value) < 20 or len(value) > 500 or any(ch.isspace() for ch in value):
                raise BackupConfigError("توکن گیت‌هاب شکل درستی ندارد؛ توکن تازه را کامل بچسبان.")
            clean[KEY_TOKEN] = value
    if day is not None:
        value = day.strip().lower()
        if value not in DAYS:
            raise BackupConfigError("روز هفته باید یکی از sat…fri باشد.")
        clean[KEY_DAY] = value
    if time_value is not None:
        value = time_value.strip()
        match = TIME_RE.match(value)
        if not match:
            raise BackupConfigError("ساعت باید به شکل HH:MM باشد؛ مثلاً 03:00.")
        clean[KEY_TIME] = f"{int(match.group(1)):02d}:{match.group(2)}"
    if keep_last is not None:
        try:
            value_int = int(keep_last)
        except (TypeError, ValueError):
            raise BackupConfigError("تعداد نسخهٔ محلی باید یک عدد بین ۱ تا ۵۲ باشد.") from None
        if value_int < 1 or value_int > 52:
            raise BackupConfigError("تعداد نسخهٔ محلی باید بین ۱ تا ۵۲ باشد.")
        clean[KEY_KEEP] = str(value_int)
    return clean


def save_config(db, clean: dict, *, updated_by: int | None = None) -> list[str]:
    """Write the cleaned keys; returns the names of the fields touched."""
    changed: list[str] = []
    for key, value in clean.items():
        _put_setting(db, key, value, updated_by)
        changed.append(key)
    return changed


# --- export -----------------------------------------------------------------------------

def _clean_row(row: dict) -> dict:
    out = {}
    for key, value in row.items():
        if key in FORBIDDEN_KEYS:
            raise BackupUploadError(f"secret column refused in export: {key}")
        if isinstance(value, datetime):
            value = value.isoformat()
        out[key] = value
    return out


def _write_json(path: Path, data) -> bytes:
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"), default=_json_default).encode("utf-8")
    path.write_bytes(payload)
    return payload


def export_snapshot(db, out_dir: str | Path, *, date_str: str | None = None,
                    table_names: list[str] | None = None) -> dict:
    """Write <table>.json files, the gzipped bundle and manifest.json into out_dir."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    now_utc = _now()
    date_value = date_str or now_utc.astimezone(TEHRAN).date().isoformat()
    selected = list(table_names) if table_names is not None else list(TABLE_SPECS)
    for name in selected:
        if name not in TABLE_SPECS:
            raise ValueError(f"unknown backup table: {name}")

    bind = db.get_bind() if hasattr(db, "get_bind") else None
    existing: set[str] | None = None
    if bind is not None:
        try:
            existing = set(inspect(bind).get_table_names())
        except Exception:
            existing = None

    tables_meta: dict[str, dict] = {}
    summary: dict[str, int] = {}
    bundle_tables: dict[str, list] = {}
    total_bytes = 0
    total_rows = 0

    for table in selected:
        if existing is not None and table not in existing:
            continue
        cols = TABLE_SPECS[table]
        sql = f'SELECT {", ".join(cols)} FROM {table} ORDER BY id'
        rows = [_clean_row(dict(row)) for row in db.execute(text(sql)).mappings().all()]
        payload = _write_json(out / f"{table}.json", rows)
        sha = hashlib.sha256(payload).hexdigest()
        tables_meta[table] = {
            "file": f"{table}.json",
            "rows": len(rows),
            "bytes": len(payload),
            "sha256": sha,
        }
        summary[table] = len(rows)
        bundle_tables[table] = rows
        total_bytes += len(payload)
        total_rows += len(rows)

    bundle_obj = {
        "created_at": now_utc.isoformat(),
        "date": date_value,
        "app_version": APP_VERSION,
        "tables": bundle_tables,
    }
    bundle_raw = json.dumps(bundle_obj, ensure_ascii=False, separators=(",", ":"),
                            default=_json_default).encode("utf-8")
    bundle_gz = gzip.compress(bundle_raw, compresslevel=9, mtime=0)
    (out / "site-backup.json.gz").write_bytes(bundle_gz)
    bundle_sha = hashlib.sha256(bundle_gz).hexdigest()

    manifest = {
        "format": 1,
        "date": date_value,
        "created_at": now_utc.isoformat(),
        "app_version": APP_VERSION,
        "total_rows": total_rows,
        "total_table_bytes": total_bytes,
        "summary": summary,
        "tables": tables_meta,
        "bundle": {
            "file": "site-backup.json.gz",
            "bytes": len(bundle_gz),
            "sha256": bundle_sha,
        },
        "left_out": [
            "sessions", "auth_flows", "email_action_tokens", "phone_otps",
            "api_tokens", "app_settings", "telegram_outbox", "audit_log",
            "admin_email_allowlist", "download_views",
        ],
        "note_fa": (
            "این بکاپ فقط داده‌های عمومی/محتوایی سایت است؛ نشست‌ها، توکن‌ها، رمزها و "
            "اطلاعات ورود کاربران عمداً بیرون مانده‌اند. بازگردانی دستی از همین JSONها "
            "ممکن است (فعلاً دکمهٔ بازگردانی خودکار وجود ندارد)."
        ),
    }
    manifest_bytes = json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8")
    (out / "manifest.json").write_bytes(manifest_bytes)
    return manifest


# --- upload to GitHub -------------------------------------------------------------------

def _github_request(url: str, token: str, *, method: str = "GET", payload: dict | None = None,
                    timeout: int = 30) -> tuple[int, dict | list | None]:
    headers = {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {token}",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "RitroHub-Backup/1.0",
    }
    data = None
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urlrequest.Request(url, data=data, headers=headers, method=method)
    try:
        with urlrequest.urlopen(req, timeout=timeout) as response:
            raw = response.read().decode("utf-8", errors="replace")
            body = json.loads(raw) if raw else None
            return response.status, body
    except urlerror.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        message = ""
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                message = str(parsed.get("message") or "")
        except ValueError:
            message = raw[:300]
        raise BackupUploadError(_safe(f"GitHub {exc.code}: {message or exc.reason}", token)) from None
    except urlerror.URLError as exc:
        raise BackupUploadError(_safe(f"اتصال به گیت‌هاب برقرار نشد: {exc.reason}", token)) from None
    except TimeoutError:
        raise BackupUploadError("مهلت اتصال به گیت‌هاب تمام شد.") from None


def _remote_dir_shas(repo: str, branch: str, dir_path: str, token: str) -> dict[str, str]:
    url = (f"{GITHUB_API}/repos/{repo}/contents/{urlparse.quote(dir_path, safe='/')}"
           f"?ref={urlparse.quote(branch, safe='')}")
    try:
        _, body = _github_request(url, token)
    except BackupUploadError as exc:
        if "GitHub 404" in str(exc):
            return {}
        raise
    if not isinstance(body, list):
        return {}
    return {str(item.get("name")): str(item.get("sha")) for item in body
            if isinstance(item, dict) and item.get("name") and item.get("sha")}


def upload_snapshot(out_dir: str | Path, manifest: dict, cfg: dict) -> dict:
    repo = cfg["repo"]
    branch = cfg["branch"]
    token = cfg["token"]
    date_value = manifest["date"]
    dir_path = f"backups/{date_value}"
    existing = _remote_dir_shas(repo, branch, dir_path, token)
    message = COMMIT_MESSAGE_FA.format(date=date_value)

    files: list[str] = []
    for table, meta in manifest.get("tables", {}).items():
        files.append(meta["file"])
    files.append(manifest["bundle"]["file"])
    files.append("manifest.json")

    uploaded: list[str] = []
    for name in files:
        local = Path(out_dir) / name
        content = base64.b64encode(local.read_bytes()).decode("ascii")
        payload = {"message": message, "content": content, "branch": branch}
        if existing.get(name):
            payload["sha"] = existing[name]
        url = (f"{GITHUB_API}/repos/{repo}/contents/"
               f"{urlparse.quote(f'{dir_path}/{name}', safe='/')}")
        _github_request(url, token, method="PUT", payload=payload)
        uploaded.append(f"{dir_path}/{name}")
    return {"uploaded": len(uploaded), "paths": uploaded, "commit_message": message}


def prune_local_backups(keep_last: int, root: str | Path | None = None) -> list[str]:
    base = Path(root) if root is not None else backup_dir()
    if not base.is_dir():
        return []
    dirs = sorted((p for p in base.iterdir() if p.is_dir() and DATE_DIR_RE.match(p.name)),
                  key=lambda p: p.name, reverse=True)
    removed: list[str] = []
    for old in dirs[max(1, int(keep_last)):]:
        shutil.rmtree(old, ignore_errors=True)
        removed.append(old.name)
    return removed


# --- run + scheduling -------------------------------------------------------------------

_run_lock = threading.Lock()
_lazy_lock = threading.Lock()
_lazy_running = False
_lazy_spawned_at = 0.0


def _record_state(db, *, status: str, message: str, date_value: str | None = None,
                  rows: int = 0, success: bool = False) -> None:
    _put_setting(db, KEY_LAST_STATUS, status)
    _put_setting(db, KEY_LAST_MESSAGE, message[:500])
    if success:
        _put_setting(db, KEY_LAST_AT, _now().isoformat())
        if date_value:
            _put_setting(db, KEY_LAST_DATE, date_value)
        _put_setting(db, KEY_LAST_ROWS, str(int(rows)))
    db.commit()


def run_backup(db, *, dry_run: bool = False, trigger: str = "manual") -> dict:
    """Export the site data and (unless dry_run) upload it to GitHub.

    Returns a small report the panel/CLI can print as one line.  Never carries the token.
    """
    if dry_run:
        with tempfile.TemporaryDirectory(prefix="ritro-backup-dry-") as tmp:
            manifest = export_snapshot(db, tmp)
            return {
                "ok": True,
                "status": "dry_run",
                "trigger": trigger,
                "date": manifest["date"],
                "total_rows": manifest["total_rows"],
                "tables": len(manifest["summary"]),
                "bytes": manifest["total_table_bytes"],
                "bundle_bytes": manifest["bundle"]["bytes"],
                "message": (
                    f"آزمایشی: {manifest['total_rows']} ردیف در {len(manifest['summary'])} جدول "
                    f"({manifest['total_table_bytes']:,} بایت + باندل gz {manifest['bundle']['bytes']:,} بایت) "
                    "آماده شد؛ چیزی به گیت‌هاب نرفت."
                ),
            }

    cfg = get_config(db)
    if not cfg["repo"] or not cfg["token"]:
        report = {
            "ok": False, "status": "error", "trigger": trigger,
            "message": "اول مخزن (owner/name) و توکن گیت‌هاب را در کارت «بکاپ در گیت‌هاب» ثبت کن.",
        }
        return report
    if not REPO_RE.match(cfg["repo"]):
        report = {"ok": False, "status": "error", "trigger": trigger,
                  "message": "نام مخزن ذخیره‌شده درست نیست؛ دوباره owner/name را ثبت کن."}
        return report

    if not _run_lock.acquire(blocking=False):
        return {"ok": False, "status": "busy", "trigger": trigger,
                "message": "یک بکاپ دیگر همین حالا در حال اجراست؛ چند لحظه بعد نتیجه‌اش را ببین."}
    try:
        date_value = _now().astimezone(TEHRAN).date().isoformat()
        out_dir = backup_dir() / date_value
        try:
            manifest = export_snapshot(db, out_dir, date_str=date_value)
        except Exception as exc:
            message = _safe(f"ساخت فایل بکاپ نشد: {exc}", cfg["token"])
            _record_state(db, status="failed", message=message)
            return {"ok": False, "status": "failed", "trigger": trigger, "message": message}

        try:
            upload = upload_snapshot(out_dir, manifest, cfg)
        except BackupUploadError as exc:
            message = _safe(str(exc), cfg["token"])
            _record_state(db, status="failed", message=message, date_value=date_value,
                          rows=manifest["total_rows"])
            return {
                "ok": False, "status": "failed", "trigger": trigger, "date": date_value,
                "total_rows": manifest["total_rows"], "tables": len(manifest["summary"]),
                "message": "ارسال به گیت‌هاب نشد؛ فایل‌ها محلی ماندند: " + message,
            }
        except Exception as exc:  # keep any unexpected error free of the token
            message = _safe(f"ارسال به گیت‌هاب نشد: {exc}", cfg["token"])
            _record_state(db, status="failed", message=message, date_value=date_value,
                          rows=manifest["total_rows"])
            return {"ok": False, "status": "failed", "trigger": trigger, "date": date_value,
                    "total_rows": manifest["total_rows"], "message": message}

        removed = prune_local_backups(cfg["keep_last"])
        message = (
            f"بکاپ {date_value} رفت: {manifest['total_rows']} ردیف در "
            f"{len(manifest['summary'])} جدول، {upload['uploaded']} فایل "
            f"({manifest['total_table_bytes']:,} بایت + gz)."
        )
        if removed:
            message += " نسخه‌های محلی قدیمی‌تر پاک شد: " + "، ".join(removed) + "."
        _record_state(db, status="success", message=message, date_value=date_value,
                      rows=manifest["total_rows"], success=True)
        return {
            "ok": True,
            "status": "success",
            "trigger": trigger,
            "date": date_value,
            "total_rows": manifest["total_rows"],
            "tables": len(manifest["summary"]),
            "summary": manifest["summary"],
            "files_uploaded": upload["uploaded"],
            "bytes": manifest["total_table_bytes"],
            "bundle_bytes": manifest["bundle"]["bytes"],
            "removed_local": removed,
            "message": message,
        }
    finally:
        _run_lock.release()


def is_lazy_due(last_at: str | None, now: datetime | None = None,
                max_age_days: int = LAZY_MAX_AGE_DAYS) -> bool:
    now = now or _now()
    parsed = _parse_dt(last_at)
    if parsed is None:
        return True
    return (now - parsed).total_seconds() >= max_age_days * 86400


def _lazy_worker() -> None:
    global _lazy_running
    token = ""
    try:
        from app.db.session import SessionLocal
        with SessionLocal() as db:
            cfg = get_config(db)
            token = cfg["token"]
            if cfg["enabled"] and cfg["repo"] and cfg["token"] and is_lazy_due(cfg["last_at"]):
                run_backup(db, dry_run=False, trigger="lazy")
    except Exception as exc:
        log.warning("lazy GitHub backup failed: %s", _safe(exc, token))
    finally:
        with _lazy_lock:
            _lazy_running = False


def schedule_lazy_if_due(db, now: datetime | None = None) -> bool:
    """Cheap, guarded check called from the owner panel: run in a thread if >7 days old."""
    global _lazy_running, _lazy_spawned_at
    try:
        cfg = get_config(db)
    except Exception:
        return False
    if not cfg["enabled"] or not cfg["repo"] or not cfg["token"]:
        return False
    if not is_lazy_due(cfg["last_at"], now or _now()):
        return False
    with _lazy_lock:
        if _lazy_running or (time.time() - _lazy_spawned_at) < LAZY_COOLDOWN_SECONDS:
            return False
        _lazy_running = True
        _lazy_spawned_at = time.time()
    threading.Thread(target=_lazy_worker, daemon=True, name="ritro-backup-lazy").start()
    return True
