"""Facade for Pally's admin ops toolkit (see pally_ops_core and the handler modules)."""
from __future__ import annotations

import json
from typing import Any

from app.services import pally_ops_core as _core
from app.services.pally_ops_core import (
    COMMAND_SPECS, DEFAULT_ACTIONS, EDITABLE_LISTING_FIELDS, GROUP_ALIASES,
    LISTING_KINDS, OpsError, SINGLE_COMMANDS, STAFF_ROLES, ASSIGNABLE_ROLES,
    WRITE_COMMANDS, as_bool, authorize_ops_token, coerce_field_value,
    format_bytes, parse_params, parse_task, validate_edit_field,
    _audit, _call_route, _int, _iso, _listing_brief, _norm_key, _now,
    _resolve_listing, _resolve_user, _user_brief,
)
from app.services.pally_ops_queues import (
    _feedback_item, _ticket_brief, feedback_list, feedback_show, feedback_reply,
    support_list, support_show, support_reply, support_status,
    submissions_list, submissions_show, submissions_approve, submissions_reject,
    sources_list, sources_add, sources_toggle,
)
from app.services.pally_ops_listings import (
    auto_import_map, auto_import_preview, listings_list, listings_search,
    listings_show, listings_publish, listings_unpublish, listings_delete,
    listings_edit_field, listings_move_category, _moderate_listing,
)
from app.services.pally_ops_users_files import (
    admins_list, admins_add, admins_remove, users_list, users_search, users_show,
    users_set_role, _set_user_role, _frontend_root, safe_data_path,
    _public_data_url, _walk_files, _dir_summary, files_list, files_largest,
    files_scan_orphans, files_organize_move, _replace_in_value, _count_in_value,
    count_file_references, replace_file_references, _reference_columns, _column_values,
)
from app.services.pally_ops_diag import (
    ERROR_PATTERN, logs_tail, logs_errors, stats_overview, _tail_file, _find_log_file,
    _docker_logs,
)
from app.services.pally_ops_account import (
    init_pally, init_pally_handler, ensure_pally_handler, ping_handler,
    _ensure_pally_user, _issue_pally_token,
)

# Backwards-compatible aliases on the facade.
_public_data_url = _public_data_url


HANDLERS = {
    "feedback.list": feedback_list, "feedback.show": feedback_show, "feedback.reply": feedback_reply,
    "support.list": support_list, "support.show": support_show,
    "support.reply": support_reply, "support.status": support_status,
    "submissions.list": submissions_list, "submissions.show": submissions_show,
    "submissions.approve": submissions_approve, "submissions.reject": submissions_reject,
    "sources.list": sources_list, "sources.add": sources_add, "sources.toggle": sources_toggle,
    "auto-import.map": auto_import_map, "auto-import.preview": auto_import_preview,
    "listings.list": listings_list, "listings.search": listings_search,
    "listings.show": listings_show, "listings.publish": listings_publish,
    "listings.unpublish": listings_unpublish, "listings.delete": listings_delete,
    "listings.edit-field": listings_edit_field,
    "listings.move-category": listings_move_category,
    "admins.list": admins_list, "admins.add": admins_add, "admins.remove": admins_remove,
    "users.list": users_list, "users.search": users_search, "users.show": users_show,
    "users.set-role": users_set_role,
    "files.list": files_list, "files.largest": files_largest,
    "files.scan-orphans": files_scan_orphans, "files.organize-move": files_organize_move,
    "logs.tail": logs_tail, "logs.errors": logs_errors,
    "stats.overview": stats_overview,
    "init-pally": init_pally_handler, "ensure-pally": ensure_pally_handler,
    "ping": ping_handler,
}


def dispatch(db, actor, task: str, params: dict | None = None) -> dict:
    key = parse_task(task)
    params = dict(params or {})
    if key in WRITE_COMMANDS and key not in ("init-pally", "ensure-pally"):
        if actor is None:
            raise OpsError("حساب مدیر پیدا نشد؛ اول init-pally را روی دیتابیس اجرا کن.", status=403)
        if getattr(actor, "role", "") not in ("admin", "owner"):
            raise OpsError("این دستور به حساب مدیر یا مالک نیاز دارد.", status=403)
    handler = HANDLERS.get(key)
    if handler is None:
        raise OpsError(f"دستور «{key}» پیاده‌سازی نشده.", status=404)
    result = handler(db, actor, params)
    if not isinstance(result, dict):
        result = {"result": result}
    result.setdefault("ok", True)
    result["command"] = key
    return result


# --- text formatting --------------------------------------------------------------------

def _clean_lines(items: list[str]) -> str:
    return "\n".join(str(line) for line in items)


def format_result(command: str, result: dict) -> str:
    key = parse_task(command)
    r = result or {}
    if key == "stats.overview":
        c = r.get("counts") or {}
        p = r.get("pending") or {}
        d = r.get("disk") or {}
        return _clean_lines([
            f"کاربران: {c.get('users', 0)} (فعال {c.get('users_active', 0)})",
            f"مطالب: {c.get('listings', 0)} | وضعیت‌ها: {c.get('listings_by_status')}",
            f"صف‌ها: {p}",
            f"دیسک: {d.get('used', '?')} از {d.get('total', '?')} ({d.get('used_percent', '?')}٪) آزاد {d.get('free', '?')}",
            f"pally: {r.get('pally', {}).get('user', {}).get('username', '-')} توکن فعال: {r.get('pally', {}).get('active_tokens', 0)}",
        ])
    if key in ("feedback.list", "submissions.list", "listings.list", "listings.search",
               "sources.list", "admins.list", "users.list", "users.search", "support.list"):
        items = r.get("items") or []
        lines = [f"{r.get('count', len(items))} مورد"]
        for item in items:
            if "title" in item and "status" in item:
                lines.append(f"#{item.get('id')} [{item.get('status')}] {item.get('title')} ({item.get('kind', '')})")
            elif "subject" in item:
                lines.append(f"#{item.get('id')} [{item.get('status')}] {item.get('subject')}")
            elif "message" in item:
                lines.append(f"#{item.get('id')} [{item.get('status')}] {str(item.get('message'))[:100]}")
            elif "name" in item and "is_active" in item:
                lines.append(f"#{item.get('id')} {item.get('name')} [{item.get('kind', '')}] active={item.get('is_active')}")
            elif "username" in item:
                lines.append(f"#{item.get('id')} {item.get('username')} [{item.get('role')}] active={item.get('is_active')}")
            else:
                lines.append(str(item))
        return _clean_lines(lines)
    if key == "init-pally":
        lines = [f"حساب pally: id={r.get('user', {}).get('id')} role={r.get('user', {}).get('role')} created={r.get('created')}"]
        if r.get("api_token"):
            lines.append("PALLY_API_TOKEN=" + str(r.get("api_token")))
            lines.append("این توکن فقط یک بار چاپ می‌شود؛ در GitHub Secret با نام PALLY_API_TOKEN ذخیره کن.")
        return _clean_lines(lines)
    if key in ("listings.publish", "listings.unpublish", "listings.move-category"):
        listing = r.get("listing") or {}
        return f"#{listing.get('id', r.get('id'))} {listing.get('title', '')} -> {listing.get('status', r.get('moved_to', ''))}"
    if key == "logs.tail":
        lines = list(r.get("lines") or [])
        if r.get("note") and not lines:
            lines = [str(r.get("note"))]
        return _clean_lines(lines) or "(خالی)"
    if key == "logs.errors":
        return _clean_lines([f"{k}: {v}" for k, v in (r.get("counts") or {}).items()])
    if key == "files.list":
        if "items" in r:
            return _clean_lines([f"{item.get('size')}  {item.get('path')}" for item in r.get("items", [])])
        return _clean_lines([f"{k}: {v.get('size', v) if isinstance(v, dict) else v}"
                             for k, v in (r.get("dirs") or {}).items()] or [str(r)])
    if key == "files.largest":
        return _clean_lines([f"{item.get('size')}  {item.get('path')}" for item in r.get("items", [])])
    if key == "files.organize-move":
        return f"{r.get('src')} -> {r.get('dest')} applied={r.get('applied')} refs={r.get('references', 0)}"
    if key == "files.scan-orphans":
        return _clean_lines([f"{k}: {v}" for k, v in r.items() if k not in ("orphans", "by_dir", "command")])
    if key == "auto-import.map":
        return (f"نقشه: {r.get('count', 0)} مچ | وضعیت اجرا: {(r.get('state') or {}).get('status')}\n"
                + _clean_lines([f"{m.get('appid')}  {m.get('title')} -> {m.get('steam_name')} ({m.get('score')})"
                                for m in (r.get("sample") or [])[:10]]))
    if key == "auto-import.preview":
        return json.dumps(r.get("summary") or r, ensure_ascii=False, indent=2, default=str)
    if r.get("ok") is False and r.get("error"):
        return f"خطا: {r.get('error')}"
    if r.get("ok") and key.endswith((".reply", ".add", ".toggle", ".approve", ".reject",
                                     ".delete", ".set-role", ".remove", ".publish",
                                     ".unpublish", ".move-category")):
        return "انجام شد: " + ", ".join(
            f"{k}={v}" for k, v in r.items()
            if k not in ("ok", "command", "listing", "ticket", "submission", "source"))
    return json.dumps(r, ensure_ascii=False, indent=2, default=str)
