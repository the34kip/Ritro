"""Core helpers, command registry and argument parsing for Pally ops."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

COMMAND_SPECS: dict[str, dict] = {
    "feedback.list": {"positional": [], "help": "list feedback [status] [limit] [q]"},
    "feedback.show": {"positional": ["id"], "help": "show one feedback message"},
    "feedback.reply": {"positional": ["id", "text", "status"], "help": "staff note/reply and status"},
    "support.list": {"positional": ["status"], "help": "list support tickets"},
    "support.show": {"positional": ["id"], "help": "show a ticket with its messages"},
    "support.reply": {"positional": ["id", "text", "status"], "help": "staff reply to a ticket"},
    "support.status": {"positional": ["id", "status"], "help": "change ticket status"},
    "submissions.list": {"positional": ["status"], "help": "list content submissions"},
    "submissions.show": {"positional": ["id"], "help": "show one submission"},
    "submissions.approve": {"positional": ["id", "note"], "help": "approve submission (draft listing + XP)"},
    "submissions.reject": {"positional": ["id", "note"], "help": "reject submission with a note"},
    "sources.list": {"positional": ["kind"], "help": "list source/client registry rows"},
    "sources.add": {"positional": ["name", "url"], "help": "add a source or client row"},
    "sources.toggle": {"positional": ["id", "active"], "help": "toggle or set is_active"},
    "auto-import.map": {"positional": [], "help": "show saved Par30->Steam map and run state"},
    "auto-import.preview": {"positional": ["file"], "help": "dry-run preview of the Par30 import"},
    "listings.list": {"positional": ["status"], "help": "list listings [status] [kind] [q] [limit]"},
    "listings.search": {"positional": ["q"], "help": "search listings"},
    "listings.show": {"positional": ["id"], "help": "show one listing by id or slug"},
    "listings.publish": {"positional": ["id", "note"], "help": "approve and publish a listing"},
    "listings.unpublish": {"positional": ["id", "note"], "help": "take a listing offline"},
    "listings.delete": {"positional": ["id"], "help": "delete a listing and its child rows"},
    "listings.edit-field": {"positional": ["id", "field", "value"], "help": "edit one whitelisted field"},
    "listings.move-category": {"positional": ["id", "kind"], "help": "change a listing's kind"},
    "admins.list": {"positional": [], "help": "list staff accounts and capabilities"},
    "admins.add": {"positional": ["user", "role"], "help": "give an account a staff role"},
    "admins.remove": {"positional": ["user"], "help": "remove a staff role (back to member)"},
    "users.list": {"positional": [], "help": "list users [role] [limit]"},
    "users.search": {"positional": ["q"], "help": "search users"},
    "users.show": {"positional": ["id"], "help": "show one user by id or username"},
    "users.set-role": {"positional": ["user", "role"], "help": "set a user's role"},
    "files.list": {"positional": ["subdir"], "help": "summarise data folders or list one folder"},
    "files.largest": {"positional": ["limit"], "help": "largest files under FRONTEND_DIR/data"},
    "files.scan-orphans": {"positional": [], "help": "find orphan uploads (--delete removes)"},
    "files.organize-move": {"positional": ["src", "dest"], "help": "plan/move one file under data (--apply)"},
    "logs.tail": {"positional": ["lines"], "help": "tail API logs (--file/--grep)"},
    "logs.errors": {"positional": [], "help": "bug scan: log errors + reports/feedback/audit"},
    "stats.overview": {"positional": [], "help": "counts, pending queues and disk"},
    "init-pally": {"positional": [], "help": "create/reuse pally admin and issue an ops token"},
    "ensure-pally": {"positional": [], "help": "ensure pally admin (--token issues a token)"},
    "ping": {"positional": [], "help": "verify connectivity and show the acting account"},
}

SINGLE_COMMANDS = ("init-pally", "ensure-pally", "ping")
DEFAULT_ACTIONS = {"stats": "overview", "auto-import": "map", "autoimport": "map", "auto_import": "map"}
GROUP_ALIASES = {"autoimport": "auto-import", "auto_import": "auto-import"}

WRITE_COMMANDS = frozenset({
    "feedback.reply", "support.reply", "support.status",
    "submissions.approve", "submissions.reject",
    "sources.add", "sources.toggle",
    "listings.publish", "listings.unpublish", "listings.delete",
    "listings.edit-field", "listings.move-category",
    "admins.add", "admins.remove", "users.set-role",
    "files.scan-orphans", "files.organize-move",
    "init-pally", "ensure-pally",
})

EDITABLE_LISTING_FIELDS = frozenset({
    "title", "kind", "summary", "description", "body", "contributor_name",
    "source_site_name", "source_site_url", "source_site_logo", "source_ids", "client_ids",
    "images", "requirements_min", "requirements_recommended", "companies", "company_id",
    "company_name", "download_parts", "archive_password", "tags", "file_size_label",
    "file_format", "version", "video_url", "game_listing_id", "ai_declared",
    "price_toman", "moderation_note", "pinned_related", "source_id",
})
LISTING_KINDS = ("mod", "game", "localization", "featured", "tool")
STAFF_ROLES = ("content_admin", "admin", "owner")
ASSIGNABLE_ROLES = ("member", "content_admin", "admin")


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


def parse_task(raw: str) -> str:
    text = str(raw or "").strip().lower()
    if not text:
        raise OpsError("نام دستور خالی است.")
    if text in COMMAND_SPECS:
        return text
    text = text.replace("/", ".").replace(":", ".")
    parts = [part for part in re.split(r"[.\s]+", text) if part]
    if not parts:
        raise OpsError("نام دستور خالی است.")
    if len(parts) == 1:
        word = parts[0]
        if word in SINGLE_COMMANDS:
            return word
        if word in DEFAULT_ACTIONS:
            return f"{word}.{DEFAULT_ACTIONS[word]}"
        raise OpsError(f"دستور «{word}» شناخته نشد؛ --list-commands را ببین.")
    group = GROUP_ALIASES.get(parts[0], parts[0])
    action = "-".join(parts[1:])
    key = f"{group}.{action}"
    if key in COMMAND_SPECS:
        return key
    aliases = {
        "listings.edit": "listings.edit-field",
        "listings.move": "listings.move-category",
        "files.orphans": "files.scan-orphans",
        "files.move": "files.organize-move",
        "auto-import.status": "auto-import.map",
        "support.close": "support.status",
    }
    alt = aliases.get(key)
    if alt:
        return alt
    raise OpsError(f"دستور «{key}» شناخته نشد؛ --list-commands را ببین.")


def _norm_key(key: str) -> str:
    return re.sub(r"[^a-z0-9_]+", "_", str(key or "").strip().lower().replace("-", "_")).strip("_")


def parse_params(command_key: str, tokens: list[str] | None = None, *,
                 extra_arg: Any = None) -> dict:
    spec = COMMAND_SPECS.get(command_key) or {"positional": []}
    params: dict[str, Any] = {}
    bare: list[Any] = []

    def absorb_extra(extra):
        if extra is None or extra == "":
            return
        data = extra
        if isinstance(extra, str):
            text = extra.strip()
            if not text:
                return
            parsed = None
            if text[0] in "{[" or text in ("true", "false", "null"):
                try:
                    parsed = json.loads(text)
                except ValueError:
                    parsed = None
            elif re.fullmatch(r"-?\d+(?:\.\d+)?", text):
                try:
                    parsed = json.loads(text)
                except ValueError:
                    parsed = None
            if parsed is not None:
                data = parsed
            else:
                data = text
        if isinstance(data, dict):
            for key, value in data.items():
                params[_norm_key(key)] = value
        elif isinstance(data, list):
            for item in data:
                bare.append(item if isinstance(item, str) else json.dumps(item, ensure_ascii=False))
        else:
            bare.append(data if isinstance(data, str) else data)

    absorb_extra(extra_arg)
    tokens = [str(t) for t in (tokens or [])]
    index = 0
    while index < len(tokens):
        token = tokens[index]
        if token.startswith("--") and len(token) > 2:
            body = token[2:]
            if "=" in body:
                raw_key, _, raw_value = body.partition("=")
                params[_norm_key(raw_key)] = raw_value
            else:
                key = _norm_key(body)
                nxt = tokens[index + 1] if index + 1 < len(tokens) else None
                if nxt is not None and not str(nxt).startswith("--"):
                    params[key] = nxt
                    index += 1
                else:
                    params[key] = True
        elif "=" in token and not token.startswith("="):
            raw_key, _, raw_value = token.partition("=")
            if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_-]*", raw_key):
                params[_norm_key(raw_key)] = raw_value
            else:
                bare.append(token)
        else:
            bare.append(token)
        index += 1

    names = list(spec.get("positional") or [])
    for position, value in enumerate(bare):
        if position < len(names):
            name = names[position]
            if name not in params or params.get(name) in (None, ""):
                params[name] = value
        else:
            extra = params.setdefault("_extra", [])
            if isinstance(extra, list):
                extra.append(value)
    return params


def coerce_field_value(field: str, value: Any) -> Any:
    key = _norm_key(field)
    if key in ("source_ids", "client_ids", "pinned_related"):
        if isinstance(value, list):
            return [int(v) for v in value]
        if isinstance(value, str):
            try:
                parsed = json.loads(value)
                if isinstance(parsed, list):
                    return [int(v) for v in parsed]
            except (ValueError, TypeError):
                pass
            return [int(part) for part in re.split(r"[,\s]+", value.strip()) if part]
    if key in ("images", "tags", "download_parts", "companies"):
        if isinstance(value, str):
            text = value.strip()
            if text[:1] in "[\"":
                try:
                    return json.loads(text)
                except ValueError:
                    pass
            if key in ("tags", "images"):
                return [part.strip() for part in re.split(r"[,\n]+", text) if part.strip()]
            raise OpsError(f"مقدار «{field}» باید JSON باشد.")
        return value
    if key in ("company_id", "game_listing_id", "source_id"):
        if value in (None, "", "null"):
            return None
        return _int(value, name=field)
    if key in ("price_toman",):
        if value in (None, "", "null"):
            return None
        number = _int(value, name=field)
        return number if number > 0 else None
    if key in ("ai_declared",):
        return as_bool(value)
    if key in ("kind",):
        return str(value or "").strip().lower()
    return value


def validate_edit_field(field: str) -> str:
    key = _norm_key(field)
    key = {"category": "kind", "type": "kind"}.get(key, key)
    if key not in EDITABLE_LISTING_FIELDS:
        raise OpsError(
            f"فیلد «{field}» از طریق edit-field قابل تغییر نیست. فیلدهای مجاز: "
            + ", ".join(sorted(EDITABLE_LISTING_FIELDS)))
    return key


def authorize_ops_token(user, token_row) -> None:
    from app.services import api_tokens
    if token_row is None:
        raise OpsError("توکن معتبر نیست.", status=401)
    if not api_tokens.has_scope(token_row, api_tokens.OPS_SCOPE):
        raise OpsError("این توکن دسترسی ops ندارد.", status=403)
    if user is None or not getattr(user, "is_active", False):
        raise OpsError("حساب مربوط به توکن فعال نیست.", status=401)
    if getattr(user, "role", "") not in ("admin", "owner"):
        raise OpsError("حساب مربوط به توکن دسترسی مدیریت ندارد.", status=403)


def _call_route(fn, *args, **kwargs):
    from fastapi import HTTPException
    from pydantic import ValidationError
    try:
        return fn(*args, **kwargs)
    except HTTPException as exc:
        detail = exc.detail
        if not isinstance(detail, str):
            try:
                detail = json.dumps(detail, ensure_ascii=False)
            except Exception:
                detail = str(detail)
        raise OpsError(detail or "درخواست رد شد.", status=int(exc.status_code or 400)) from None
    except ValidationError as exc:
        raise OpsError(f"مقادیر ورودی معتبر نیستند: {exc.errors()[0].get('msg', '')}", status=422) from None


def _audit(db, actor, action: str, detail: str) -> None:
    from app.services.accounts import audit
    audit(db, getattr(actor, "id", None), action, None, detail)


def _resolve_listing(db, value):
    from app.models import DownloadListing
    text = str(value or "").strip()
    if not text:
        raise OpsError("شناسه یا اسلاگ مطلب لازم است.")
    row = None
    if text.isdigit():
        row = db.get(DownloadListing, int(text))
    if row is None:
        row = db.query(DownloadListing).filter(DownloadListing.slug == text).first()
    if row is None:
        raise OpsError("مطلب پیدا نشد.", status=404)
    return row


def _resolve_user(db, value):
    from sqlalchemy import func
    from app.models import User
    text = str(value or "").strip()
    if not text:
        raise OpsError("شناسه یا نام کاربری لازم است.")
    row = None
    if text.isdigit():
        row = db.get(User, int(text))
    if row is None:
        row = db.query(User).filter(func.lower(User.username) == text.lower()).first()
    if row is None:
        row = db.query(User).filter(func.lower(User.email) == text.lower()).first()
    if row is None:
        raise OpsError("کاربر پیدا نشد.", status=404)
    return row


def _user_brief(user) -> dict:
    if user is None:
        return {}
    return {
        "id": user.id, "username": user.username,
        "display_name": user.display_name or "", "email": user.email,
        "role": user.role, "is_active": bool(user.is_active),
    }


def _listing_brief(row) -> dict:
    from app.services import urls as site_urls
    return {
        "id": row.id, "slug": row.slug, "title": row.title, "kind": row.kind,
        "status": row.status, "source": row.source_site_name or "",
        "steam_appid": row.steam_appid, "tags": list(row.tags or []),
        "url": site_urls.listing_path(row), "created_at": _iso(row.created_at),
        "updated_at": _iso(row.updated_at), "published_at": _iso(row.published_at),
    }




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
