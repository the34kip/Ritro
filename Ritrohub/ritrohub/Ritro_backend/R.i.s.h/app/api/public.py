"""Public JSON API, RSS feed and public creator pages (release 110).

Three public, read-only surfaces built from approved listings only:

* ``GET /api/public/listings?limit=&kind=&page=`` — a small stable JSON page for tools and
  bots: id, slug, title, kind, summary, absolute URL, cover, tags, rating and dates.
* ``GET /api/rss.xml`` — RSS 2.0 of the latest 50 approved listings (also proxied at the
  site root ``/rss.xml``).
* ``GET /api/creators/{username}`` — the public creator page behind ``/creator/<username>``:
  an account's approved listings (owned or published from its submissions), its approved
  submissions and its approved GitHub projects. Never an email, a role grant or a device.

Nothing here writes to the database or exposes a non-approved listing.
"""
from __future__ import annotations

import math
import re

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models import (
    ContentSubmission,
    DownloadListing,
    GithubProject,
    User,
)
from app.services import profiles as profile_service
from app.services import pro as pro_service
from app.services import urls as site_urls
from app.services.downloads import KIND_LABELS_FA, kind_filter
from app.services.pagination import clean_page, clean_per_page
from app.services.public_cards import cards_for
from app.services.rss_feed import RSS_LIMIT, SITE_ORIGIN, build_rss

router = APIRouter(prefix="/api", tags=["public"])

PUBLIC_STATUS = "approved"
PUBLIC_MAX_PER_PAGE = 100
USERNAME_RE = re.compile(r"^[A-Za-z0-9_.-]{2,32}$")


def _iso(value) -> str | None:
    return value.isoformat() if value else None


def _absolute(path: str, origin: str = SITE_ORIGIN) -> str:
    value = str(path or "").strip()
    if not value:
        return ""
    if value.startswith("http://") or value.startswith("https://"):
        return value
    return f"{origin.rstrip('/')}/{value.lstrip('/')}"


def _public_listing(row: DownloadListing) -> dict:
    path = site_urls.listing_path(row)
    cover = (row.images or [""])[0] if row.images else ""
    ai_made = bool(getattr(row, "ai_declared", False) or getattr(row, "ai_detected", False))
    return {
        "id": row.id,
        "slug": row.slug,
        "title": row.title,
        "kind": row.kind,
        "kind_label": KIND_LABELS_FA.get(row.kind, row.kind),
        "summary": row.summary or "",
        "path": path,
        "url": _absolute(path),
        "cover": _absolute(cover) if cover else "",
        "tags": list(row.tags or []),
        "source": row.source_site_name or "",
        "rating_avg": round(float(row.rating_avg or 0), 2),
        "rating_count": int(row.rating_count or 0),
        "download_count": int(row.download_count or 0),
        "view_count": int(row.view_count or 0),
        "file_size_label": row.file_size_label or "",
        "file_format": row.file_format or "",
        "version": row.latest_version or row.version or "",
        "is_adult": bool(getattr(row, "is_adult", False)),
        "ai_made": ai_made,
        "price_toman": int(row.price_toman) if getattr(row, "price_toman", None) else None,
        "is_paid": bool(getattr(row, "price_toman", None)),
        "published_at": _iso(row.published_at),
        "last_update_at": _iso(row.last_update_at),
        "created_at": _iso(row.created_at),
    }


def _public_query(db: Session, kind: str = ""):
    query = db.query(DownloadListing).filter(DownloadListing.status == PUBLIC_STATUS)
    wanted = kind_filter(kind)
    if wanted:
        query = query.filter(DownloadListing.kind == wanted)
    return query.order_by(DownloadListing.published_at.desc().nullslast(),
                          DownloadListing.id.desc()), wanted


@router.get("/public/listings")
def public_listings(limit: int = 20, kind: str = "", page: int = 1,
                    db: Session = Depends(get_db)):
    """One simple page of approved listings, newest first."""
    per_page = clean_per_page(limit, default=20, maximum=PUBLIC_MAX_PER_PAGE)
    current = clean_page(page)
    query, wanted = _public_query(db, kind)
    total = int(query.order_by(None).with_entities(func.count(DownloadListing.id)).scalar() or 0)
    pages = max(1, math.ceil(total / per_page)) if total else 1
    current = min(current, pages)
    rows = query.offset((current - 1) * per_page).limit(per_page).all()
    return {
        "items": [_public_listing(row) for row in rows],
        "total": total,
        "page": current,
        "limit": per_page,
        "pages": pages,
        "has_next": current < pages,
        "kind": wanted,
    }


@router.get("/rss.xml")
def rss_feed(limit: int = RSS_LIMIT, kind: str = "", db: Session = Depends(get_db)):
    """RSS 2.0 of the latest approved listings (50 by default, at most 100)."""
    per_page = clean_per_page(limit, default=RSS_LIMIT, maximum=100)
    query, _wanted = _public_query(db, kind)
    rows = query.limit(per_page).all()
    xml = build_rss([_public_listing(row) for row in rows], limit=per_page)
    return Response(content=xml, media_type="application/rss+xml; charset=utf-8", headers={
        "Cache-Control": "public, max-age=900",
    })


def _github_payload(row: GithubProject) -> dict:
    return {
        "id": row.id,
        "owner_login": row.owner_login,
        "repo_name": row.repo_name,
        "full_name": f"{row.owner_login}/{row.repo_name}",
        "url": row.url,
        "description": row.description or "",
        "stars": int(row.stars or 0),
        "language": row.language or "",
        "last_release_tag": row.last_release_tag or "",
        "last_release_url": row.last_release_url or "",
        "releases_url": f"{row.url}/releases",
        "topics": list(row.topics or []),
        "created_at": _iso(row.created_at),
    }


def _creator_lookup(db: Session, needle: str) -> User | None:
    value = str(needle or "").strip().lstrip("@")
    if not value:
        return None
    by_public = (db.query(User)
                   .filter(User.public_id == value, User.is_active.is_(True)).first())
    if by_public is not None:
        return by_public
    if not USERNAME_RE.match(value):
        return None
    return (db.query(User)
              .filter(func.lower(User.username) == value.lower(), User.is_active.is_(True))
              .first())


@router.get("/creators/{username}")
def public_creator(username: str, db: Session = Depends(get_db)):
    """Public creator page: approved listings, approved submissions and GitHub projects."""
    row = _creator_lookup(db, username)
    if row is None:
        raise HTTPException(status_code=404, detail="این سازنده پیدا نشد.")

    submissions = (db.query(ContentSubmission)
                     .filter(ContentSubmission.user_id == row.id,
                             ContentSubmission.status == "approved")
                     .order_by(ContentSubmission.created_at.desc(), ContentSubmission.id.desc())
                     .limit(100).all())
    submission_listing_ids = [int(item.listing_id) for item in submissions
                              if getattr(item, "listing_id", None)]
    listing_query = db.query(DownloadListing).filter(DownloadListing.status == PUBLIC_STATUS)
    if submission_listing_ids:
        listing_query = listing_query.filter(or_(
            DownloadListing.contributor_id == row.id,
            DownloadListing.id.in_(submission_listing_ids),
        ))
    else:
        listing_query = listing_query.filter(DownloadListing.contributor_id == row.id)
    listing_rows = (listing_query
                      .order_by(DownloadListing.published_at.desc().nullslast(),
                                DownloadListing.id.desc())
                      .limit(60).all())
    listings = cards_for(db, listing_rows)

    projects = (db.query(GithubProject)
                  .filter(GithubProject.submitted_by == row.id,
                          GithubProject.status == "approved")
                  .order_by(GithubProject.stars.desc(), GithubProject.id.desc())
                  .limit(50).all())

    appearance = profile_service.public_user_appearance(getattr(row, "profile_appearance", None))
    account_is_pro = pro_service.is_pro(row)
    if not account_is_pro:
        for key in profile_service.PRO_ONLY_FIELDS:
            appearance.pop(key, None)
    avatar = appearance.get("avatar") or (row.steam_avatar_url or row.google_avatar_url or row.github_avatar_url or "")

    submission_items = [{
        "id": item.id,
        "kind": item.kind,
        "kind_label": KIND_LABELS_FA.get(item.kind, item.kind),
        "title": item.title,
        "description": item.description or "",
        "listing_id": int(item.listing_id) if getattr(item, "listing_id", None) else None,
        "created_at": _iso(item.created_at),
    } for item in submissions]

    return {
        "username": row.username,
        "public_id": row.public_id,
        "display_name": row.display_name or row.username,
        "avatar_url": str(avatar),
        "bio": appearance.get("bio") or "",
        "role": (row.role if row.role in ("owner", "admin", "content_admin") else ""),
        "is_pro": account_is_pro,
        "joined_at": _iso(row.created_at),
        "url": f"/creator/{row.username}",
        "member_url": site_urls.member_path(row.public_id),
        "listings": listings,
        "listings_count": len(listings),
        "submissions": submission_items,
        "submissions_count": len(submission_items),
        "github_projects": [_github_payload(project) for project in projects],
        "github_projects_count": len(projects),
    }
