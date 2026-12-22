from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.services.pally_ops_core import (
    OpsError, _now, _iso, _int, as_bool, format_bytes, _norm_key,
    _call_route, _audit, _resolve_listing, _resolve_user, _user_brief,
    _listing_brief, validate_edit_field, coerce_field_value, LISTING_KINDS,
    STAFF_ROLES, ASSIGNABLE_ROLES, _frontend_root, safe_data_path,
    _public_data_url, _walk_files, _dir_summary, EDITABLE_LISTING_FIELDS,
    COMMAND_SPECS, WRITE_COMMANDS, SINGLE_COMMANDS, parse_task, parse_params,
    authorize_ops_token,
    ERROR_PATTERN, _tail_file, _find_log_file, _docker_logs, _replace_in_value,
    _count_in_value, _reference_columns, _column_values, count_file_references,
    replace_file_references,
)

# --- admins / users ---------------------------------------------------------------------

def admins_list(db, actor, params):
    from app.models import User
    from app.services.roles import effective_capabilities
    rows = (db.query(User).filter(User.role.in_(tuple(STAFF_ROLES)))
              .order_by(User.role, User.username).all())
    items = []
    for row in rows:
        try:
            caps = sorted(effective_capabilities(row, db=db))
        except Exception:
            caps = []
        items.append({**_user_brief(row), "capabilities_count": len(caps),
                      "github_username": row.github_username or ""})
    return {"count": len(items), "items": items}


def _set_user_role(db, actor, target, new_role: str) -> dict:
    if target.role == "owner":
        raise OpsError("نقش مالک فقط با ورود حساب GitHub تنظیم‌شده تعیین می‌شود و قابل تغییر دستی نیست.", status=400)
    if actor is not None and getattr(actor, "id", None) == target.id:
        raise OpsError("نمی‌توانی نقش حساب فعلی خودت را از این دستور عوض کنی.", status=400)
    old_role = target.role
    if old_role == new_role:
        return {"ok": True, "unchanged": True, "user": _user_brief(target)}
    target.role = new_role
    if new_role == "admin" and old_role != "admin":
        action = "owner.admin_grant"
    elif old_role == "admin" and new_role != "admin":
        action = "owner.admin_revoke"
    else:
        action = "owner.role_change"
    _audit(db, actor, action, f"user {target.id}: {old_role} -> {new_role}")
    db.commit()
    db.refresh(target)
    return {"ok": True, "unchanged": False, "old_role": old_role, "user": _user_brief(target)}


def admins_add(db, actor, params):
    target = _resolve_user(db, params.get("user") or params.get("id") or params.get("username"))
    role = str(params.get("role") or "content_admin").strip().lower()
    if role not in ("content_admin", "admin"):
        raise OpsError("برای admins add نقش باید content_admin یا admin باشد.")
    result = _set_user_role(db, actor, target, role)
    if not result.get("unchanged"):
        _audit(db, actor, "admins.add", f"user {target.id} -> {role}")
        db.commit()
    return result


def admins_remove(db, actor, params):
    target = _resolve_user(db, params.get("user") or params.get("id") or params.get("username"))
    result = _set_user_role(db, actor, target, "member")
    if not result.get("unchanged"):
        _audit(db, actor, "admins.remove", f"user {target.id} -> member")
        db.commit()
    return result


def users_list(db, actor, params):
    from app.models import User
    role = str(params.get("role") or "").strip().lower()
    if role and role not in ASSIGNABLE_ROLES + ("owner", "all"):
        raise OpsError("نقش معتبر نیست.")
    limit = _int(params.get("limit"), 50, name="limit", minimum=1, maximum=200)
    q = str(params.get("q") or "").strip()[:100]
    query = db.query(User)
    if role and role != "all":
        query = query.filter(User.role == role)
    if q:
        like = "%" + q.replace("%", "\\%").replace("_", "\\_") + "%"
        query = query.filter((User.username.ilike(like, escape="\\"))
                             | (User.email.ilike(like, escape="\\"))
                             | (User.display_name.ilike(like, escape="\\"))
                             | (User.github_username.ilike(like, escape="\\")))
    rows = query.order_by(User.id.desc()).limit(limit).all()
    return {"count": len(rows), "items": [_user_brief(r) for r in rows]}


def users_search(db, actor, params):
    q = str(params.get("q") or params.get("query") or "").strip()
    if not q:
        raise OpsError("عبارت جستجو لازم است.")
    return users_list(db, actor, {**params, "q": q, "role": params.get("role") or "all"})


def users_show(db, actor, params):
    value = params.get("id") or params.get("user") or params.get("username")
    row = _resolve_user(db, value)
    return {"user": {
        **_user_brief(row), "is_trusted": bool(row.is_trusted),
        "is_pro": bool(getattr(row, "is_pro", False)),
        "comment_muted": bool(getattr(row, "comment_muted", False)),
        "github_id": row.github_id, "github_username": row.github_username or "",
        "steam_id": row.steam_id, "phone_verified": bool(row.phone_verified),
        "last_login_at": _iso(row.last_login_at), "created_at": _iso(row.created_at),
    }}


def users_set_role(db, actor, params):
    target = _resolve_user(db, params.get("user") or params.get("id") or params.get("username"))
    role = str(params.get("role") or "").strip().lower()
    if role not in ASSIGNABLE_ROLES:
        if role == "owner":
            raise OpsError("نقش owner فقط از حساب GitHub تنظیم‌شده تعیین می‌شود.", status=400)
        raise OpsError("نقش باید member، content_admin یا admin باشد.")
    return _set_user_role(db, actor, target, role)


# --- files ------------------------------------------------------------------------------

def files_list(db, actor, params):
    root = _frontend_root()
    subdir = str(params.get("subdir") or "").strip().strip("/")
    limit = _int(params.get("limit"), 100, name="limit", minimum=1, maximum=1000)
    data_root = root / "data"
    if subdir:
        target = safe_data_path(subdir)
        if not target.exists():
            raise OpsError("این مسیر پیدا نشد.", status=404)
        if target.is_file():
            stat = target.stat()
            rel = target.resolve().relative_to(data_root.resolve()).as_posix()
            return {"path": "/data/" + rel, "bytes": stat.st_size, "size": format_bytes(stat.st_size)}
        entries = []
        for file in _walk_files(target, limit=limit):
            try:
                stat = file.stat()
            except OSError:
                continue
            rel = file.relative_to(data_root.resolve()).as_posix()
            entries.append({"path": "/data/" + rel, "bytes": stat.st_size,
                            "size": format_bytes(stat.st_size)})
        entries.sort(key=lambda item: item["bytes"], reverse=True)
        return {"path": "/data/" + subdir, "count": len(entries), "items": entries}
    dirs = {}
    for name in ("uploads", "downloads", "ads", "tmp"):
        dirs[name] = _dir_summary(data_root / name)
    dirs["quarantine"] = _dir_summary(root / "quarantine")
    total = sum(item["bytes"] for item in dirs.values())
    return {"root": str(root), "total_bytes": total, "total_size": format_bytes(total),
            "dirs": dirs,
            "data_dirs": sorted(p.name for p in data_root.iterdir() if p.is_dir())
            if data_root.is_dir() else []}


def files_largest(db, actor, params):
    root = _frontend_root()
    limit = _int(params.get("limit"), 20, name="limit", minimum=1, maximum=200)
    found: list[tuple[int, str]] = []
    for base in (root / "data", root / "quarantine"):
        for file in _walk_files(base):
            try:
                size = file.stat().st_size
            except OSError:
                continue
            try:
                display = "/" + file.resolve().relative_to(root.resolve()).as_posix()
            except ValueError:
                display = str(file)
            found.append((size, display))
    found.sort(reverse=True)
    items = [{"path": path, "bytes": size, "size": format_bytes(size)}
             for size, path in found[:limit]]
    return {"count": len(items), "total_files": len(found), "items": items}


def files_scan_orphans(db, actor, params):
    from app.services.orphan_files import scan_orphans
    dry_run = not as_bool(params.get("delete") or params.get("apply"), False)
    min_age = float(params.get("min_age_hours") or 24)
    stats = scan_orphans(db, dry_run=dry_run, min_age_hours=min_age)
    if not dry_run:
        _audit(db, actor, "files.orphans_deleted",
               f"deleted {stats.get('deleted_count', 0)} files, {stats.get('deleted_bytes', 0)} bytes")
        db.commit()
    return stats


def files_organize_move(db, actor, params):
    root = _frontend_root()
    src_rel = str(params.get("src") or "").strip()
    dest_rel = str(params.get("dest") or "").strip()
    if not src_rel or not dest_rel:
        raise OpsError("مسیر مبدأ (src) و مقصد (dest) لازم است.")
    src = safe_data_path(src_rel, root)
    if not src.exists():
        raise OpsError("فایل مبدأ پیدا نشد.", status=404)
    if not src.is_file():
        raise OpsError("فقط جابه‌جایی یک فایل پشتیبانی می‌شود.")
    dest_path = safe_data_path(dest_rel.rstrip("/"), root)
    if str(dest_rel).endswith("/") or dest_path.is_dir():
        dest_path = dest_path / src.name
    if dest_path == src:
        raise OpsError("مبدأ و مقصد یکی است.")
    if dest_path.exists() and not as_bool(params.get("overwrite"), False):
        raise OpsError("فایل مقصد از قبل وجود دارد؛ برای جایگزینی --overwrite بده.", status=409)
    old_url = _public_data_url(src, root)
    new_url = _public_data_url(dest_path, root)
    apply = as_bool(params.get("apply"), False)
    update_refs = as_bool(params.get("update_refs"), False)
    refs = count_file_references(db, old_url)
    if refs and not update_refs:
        raise OpsError(f"این فایل {refs} ارجاع در دیتابیس دارد؛ برای جابه‌جایی همراه به‌روزرسانی --update-refs بده.", status=409)
    plan = {"src": old_url, "dest": new_url, "references": refs,
            "update_refs": update_refs, "applied": False}
    if not apply:
        plan["dry_run"] = True
        plan["note"] = "برای انجام واقعی --apply بده."
        return plan
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    if dest_path.exists():
        dest_path.unlink()
    shutil.move(str(src), str(dest_path))
    updated = 0
    if update_refs:
        updated = replace_file_references(db, old_url, new_url)
    _audit(db, actor, "files.organize_move", f"{old_url} -> {new_url}; refs_updated={updated}")
    db.commit()
    plan.update({"applied": True, "dry_run": False, "references_updated": updated})
    return plan


