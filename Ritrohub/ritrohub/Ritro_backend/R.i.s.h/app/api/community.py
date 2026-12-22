"""The small in-site community («انجمن سایت»): categories, topics, replies, author cards.

Text only and no file storage. Bodies are stored as their cleaned original and rendered
through app/services/community_text.py (the same آپارات/یوتیوب whitelist and non-provider
stripping as comments, plus safe image URLs). Signed-in writes use the shared comment
anti-spam rules; admins pin, lock and delete from /admin/community.
"""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import current_user, optional_user, require_scope, token_user
from app.db.session import get_db
from app.models import CommunityCategory, CommunityPost, CommunityTopic, User
from app.services import community as community_service
from app.services import comment_guard
from app.services import xp
from app.services.accounts import audit
from app.services.community_text import IMAGE_FAILED_FA, sanitize_community_body
from app.services.pagination import paginate
from app.services.roles import CONTENT_ROLES, has_capability

router = APIRouter(prefix="/api", tags=["community"])

SEED_CATEGORIES = (
    ("talk", "گفت‌وگوی بازی‌ها", "دربارهٔ بازی‌ها، تجربه‌ها و پیشنهادها حرف بزنیم."),
    ("help", "کمک و پرسش", "هر سؤالی دربارهٔ دانلود، نصب یا اجرا داری این‌جا بپرس."),
    ("mods", "مود و فارسی‌ساز", "مود‌ها، فارسی‌سازها و سازگاری‌شان."),
    ("news", "اخبار ریترو", "تازه‌های سایت و تغییرات مهم."),
)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(value) -> str | None:
    return value.isoformat() if value else None


def _is_staff(user: User | None) -> bool:
    return bool(user and user.role in CONTENT_ROLES)


class TopicIn(BaseModel):
    title: str = ""
    body: str = ""
    website: str = ""
    form_token: str = ""


class ReplyIn(BaseModel):
    body: str = ""
    website: str = ""
    form_token: str = ""


class AdminTopicIn(BaseModel):
    pinned: bool | None = None
    locked: bool | None = None
    deleted: bool | None = None


class AdminPostIn(BaseModel):
    deleted: bool | None = None


# --- payload builders ---

def _category_payload(row: CommunityCategory, *, topics: int = 0, posts: int = 0,
                      last_activity_at=None) -> dict:
    return {
        "id": row.id,
        "slug": row.slug,
        "title": row.title,
        "description": row.description or "",
        "sort": int(row.sort or 0),
        "topic_count": int(topics or 0),
        "post_count": int(posts or 0),
        "last_activity_at": _iso(last_activity_at),
    }


def _render(raw_body: str, *, staff: bool) -> dict:
    shown = sanitize_community_body(raw_body)
    video = shown["video"]
    payload = {
        "body": shown["text"],
        "images": shown["images"],
        "video": video.as_dict() if video else None,
        "image_failed_text": IMAGE_FAILED_FA,
    }
    if staff:
        payload["body_raw"] = raw_body
        payload["video_removed"] = int(shown["removed"] or 0)
    return payload


def _topic_payload(topic: CommunityTopic, card: dict | None, *, staff: bool,
                   include_body: bool = True, category_slug: str = "") -> dict:
    payload = {
        "id": topic.id,
        "title": topic.title,
        "slug": topic.slug,
        "category_id": topic.category_id,
        "category_slug": category_slug,
        "pinned": bool(topic.pinned),
        "locked": bool(topic.locked),
        "reply_count": int(topic.reply_count or 0),
        "last_activity_at": _iso(topic.last_activity_at),
        "created_at": _iso(topic.created_at),
        "author": card,
        "url": f"/community/topic/{topic.id}",
        "deleted": bool(topic.deleted_at),
    }
    if include_body:
        payload.update(_render(topic.body, staff=staff))
    return payload


def _post_payload(post: CommunityPost, card: dict | None, *, staff: bool) -> dict:
    payload = {
        "id": post.id,
        "topic_id": post.topic_id,
        "created_at": _iso(post.created_at),
        "edited_at": _iso(post.edited_at),
        "author": card,
        "deleted": bool(post.deleted_at),
    }
    payload.update(_render(post.body, staff=staff))
    return payload


def _cards_for_topics(db: Session, topics: list[CommunityTopic]) -> dict[int, dict]:
    return community_service.author_cards(db, {topic.author_user_id for topic in topics})


def _require_cap(user: User, capability: str, db: Session) -> None:
    if not has_capability(user, capability, db):
        raise HTTPException(status_code=403,
                            detail="این دسترسی برای حساب تو خاموشه؛ از مالک بخواه از «فضای مالک» روشنش کنه.")


# --- public routes ---

@router.get("/community")
def community_home(user: User | None = Depends(optional_user), db: Session = Depends(get_db)):
    """The categories with their topic/post counts and newest activity."""
    categories = (db.query(CommunityCategory)
                    .order_by(CommunityCategory.sort.asc(), CommunityCategory.id.asc()).all())
    topic_counts = dict(
        db.query(CommunityTopic.category_id, func.count(CommunityTopic.id))
          .filter(CommunityTopic.deleted_at.is_(None))
          .group_by(CommunityTopic.category_id).all())
    last_activity = dict(
        db.query(CommunityTopic.category_id, func.max(CommunityTopic.last_activity_at))
          .filter(CommunityTopic.deleted_at.is_(None))
          .group_by(CommunityTopic.category_id).all())
    post_counts = dict(
        db.query(CommunityTopic.category_id, func.count(CommunityPost.id))
          .join(CommunityTopic, CommunityTopic.id == CommunityPost.topic_id)
          .filter(CommunityTopic.deleted_at.is_(None), CommunityPost.deleted_at.is_(None))
          .group_by(CommunityTopic.category_id).all())
    return {
        "categories": [
            _category_payload(row, topics=topic_counts.get(row.id, 0),
                              posts=post_counts.get(row.id, 0),
                              last_activity_at=last_activity.get(row.id))
            for row in categories
        ],
        "form_token": comment_guard.issue_form_token(),
        "signed_in": bool(user),
    }


@router.get("/community/topic/{topic_id}")
def community_topic(topic_id: int, user: User | None = Depends(optional_user),
                    db: Session = Depends(get_db)):
    """One topic with its visible replies and author cards; staff also get the raw body."""
    topic = db.get(CommunityTopic, topic_id)
    if not topic or topic.deleted_at is not None:
        raise HTTPException(status_code=404, detail="این موضوع پیدا نشد.")
    category = db.get(CommunityCategory, topic.category_id)
    posts = (db.query(CommunityPost)
               .filter(CommunityPost.topic_id == topic.id,
                       CommunityPost.deleted_at.is_(None))
               .order_by(CommunityPost.created_at.asc(), CommunityPost.id.asc())
               .limit(300).all())
    ids = {topic.author_user_id} | {post.author_user_id for post in posts}
    cards = community_service.author_cards(db, ids)
    staff = _is_staff(user)
    return {
        "topic": _topic_payload(topic, cards.get(topic.author_user_id), staff=staff,
                                category_slug=category.slug if category else ""),
        "category": _category_payload(category, last_activity_at=topic.last_activity_at)
        if category else None,
        "posts": [_post_payload(post, cards.get(post.author_user_id), staff=staff)
                  for post in posts],
        "count": len(posts),
        "form_token": comment_guard.issue_form_token(),
        "signed_in": bool(user),
        "can_moderate": bool(user and user.role in CONTENT_ROLES),
    }


@router.post("/community/topic/{topic_id}/reply", status_code=201)
def community_reply(topic_id: int, data: ReplyIn, request: Request,
                    user: User = Depends(token_user), db: Session = Depends(get_db)):
    """Add a reply. Signed-in only (cookie or Bearer, scope comment) and never on a locked topic."""
    require_scope(request, "comment")
    topic = db.get(CommunityTopic, topic_id)
    if not topic or topic.deleted_at is not None:
        raise HTTPException(status_code=404, detail="این موضوع پیدا نشد.")
    if bool(topic.locked):
        raise HTTPException(status_code=403, detail=community_service.LOCKED_MESSAGE)
    body = community_service.guard_reply(db, request, user, data.body,
                                         data.form_token, data.website)
    post = CommunityPost(topic_id=topic.id, author_user_id=user.id, body=body)
    db.add(post)
    db.flush()
    visible = (db.query(func.count(CommunityPost.id))
                 .filter(CommunityPost.topic_id == topic.id,
                         CommunityPost.deleted_at.is_(None)).scalar() or 0)
    topic.reply_count = int(visible)
    topic.last_activity_at = _now()
    awarded = xp.award(db, user, "community_reply", "post", post.id)
    audit(db, user.id, "community.replied", request, f"topic {topic.id}")
    db.commit()
    return {"id": post.id, "topic_id": topic.id, "message": "پاسخ ثبت شد.",
            "xp_awarded": awarded}


@router.get("/community/{category_slug}")
def community_category(category_slug: str, page: int = 1, per_page: int = 20,
                       user: User | None = Depends(optional_user),
                       db: Session = Depends(get_db)):
    """Topics of one category, paged, pinned first and newest activity next."""
    category = db.query(CommunityCategory).filter(CommunityCategory.slug == category_slug).first()
    if not category:
        raise HTTPException(status_code=404, detail="این بخش انجمن پیدا نشد.")
    query = (db.query(CommunityTopic)
               .filter(CommunityTopic.category_id == category.id,
                       CommunityTopic.deleted_at.is_(None))
               .order_by(CommunityTopic.pinned.desc(),
                         CommunityTopic.last_activity_at.desc(),
                         CommunityTopic.id.desc()))
    rows, meta = paginate(query, page, per_page)
    cards = _cards_for_topics(db, rows)
    staff = _is_staff(user)
    items = []
    for topic in rows:
        shown = sanitize_community_body(topic.body)
        excerpt = shown["text"]
        if len(excerpt) > 160:
            excerpt = excerpt[:160].rstrip() + "…"
        payload = _topic_payload(topic, cards.get(topic.author_user_id), staff=staff,
                                 include_body=False, category_slug=category.slug)
        payload["excerpt"] = excerpt
        payload["has_video"] = bool(shown["video"])
        payload["image_count"] = len(shown["images"])
        items.append(payload)
    total_topics = (db.query(func.count(CommunityTopic.id))
                      .filter(CommunityTopic.category_id == category.id,
                              CommunityTopic.deleted_at.is_(None)).scalar() or 0)
    return {
        "category": _category_payload(category, topics=total_topics),
        "items": items,
        "form_token": comment_guard.issue_form_token(),
        "signed_in": bool(user),
        **meta,
    }


@router.post("/community/{category_slug}/topics", status_code=201)
def community_create_topic(category_slug: str, data: TopicIn, request: Request,
                           user: User = Depends(token_user), db: Session = Depends(get_db)):
    """Start a topic in a fixed category. Signed-in only, cookie or Bearer with comment scope."""
    require_scope(request, "comment")
    category = db.query(CommunityCategory).filter(CommunityCategory.slug == category_slug).first()
    if not category:
        raise HTTPException(status_code=404, detail="این بخش انجمن پیدا نشد.")
    title, body = community_service.guard_topic(db, request, user, data.title, data.body,
                                                data.form_token, data.website)
    slug = community_service.make_unique_slug(db, title)
    topic = CommunityTopic(category_id=category.id, author_user_id=user.id, title=title,
                           slug=slug, body=body, last_activity_at=_now())
    db.add(topic)
    db.flush()
    awarded = xp.award(db, user, "community_topic", "topic", topic.id)
    audit(db, user.id, "community.topic_created", request, f"category {category.slug} topic {topic.id}")
    db.commit()
    return {"id": topic.id, "slug": topic.slug, "url": f"/community/topic/{topic.id}",
            "message": "موضوع ثبت شد.", "xp_awarded": awarded}


# --- administrator moderation (/admin/community) ---

@router.get("/admin/community")
def admin_community(page: int = 1, per_page: int = 30, status: str = "all",
                    actor: User = Depends(current_user), db: Session = Depends(get_db)):
    """Simple moderation list: every topic with its replies, flags and author."""
    _require_cap(actor, "edit_comments", db)
    query = db.query(CommunityTopic)
    if status == "open":
        query = query.filter(CommunityTopic.deleted_at.is_(None))
    elif status == "deleted":
        query = query.filter(CommunityTopic.deleted_at.isnot(None))
    rows, meta = paginate(query.order_by(CommunityTopic.last_activity_at.desc(),
                                         CommunityTopic.id.desc()), page, per_page)
    cards = _cards_for_topics(db, rows)
    post_rows = (db.query(CommunityPost)
                   .filter(CommunityPost.topic_id.in_([row.id for row in rows]))
                   .order_by(CommunityPost.created_at.asc(), CommunityPost.id.asc()).all()
                   if rows else [])
    posts_by_topic: dict[int, list[CommunityPost]] = {}
    for post in post_rows:
        posts_by_topic.setdefault(post.topic_id, []).append(post)
    post_cards = community_service.author_cards(db, {post.author_user_id for post in post_rows})
    categories = {row.id: row for row in db.query(CommunityCategory).all()}
    counts = {
        "total": db.query(func.count(CommunityTopic.id)).scalar() or 0,
        "open": db.query(func.count(CommunityTopic.id)).filter(CommunityTopic.deleted_at.is_(None)).scalar() or 0,
        "deleted": db.query(func.count(CommunityTopic.id)).filter(CommunityTopic.deleted_at.isnot(None)).scalar() or 0,
        "pinned": db.query(func.count(CommunityTopic.id)).filter(CommunityTopic.pinned.is_(True)).scalar() or 0,
        "locked": db.query(func.count(CommunityTopic.id)).filter(CommunityTopic.locked.is_(True)).scalar() or 0,
        "posts": db.query(func.count(CommunityPost.id)).scalar() or 0,
    }
    items = []
    for topic in rows:
        category = categories.get(topic.category_id)
        payload = _topic_payload(topic, cards.get(topic.author_user_id), staff=True,
                                 category_slug=category.slug if category else "")
        payload["category_title"] = category.title if category else ""
        payload["posts"] = [
            _post_payload(post, post_cards.get(post.author_user_id), staff=True)
            for post in posts_by_topic.get(topic.id, [])
        ]
        items.append(payload)
    return {"items": items, "counts": counts, **meta}


@router.patch("/admin/community/topics/{topic_id}")
def admin_update_topic(topic_id: int, data: AdminTopicIn, request: Request,
                       actor: User = Depends(current_user), db: Session = Depends(get_db)):
    """Pin, lock, delete — or restore — one topic. Each flag has its own capability."""
    topic = db.get(CommunityTopic, topic_id)
    if not topic:
        raise HTTPException(status_code=404, detail="این موضوع پیدا نشد.")
    if data.pinned is not None or data.locked is not None:
        _require_cap(actor, "pin_comments", db)
    if data.deleted is not None:
        _require_cap(actor, "edit_comments", db)
    if data.pinned is not None:
        topic.pinned = bool(data.pinned)
    if data.locked is not None:
        topic.locked = bool(data.locked)
    if data.deleted is not None:
        topic.deleted_at = _now() if data.deleted else None
    audit(db, actor.id, "admin.community_topic", request,
          f"topic {topic.id} pinned={bool(topic.pinned)} locked={bool(topic.locked)} deleted={bool(topic.deleted_at)}")
    db.commit()
    return {"ok": True, "id": topic.id, "pinned": bool(topic.pinned),
            "locked": bool(topic.locked), "deleted": bool(topic.deleted_at)}


@router.patch("/admin/community/posts/{post_id}")
def admin_update_post(post_id: int, data: AdminPostIn, request: Request,
                      actor: User = Depends(current_user), db: Session = Depends(get_db)):
    """Delete or restore one reply and keep the topic's reply count honest."""
    _require_cap(actor, "edit_comments", db)
    post = db.get(CommunityPost, post_id)
    if not post:
        raise HTTPException(status_code=404, detail="این پاسخ پیدا نشد.")
    if data.deleted is not None:
        post.deleted_at = _now() if data.deleted else None
        visible = (db.query(func.count(CommunityPost.id))
                     .filter(CommunityPost.topic_id == post.topic_id,
                             CommunityPost.deleted_at.is_(None)).scalar() or 0)
        topic = db.get(CommunityTopic, post.topic_id)
        if topic:
            topic.reply_count = int(visible)
    audit(db, actor.id, "admin.community_post", request,
          f"post {post.id} deleted={bool(post.deleted_at)}")
    db.commit()
    return {"ok": True, "id": post.id, "deleted": bool(post.deleted_at)}
