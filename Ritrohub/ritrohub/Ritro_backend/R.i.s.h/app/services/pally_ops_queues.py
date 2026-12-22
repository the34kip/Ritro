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

# --- feedback ---------------------------------------------------------------------------

def _feedback_item(row, *, listing=None) -> dict:
    return {
        "id": row.id, "kind": row.kind, "status": row.status, "message": row.message,
        "contact": row.contact or "", "item_label": row.item_label or "",
        "page_url": row.page_url or "", "listing_id": row.listing_id,
        "listing_slug": listing.slug if listing is not None else "",
        "listing_title": listing.title if listing is not None else "",
        "user_id": row.user_id, "note": row.note or "",
        "handled_by_id": row.handled_by_id,
        "created_at": _iso(row.created_at), "updated_at": _iso(row.updated_at),
    }


def feedback_list(db, actor, params):
    from sqlalchemy import func
    from app.models import Feedback
    status = str(params.get("status") or "open").strip()
    if status not in ("open", "read", "resolved", "all", ""):
        raise OpsError("وضعیت بازخورد معتبر نیست (open/read/resolved/all).")
    limit = _int(params.get("limit"), 20, name="limit", minimum=1, maximum=100)
    query = db.query(Feedback)
    if status and status != "all":
        query = query.filter(Feedback.status == status)
    kind = str(params.get("kind") or "").strip()
    if kind:
        query = query.filter(Feedback.kind == kind)
    needle = str(params.get("q") or "").strip()[:100]
    if needle:
        like = "%" + needle.replace("%", "\\%").replace("_", "\\_") + "%"
        query = query.filter((Feedback.message.ilike(like, escape="\\"))
                             | (Feedback.contact.ilike(like, escape="\\"))
                             | (Feedback.item_label.ilike(like, escape="\\")))
    rows = query.order_by(Feedback.id.desc()).limit(limit).all()
    counts = dict(db.query(Feedback.status, func.count(Feedback.id)).group_by(Feedback.status).all())
    return {"status": status or "open", "count": len(rows),
            "counts": {str(k): int(v) for k, v in counts.items()},
            "items": [_feedback_item(row) for row in rows]}


def feedback_show(db, actor, params):
    from app.models import DownloadListing, Feedback
    feedback_id = _int(params.get("id"), name="id", minimum=1)
    row = db.get(Feedback, feedback_id) if feedback_id else None
    if row is None:
        raise OpsError("پیام بازخورد پیدا نشد.", status=404)
    listing = db.get(DownloadListing, row.listing_id) if row.listing_id else None
    return {"feedback": _feedback_item(row, listing=listing)}


def feedback_reply(db, actor, params):
    from app.models import Feedback, User
    from app.services import xp
    feedback_id = _int(params.get("id"), name="id", minimum=1)
    text = str(params.get("text") or params.get("note") or params.get("message") or "").strip()
    if not feedback_id:
        raise OpsError("شناسه بازخورد لازم است.")
    if not text:
        raise OpsError("متن پاسخ/یادداشت لازم است.")
    status = str(params.get("status") or "read").strip()
    if status not in ("open", "read", "resolved"):
        raise OpsError("وضعیت باید open، read یا resolved باشد.")
    row = db.get(Feedback, feedback_id)
    if row is None:
        raise OpsError("پیام بازخورد پیدا نشد.", status=404)
    row.note = text[:1000]
    row.status = status
    row.handled_by_id = actor.id if status in ("read", "resolved") else None
    row.updated_at = _now()
    awarded = 0
    if status in ("read", "resolved") and row.user_id:
        reporter = db.get(User, row.user_id)
        if reporter is not None:
            try:
                awarded = xp.award(db, reporter, "feedback_reviewed", "feedback", row.id)
            except Exception:
                awarded = 0
    _audit(db, actor, f"feedback.{status}", f"feedback {row.id}")
    db.commit()
    return {"ok": True, "id": row.id, "status": row.status, "note": row.note,
            "handled_by_id": row.handled_by_id, "xp_awarded": awarded}


# --- support tickets --------------------------------------------------------------------

def _ticket_brief(row, db, *, include_messages: bool = False) -> dict:
    from app.models import SupportTicketMessage, User
    owner = db.get(User, row.user_id) if row.user_id else None
    out = {
        "id": row.id, "subject": row.subject, "topic": row.topic, "status": row.status,
        "user_id": row.user_id,
        "user_name": (owner.display_name or owner.username) if owner else (row.name or ""),
        "user_email": (owner.email if owner else row.email) or "",
        "assigned_admin_id": row.assigned_admin_id,
        "created_at": _iso(row.created_at), "updated_at": _iso(row.updated_at),
        "message_preview": (row.message or "")[:240],
    }
    if include_messages:
        rows = (db.query(SupportTicketMessage)
                  .filter(SupportTicketMessage.ticket_id == row.id)
                  .order_by(SupportTicketMessage.id.asc()).all())
        out["message_count"] = len(rows)
        out["messages"] = [{
            "id": m.id, "author_id": m.author_id, "is_staff": bool(m.is_staff),
            "body": m.body, "created_at": _iso(m.created_at),
        } for m in rows]
    return out


def support_list(db, actor, params):
    from app.models import SupportTicket
    status = str(params.get("status") or "").strip()
    if status and status not in ("open", "reviewing", "resolved", "closed", "all"):
        raise OpsError("وضعیت تیکت معتبر نیست.")
    limit = _int(params.get("limit"), 30, name="limit", minimum=1, maximum=200)
    query = db.query(SupportTicket)
    if status and status != "all":
        query = query.filter(SupportTicket.status == status)
    rows = query.order_by(SupportTicket.updated_at.desc(), SupportTicket.id.desc()).limit(limit).all()
    return {"status": status or "all", "count": len(rows),
            "items": [_ticket_brief(row, db) for row in rows]}


def support_show(db, actor, params):
    from app.models import SupportTicket
    ticket_id = _int(params.get("id"), name="id", minimum=1)
    row = db.get(SupportTicket, ticket_id) if ticket_id else None
    if row is None:
        raise OpsError("تیکت پیدا نشد.", status=404)
    return {"ticket": _ticket_brief(row, db, include_messages=True)}


def support_reply(db, actor, params):
    from app.models import SupportTicket, SupportTicketMessage
    ticket_id = _int(params.get("id"), name="id", minimum=1)
    text = str(params.get("text") or params.get("message") or "").strip()
    if not ticket_id:
        raise OpsError("شناسه تیکت لازم است.")
    if len(text) < 2:
        raise OpsError("متن پاسخ خیلی کوتاه است.")
    if len(text) > 5000:
        raise OpsError("متن پاسخ بیشتر از ۵۰۰۰ کاراکتر است.")
    row = db.get(SupportTicket, ticket_id)
    if row is None:
        raise OpsError("تیکت پیدا نشد.", status=404)
    if row.assigned_admin_id is None:
        row.assigned_admin_id = actor.id
    status = str(params.get("status") or "").strip()
    if status:
        if status not in ("open", "reviewing", "resolved", "closed"):
            raise OpsError("وضعیت تیکت معتبر نیست.")
        row.status = status
    db.add(SupportTicketMessage(ticket_id=row.id, author_id=actor.id,
                                body=text[:5000], is_staff=True))
    row.updated_at = _now()
    _audit(db, actor, "support.ticket_reply", f"ticket={row.id};staff=True")
    db.commit()
    db.refresh(row)
    return {"ok": True, "ticket": _ticket_brief(row, db, include_messages=True)}


def support_status(db, actor, params):
    from app.models import SupportTicket
    ticket_id = _int(params.get("id"), name="id", minimum=1)
    status = str(params.get("status") or "").strip()
    if status not in ("open", "reviewing", "resolved", "closed"):
        raise OpsError("وضعیت تیکت باید open، reviewing، resolved یا closed باشد.")
    row = db.get(SupportTicket, ticket_id) if ticket_id else None
    if row is None:
        raise OpsError("تیکت پیدا نشد.", status=404)
    row.status = status
    if row.assigned_admin_id is None:
        row.assigned_admin_id = actor.id
    row.updated_at = _now()
    _audit(db, actor, "support.ticket_status", f"ticket={row.id};status={status}")
    db.commit()
    return {"ok": True, "ticket": _ticket_brief(row, db)}


# --- content submissions ----------------------------------------------------------------

def submissions_list(db, actor, params):
    from sqlalchemy import func
    from app.models import ContentSubmission, User
    status = str(params.get("status") or "pending").strip()
    if status not in ("pending", "approved", "rejected", "all"):
        raise OpsError("وضعیت ارسال معتبر نیست (pending/approved/rejected/all).")
    limit = _int(params.get("limit"), 20, name="limit", minimum=1, maximum=100)
    query = db.query(ContentSubmission)
    if status != "all":
        query = query.filter(ContentSubmission.status == status)
    needle = str(params.get("q") or "").strip()[:100]
    if needle:
        like = "%" + needle.replace("%", "\\%").replace("_", "\\_") + "%"
        query = query.filter((ContentSubmission.title.ilike(like, escape="\\"))
                             | (ContentSubmission.source_name.ilike(like, escape="\\")))
    rows = query.order_by(ContentSubmission.id.desc()).limit(limit).all()
    users = {u.id: u for u in db.query(User).filter(User.id.in_({r.user_id for r in rows})).all()} if rows else {}
    counts = dict(db.query(ContentSubmission.status, func.count(ContentSubmission.id))
                    .group_by(ContentSubmission.status).all())
    items = [{
        "id": row.id, "kind": row.kind, "title": row.title, "status": row.status,
        "submitter": _user_brief(users.get(row.user_id)),
        "listing_id": row.listing_id, "links_count": len(row.download_parts or []),
        "ai_declared": bool(getattr(row, "ai_declared", False)),
        "ai_detected": bool(getattr(row, "ai_detected", False)),
        "created_at": _iso(row.created_at), "reviewed_at": _iso(row.reviewed_at),
    } for row in rows]
    return {"status": status, "count": len(items),
            "counts": {str(k): int(v) for k, v in counts.items()}, "items": items}


def submissions_show(db, actor, params):
    from app.models import ContentSubmission, User
    sub_id = _int(params.get("id"), name="id", minimum=1)
    row = db.get(ContentSubmission, sub_id) if sub_id else None
    if row is None:
        raise OpsError("ارسال محتوا پیدا نشد.", status=404)
    submitter = db.get(User, row.user_id) if row.user_id else None
    return {"submission": {
        "id": row.id, "kind": row.kind, "title": row.title,
        "description": row.description or "", "status": row.status,
        "source_name": row.source_name or "", "source_url": row.source_url or "",
        "images": list(row.images or []), "download_parts": list(row.download_parts or []),
        "admin_note": row.admin_note or "", "listing_id": row.listing_id,
        "submitter": _user_brief(submitter),
        "ai_declared": bool(getattr(row, "ai_declared", False)),
        "ai_detected": bool(getattr(row, "ai_detected", False)),
        "ai_reasons": list(getattr(row, "ai_reasons", None) or []),
        "created_at": _iso(row.created_at), "reviewed_at": _iso(row.reviewed_at),
    }}


def submissions_approve(db, actor, params):
    from app.api.submissions import ApproveIn, approve_submission
    sub_id = _int(params.get("id"), name="id", minimum=1)
    note = str(params.get("note") or "").strip()[:500]
    result = _call_route(approve_submission, sub_id, ApproveIn(note=note), None, actor, db)
    return {"ok": True, "id": result.get("id"), "status": result.get("status"),
            "listing_id": result.get("listing_id"),
            "listing_url": result.get("listing_url", ""),
            "xp_awarded": result.get("xp_awarded", 0)}


def submissions_reject(db, actor, params):
    from app.api.submissions import RejectIn, reject_submission
    sub_id = _int(params.get("id"), name="id", minimum=1)
    note = str(params.get("note") or "").strip()[:500]
    if not note:
        raise OpsError("برای رد کردن، یادداشت (note) لازم است.")
    result = _call_route(reject_submission, sub_id, RejectIn(note=note), None, actor, db)
    return {"ok": True, "id": result.get("id"), "status": result.get("status"), "note": note}


# --- source registry --------------------------------------------------------------------

def sources_list(db, actor, params):
    from app.models import SourceSite
    kind = str(params.get("kind") or "").strip().lower()
    if kind and kind not in ("source", "client", "all"):
        raise OpsError("نوع منبع باید source یا client باشد.")
    limit = _int(params.get("limit"), 100, name="limit", minimum=1, maximum=500)
    query = db.query(SourceSite)
    if kind and kind != "all":
        query = query.filter(SourceSite.kind == kind)
    needle = str(params.get("q") or "").strip()[:100]
    if needle:
        like = "%" + needle.replace("%", "\\%").replace("_", "\\_") + "%"
        query = query.filter((SourceSite.name.ilike(like, escape="\\"))
                             | (SourceSite.url.ilike(like, escape="\\")))
    rows = query.order_by(SourceSite.sort_order.asc(), SourceSite.id.asc()).limit(limit).all()
    items = [{
        "id": r.id, "name": r.name, "url": r.url or "", "logo": r.logo or "",
        "kind": r.kind, "platform": r.platform or "", "sort_order": r.sort_order,
        "is_active": bool(r.is_active),
    } for r in rows]
    return {"count": len(items), "items": items}


def sources_add(db, actor, params):
    from app.api.sources import SourceIn, create_source
    name = str(params.get("name") or "").strip()
    url = str(params.get("url") or "").strip()
    if not name:
        raise OpsError("نام منبع لازم است.")
    data = SourceIn(name=name, url=url,
                    logo=str(params.get("logo") or "").strip(),
                    kind=str(params.get("kind") or "source").strip().lower(),
                    platform=str(params.get("platform") or "").strip())
    result = _call_route(create_source, data, None, actor, db)
    return {"ok": True, "source": result.get("source", {})}


def sources_toggle(db, actor, params):
    from app.models import SourceSite
    source_id = _int(params.get("id"), name="id", minimum=1)
    row = db.get(SourceSite, source_id) if source_id else None
    if row is None:
        raise OpsError("ردیف منبع پیدا نشد.", status=404)
    explicit = params.get("active")
    if explicit is not None and str(explicit).strip() != "":
        new_state = as_bool(explicit, not bool(row.is_active))
    else:
        new_state = not bool(row.is_active)
    row.is_active = new_state
    row.updated_at = _now()
    _audit(db, actor, f"{row.kind}.toggled", f"registry row {row.id}; active={int(new_state)}")
    db.commit()
    return {"ok": True, "id": row.id, "name": row.name, "kind": row.kind,
            "is_active": bool(row.is_active)}


