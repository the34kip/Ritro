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

# --- auto import ------------------------------------------------------------------------

def auto_import_map(db, actor, params):
    from app.api.auto_import import KEY_MAP, _load_map, _read_runs, _read_state
    from app.models import AppSetting
    from app.services import auto_import as svc
    limit = _int(params.get("limit"), 20, name="limit", minimum=1, maximum=200)
    payload = _load_map(db)
    summary = svc.map_summary(payload)
    sample = svc.map_sample(payload, limit)
    state = _read_state(db)
    runs = _read_runs(db)
    updated = db.get(AppSetting, KEY_MAP)
    return {
        "count": summary.get("count", 0), "summary": summary,
        "updated_at": _iso(updated.updated_at) if updated is not None else "",
        "sample": sample,
        "state": {
            "status": state.get("status"), "running": bool(state.get("running")),
            "mode": state.get("mode"), "stage": state.get("stage"),
            "counts": state.get("counts"), "error": state.get("error") or "",
            "errors": state.get("errors") or [],
            "started_at": state.get("started_at"), "finished_at": state.get("finished_at"),
        },
        "recent_runs": [{k: run.get(k) for k in ("id", "mode", "status", "started_at", "finished_at", "counts")}
                        for run in runs[:5]],
    }


def auto_import_preview(db, actor, params):
    from app.services import par30_json_import as svc
    file_path = str(params.get("file") or params.get("path") or "").strip()
    limit = _int(params.get("limit"), 0, name="limit", minimum=0, maximum=5000)
    update = as_bool(params.get("update"), False)
    if file_path:
        path = Path(file_path)
        if not path.is_file():
            raise OpsError("فایل JSON پیدا نشد.", status=404)
        records = svc.load_records(path)
        source = str(path)
    else:
        from app.api.auto_import import _load_map
        payload = _load_map(db)
        matches = list(payload.get("matches") or [])
        records = []
        for row in matches[: (limit or 200)]:
            if not isinstance(row, dict):
                continue
            records.append({
                "name": row.get("steam_name") or row.get("title") or "",
                "url": row.get("url") or "",
                "steam_appid": row.get("appid"),
                "description": "",
            })
        source = "saved-map"
    if not records:
        raise OpsError("رکوردی برای پیش‌نمایش پیدا نشد.")
    summary = svc.run_import(db, actor, records, dry_run=True, update=update,
                             limit=(limit or None), store_artwork=False)
    return {"source": source, "dry_run": True, "summary": summary}


# --- listings ---------------------------------------------------------------------------

def listings_list(db, actor, params):
    from sqlalchemy import func
    from app.models import DownloadListing
    status = str(params.get("status") or "all").strip()
    if status not in ("pending", "approved", "rejected", "unpublished", "all", ""):
        raise OpsError("وضعیت مطلب معتبر نیست.")
    kind = str(params.get("kind") or "").strip().lower()
    if kind and kind not in LISTING_KINDS + ("all",):
        raise OpsError("نوع مطلب معتبر نیست.")
    limit = _int(params.get("limit"), 25, name="limit", minimum=1, maximum=200)
    query = db.query(DownloadListing)
    if status and status != "all":
        query = query.filter(DownloadListing.status == status)
    if kind and kind != "all":
        query = query.filter(DownloadListing.kind == kind)
    needle = str(params.get("q") or "").strip()[:100]
    if needle:
        like = "%" + needle.replace("%", "\\%").replace("_", "\\_") + "%"
        query = query.filter((DownloadListing.title.ilike(like, escape="\\"))
                             | (DownloadListing.slug.ilike(like, escape="\\"))
                             | (DownloadListing.source_site_name.ilike(like, escape="\\")))
    rows = query.order_by(DownloadListing.id.desc()).limit(limit).all()
    counts = dict(db.query(DownloadListing.status, func.count(DownloadListing.id))
                    .group_by(DownloadListing.status).all())
    kind_counts = dict(db.query(DownloadListing.kind, func.count(DownloadListing.id))
                         .group_by(DownloadListing.kind).all())
    return {"status": status or "all", "count": len(rows),
            "counts": {str(k): int(v) for k, v in counts.items()},
            "kind_counts": {str(k): int(v) for k, v in kind_counts.items()},
            "items": [_listing_brief(r) for r in rows]}


def listings_search(db, actor, params):
    q = str(params.get("q") or params.get("query") or "").strip()
    if not q:
        raise OpsError("عبارت جستجو لازم است.")
    merged = dict(params)
    merged["q"] = q
    merged.setdefault("status", "all")
    merged.setdefault("limit", 25)
    result = listings_list(db, actor, merged)
    if q.isdigit():
        from app.models import DownloadListing
        row = db.get(DownloadListing, int(q))
        if row is not None and all(item["id"] != row.id for item in result["items"]):
            result["items"].insert(0, _listing_brief(row))
            result["count"] = len(result["items"])
    result["query"] = q
    return result


def listings_show(db, actor, params):
    from app.models import ListingClient, ListingSource, SourceSite
    from app.services import urls as site_urls
    row = _resolve_listing(db, params.get("id") or params.get("slug"))
    registry = {s.id: s for s in db.query(SourceSite).all()}
    source_ids = [x.source_id for x in db.query(ListingSource).filter(ListingSource.listing_id == row.id).all()]
    client_ids = [x.source_id for x in db.query(ListingClient).filter(ListingClient.listing_id == row.id).all()]
    return {"listing": {
        **_listing_brief(row),
        "summary": row.summary or "", "description": row.description or "",
        "body": row.body or "", "source_id": row.source_id,
        "source_site_name": row.source_site_name or "",
        "source_site_url": row.source_site_url or "",
        "sources": [{"id": sid, "name": getattr(registry.get(sid), "name", "")} for sid in source_ids],
        "clients": [{"id": sid, "name": getattr(registry.get(sid), "name", "")} for sid in client_ids],
        "images": list(row.images or []),
        "gallery_media_count": len(getattr(row, "gallery_media", None) or []),
        "download_parts": list(row.download_parts or []),
        "archive_password": row.archive_password or "",
        "requirements_min": row.requirements_min or "",
        "requirements_recommended": row.requirements_recommended or "",
        "contributor_name": row.contributor_name or "",
        "game_listing_id": row.game_listing_id,
        "file_size_label": row.file_size_label or "",
        "file_format": row.file_format or "", "version": row.version or "",
        "ai_declared": bool(getattr(row, "ai_declared", False)),
        "ai_detected": bool(getattr(row, "ai_detected", False)),
        "is_adult": bool(getattr(row, "is_adult", False)),
        "moderation_note": row.moderation_note or "",
        "download_count": int(row.download_count or 0),
        "view_count": int(row.view_count or 0),
        "reviewed_by_id": row.reviewed_by_id,
        "share_url": site_urls.share_path(row.id),
    }}


def _moderate_listing(db, actor, row, action: str, note: str = "") -> dict:
    from app.api.downloads import _approval_problem
    from app.services import telegram_channel
    from app.services.tags import recount_tags
    now = _now()
    if action == "approve":
        problem = _approval_problem(db, row)
        if problem:
            raise OpsError(problem, status=422)
        row.status = "approved"
        row.published_at = row.published_at or now
    elif action == "unpublish":
        row.status = "unpublished"
        row.published_at = None
    elif action == "reject":
        row.status = "rejected"
        row.published_at = None
    else:
        raise OpsError("عملیات نامعتبر است.")
    if note:
        row.moderation_note = note.strip()[:500]
    row.reviewed_by_id = actor.id
    row.updated_at = now
    recount_tags(db, list(row.tags or []))
    queued = False
    if action == "approve":
        try:
            queued = telegram_channel.post_listing(db, row) is not None
        except Exception:
            queued = False
    _audit(db, actor, f"download.{action}", f"listing {row.id}")
    db.commit()
    db.refresh(row)
    return {"ok": True, "listing": _listing_brief(row), "telegram_queued": queued}


def listings_publish(db, actor, params):
    row = _resolve_listing(db, params.get("id") or params.get("slug"))
    return _moderate_listing(db, actor, row, "approve", str(params.get("note") or ""))


def listings_unpublish(db, actor, params):
    row = _resolve_listing(db, params.get("id") or params.get("slug"))
    return _moderate_listing(db, actor, row, "unpublish", str(params.get("note") or ""))


def listings_delete(db, actor, params):
    from app.api.downloads import admin_delete_listing
    row = _resolve_listing(db, params.get("id") or params.get("slug"))
    listing_id = row.id
    result = _call_route(admin_delete_listing, listing_id, None, actor, db)
    return {"ok": True, "deleted": result.get("deleted", listing_id)}


def listings_edit_field(db, actor, params):
    from starlette.background import BackgroundTasks
    from app.api.downloads import admin_update_listing
    from app.schemas.downloads import DownloadAdminUpdateIn
    row = _resolve_listing(db, params.get("id") or params.get("slug"))
    field = validate_edit_field(str(params.get("field") or ""))
    if "value" not in params:
        raise OpsError("مقدار (value) این فیلد لازم است.")
    value = coerce_field_value(field, params.get("value"))
    payload = {"title": row.title}
    payload[field] = value
    try:
        data = DownloadAdminUpdateIn(**payload)
    except Exception as exc:
        raise OpsError(f"مقدار فیلد «{field}» معتبر نیست: {exc}", status=422) from None
    _call_route(admin_update_listing, row.id, data, None, BackgroundTasks(), actor, db)
    db.refresh(row)
    return {"ok": True, "id": row.id, "field": field, "listing": _listing_brief(row)}


def listings_move_category(db, actor, params):
    row = _resolve_listing(db, params.get("id") or params.get("slug"))
    kind = str(params.get("kind") or params.get("category") or "").strip().lower()
    if kind not in LISTING_KINDS:
        raise OpsError("نوع مطلب باید یکی از mod، game، localization، featured یا tool باشد.")
    edit = {"id": row.id, "field": "kind", "value": kind}
    result = listings_edit_field(db, actor, edit)
    result["moved_to"] = kind
    return result


