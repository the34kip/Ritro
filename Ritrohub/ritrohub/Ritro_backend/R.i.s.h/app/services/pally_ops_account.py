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

# --- pally account ----------------------------------------------------------------------

def _ensure_pally_user(db, actor, *, username: str = "pally", role: str = "admin"):
    from sqlalchemy import func
    from app.models import AdminCapability, User
    from app.services.roles import CAPABILITY_KEYS
    clean_username = str(username or "pally").strip().lower()
    if not re.fullmatch(r"[a-z0-9_]{2,32}", clean_username):
        raise OpsError("نام کاربری pally باید ۲ تا ۳۲ کاراکتر انگلیسی/عدد/زیرخط باشد.")
    clean_role = str(role or "admin").strip().lower()
    if clean_role == "owner":
        raise OpsError("نقش owner فقط به حساب GitHub تنظیم‌شده در OWNER_GITHUB_ID داده می‌شود و "
                       "reconcile_owner_identity هر نقش owner دیگری را برمی‌دارد؛ برای pally از admin "
                       "با همهٔ قابلیت‌ها استفاده کن.")
    if clean_role not in ("admin", "content_admin"):
        raise OpsError("نقش pally باید admin یا content_admin باشد.")
    now = _now()
    user = db.query(User).filter(func.lower(User.username) == clean_username).first()
    created = False
    if user is None:
        user = User(username=clean_username, display_name="Pally", email=None,
                    password_hash=None, role=clean_role, is_active=True,
                    email_verified=False, created_at=now)
        db.add(user)
        db.flush()
        created = True
    else:
        if user.role != "owner":
            user.role = clean_role
        if not user.is_active:
            user.is_active = True
        if not (user.display_name or "").strip():
            user.display_name = "Pally"
    existing = {row.capability: row for row in
                db.query(AdminCapability).filter(AdminCapability.user_id == user.id).all()}
    for cap in CAPABILITY_KEYS:
        row = existing.get(cap)
        if row is None:
            db.add(AdminCapability(user_id=user.id, capability=cap, enabled=True,
                                   updated_at=now, updated_by=getattr(actor, "id", None)))
        else:
            row.enabled = True
            row.updated_at = now
            row.updated_by = getattr(actor, "id", None)
    db.flush()
    return user, created


def _issue_pally_token(db, user, *, name: str = "pally ops (GitHub Actions)",
                       days: int = 365, rotate: bool = True):
    from app.services import api_tokens
    now = _now()
    revoked = 0
    if rotate:
        for row in api_tokens.list_for_user(db, user.id):
            if row.name == name and row.revoked_at is None:
                row.revoked_at = now
                revoked += 1
        if revoked:
            db.commit()
    lifetime = max(1, min(int(days or api_tokens.DEFAULT_DAYS), api_tokens.MAX_DAYS))
    raw, token_row = api_tokens.create_token(db, user, name, days=lifetime,
                                             scopes=list(api_tokens.OPS_SCOPES))
    return raw, token_row, revoked


def init_pally(db, actor, params, *, issue_token: bool = True) -> dict:
    username = str(params.get("username") or "pally").strip().lower()
    role = str(params.get("role") or "admin").strip().lower()
    token_wanted = issue_token and not as_bool(params.get("no_token"), False)
    user, created = _ensure_pally_user(db, actor, username=username, role=role)
    _audit(db, actor, "pally.ensure", f"user {user.id}; created={int(created)}; role={user.role}")
    if not token_wanted:
        db.commit()
        db.refresh(user)
        return {"ok": True, "created": created, "user": _user_brief(user), "capabilities": "all"}
    days = _int(params.get("token_days") or params.get("days"), 365,
                name="token_days", minimum=1, maximum=365)
    rotate = not as_bool(params.get("no_rotate"), False)
    token_name = str(params.get("token_name") or "pally ops (GitHub Actions)")[:40]
    raw, token_row, revoked = _issue_pally_token(db, user, name=token_name, days=days, rotate=rotate)
    db.refresh(user)
    return {
        "ok": True, "created": created, "user": _user_brief(user),
        "capabilities": "all", "revoked_old_tokens": revoked,
        "token_info": {
            "id": token_row.id, "name": token_row.name, "prefix": token_row.prefix,
            "scopes": list(token_row.scopes or []), "expires_at": _iso(token_row.expires_at),
        },
        "api_token": raw, "store_as": "PALLY_API_TOKEN",
        "warning": "این توکن فقط همین یک بار چاپ می‌شود؛ همین حالا آن را در GitHub Secret با نام PALLY_API_TOKEN ذخیره کن.",
    }


def init_pally_handler(db, actor, params):
    return init_pally(db, actor, params, issue_token=True)


def ensure_pally_handler(db, actor, params):
    wants_token = as_bool(params.get("token") or params.get("issue_token"), False)
    return init_pally(db, actor, params, issue_token=wants_token)


def ping_handler(db, actor, params):
    from app.models import User
    return {"ok": True, "actor": _user_brief(actor),
            "counts": {"users": db.query(User).count()}, "time": _iso(_now())}


