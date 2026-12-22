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

# --- logs / error scan ------------------------------------------------------------------

def logs_tail(db, actor, params):
    lines = _int(params.get("lines"), 200, name="lines", minimum=1, maximum=5000)
    grep = str(params.get("grep") or "").strip()
    if as_bool(params.get("errors"), False) and not grep:
        grep = ERROR_PATTERN.pattern
    path = _find_log_file(params)
    if path is not None:
        rows = _tail_file(path, lines, grep)
        return {"ok": True, "source": str(path), "count": len(rows), "lines": rows}
    rows = _docker_logs(lines)
    if rows is not None:
        if grep:
            try:
                pattern = re.compile(grep, re.IGNORECASE)
                rows = [r for r in rows if pattern.search(r)]
            except re.error:
                rows = [r for r in rows if grep.lower() in r.lower()]
        rows = rows[-lines:]
        return {"ok": True,
                "source": "docker logs " + os.getenv("MANAGE_OPS_API_CONTAINER", "ritro1-api-1"),
                "count": len(rows), "lines": rows}
    return {"ok": True, "source": "unavailable", "count": 0, "lines": [],
            "note": "اینجا فایل لاگ نیست؛ API در stdout داکر لاگ می‌کند. در manage.yml دستور logs.tail روی هاست docker logs را می‌خواند."}


def logs_errors(db, actor, params):
    from sqlalchemy import or_
    from app.models import (AppSetting, AuditLog, DownloadListing, Feedback, ImportRun,
                            ListingReport, TelegramOutbox)
    limit = _int(params.get("limit"), 20, name="limit", minimum=1, maximum=100)
    path = _find_log_file(params)
    log_lines: list[str] = []
    log_source = "unavailable"
    grep = str(params.get("grep") or "").strip()
    if path is not None:
        log_lines = [line for line in _tail_file(path, 2000)
                     if ERROR_PATTERN.search(line) or (grep and grep.lower() in line.lower())][-limit:]
        log_source = str(path)
    else:
        rows = _docker_logs(2000)
        if rows is not None:
            log_lines = [line for line in rows
                         if ERROR_PATTERN.search(line) or (grep and grep.lower() in line.lower())][-limit:]
            log_source = "docker logs"

    report_rows = (db.query(ListingReport).filter(ListingReport.status == "open")
                     .order_by(ListingReport.id.desc()).limit(limit).all())
    listings = {}
    if report_rows:
        listings = {r.id: r for r in db.query(DownloadListing)
                      .filter(DownloadListing.id.in_({r.listing_id for r in report_rows})).all()}
    reports = [{
        "id": r.id, "listing_id": r.listing_id,
        "listing_title": listings[r.listing_id].title if r.listing_id in listings else "",
        "listing_slug": listings[r.listing_id].slug if r.listing_id in listings else "",
        "part_index": r.part_index, "reason": r.reason, "note": r.note or "",
        "created_at": _iso(r.created_at),
    } for r in report_rows]

    fb_rows = (db.query(Feedback).filter(Feedback.status == "open")
                 .filter(Feedback.kind.in_(("broken_link", "wrong_file")))
                 .order_by(Feedback.id.desc()).limit(limit).all())
    feedback = [{"id": r.id, "kind": r.kind, "message": r.message[:240],
                 "item_label": r.item_label or "", "contact": r.contact or "",
                 "created_at": _iso(r.created_at)} for r in fb_rows]

    outbox_rows = (db.query(TelegramOutbox).filter(TelegramOutbox.status == "failed")
                     .order_by(TelegramOutbox.id.desc()).limit(limit).all())
    outbox = [{"id": r.id, "listing_id": r.listing_id, "attempts": r.attempts,
               "last_error": (r.last_error or "")[:300]} for r in outbox_rows]

    import_rows = (db.query(ImportRun).filter(ImportRun.failed > 0)
                     .order_by(ImportRun.id.desc()).limit(limit).all())
    imports = [{"id": r.id, "source": r.source, "failed": r.failed, "total": r.total,
                "note": r.note or "", "finished_at": _iso(r.finished_at)} for r in import_rows]

    auto_errors: list[str] = []
    try:
        setting = db.get(AppSetting, "auto_import_state")
        if setting and setting.value:
            state = json.loads(setting.value)
            if state.get("error"):
                auto_errors.append(str(state["error"]))
            auto_errors.extend(str(x) for x in (state.get("errors") or [])[-limit:])
    except Exception:
        pass

    audit_rows = (db.query(AuditLog)
                    .filter(or_(AuditLog.action.ilike("%fail%"), AuditLog.action.ilike("%error%"),
                                AuditLog.detail.ilike("%fail%"), AuditLog.detail.ilike("%error%")))
                    .order_by(AuditLog.id.desc()).limit(limit).all())
    audit_errors = [{"id": r.id, "action": r.action, "detail": r.detail or "",
                     "created_at": _iso(r.created_at)} for r in audit_rows]

    counts = {"log_errors": len(log_lines), "reports_open": len(reports),
              "feedback_broken_open": len(feedback), "telegram_failed": len(outbox),
              "import_failed_runs": len(imports), "auto_import_errors": len(auto_errors),
              "audit_errors": len(audit_errors)}
    return {"ok": True, "log_source": log_source, "counts": counts,
            "log_errors": log_lines, "reports": reports, "feedback": feedback,
            "telegram_failed": outbox, "import_failed": imports,
            "auto_import_errors": auto_errors, "audit_errors": audit_errors}


# --- stats ------------------------------------------------------------------------------

def stats_overview(db, actor, params):
    from sqlalchemy import func
    from app.models import (ApiToken, CommunityPost, CommunityTopic, Company, ContentSubmission,
                            DownloadComment, DownloadListing, Feedback, GithubProject,
                            ImportRun, ListingReport, SourceSite, SupportTicket, Tag, User)
    from app.services import api_tokens
    counts = {
        "users": db.query(func.count(User.id)).scalar() or 0,
        "users_active": db.query(func.count(User.id)).filter(User.is_active.is_(True)).scalar() or 0,
        "users_by_role": {str(k): int(v) for k, v in
                          db.query(User.role, func.count(User.id)).group_by(User.role).all()},
        "listings": db.query(func.count(DownloadListing.id)).scalar() or 0,
        "listings_by_status": {str(k): int(v) for k, v in
                               db.query(DownloadListing.status, func.count(DownloadListing.id))
                                 .group_by(DownloadListing.status).all()},
        "listings_by_kind": {str(k): int(v) for k, v in
                             db.query(DownloadListing.kind, func.count(DownloadListing.id))
                               .group_by(DownloadListing.kind).all()},
        "feedback_by_status": {str(k): int(v) for k, v in
                               db.query(Feedback.status, func.count(Feedback.id))
                                 .group_by(Feedback.status).all()},
        "tickets_by_status": {str(k): int(v) for k, v in
                              db.query(SupportTicket.status, func.count(SupportTicket.id))
                                .group_by(SupportTicket.status).all()},
        "reports_by_status": {str(k): int(v) for k, v in
                              db.query(ListingReport.status, func.count(ListingReport.id))
                                .group_by(ListingReport.status).all()},
        "submissions_by_status": {str(k): int(v) for k, v in
                                  db.query(ContentSubmission.status, func.count(ContentSubmission.id))
                                    .group_by(ContentSubmission.status).all()},
        "sources": db.query(func.count(SourceSite.id)).scalar() or 0,
        "sources_active": db.query(func.count(SourceSite.id)).filter(SourceSite.is_active.is_(True)).scalar() or 0,
        "companies": db.query(func.count(Company.id)).scalar() or 0,
        "comments": db.query(func.count(DownloadComment.id)).scalar() or 0,
        "community_topics": db.query(func.count(CommunityTopic.id)).filter(CommunityTopic.deleted_at.is_(None)).scalar() or 0,
        "community_posts": db.query(func.count(CommunityPost.id)).filter(CommunityPost.deleted_at.is_(None)).scalar() or 0,
        "tags": db.query(func.count(Tag.id)).scalar() or 0,
        "github_projects": db.query(func.count(GithubProject.id)).scalar() or 0,
    }
    pending = {
        "listings_pending": db.query(func.count(DownloadListing.id)).filter(DownloadListing.status == "pending").scalar() or 0,
        "feedback_open": db.query(func.count(Feedback.id)).filter(Feedback.status == "open").scalar() or 0,
        "tickets_open": db.query(func.count(SupportTicket.id)).filter(SupportTicket.status.in_(("open", "reviewing"))).scalar() or 0,
        "reports_open": db.query(func.count(ListingReport.id)).filter(ListingReport.status == "open").scalar() or 0,
        "submissions_pending": db.query(func.count(ContentSubmission.id)).filter(ContentSubmission.status == "pending").scalar() or 0,
        "github_projects_pending": db.query(func.count(GithubProject.id)).filter(GithubProject.status == "pending").scalar() or 0,
    }
    root = _frontend_root()
    try:
        usage = shutil.disk_usage(root if root.exists() else Path("/"))
        disk = {"path": str(root), "total_bytes": usage.total, "used_bytes": usage.used,
                "free_bytes": usage.free, "used_percent": round(usage.used / usage.total * 100, 1),
                "total": format_bytes(usage.total), "used": format_bytes(usage.used),
                "free": format_bytes(usage.free)}
    except OSError:
        disk = {"path": str(root), "error": "disk usage unavailable"}
    storage = {}
    for name, base in (("uploads", root / "data" / "uploads"),
                       ("downloads", root / "data" / "downloads"),
                       ("ads", root / "data" / "ads"),
                       ("quarantine", root / "quarantine")):
        storage[name] = _dir_summary(base)
    pally_user = db.query(User).filter(func.lower(User.username) == "pally").first()
    pally_tokens = []
    if pally_user is not None:
        pally_tokens = [api_tokens.payload(t) for t in api_tokens.list_for_user(db, pally_user.id)]
    last_import = db.query(ImportRun).order_by(ImportRun.id.desc()).first()
    auto_state = None
    try:
        from app.models import AppSetting
        setting = db.get(AppSetting, "auto_import_state")
        if setting and setting.value:
            raw = json.loads(setting.value)
            auto_state = {k: raw.get(k) for k in ("status", "running", "mode", "counts", "error", "finished_at")}
    except Exception:
        auto_state = None
    return {
        "counts": counts, "pending": pending, "disk": disk, "storage": storage,
        "pally": {
            "exists": pally_user is not None, "user": _user_brief(pally_user),
            "active_tokens": sum(1 for t in pally_tokens if t.get("status") == "active"),
            "tokens": pally_tokens[:5],
        },
        "last_import": ({"id": last_import.id, "source": last_import.source,
                         "finished_at": _iso(last_import.finished_at),
                         "created": last_import.created, "failed": last_import.failed}
                        if last_import else None),
        "auto_import": auto_state, "generated_at": _iso(_now()),
    }


