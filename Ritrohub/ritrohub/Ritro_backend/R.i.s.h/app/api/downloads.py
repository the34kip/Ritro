"""Public downloads directory and the homepage discovery feed.

Anyone can browse approved listings; a signed-in account can comment, rate a listing 1–5
stars, open a listing (which counts a view) and save it to its library. Publishing is
staff work: member submissions were removed in R1-lite13, so there is no «send a link and
wait for review» path any more — content admins, admins and the owner publish and edit
through the panel, and only staff can see a listing that is not approved.

A listing carries several registry source sites (1..6), several client/platform logos
(0..6) and its editions and DLCs, each with its own parts and archive password. The
listing's own version/parts/password stay the default edition, so a listing saved before
any of this still renders exactly as it did.
"""
import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import RedirectResponse
from sqlalchemy import String, Text, case, cast, func, or_
from sqlalchemy.orm import Session

from app.api.deps import current_user, field_error, optional_token_user, optional_user, require_scope, token_user
from app.core.config import settings
from app.core.rate_limit import limiter
from app.db.session import get_db
from app.models import (
    AuditLog,
    CommentStar,
    Company,
    DownloadComment,
    DownloadListing,
    Feedback,
    ListingClient,
    ListingEdition,
    ListingFavourite,
    ListingPatch,
    ListingRating,
    ListingReport,
    ListingSource,
    ListingView,
    SourceSite,
    TelegramOutbox,
    User,
)
from app.schemas.downloads import (
    AIDeclaredIn,
    AIScanIn,
    AdultFlagIn,
    AdultScanIn,
    DownloadAdminUpdateIn,
    DownloadCommentIn,
    DownloadModerationIn,
    DownloadPublishIn,
    EditionCreateIn,
    EditionReorderIn,
    EditionUpdateIn,
    ListingPatchIn,
    ListingPatchUpdateIn,
    RatingIn,
)
from app.services import adult as adult_service
from app.services import ai_check as ai_service
from app.services.accounts import audit
from app.services.downloads import (
    KIND_LABELS_FA,
    DownloadValidationError,
    is_suspicious_host,
    kind_filter,
    related_ids,
    tag_key,
    unique_slug,
    validate_listing_payload,
)
from app.services import editions as edition_service
from app.services import source_promo as source_promo_service
from app.services import ratings as rating_service
from app.services import patches as patch_service
from app.services import comment_guard, comment_lifecycle
from app.services import companies as company_service
from app.services import telegram_channel
from app.services import game_links
from app.services import image_mirror
from app.services import download_gate
from app.services import pro as pro_service
from app.services import profiles as profile_service
from app.services import groups as group_service
from app.services import steam_stats as steam_stats_service
from app.services import steam_sync as steam_sync_service
from app.services import achievements as achievement_service
from app.services import webp_media
from app.services import visits as visits_service
from app.services import gate_block
from app.services import xp
from app.services.sessions import request_device_id
from app.services.video import PROVIDER_LABELS, sanitize_comment
from app.services.community_text import IMAGE_FAILED_FA
from app.services.feed import build_feed
from app.services.pagination import DEFAULT_PER_PAGE, paginate
from app.services.roles import CAPABILITY_DENIED_FA, CONTENT_ROLES, has_capability, is_admin, is_content
from app.services.sources import (
    KIND_CLIENT,
    KIND_SOURCE,
    MAX_LISTING_CLIENTS,
    MAX_LISTING_SOURCES,
    check_registry_ids,
    clients_lists,
    listing_clients,
    listing_sources,
    resolve,
    set_links,
    sources_lists,
    source_map,
)
from app.services import sharecards
from app.services import urls as site_urls
from app.services.directory_filters import matches_platform, matches_size, parse_directory_filters
from app.services.public_cards import cards_for
from app.services.recommend import rank_similar
from app.services.tags import recount_tags, register_tags, tag_slug, dedupe_tags

router = APIRouter(prefix="/api", tags=["downloads"])
share_router = APIRouter(tags=["share"])
log = logging.getLogger("ritro.downloads")

PUBLIC_STATUS = "approved"
STAFF_ROLES = CONTENT_ROLES
PUBLISH_STATUSES = {"pending", "approved"}
SORTS = {"newest", "oldest", "updated", "popular", "downloads", "title", "rating"}
MOD_KINDS = ("mod", "localization")
GAME_KINDS = ("game", "featured")
TAG_SCAN_LIMIT = 600
# Release 101: images are smaller — 1 MB each, cover 512 px, gallery/background 1280 px,
# WebP quality 70 (see app.services.webp_media).
MAX_IMAGE_BYTES = 1 * 1024 * 1024
MAX_IMAGE_PIXELS = 16_000_000
MAX_PATCHES_PER_LISTING = 20
# How many of an account's saved listings the public profile shows (the total is kept).
MEMBER_FAVOURITES_LIMIT = 24


def _iso(value) -> str | None:
    return value.isoformat() if value else None


def _company_of(row: DownloadListing) -> dict | None:
    """The linked registry company, else the first legacy JSON company as a link-shaped dict."""
    linked = getattr(row, "company", None)
    if linked is not None:
        return company_service.public_company(linked)
    for item in (getattr(row, "companies", None) or []):
        if isinstance(item, dict) and str(item.get("name") or "").strip():
            name = str(item["name"]).strip()
            slug = company_service.company_slug(name)
            return {"id": None, "slug": slug, "name": name, "name_en": "",
                    "logo": str(item.get("logo") or ""), "url": "",
                    "url_path": f"/company/{slug}"}
    return None


def _company_map(db: Session, rows: list[DownloadListing]) -> dict[int, dict | None]:
    """listing id -> company payload for a whole page, without one query per card."""
    ids = {int(row.company_id) for row in rows if getattr(row, "company_id", None)}
    registry = ({c.id: c for c in db.query(Company).filter(Company.id.in_(ids)).all()}
                if ids else {})
    out: dict[int, dict | None] = {}
    for row in rows:
        linked = registry.get(int(row.company_id)) if getattr(row, "company_id", None) else None
        out[row.id] = company_service.public_company(linked) if linked else _company_of(row)
    return out


def _publisher(row: DownloadListing) -> str:
    """The publisher line under the title: the first company, uppercased («VALVE»).

    The mock the owner drew puts a small-caps publisher name right under the Latin title.
    The listing's first company is the honest source of it; no company means no line.
    """
    for company in (row.companies or []):
        name = str((company or {}).get("name") or "").strip() if isinstance(company, dict) else ""
        if name:
            return name.upper()[:80]
    return ""


def _is_staff(user: User | None) -> bool:
    return bool(user and user.role in STAFF_ROLES)


def _can_publish(user: User, db: Session | None = None) -> bool:
    """Publishing/editing: staff with ``publish_listings``, or an approved upload group.

    Release 79: uploads are no longer open. A regular account must be a member of an
    approved group (registered in /upload and approved by an admin) before it may
    publish or upload an image here; staff keep their capability.
    """
    if has_capability(user, "publish_listings", db):
        return True
    if db is None:
        return False
    return group_service.can_upload(user, db)


SIGN_IN_MESSAGE = "برای ستاره دادن و نظر نوشتن یه ورود کوچیک لازمه."


def _signed_in(request: Request, response: Response, db: Session = Depends(get_db)) -> User:
    """The account behind this request, or a Persian 401.

    Rating and commenting both ask this on the server, not only by hiding the form: a
    guest who posts to the address directly gets the same refusal.
    """
    user = optional_token_user(request, response, db)
    if user is None:
        raise HTTPException(status_code=401, detail=SIGN_IN_MESSAGE)
    return user


def _paid_fields(row: DownloadListing, source_url: str = "", fallback_url: str = "") -> dict:
    """Release 117: price fields for a listing's public payload.

    price_toman is None for a free listing; a positive number marks it as paid and
    buy_url points at the source site's product page where the visitor buys it.
    """
    try:
        price = int(getattr(row, "price_toman", None) or 0)
    except (TypeError, ValueError):
        price = 0
    if price <= 0:
        return {"price_toman": None, "is_paid": False, "buy_url": ""}
    buy = str(source_url or "").strip() or str(fallback_url or "").strip()
    return {"price_toman": price, "is_paid": True, "buy_url": buy}


def _payload(row: DownloadListing, *, include_private: bool = False, full: bool = True,
             registry: dict | None = None, favourite: bool = False, my_rating: int = 0,
             sources: list | None = None, clients: list | None = None,
             summary: dict | None = None, editions: list | None = None,
             related_game: dict | None = None, company: dict | None = None) -> dict:
    """One listing as the API hands it out.

    ``sources`` and ``clients`` are the resolved registry rows when the caller already
    fetched them for a whole page, and ``summary`` is the editions summary a card draws —
    so twelve cards still cost one query for editions, not twelve. A single-row endpoint
    leaves them out, which is exactly what a listing with none of these looks like.

    ``editions`` (with their parts) is drawn on the detail page only: a card needs the
    platforms and the DLC count, never the links.
    """
    registry = registry if registry is not None else {}
    source = resolve(row, registry)
    summary = summary or {}
    # Release 77: a part hosted by this site (under /data/downloads/) never leaves the API
    # as a raw address on a public payload; staff payloads (include_private) keep it so the
    # edit form can read it back. External links stay as they are.
    raw_first_part = (((row.download_parts or [{}])[0] or {}).get("url", "")
                      if row.download_parts else str(summary.get("first_part_url") or ""))
    if include_private:
        first_part_url, first_part_hosted = raw_first_part, False
    else:
        first_part_url, first_part_hosted = download_gate.public_first_part(raw_first_part)
    # Registry links first; a listing saved before the registry still reports its stored
    # source as a one-item list, so every consumer (cards, page, panel) sees sources.
    source_list = list(sources or [])
    if not source_list and source["source_site_name"]:
        source_list = [{
            "id": source["source_id"] or 0,
            "name": source["source_site_name"],
            "url": source["source_site_url"],
            "logo": source["source_site_logo"],
            "kind": "source",
            "platform": "",
        }]
    out = {
        "id": row.id,
        "slug": row.slug,
        # The canonical address the owner asked for: /<title-slug>/<Kind>/<id>, plus the
        # social card of this listing. Python builds both, the site only copies them.
        "url": site_urls.listing_path(row),
        "updates_url": site_urls.updates_path(row),
        "share_image": site_urls.share_path(row.id),
        "title": row.title,
        "kind": row.kind,
        "kind_label": KIND_LABELS_FA.get(row.kind, row.kind),
        # The explicit mod -> game relation and the small game block cards draw under the
        # mod's cover («این ماد برای بازیِ … است»), or null when there is none.
        "game_listing_id": int(row.game_listing_id) if getattr(row, "game_listing_id", None) else None,
        "related_game": related_game,
        "summary": row.summary,
        "description": row.description,
        # Every source site of this listing, resolved from the registry in display order.
        # «از P30Day، گیم‌بانانا» on a card, one small logo+name pair each on the page.
        "sources": source_list,
        # The client/platform logos under the cover, resolved the same way.
        "clients": list(clients or []),
        # Which platforms have an edition, how many editions and DLCs there are: the pills
        # next to the logo and the «+۲ DLC» badge read these and nothing else.
        "platforms": [str(value) for value in (summary.get("platforms") or [])],
        "editions_count": int(summary.get("editions_count") or 0),
        "dlc_count": int(summary.get("dlc_count") or 0),
        # The one legacy source, kept for an old card and for a listing nobody re-saved:
        # it is the first registry source when there is one, else the stored text.
        "source_id": source["source_id"],
        "source_site_name": source["source_site_name"],
        "source_site_url": source["source_site_url"],
        "source_site_logo": source["source_site_logo"],
        "source_from_registry": source["source_from_registry"],
        "images": list(row.images or []),
        # Release 108: tagged gallery media (image orientation + external trailer links).
        "gallery_media": list(getattr(row, "gallery_media", None) or []),
        "cover": (row.images or [""])[0] if row.images else "",
        "tags": dedupe_tags(row.tags or []),
        # Each tag with its registry slug, so a chip links to /tags/<slug> without the
        # frontend having to re-implement the slug rule.
        "tag_links": [{"name": str(name), "slug": tag_slug(str(name))} for name in dedupe_tags(row.tags or []) if name is not None],
        "file_size_label": row.file_size_label,
        # One metadata line on the card and the page head: «RAR · ۲۶ مگابایت».
        "file_format": row.file_format or "",
        "contributor_name": row.contributor_name,
        # The publisher line under the title (first company, uppercased) and the version the
        # publisher typed. Both are strings; an empty one means the line is not drawn.
        "publisher": _publisher(row),
        "company": company if company is not None else _company_of(row),
        "company_id": int(row.company_id) if getattr(row, "company_id", None) else None,
        "version": row.version or "",
        "latest_version": row.latest_version or row.version or "",
        # The listing's video (آپارات یا یوتیوب): the typed address, its provider and the
        # embed address built on the server. Empty strings mean there is no video.
        "video_url": row.video_url or "",
        "video_provider": row.video_provider or "",
        "video_provider_label": PROVIDER_LABELS.get(row.video_provider or "", ""),
        "video_embed": row.video_embed or "",
        # Patch notes («اخبار و تغییرات») as a summary: how many entries and the date of the
        # newest, so a card shows «+N تغییر» / «آخرین تغییر» without asking again.
        "patch_count": int(row.patch_count or 0),
        "last_update_at": _iso(row.last_update_at),
        "status": row.status,
        "download_count": row.download_count or 0,
        "view_count": row.view_count or 0,
        # The star rating, as a number: the average of every 1–5 vote and how many there are.
        # my_rating is this account's own vote, 0 when it has not rated the listing.
        "rating_avg": round(float(row.rating_avg or 0), 2),
        "rating_count": int(row.rating_count or 0),
        "my_rating": int(my_rating or 0),
        # Release 102: 18+ flag. The card draws a blurred placeholder and «محتوای +۱۸»
        # badge for it until the visitor turns adult display on in account settings.
        "is_adult": bool(getattr(row, "is_adult", False)),
        # Release 108: «ساخته شده با هوش مصنوعی» — declared by the uploader or found by
        # the automatic check; the card and the listing page draw the corner badge.
        **ai_service.public_ai_fields(row),
        # Release 117: a paid listing keeps its page but sells on the source site: the badge
        # shows «پولی — N تومان» and buy_url opens the source product page.
        **_paid_fields(row, source["source_site_url"], raw_first_part),
        # Saved to the library (محبوب‌ها) — a separate action from the star rating.
        "favourite": favourite,
        "in_library": favourite,
        # The first numbered part's external address, for a list card that links straight to
        # an external source. Empty for a site-hosted part (first_part_hosted true), which
        # goes through POST /api/downloads/<slug>/request and a signed token instead. A
        # listing whose links live only inside its editions falls back to the first edition.
        "first_part_url": first_part_url,
        "first_part_hosted": first_part_hosted,
        "parts_count": len(row.download_parts or []) or int(summary.get("parts_count") or 0),
        "created_at": _iso(row.created_at),
        "published_at": _iso(row.published_at),
    }
    if full:
        public_editions = list(editions or [])
        if not include_private:
            public_editions = [
                {**item, "download_parts": download_gate.public_parts(item.get("download_parts"))}
                if isinstance(item, dict) else item
                for item in public_editions
            ]
        # Public Steam App ID: the listing page keys its Steam hero, logotype and
        # Open Graph cover off it for every visitor, not only staff.
        out["steam_appid"] = int(row.steam_appid) if getattr(row, "steam_appid", None) else None
        out.update({
            "body": row.body,
            "requirements_min": row.requirements_min,
            "requirements_recommended": row.requirements_recommended,
            "companies": list(row.companies or []),
            "download_parts": (list(row.download_parts or []) if include_private
                               else download_gate.public_parts(row.download_parts)),
            "archive_password": row.archive_password,
            # The editions and DLCs with their own parts: the detail page's picker.
            "editions": public_editions,
            # Release 78: the Pro-only look of this listing page; an empty object means
            # the page renders exactly as before.
            "pro_appearance": pro_service.public_appearance(getattr(row, "pro_appearance", None)),
        })
    if include_private:
        out["tags_pending"] = list(row.tags_pending or [])
        out["moderation_note"] = row.moderation_note
        out["pinned_related"] = list(row.pinned_related or [])
        # The Steam App ID the listing was imported from (release 68); NULL when none.
        out["steam_appid"] = int(row.steam_appid) if getattr(row, "steam_appid", None) else None
        # Release 102: how the 18+ flag was decided (heuristic or staff) and the latest score.
        out["adult_source"] = str(getattr(row, "adult_source", "") or "")
        out["adult_score"] = round(float(getattr(row, "adult_score", 0) or 0), 4)
        out["adult_checked_at"] = _iso(getattr(row, "adult_checked_at", None))
        # Release 108: why the checker flagged this listing (codes + Persian labels).
        out["ai_reasons"] = list(getattr(row, "ai_reasons", None) or [])
        out["ai_checked_at"] = _iso(getattr(row, "ai_checked_at", None))
    return out



def _approval_problem(db: Session, row: DownloadListing) -> str | None:
    """Why this listing may not go public yet, or None.

    A listing is publishable when it has at least one download link — its own or one of an
    edition — and at least one source site, from the registry or from its own stored text.
    """
    editions = edition_service.list_for(db, row.id) if row.id else []
    has_parts = bool(row.download_parts) or any(bool(item.download_parts) for item in editions)
    if not has_parts:
        return "برای انتشار، حداقل یک لینک دانلود لازم است."
    linked = (db.query(ListingSource.id)
                .filter(ListingSource.listing_id == row.id).first() is not None) if row.id else False
    if not linked and not (row.source_site_name or "").strip():
        return "برای انتشار، حداقل یک سایت منبع لازم است."
    return None


def _apply_lists(db: Session, clean: dict, *, source_ids, client_ids) -> tuple[list, list]:
    """Resolve the picked registry ids to rows of the right kind.

    Refuses an id that does not exist, a client picked as a source (or the other way
    round), and more than six of either — with a message the panel can show. The first
    source is also copied into the legacy single-source fields, so an old card and the
    fallback path still see one sensible source.
    """
    sources = check_registry_ids(db, source_ids, kind=KIND_SOURCE, limit=MAX_LISTING_SOURCES,
                                 field="source_ids") if source_ids is not None else []
    clients = check_registry_ids(db, client_ids, kind=KIND_CLIENT, limit=MAX_LISTING_CLIENTS,
                                 field="client_ids") if client_ids is not None else []
    if sources:
        clean["source_id"] = sources[0].id
        clean["source_site_name"] = sources[0].name
        clean["source_site_url"] = sources[0].url or ""
        clean["source_site_logo"] = sources[0].logo or ""
    return sources, clients



def _apply_tags(db: Session, clean: dict, actor: User) -> dict:
    """Keep the tag registry in step with a listing's tags.

    Staff and trusted accounts add new tags already approved; a regular contributor's
    brand-new tags are stored as pending on the listing and stay out of the public index
    until staff approve them. Existing tags always keep their registry spelling.
    """
    auto = _is_staff(actor)
    public, pending = register_tags(db, clean.get("tags") or [], created_by=actor.id, auto_approve=auto)
    clean["tags"] = public
    clean["tags_pending"] = pending
    return clean


def _favourite_ids(db: Session, user: User | None, listing_ids: list[int]) -> set[int]:
    if user is None or not listing_ids:
        return set()
    rows = (db.query(ListingFavourite.listing_id)
              .filter(ListingFavourite.user_id == user.id, ListingFavourite.listing_id.in_(listing_ids))
              .all())
    return {int(pid) for (pid,) in rows}


def _record_view(db: Session, user_id: int, listing_id: int) -> None:
    now = datetime.now(timezone.utc)
    view = db.get(ListingView, {"user_id": user_id, "listing_id": listing_id})
    if view is None:
        db.add(ListingView(user_id=user_id, listing_id=listing_id, created_at=now, updated_at=now))
    else:
        view.updated_at = now


@router.get("/feed")
def homepage_feed(request: Request, user: User | None = Depends(optional_user), db: Session = Depends(get_db)):
    """Every homepage section in page order; guests get the popularity fallback."""
    limiter.check(request, bucket="downloads-feed", limit=120, window_seconds=60)
    return build_feed(db, user)


@router.get("/downloads")
def list_downloads(
    request: Request,
    q: str = "",
    source: str = "",
    kind: str = "",
    tag: str = "",
    company: str = "",
    platform: str = "win",
    year_from: str = "",
    year_to: str = "",
    min_rating: str = "",
    size_min: str = "",
    size_max: str = "",
    sort: str = "newest",
    limit: int = 24,
    offset: int = 0,
    user: User | None = Depends(optional_user),
    db: Session = Depends(get_db),
):
    limiter.check(request, bucket="downloads-list", limit=120, window_seconds=60)
    limit = max(1, min(int(limit or 24), 60))
    offset = max(0, int(offset or 0))
    sort = sort if sort in SORTS else "newest"
    # Release 110: advanced filters — platform (Windows default), release year range,
    # minimum rating and size range in MB.
    filters = parse_directory_filters(
        platform=platform, year_from=year_from, year_to=year_to,
        min_rating=min_rating, size_min=size_min, size_max=size_max,
    )

    query = db.query(DownloadListing).filter(DownloadListing.status == PUBLIC_STATUS)
    if q.strip():
        # Tolerant search (owner 2026-12-23): Arabic/Persian letter variants and half-spaces
        # fold together, every word must match, and a word without spaces matches a spaced
        # title too. Digits match in both Persian and Latin.
        from app.services.search_text import search_tokens
        tokens = search_tokens(q)
        compact_title = func.replace(func.replace(func.replace(DownloadListing.title, ' ', ''), '\u200c', ''), '-', '')
        if tokens:
            for variants in tokens:
                clauses = []
                for token in variants:
                    like = f"%{token}%"
                    compact_token = token.replace(' ', '')
                    clauses.extend([
                        DownloadListing.title.ilike(like),
                        DownloadListing.slug.ilike(f"%{compact_token}%"),
                        DownloadListing.summary.ilike(like),
                        DownloadListing.body.ilike(like),
                        DownloadListing.source_site_name.ilike(like),
                        DownloadListing.contributor_name.ilike(like),
                        cast(DownloadListing.tags, Text).ilike(like),
                        cast(DownloadListing.tags_pending, Text).ilike(like),
                        compact_title.ilike(f"%{compact_token}%"),
                    ])
                query = query.filter(or_(*clauses))
    if source.strip():
        name = source.strip()[:120]
        source_id = db.query(SourceSite.id).filter(SourceSite.name == name).scalar()
        if source_id:
            query = query.filter(or_(DownloadListing.source_site_name == name,
                                     DownloadListing.source_id == source_id))
        else:
            query = query.filter(DownloadListing.source_site_name == name)
    wanted_kind = kind_filter(kind)
    if wanted_kind:
        query = query.filter(DownloadListing.kind == wanted_kind)
    if filters["min_rating"] is not None:
        query = query.filter(func.coalesce(DownloadListing.rating_avg, 0) >= filters["min_rating"])
    release_at = func.coalesce(DownloadListing.published_at, DownloadListing.created_at)
    if filters["year_from"] is not None:
        query = query.filter(release_at >= datetime(filters["year_from"], 1, 1, tzinfo=timezone.utc))
    if filters["year_to"] is not None:
        query = query.filter(release_at < datetime(filters["year_to"] + 1, 1, 1, tzinfo=timezone.utc))

    if sort == "rating":
        # «محبوب‌ترین‌ها» by stars: the average first, then how many votes it is based on,
        # then the old popularity numbers as the last tiebreak.
        query = query.order_by(func.coalesce(DownloadListing.rating_avg, 0).desc(),
                               func.coalesce(DownloadListing.rating_count, 0).desc(),
                               (func.coalesce(DownloadListing.view_count, 0)
                                + func.coalesce(DownloadListing.download_count, 0)).desc(),
                               DownloadListing.published_at.desc().nullslast())
    elif sort == "popular":
        # Release 79: follow Steam's own popularity order when we know the game's app id
        # (steam_rank ascending); listings without a Steam rank keep the old views+downloads.
        query = query.order_by(case((DownloadListing.steam_rank.is_(None), 1), else_=0).asc(),
                               DownloadListing.steam_rank.asc().nullslast(),
                               (func.coalesce(DownloadListing.view_count, 0)
                                + func.coalesce(DownloadListing.download_count, 0)).desc(),
                               DownloadListing.published_at.desc().nullslast())
    elif sort == "title":
        query = query.order_by(DownloadListing.title.asc())
    elif sort == "oldest":
        query = query.order_by(DownloadListing.published_at.asc().nullslast(),
                               DownloadListing.id.asc())
    elif sort == "updated":
        query = query.order_by(func.coalesce(DownloadListing.last_update_at,
                                             DownloadListing.published_at,
                                             DownloadListing.created_at).desc(),
                               DownloadListing.id.desc())
    elif sort == "downloads":
        query = query.order_by(func.coalesce(DownloadListing.download_count, 0).desc(),
                               func.coalesce(DownloadListing.view_count, 0).desc(),
                               DownloadListing.id.desc())
    else:
        query = query.order_by(DownloadListing.published_at.desc().nullslast(), DownloadListing.id.desc())

    # Release 104: the directory filters by company slug as well as by source and tag.
    # The linked company_id is the primary path; rows saved before the link existed carry
    # the same name in their JSON companies list, so a short scan catches those too.
    wanted_company = (company or "").strip()[:80]
    if wanted_company:
        from app.models import Company
        linked_company = db.query(Company).filter(Company.slug == wanted_company).first()
        legacy_ids = []
        for row in query.filter(DownloadListing.companies.isnot(None)).all():
            names = [str((item or {}).get("name") or "") for item in (row.companies or []) if isinstance(item, dict)]
            if any(company_service.company_slug(name) == wanted_company for name in names):
                legacy_ids.append(int(row.id))
        clauses = []
        if linked_company is not None:
            clauses.append(DownloadListing.company_id == int(linked_company.id))
        if legacy_ids:
            clauses.append(DownloadListing.id.in_(legacy_ids))
        query = query.filter(or_(*clauses)) if clauses else query.filter(DownloadListing.id < 0)

    wanted_tag = tag_key(tag) if tag.strip() else ""
    wants_platform = bool(filters["platform"])
    wants_size = filters["size_min"] is not None or filters["size_max"] is not None
    if wanted_tag or wants_platform or wants_size:
        # Tags, platform (from a listing's editions) and the publisher-typed size label are
        # not plain columns on every row. Filter the whole window in order, then page it, so
        # an active filter never leaves an empty page while matching rows exist further down.
        # Release 120: filter the whole result window, not only the first 600 rows.
        scan = query.all()
        if wanted_tag:
            scan = [row for row in scan
                    if wanted_tag in {tag_key(value) for value in (row.tags or [])}]
        if wants_platform:
            summaries = edition_service.summary_map(db, [row.id for row in scan])
            scan = [row for row in scan
                    if matches_platform((summaries.get(row.id) or {}).get("platforms") or [],
                                        filters["platform"])]
        if wants_size:
            scan = [row for row in scan
                    if matches_size(row.file_size_label, filters["size_min"], filters["size_max"])]
        total = len(scan)
        rows = scan[offset:offset + limit]
    else:
        total = query.order_by(None).with_entities(func.count(DownloadListing.id)).scalar() or 0
        rows = query.offset(offset).limit(limit).all()

    registry = source_map(db)
    page_ids = [row.id for row in rows]
    favourites = _favourite_ids(db, user, page_ids)
    my_ratings = rating_service.mine_many(db, user.id if user else None, page_ids)
    # One query each for the whole page: sources, client logos and the editions summary.
    sources = sources_lists(db, page_ids, registry)
    clients = clients_lists(db, page_ids, registry)
    summaries = edition_service.summary_map(db, page_ids)
    games = game_links.game_map(db, rows)
    company_map = _company_map(db, rows)
    return {"items": [_payload(row, full=False, registry=registry, favourite=row.id in favourites,
                               my_rating=my_ratings.get(row.id, 0),
                               sources=sources.get(row.id), clients=clients.get(row.id),
                               summary=summaries.get(row.id), related_game=games.get(row.id),
                               company=company_map.get(row.id)) for row in rows],
            "total": total, "limit": limit, "offset": offset, "sort": sort, "tag": tag.strip(), "kind": wanted_kind,
            "company": wanted_company,
            "platform": filters["platform"], "year_from": filters["year_from"],
            "year_to": filters["year_to"], "min_rating": filters["min_rating"],
            "size_min": filters["size_min"], "size_max": filters["size_max"]}


@router.get("/downloads/sources")
def download_sources(db: Session = Depends(get_db)):
    """Approved listings per source, counted through the registry links and the old text."""
    registry = source_map(db)
    counts: dict[str, int] = {}
    for source_id, count in (db.query(ListingSource.source_id, func.count(ListingSource.id))
                               .join(DownloadListing, DownloadListing.id == ListingSource.listing_id)
                               .filter(DownloadListing.status == PUBLIC_STATUS)
                               .group_by(ListingSource.source_id).all()):
        source = registry.get(int(source_id))
        if source:
            counts[source.name] = counts.get(source.name, 0) + int(count)
    for name, count in (db.query(DownloadListing.source_site_name, func.count(DownloadListing.id))
                          .filter(DownloadListing.status == PUBLIC_STATUS)
                          .group_by(DownloadListing.source_site_name).all()):
        # A listing saved before the join tables existed still names one site of its own;
        # it is counted only when that name is not already counted through the registry.
        if name and name not in counts:
            counts[name] = counts.get(name, 0) + int(count)
    items = sorted(counts.items(), key=lambda item: -item[1])[:40]
    return {"items": [{"source_site": name, "count": count} for name, count in items]}


@router.get("/downloads/tags")
def download_tags(db: Session = Depends(get_db)):
    from app.services.feed import top_tags
    return {"items": top_tags(db, limit=40)}


def _create_listing(db: Session, request: Request, actor: User, clean: dict, *,
                    status: str, sources=(), clients=(), editions=(),
                    company_id=None, company_name="") -> DownloadListing:
    """Write one listing with its sources, client logos and editions, in one transaction."""
    clean = _apply_tags(db, clean, actor)
    clean["contributor_name"] = clean.get("contributor_name") or (actor.display_name or actor.username)
    row = DownloadListing(
        slug=unique_slug(db, DownloadListing, clean["title"]),
        # No account is tied to a listing any more: the credit is the plain name an admin
        # types, and only staff can open the panel at all.
        contributor_id=None,
        status=status,
        published_at=datetime.now(timezone.utc) if status == PUBLIC_STATUS else None,
        **{key: value for key, value in clean.items() if key != "contributor_name"},
    )
    db.add(row)
    db.flush()
    if company_id is not None or str(company_name or "").strip() or clean.get("companies"):
        try:
            company_service.ensure_for_listing(db, row, company_id=company_id,
                                               company_name=company_name)
        except DownloadValidationError as exc:
            db.rollback()
            raise field_error(exc.field, exc.message) from None
    set_links(db, ListingSource, row.id, list(sources))
    set_links(db, ListingClient, row.id, list(clients))
    if editions:
        try:
            edition_service.sync(db, row, [dict(item) for item in editions])
        except DownloadValidationError as exc:
            db.rollback()
            raise field_error(exc.field, exc.message) from None
    # Release 102: the local image heuristic decides the 18+ flag of a new listing.
    try:
        adult_service.apply_auto_flag(row)
    except Exception:                                   # noqa: BLE001 - never block a publish
        log.exception("adult heuristic failed for listing %s", row.id)
    # Release 108: the AI-signature check (images + description hint) sets ai_detected.
    try:
        ai_service.apply_to_listing(row, fetch_remote=True)
    except Exception:                                   # noqa: BLE001 - never block a publish
        log.exception("ai check failed for listing %s", row.id)
    # No patch entries yet, so the summary is just the version the publisher typed.
    patch_service.recount(db, row)
    recount_tags(db, list(row.tags or []) + list(row.tags_pending or []))
    audit(db, actor.id, "download.published" if status == PUBLIC_STATUS else "download.drafted",
          request, f"listing {row.id}")
    db.commit()
    db.refresh(row)
    return row


@router.post("/downloads/publish", status_code=201)
def publish_listing(data: DownloadPublishIn, request: Request, background_tasks: BackgroundTasks,
                    user: User = Depends(current_user), db: Session = Depends(get_db)):
    """The publishing panel. Staff only; there is no member submission path any more."""
    if not _can_publish(user, db):
        raise HTTPException(status_code=403,
                            detail="برای بارگذاری باید عضو یک گروه تأییدشده باشی؛ اول از صفحهٔ /upload گروه‌ت رو ثبت کن تا مدیر تأییدش کنه.")
    limiter.check(request, bucket="downloads-publish", limit=60, window_seconds=3600)
    try:
        clean = validate_listing_payload(data.model_dump(), require_parts=False)
        # release 46: an external http(s) cover/image is copied to this server and stored as
        # /data/uploads/mirrored/... — a failed download keeps the original URL.
        try:
            clean["images"] = image_mirror.validate_and_mirror_images(clean.get("images") or [])
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from None
        # Release 78: Pro-only look of the listing page. Sent by a non-Pro account it is
        # refused here, on the server, whatever the form hid.
        if "pro_appearance" in data.model_fields_set:
            if not pro_service.is_pro(user):
                raise HTTPException(status_code=403, detail=pro_service.PRO_DENIED_FA)
            try:
                appearance = pro_service.normalize_appearance(
                    data.pro_appearance.model_dump() if data.pro_appearance else None)
            except ValueError as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from None
            if appearance and appearance.get("background_image"):
                appearance["background_image"] = image_mirror.mirror_optional(
                    appearance["background_image"]) or appearance["background_image"]
            clean["pro_appearance"] = appearance
        edition_rows = edition_service.normalize_editions(
            [item.model_dump() for item in (data.editions or [])])
        try:
            clean["game_listing_id"] = game_links.resolve_game_listing_id(db, data.game_listing_id)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from None
        sources, clients = _apply_lists(db, clean, source_ids=data.source_ids,
                                        client_ids=data.client_ids)
    except DownloadValidationError as exc:
        raise field_error(exc.field, exc.message) from None
    if data.source_ids is None and data.source_id is not None:
        # An older panel build still sends the single id: treat it as a one-item list.
        try:
            sources, _ = _apply_lists(db, clean, source_ids=[data.source_id], client_ids=None)
        except DownloadValidationError as exc:
            raise field_error(exc.field, exc.message) from None

    wanted = (data.status or "approved").strip().lower()
    if wanted not in PUBLISH_STATUSES:
        raise HTTPException(status_code=422, detail="وضعیت درخواستی معتبر نیست.")
    status = wanted

    if status == PUBLIC_STATUS:
        has_parts = bool(clean["download_parts"]) or any(row["download_parts"] for row in edition_rows)
        if not has_parts:
            raise HTTPException(status_code=422, detail="برای انتشار مستقیم، حداقل یک لینک دانلود لازم است.")
        if not sources and not clean["source_site_name"]:
            raise HTTPException(status_code=422, detail="برای انتشار مستقیم، حداقل یک سایت منبع لازم است.")

    row = _create_listing(db, request, user, clean, status=status,
                          sources=sources, clients=clients, editions=edition_rows,
                          company_id=data.company_id, company_name=data.company_name)
    if status == PUBLIC_STATUS and telegram_channel.post_listing(db, row) is not None:
        db.commit()
        background_tasks.add_task(telegram_channel.flush_outbox_background)
    message = "مطلب منتشر شد." if status == PUBLIC_STATUS else "مطلب ثبت شد و در صف بررسی قرار گرفت."
    if row.ai_detected:
        message += (" سیستم خودکار نشانه‌هایی از ساخت با هوش مصنوعی دید؛ مطلب برای بررسی مدیر علامت خورد.")
    elif row.ai_declared:
        message += " علامت «ساخته شده با هوش مصنوعی» روی مطلب ثبت شد."
    registry = source_map(db)
    published_game = game_links.game_for(db, row)
    return {"listing": _payload(row, include_private=True, registry=registry,
                                sources=listing_sources(db, row.id, registry),
                                clients=listing_clients(db, row.id, registry),
                                summary=edition_service.summary_for(db, row.id),
                                editions=[edition_service.payload(item)
                                          for item in edition_service.list_for(db, row.id)],
                                related_game=game_links.mini_listing(published_game) if published_game else None),
            "message": message}


@router.post("/admin/downloads/image")
async def upload_listing_image(file: UploadFile = File(...), kind: str = Form("gallery"),
                               user: User = Depends(current_user),
                               db: Session = Depends(get_db)):
    """Store a publishing-panel image under /data/uploads/listings and return its URL.

    Release 101: ``kind`` picks the size cap — ``cover`` 512 px, ``background`` and
    ``gallery`` 1280 px; every picture is WebP quality 70, max 1 MB.
    """
    if not _can_publish(user, db):
        raise HTTPException(status_code=403,
                            detail="برای بارگذاری تصویر باید عضو یک گروه تأییدشده باشی؛ اول گروه‌ت رو ثبت کن.")
    raw = await file.read(MAX_IMAGE_BYTES + 1)
    if len(raw) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="تصویر باید حداکثر ۱ مگابایت باشد.")
    wanted = str(kind or "gallery").strip().lower()
    if wanted not in {"cover", "gallery", "background"}:
        wanted = "gallery"
    max_side = webp_media.COVER_MAX_SIDE if wanted == "cover" else webp_media.GALLERY_MAX_SIDE
    try:
        width, height = webp_media.image_size(raw)
        if width * height > MAX_IMAGE_PIXELS:
            raise HTTPException(status_code=413, detail="ابعاد تصویر بیش از حد بزرگ است.")
        # Release 101: WebP quality 70, method 6, alpha kept; animated GIFs stay GIF.
        converted = webp_media.to_webp(raw, max_side=max_side)
    except webp_media.ImageConvertError:
        raise HTTPException(status_code=415, detail="فایل تصویر معتبر نیست.") from None
    root = Path(os.getenv("FRONTEND_DIR") or "/app/site") / "data" / "uploads" / "listings"
    root.mkdir(parents=True, exist_ok=True)
    name = f"{uuid4().hex}.{converted.extension}"
    (root / name).write_bytes(converted.data)
    return {"ok": True, "image_url": f"/data/uploads/listings/{name}", "kind": wanted,
            "width": converted.width, "height": converted.height,
            "bytes": len(converted.data)}


def _detail(db: Session, row: DownloadListing | None, user: User | None) -> dict:
    """One listing's whole page payload, by slug or by id — one body for both addresses."""
    if not row:
        raise HTTPException(status_code=404, detail="این دانلود پیدا نشد.")
    # No member owns a listing any more: an unpublished one is for staff eyes only.
    mine = False
    if row.status != PUBLIC_STATUS and not _is_staff(user):
        raise HTTPException(status_code=404, detail="این دانلود پیدا نشد.")

    # Reading a listing never counts a view: the browser preloads links on hover, so a
    # GET here would count pages nobody opened (release 105 fix). The listing page fires
    # POST /api/listings/<id>/view when it actually mounts; /go keeps counting downloads.
    db.commit()

    def mini(other: DownloadListing) -> dict:
        return {**game_links.mini_listing(other), "tags": list(other.tags or [])}

    registry = source_map(db)
    mod_rows = [db.get(DownloadListing, i) for i in related_ids(db, DownloadListing, row, kinds=game_links.MOD_KINDS)]
    game_rows = [db.get(DownloadListing, i) for i in related_ids(db, DownloadListing, row, kinds=GAME_KINDS)]
    # Explicit relation first, shared tag / pinned as fallback (see game_links).
    related_game_row = game_links.game_for(db, row) if row.kind in game_links.MOD_KINDS else None
    related_game = mini(related_game_row) if related_game_row else None
    # «ماد‌های این بازی»: explicit game_listing_id mods first, then shared-tag/pinned mods.
    game_mods: list[dict] = []
    if row.kind in GAME_KINDS:
        seen_mods: set[int] = set()
        for mod in game_links.mods_for_game(db, row) + [m for m in mod_rows if m]:
            if mod and mod.id not in seen_mods and mod.id != row.id:
                seen_mods.add(mod.id)
                game_mods.append(mini(mod))
    mod_game_map = game_links.game_map(db, [m for m in mod_rows if m])
    if row.kind in GAME_KINDS:
        for mod in mod_rows:
            if mod and mod.id not in mod_game_map:
                mod_game_map[mod.id] = mini(row)
    # The public count: a private note («فقط برای یک نفر») is not part of the thread the
    # site shows, so it is not part of the number either.
    comments = (db.query(func.count(DownloadComment.id))
                  .filter(DownloadComment.listing_id == row.id,
                          DownloadComment.visible_to_user_id.is_(None)).scalar() or 0)
    favourite = bool(user and db.query(ListingFavourite.id)
                                  .filter(ListingFavourite.user_id == user.id,
                                          ListingFavourite.listing_id == row.id).first())
    favourites_total = (db.query(func.count(ListingFavourite.id))
                          .filter(ListingFavourite.listing_id == row.id).scalar() or 0)
    my_rating = rating_service.mine(db, user.id if user else None, row.id)
    edition_rows = edition_service.list_for(db, row.id)
    # The contributor's staff role (owner / admin / content_admin), for the coloured pixel
    # star beside «معرفی‌کننده»; empty when the name is free text or an ordinary member.
    # Release 78: a Pro contributor's star is olive and carries the «پرو» marker too.
    contributor_role = ""
    contributor_pro = False
    contributor_username = ""
    contributor_public_id = ""
    if row.contributor_id:
        contributor_user = db.get(User, row.contributor_id)
        if contributor_user and contributor_user.role in ("owner", "admin", "content_admin"):
            contributor_role = contributor_user.role
        contributor_pro = pro_service.is_pro(contributor_user)
        if contributor_user and getattr(contributor_user, "is_active", True):
            contributor_username = contributor_user.username or ""
            contributor_public_id = contributor_user.public_id or ""
    # Release 110: «اگه اینو دوست داشتی» — up to six similar approved listings, scored by
    # shared tags/genre, the game relation, company and kind (see app.services.recommend).
    similar_rows = _similar_rows(db, row, limit=6)
    similar_cards = cards_for(db, similar_rows)
    # Release 79: quiet Steam facts block for a listing with a Steam App ID (day-cached).
    try:
        steam_info = steam_sync_service.public_steam(db, row, allow_fetch=False)
    except Exception:
        steam_info = None
    # Release 80: the source page's promo picture (og:image / banner), mirrored as WebP and
    # cached for a few hours. None hides the labelled «تبلیغ» block on the page.
    try:
        source_promo = source_promo_service.public_promo(row.source_site_url or "", background=True)
    except Exception:
        source_promo = None
    return {
        "source_promo": source_promo,
        "listing": {**_payload(row, include_private=mine or _is_staff(user), registry=registry,
                            favourite=favourite, my_rating=my_rating,
                            sources=listing_sources(db, row.id, registry),
                            clients=listing_clients(db, row.id, registry),
                            summary=edition_service.summary(edition_rows),
                            editions=[edition_service.payload(item) for item in edition_rows],
                            related_game=related_game),
                    "source_promo": source_promo,
                    "contributor_role": contributor_role,
                    "contributor_pro": contributor_pro,
                    "contributor_username": contributor_username,
                    "contributor_public_id": contributor_public_id,
                    "contributor_url": f"/creator/{contributor_username}" if contributor_username else "",
                    "steam": steam_info},
        "steam": steam_info,
        "contributor_role": contributor_role,
        "contributor_pro": contributor_pro,
        "related_game": related_game,
        "mods": game_mods,
        "related_mods": [{**mini(x), "related_game": mod_game_map.get(x.id)} for x in mod_rows if x],
        "related_games": [mini(x) for x in game_rows if x],
        "similar": similar_cards,
        "comments_count": comments,
        "favourites_count": favourites_total,
        # The star rating is in the listing payload as well; repeated here because the page
        # header renders it on its own, next to the save (library) control.
        "rating_avg": round(float(row.rating_avg or 0), 2),
        "rating_count": int(row.rating_count or 0),
        "my_rating": my_rating,
    }


def _similar_dict(row: DownloadListing, company: dict | None = None) -> dict:
    return {
        "id": row.id,
        "kind": row.kind,
        "tags": dedupe_tags(row.tags or []),
        "game_listing_id": int(row.game_listing_id) if getattr(row, "game_listing_id", None) else None,
        "company": company,
        "company_id": getattr(row, "company_id", None),
        "companies": list(row.companies or []),
        "rating_avg": float(row.rating_avg or 0),
        "rating_count": int(row.rating_count or 0),
    }


def _similar_rows(db: Session, row: DownloadListing, *, limit: int = 6) -> list[DownloadListing]:
    """Up to ``limit`` approved listings closest to ``row`` (see app.services.recommend)."""
    candidates = (db.query(DownloadListing)
                    .filter(DownloadListing.status == PUBLIC_STATUS,
                            DownloadListing.id != row.id)
                    .order_by(DownloadListing.published_at.desc().nullslast(),
                              DownloadListing.id.desc())
                    .limit(200).all())
    if not candidates:
        return []
    company_map = _company_map(db, [row, *candidates])
    target = _similar_dict(row, company_map.get(row.id))
    by_id = {item.id: item for item in candidates}
    candidate_dicts = [_similar_dict(item, company_map.get(item.id)) for item in candidates]
    ranked = rank_similar(target, candidate_dicts, limit=limit)
    return [by_id[item["id"]] for item in ranked if item["id"] in by_id]


@router.get("/listings/{listing_id}/similar")
def listing_similar(listing_id: int, limit: int = 6,
                    db: Session = Depends(get_db)):
    """«اگه اینو دوست داشتی»: similar approved listings for one listing."""
    row = db.get(DownloadListing, listing_id)
    if not row or row.status != PUBLIC_STATUS:
        raise HTTPException(status_code=404, detail="این دانلود پیدا نشد.")
    cap = max(1, min(int(limit or 6), 24))
    rows = _similar_rows(db, row, limit=cap)
    return {"items": cards_for(db, rows), "total": len(rows)}


@router.get("/downloads/{slug}")
def get_download(slug: str, user: User | None = Depends(optional_user), db: Session = Depends(get_db)):
    """One listing by its old address. Kept so a bookmarked link still answers the data; the
    site itself redirects /downloads/<slug> to the canonical /<slug>/<Kind>/<id> (301)."""
    row = db.query(DownloadListing).filter(DownloadListing.slug == slug).first()
    return _detail(db, row, user)


@router.get("/listings/{listing_id}")
def get_listing(listing_id: int, user: User | None = Depends(optional_user),
                db: Session = Depends(get_db)):
    """One listing by id — what /<slug>/<Kind>/<id> loads, so a renamed listing keeps one
    address and the page can compare the address it was opened with to the canonical one."""
    return _detail(db, db.get(DownloadListing, listing_id), user)


@router.post("/listings/{listing_id}/view")
def count_listing_view(listing_id: int, request: Request,
                       user: User | None = Depends(optional_user),
                       db: Session = Depends(get_db)):
    """Count one real open of a listing page and answer with the fresh view total.

    Release 105 fix: the listing page fires this once per open, so a hover preload of a
    link or a plain API read never counts. One open adds one view per visitor per listing per
    Tehran day (signed-in accounts by user id, guests by a hash of IP + browser; bots are
    ignored), and staff/owner opens count too, so the owner's own check of a game moves
    its number instead of leaving it at «۰ بازدید».
    """
    row = db.get(DownloadListing, listing_id)
    if not row or row.status != PUBLIC_STATUS:
        raise HTTPException(status_code=404, detail="این دانلود پیدا نشد.")
    counted = visits_service.record_listing_view(
        row,
        user_id=user.id if user is not None else None,
        ip=gate_block.client_ip(request),
        user_agent=request.headers.get("user-agent", ""),
    )
    if counted:
        if user is not None and row.contributor_id != user.id:
            _record_view(db, user.id, row.id)
        db.commit()
    return {"ok": True, "counted": counted, "view_count": int(row.view_count or 0)}


@router.api_route("/share/{listing_id:int}.png", methods=["GET", "HEAD"])
def share_card(listing_id: int, db: Session = Depends(get_db)):
    """The social card of one listing: one 1200×630 PNG, drawn once and then cached.

    Public, like the page it belongs to. The bytes are drawn by app/services/sharecards.py
    (cover as the block, the Ritro mark in a corner, the name, the meta line and one line of
    the summary), stored under storage/share-cards/<id>-<stamp>.webp (release 110: the disk
    cache is WebP; this route answers PNG bytes decoded from it) and served with a long
    cache header, so a crawler that fetches it twice costs the server nothing.
    """
    row = db.get(DownloadListing, listing_id)
    if not row or row.status != PUBLIC_STATUS:
        raise HTTPException(status_code=404, detail="این کارت پیدا نشد.")
    try:
        data = sharecards.card_bytes(row)
    except Exception:                                   # noqa: BLE001 - never 500 a share
        log.exception("share card failed for listing %s", listing_id)
        raise HTTPException(status_code=503, detail="کارت اشتراک‌گذاری ساخته نشد.")
    return Response(content=data, media_type="image/png", headers={
        "Cache-Control": f"public, max-age={sharecards.CACHE_SECONDS}, immutable",
    })


@share_router.api_route("/share/{listing_id:int}.webp", methods=["GET", "HEAD"])
@router.api_route("/share/{listing_id:int}.webp", methods=["GET", "HEAD"])
def share_card_webp(listing_id: int, db: Session = Depends(get_db)):
    """The same card as WebP (release 52): light enough for Telegram's fetcher."""
    row = db.get(DownloadListing, listing_id)
    if not row or row.status != PUBLIC_STATUS:
        raise HTTPException(status_code=404, detail="این کارت پیدا نشد.")
    try:
        data = sharecards.card_webp_bytes(row)
    except Exception:                                   # noqa: BLE001 - never 500 a share
        log.exception("share webp failed for listing %s", listing_id)
        raise HTTPException(status_code=503, detail="کارت اشتراک‌گذاری ساخته نشد.")
    return Response(content=data, media_type="image/webp", headers={
        "Cache-Control": f"public, max-age={sharecards.CACHE_SECONDS}, immutable",
    })


@share_router.api_route("/share/{listing_id:int}.png", methods=["GET", "HEAD"])
def share_card_root(listing_id: int, db: Session = Depends(get_db)):
    """The public ``/share/<id>.png`` address the og:image names (nginx proxies /share/ here)."""
    return share_card(listing_id, db)


@router.get("/users/lookup")
def lookup_user(request: Request, username: str = "",
                user: User = Depends(_signed_in), db: Session = Depends(get_db)):
    """Exact-username lookup for a private comment's «فقط برای یک نفر» field.

    Signed-in only, exact match only (never a prefix search, so it cannot be used to walk
    the user list), rate-limited per device, and it answers with the three public facts the
    form needs — id, display name, public id — and never an email, a role or a join date.
    """
    limiter.check(request, bucket="user-lookup", limit=30, window_seconds=60,
                  message="این‌قدر سریع اسم نمی‌شه پرسید؛ یه لحظه صبر کن.")
    needle = (username or "").strip().lstrip("@")[:32]
    if not needle:
        raise HTTPException(status_code=422, detail="اسم کاربری رو بنویس.")
    row = (db.query(User)
             .filter(func.lower(User.username) == needle.lower(), User.is_active.is_(True))
             .first())
    if not row:
        raise HTTPException(status_code=404,
                            detail="کاربری با این اسم کاربری پیدا نشد؛ اسم رو دقیق بنویس.")
    return {"id": row.id, "username": row.username,
            "display_name": row.display_name or row.username,
            "public_id": row.public_id,
            "profile_url": site_urls.member_path(row.public_id)}


@router.get("/members/{public_id}")
def public_member(public_id: str, db: Session = Depends(get_db)):
    """The public profile behind /member/<public_id>: what a comment's author link opens.

    Public-safe by construction — a display name, an avatar, the month the account joined,
    and three counts (published listings, public comments, stars received), the account's
    pinned games and approved library favourites (release 101), and for a linked Steam
    account its public games/achievements/playtime stats (private profile -> status
    "private"). Never an email, a role, a provider id or a device; and only public comments
    are counted, so a private note leaves no trace here either. An unknown id is a 404.
    """
    value = (public_id or "").strip()
    row = db.query(User).filter(User.public_id == value, User.is_active.is_(True)).first() if value else None
    if not row:
        raise HTTPException(status_code=404, detail="این کاربر پیدا نشد.")
    published = (db.query(func.count(DownloadListing.id))
                   .filter(DownloadListing.contributor_id == row.id,
                           DownloadListing.status == PUBLIC_STATUS).scalar() or 0)
    comments = (db.query(func.count(DownloadComment.id))
                  .filter(DownloadComment.author_id == row.id,
                          DownloadComment.visible_to_user_id.is_(None)).scalar() or 0)
    stars = (db.query(func.coalesce(func.sum(DownloadComment.star_count), 0))
               .filter(DownloadComment.author_id == row.id,
                       DownloadComment.visible_to_user_id.is_(None)).scalar()) or 0
    appearance = profile_service.public_user_appearance(getattr(row, "profile_appearance", None))
    account_is_pro = pro_service.is_pro(row)
    if not account_is_pro:
        # Expired or removed Pro: the fancy parts stay off the public page.
        for key in profile_service.PRO_ONLY_FIELDS:
            appearance.pop(key, None)
    avatar = appearance.get("avatar") or (row.steam_avatar_url or row.google_avatar_url or row.github_avatar_url or "")
    joined = row.created_at
    pinned_games: list[dict] = []
    pinned_ids = list(appearance.get("pinned") or [])
    if pinned_ids:
        rows = (db.query(DownloadListing)
                  .filter(DownloadListing.id.in_(pinned_ids),
                          DownloadListing.status == PUBLIC_STATUS,
                          DownloadListing.kind.in_(profile_service.PINNED_KINDS))
                  .all())
        by_id = {int(item.id): item for item in rows}
        for value in pinned_ids:
            item = by_id.get(int(value))
            if item is None:
                continue
            pinned_games.append({
                "id": item.id,
                "slug": item.slug,
                "title": item.title,
                "cover": (item.images or [""])[0] if item.images else "",
                "url": site_urls.listing_path(item),
                "is_adult": bool(getattr(item, "is_adult", False)),
            })
    # Release 101: the account's library (محبوب‌ها), public-safe — only approved listings,
    # newest saved first, capped with a total so the page can say how many there are.
    favourite_rows = (db.query(ListingFavourite, DownloadListing)
                        .join(DownloadListing, DownloadListing.id == ListingFavourite.listing_id)
                        .filter(ListingFavourite.user_id == row.id,
                                DownloadListing.status == PUBLIC_STATUS)
                        .order_by(ListingFavourite.created_at.desc(), ListingFavourite.id.desc())
                        .limit(MEMBER_FAVOURITES_LIMIT).all())
    favourites = [{
        "id": item.id,
        "slug": item.slug,
        "title": item.title,
        "kind": item.kind,
        "cover": (item.images or [""])[0] if item.images else "",
        "url": site_urls.listing_path(item),
        "is_adult": bool(getattr(item, "is_adult", False)),
    } for _favourite, item in favourite_rows]
    favourites_total = (db.query(func.count(ListingFavourite.id))
                          .join(DownloadListing, DownloadListing.id == ListingFavourite.listing_id)
                          .filter(ListingFavourite.user_id == row.id,
                                  DownloadListing.status == PUBLIC_STATUS).scalar() or 0)
    # Release 101: a linked Steam account's public library stats (games, achievements,
    # playtime), read from the Steam Web API and cached per SteamID64. Private -> the
    # profile says so; nothing else about the Steam account is exposed here.
    steam_block = steam_stats_service.linked_block(
        row.steam_id, settings.steam_api_key,
        persona=row.steam_persona or "", profile_url=row.steam_profile_url or "")
    friends_list: list[dict] = []
    friends_total = 0
    try:
        from app.api.launcher_social import Friend
        friend_rows = (db.query(Friend)
                         .filter(Friend.status == "accepted",
                                 or_(Friend.requester_id == row.id, Friend.addressee_id == row.id))
                         .all())
        friends_total = len(friend_rows)
        for fr in friend_rows[:24]:
            other_id = fr.addressee_id if fr.requester_id == row.id else fr.requester_id
            other = db.get(User, other_id)
            if other is None or not getattr(other, "is_active", True) or not other.public_id:
                continue
            other_look = profile_service.public_user_appearance(getattr(other, "profile_appearance", None))
            if not pro_service.is_pro(other):
                for key in profile_service.PRO_ONLY_FIELDS:
                    other_look.pop(key, None)
            friends_list.append({
                "public_id": other.public_id,
                "display_name": other.display_name or other.username,
                "avatar_url": str(other_look.get("avatar") or (other.steam_avatar_url or other.google_avatar_url or other.github_avatar_url or "")),
                "url": site_urls.member_path(other.public_id),
            })
    except Exception:
        friends_list = []
        friends_total = 0
    payload = {
        "public_id": row.public_id,
        "username": row.username,
        "display_name": row.display_name or row.username,
        "avatar_url": str(avatar),
        "joined_year": joined.year if joined else None,
        "joined_month": joined.month if joined else None,
        "joined_at": _iso(joined),
        "listings_published": int(published),
        "comments": int(comments),
        "stars_received": int(stars),
        "url": site_urls.member_path(row.public_id),
        # Staff role, for the coloured pixel star beside the name; empty for everyone else.
        "role": (row.role if row.role in ("owner", "admin", "content_admin") else ""),
        # Release 78: Pro state for the olive star and the small «پرو» marker.
        "is_pro": account_is_pro,
        # Release 81: the account's own profile look.
        "bio": appearance.get("bio") or "",
        "banner": appearance.get("banner") or "",
        "background": appearance.get("background") or "",
        "accent": appearance.get("accent") or "",
        "pinned_games": pinned_games,
        # Release 101: the public library list and the linked Steam stats.
        "favourites": favourites,
        "favourites_total": int(favourites_total),
        "steam": steam_block,
        # Release 105: the account's own achievements (identifiers, counts, Steam icon URLs).
        "achievements": achievement_service.profile_block(db, row.id),
        "friends": friends_list,
        "friends_total": int(friends_total),
    }
    # Level only (never xp), and nothing at all when the account hid it: no hint either.
    if bool(getattr(row, "show_level", True)):
        payload["level"] = max(1, int(getattr(row, "level", 1) or 1))
    return payload


@router.get("/downloads/{slug}/updates")
def listing_updates(slug: str, limit: int = 5, offset: int = 0, db: Session = Depends(get_db)):
    """A listing's update feed, newest first, one small page at a time («اخبار و تغییرات»).

    Public and plain: the detail page shows three, its «بیشتر» expands to five, and a
    listing with more than five entries has a page of its own at /downloads/<slug>/updates.
    """
    row = db.query(DownloadListing).filter(DownloadListing.slug == slug).first()
    if not row or row.status != PUBLIC_STATUS:
        raise HTTPException(status_code=404, detail="این آیتم پیدا نشد.")
    limit = max(1, min(int(limit or 5), 50))
    offset = max(0, int(offset or 0))
    query = patch_service.newest_first(
        db.query(ListingPatch).filter(ListingPatch.listing_id == row.id))
    total = query.count()
    rows = query.offset(offset).limit(limit).all()
    return {"items": [patch_service.payload(item) for item in rows], "total": total,
            "limit": limit, "offset": offset, "version": row.version or ""}


@router.post("/downloads/{slug}/rate")
def rate_download(slug: str, data: RatingIn, request: Request, user: User = Depends(_signed_in),
                  db: Session = Depends(get_db)):
    """Save this account's 1–5 star rating of a listing (rating again replaces it).

    Signed-in only, on the server, and deliberately without an extra budget: the owner
    wants rating to stay open to any account (R1-lite21), and each account has one value
    that a new press replaces, so there is no loop to defend against.
    """
    require_scope(request, "rate")
    row = db.query(DownloadListing).filter(DownloadListing.slug == slug).first()
    if not row or row.status != PUBLIC_STATUS:
        raise HTTPException(status_code=404, detail="این دانلود پیدا نشد.")
    try:
        result = rating_service.rate(db, listing=row, user_id=user.id, value=data.value,
                                     commit=False)
    except rating_service.RatingError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    awarded = xp.award(db, user, "rating", "listing", row.id)
    audit(db, user.id, "download.rated", request, f"listing {row.id} = {result['my_rating']}")
    db.commit()
    result["xp_awarded"] = awarded
    return result


@router.delete("/downloads/{slug}/rate")
def clear_my_rating(slug: str, request: Request, user: User = Depends(_signed_in), db: Session = Depends(get_db)):
    """Take this account's rating off a listing, so it no longer counts in the average."""
    require_scope(request, "rate")
    row = db.query(DownloadListing).filter(DownloadListing.slug == slug).first()
    if not row or row.status != PUBLIC_STATUS:
        raise HTTPException(status_code=404, detail="این دانلود پیدا نشد.")
    return rating_service.clear(db, listing=row, user_id=user.id)


@router.post("/downloads/{slug}/favourite")
@router.post("/downloads/{slug}/library")
def toggle_favourite(slug: str, request: Request, user: User = Depends(token_user),
                     db: Session = Depends(get_db)):
    """Save a listing to the account's library, or take it out again (محبوب‌ها).

    Both paths do the same thing: /favourite is the original address and /library the
    wording the site now uses, kept side by side so a cached page never breaks.
    """
    limiter.check(request, bucket="download-favourite", limit=120, window_seconds=3600)
    require_scope(request, "favourite")
    row = db.query(DownloadListing).filter(DownloadListing.slug == slug).first()
    if not row or row.status != PUBLIC_STATUS:
        raise HTTPException(status_code=404, detail="این دانلود پیدا نشد.")
    existing = (db.query(ListingFavourite)
                  .filter(ListingFavourite.user_id == user.id, ListingFavourite.listing_id == row.id).first())
    if existing:
        db.delete(existing)
        saved = False
    else:
        db.add(ListingFavourite(user_id=user.id, listing_id=row.id))
        saved = True
    awarded = (xp.award(db, user, "favourite", "listing", row.id) if saved else 0)
    db.commit()
    total = (db.query(func.count(ListingFavourite.id))
               .filter(ListingFavourite.listing_id == row.id).scalar() or 0)
    return {"slug": row.slug, "favourite": saved, "in_library": saved, "count": total,
            "xp_awarded": awarded}


@router.post("/downloads/{slug}/click")
def count_download_click(slug: str, request: Request, part: int = 1,
                         user: User | None = Depends(optional_token_user),
                         db: Session = Depends(get_db)):
    """Count one press of a download link, out of band, and answer with the new total.

    The download itself is a direct link to the stored URL: nothing of ours sits between the
    press and the file. The page fires this in the background (a beacon, or a keepalive
    fetch) and ignores the answer, so counting can fail without the download failing.
    ``part`` is the 1-based index of the numbered part that was pressed; unknown parts still
    count, because the press is what is being counted.
    """
    limiter.check(request, bucket="download-click", limit=600, window_seconds=3600)
    row = db.query(DownloadListing).filter(DownloadListing.slug == slug).first()
    if not row or row.status != PUBLIC_STATUS:
        raise HTTPException(status_code=404, detail="این آیتم پیدا نشد.")
    if not (row.download_parts or []):
        raise HTTPException(status_code=404, detail="لینک دانلودی برای این آیتم ثبت نشده است.")
    row.download_count = (row.download_count or 0) + 1
    db.commit()
    return {"ok": True, "slug": row.slug, "part": max(1, int(part or 1)),
            "download_count": int(row.download_count or 0)}


@router.get("/downloads/{slug}/go")
def go_to_download(slug: str, request: Request, response: Response, part: int = 1,
                   user: User | None = Depends(optional_token_user), db: Session = Depends(get_db)):
    """Legacy redirect to a numbered part (old bookmarks and cached pages).

    Release 77: a site-hosted part never redirects to its raw path. The visitor must be
    signed in; if the file is ready the redirect goes through a short-lived token URL
    (``/api/download/<token>``), otherwise back to the listing page with a flag that shows
    the calm placeholder. External links keep redirecting as before.
    """
    row = db.query(DownloadListing).filter(DownloadListing.slug == slug).first()
    if not row or row.status != PUBLIC_STATUS:
        raise HTTPException(status_code=404, detail="این دانلود پیدا نشد.")
    parts = [p for p in (row.download_parts or []) if isinstance(p, dict)]
    index = max(1, int(part or 1)) - 1
    target_url = ""
    if parts:
        target_url = str((parts[index] if index < len(parts) else parts[0]).get("url") or "")
    if not target_url:
        raise HTTPException(status_code=404, detail="لینک دانلودی برای این آیتم ثبت نشده است.")
    key = download_gate.hosted_key(target_url)
    if key is None:
        row.download_count = (row.download_count or 0) + 1
        db.commit()
        return RedirectResponse(target_url, status_code=307)
    if user is None:
        raise HTTPException(status_code=401, detail="برای دانلود یه ورود کوچیک لازمه.")
    from app.api.download_gate import _resolve_part
    found = _resolve_part(db, row, None, int(part or 1))
    if found is None:
        raise HTTPException(status_code=404, detail="این لینک دانلود دیگر معتبر نیست.")
    edition_id, part_row = found
    if not download_gate.is_ready(key):
        return RedirectResponse(f"{site_urls.listing_path(row)}?download=not-ready#downloads",
                                status_code=307)
    row.download_count = (row.download_count or 0) + 1
    db.commit()
    filename = download_gate.download_filename(key, str(part_row.get("label") or ""))
    token = download_gate.issue_token(user_id=user.id, listing_id=row.id, key=key,
                                      edition_id=edition_id, part=int(part or 1),
                                      filename=filename)
    return RedirectResponse(f"/api/download/{token}", status_code=307)


# --- comments ---

@router.get("/downloads/{slug}/comments")
def list_comments(slug: str, user: User | None = Depends(optional_user), db: Session = Depends(get_db)):
    """The comments of one listing, each with its author's own rating of that item.

    ``body`` is what the page may display: the first valid آپارات/یوتیوب link becomes
    ``video`` (one per comment) and any other video-ish link is replaced with
    «[لینک حذف شد]». Safe image/GIF links stay in the text and are also listed in
    ``images`` (max three) for the page to render under it. The stored text is untouched;
    staff also receive ``body_raw`` so the queue can show exactly what was posted.
    ``form_token`` is the signed stamp the form returns, which is how the three-second
    rule is checked on the server's clock.
    """
    row = db.query(DownloadListing).filter(DownloadListing.slug == slug).first()
    if not row or row.status != PUBLIC_STATUS:
        raise HTTPException(status_code=404, detail="این دانلود پیدا نشد.")
    # Housekeeping rides on the read: at most once an hour this process removes the
    # comments whose two weeks ran out with no star at all (app/services/comment_lifecycle).
    comment_lifecycle.maybe_sweep(db)
    staff = _is_staff(user)
    query = db.query(DownloadComment).filter(DownloadComment.listing_id == row.id)
    if not staff:
        # A private note («فقط برای یک نفر») is in nobody's thread but its target's and its
        # author's; for everyone else it simply is not there, so nothing can leak by count,
        # by ordering or by a reply hanging off it.
        visible = [DownloadComment.visible_to_user_id.is_(None)]
        if user is not None:
            visible.append(DownloadComment.visible_to_user_id == user.id)
            visible.append(DownloadComment.author_id == user.id)
        query = query.filter(or_(*visible))
    rows = query.order_by(DownloadComment.created_at.asc()).limit(300).all()
    author_ids = {c.author_id for c in rows}
    author_rows = db.query(User).filter(User.id.in_(author_ids)).all() if rows else []
    authors = {u.id: (u.display_name or u.username) for u in author_rows}
    # The public id, so a comment's author links to /member/<public_id> and never to a
    # numeric account id.
    author_public = {u.id: (u.public_id or "") for u in author_rows}
    # Staff roles only (owner / admin / content_admin): the pixel star badge beside the
    # name is coloured by role; an ordinary member carries no role at all.
    author_role = {u.id: (u.role if u.role in ("owner", "admin", "content_admin") else "")
                   for u in author_rows}
    author_pro = {u.id: pro_service.is_pro(u) for u in author_rows}
    # The author's avatar (same source order as the account payload), for the square avatar
    # beside the comment. Empty string means the monogram stands in.
    author_avatar = {
        u.id: (u.google_avatar_url or u.github_avatar_url or u.steam_avatar_url or "")
        for u in author_rows
    }
    author_ratings = rating_service.by_user(db, row.id, author_ids)
    # Who each private note was for, for the panel (and for the target's own thread).
    target_ids = {c.visible_to_user_id for c in rows if c.visible_to_user_id}
    targets = {}
    if target_ids:
        targets = {u.id: {"display_name": u.display_name or u.username, "username": u.username,
                          "public_id": u.public_id or ""}
                   for u in db.query(User).filter(User.id.in_(target_ids)).all()}
    # Which of these comments this account already starred, in one query.
    mine: set[int] = set()
    if user is not None and rows:
        mine = {int(cid) for (cid,) in
                db.query(CommentStar.comment_id)
                  .filter(CommentStar.user_id == user.id,
                          CommentStar.comment_id.in_([c.id for c in rows])).all()}
    items = {"root": [], "replies": {}, "form_token": comment_guard.issue_form_token()}
    for comment in rows:
        shown = sanitize_comment(comment.body)
        payload = {"id": comment.id, "body": shown["text"],
                   "images": list(shown.get("images") or []),
                   "image_failed_text": IMAGE_FAILED_FA,
                   "video": shown["video"].as_dict() if shown["video"] else None,
                   "author": authors.get(comment.author_id, "کاربر Ritro"),
                   # Their rating of this item; null means they never rated it.
                   "rating": author_ratings.get(comment.author_id),
                   # The comment's own stars: one quiet toggle per account, no colour.
                   "star_count": int(comment.star_count or 0),
                   "starred_by_me": comment.id in mine,
                   "pinned": bool(comment.pinned),
                   "private": bool(comment.visible_to_user_id),
                   "author_public_id": author_public.get(comment.author_id, ""),
                   "author_role": author_role.get(comment.author_id, ""),
                   "author_pro": bool(author_pro.get(comment.author_id, False)),
                   "author_avatar": author_avatar.get(comment.author_id, ""),
                   "created_at": _iso(comment.created_at), "parent_id": comment.parent_id}
        if comment.visible_to_user_id:
            target = targets.get(comment.visible_to_user_id, {})
            payload["visible_to"] = target.get("display_name", "")
            payload["visible_to_username"] = target.get("username", "")
            payload["visible_to_public_id"] = target.get("public_id", "")
        if staff:
            # What was actually posted, removed links included — for the queue only.
            payload["body_raw"] = comment.body
            payload["video_removed"] = shown["removed"]
        if comment.parent_id:
            items["replies"].setdefault(comment.parent_id, []).append(payload)
        else:
            payload["replies"] = []
            items["root"].append(payload)
    for parent_id, replies in items["replies"].items():
        for root in items["root"]:
            if root["id"] == parent_id:
                root["replies"] = replies
    # A live count of what this read actually found, after any sweep, so the page number
    # and the thread it draws can never disagree.
    items["count"] = len(rows)
    return items


@router.post("/downloads/{slug}/comments", status_code=201)
def create_comment(slug: str, data: DownloadCommentIn, request: Request,
                   user: User = Depends(_signed_in), db: Session = Depends(get_db)):
    """Post one comment. Signed-in only, then the light guard in comment_guard: the
    honeypot, the muted flag, an empty-text refusal, a very high hourly/day cap and the
    exact-duplicate-within-seconds check. Everything else is allowed.

    The body is stored as its cleaned original — video links included — and only the
    display strips a link we do not embed (app/services/video.py).
    """
    require_scope(request, "comment")
    row = db.query(DownloadListing).filter(DownloadListing.slug == slug).first()
    if not row or row.status != PUBLIC_STATUS:
        raise HTTPException(status_code=404, detail="این دانلود پیدا نشد.")
    # «فقط برای یک نفر»: an exact-username target, resolved on the server. A name that is
    # not exactly an account gets a clear refusal before anything is written.
    visible_to_id: int | None = None
    wanted = (data.visible_to_username or "").strip().lstrip("@")
    if wanted:
        target = (db.query(User)
                    .filter(func.lower(User.username) == wanted.lower(),
                            User.is_active.is_(True)).first())
        if not target:
            raise HTTPException(status_code=422,
                                detail="کاربری با این اسم کاربری پیدا نشد؛ اسم رو دقیق بنویس.")
        visible_to_id = target.id
    body = comment_guard.guard_comment(db, request, user, row.id, data.body,
                                       data.form_token, data.website)
    parent_id = data.parent_id
    if parent_id is not None:
        parent = db.get(DownloadComment, parent_id)
        if not parent or parent.listing_id != row.id:
            raise HTTPException(status_code=422, detail="نظر والد پیدا نشد.")
        if parent.visible_to_user_id is not None and not _is_staff(user):
            # A reply can never be more public than what it answers, and nobody outside the
            # private thread may even see that it exists.
            if parent.visible_to_user_id != user.id:
                raise HTTPException(status_code=404, detail="نظر والد پیدا نشد.")
            visible_to_id = parent.visible_to_user_id
    comment = DownloadComment(listing_id=row.id, author_id=user.id, parent_id=parent_id,
                              body=body, visible_to_user_id=visible_to_id)
    db.add(comment)
    db.flush()
    awarded = xp.award(db, user, "comment", "comment", comment.id)
    audit(db, user.id, "download.commented", request, f"listing {row.id}")
    db.commit()
    db.refresh(comment)
    return {"id": comment.id, "message": "نظر ثبت شد.", "xp_awarded": awarded}


@router.post("/downloads/{slug}/comments/{comment_id}/star")
def toggle_comment_star(slug: str, comment_id: int, request: Request,
                        user: User = Depends(_signed_in), db: Session = Depends(get_db)):
    """Star a comment, or take the caller's own star off again (one per account).

    Signed-in only on the server (a guest gets the same friendly 401 the form shows), and
    the count written to ``star_count`` is recomputed from ``comment_stars`` itself, so it
    can never drift from the rows. An account may not star its own comment; the budget is
    60 toggles an hour for one account, which no ordinary reader meets.
    """
    require_scope(request, "comment")
    row = db.query(DownloadListing).filter(DownloadListing.slug == slug).first()
    if not row or row.status != PUBLIC_STATUS:
        raise HTTPException(status_code=404, detail="این دانلود پیدا نشد.")
    comment = db.get(DownloadComment, comment_id)
    if not comment or comment.listing_id != row.id:
        raise HTTPException(status_code=404, detail="این نظر پیدا نشد.")
    if comment.visible_to_user_id is not None:
        # A private note is outside the public thread, so the public star count never
        # touches it; whoever can read it reads it, nobody votes on it.
        if comment.visible_to_user_id != user.id and not _is_staff(user):
            raise HTTPException(status_code=404, detail="این نظر پیدا نشد.")
        raise HTTPException(status_code=422, detail="نظر خصوصی ستاره نمی‌گیره.")
    if comment.author_id == user.id:
        raise HTTPException(status_code=422, detail="به نظر خودت نمی‌شه ستاره داد.")
    comment_guard.check_star_budget(user.id)
    existing = (db.query(CommentStar)
                  .filter(CommentStar.comment_id == comment.id, CommentStar.user_id == user.id)
                  .first())
    if existing is not None:
        db.delete(existing)
        starred = False
    else:
        db.add(CommentStar(comment_id=comment.id, user_id=user.id))
        starred = True
    db.flush()
    count = db.query(func.count(CommentStar.id)).filter(CommentStar.comment_id == comment.id).scalar() or 0
    comment.star_count = int(count)
    db.commit()
    return {"comment_id": comment.id, "star_count": int(count), "starred_by_me": starred}


# --- administrator review queue and full edit form ---

@router.get("/admin/downloads")
def admin_queue(status: str = "pending", q: str = "", page: int = 1,
                per_page: int = DEFAULT_PER_PAGE, limit: int | None = None,
                user: User = Depends(current_user), db: Session = Depends(get_db)):
    """The review queue, paged on the server with the status filter and search in the query."""
    if not has_capability(user, "moderate_listings", db):
        raise HTTPException(status_code=403,
                            detail="دیدن صف بررسی برای حساب تو خاموشه؛ از مالک بخواه روشنش کنه.")
    if limit is not None:
        per_page = limit
    query = db.query(DownloadListing)
    if status and status != "all":
        if status not in {"pending", "approved", "rejected", "unpublished"}:
            raise HTTPException(status_code=422, detail="Unknown status filter")
        query = query.filter(DownloadListing.status == status)
    needle = str(q or "").strip()[:100]
    if needle:
        like = "%" + needle.replace("%", "\\%").replace("_", "\\_") + "%"
        query = query.filter(or_(
            DownloadListing.title.ilike(like, escape="\\"),
            DownloadListing.slug.ilike(like, escape="\\"),
            DownloadListing.source_site_name.ilike(like, escape="\\"),
            DownloadListing.contributor_name.ilike(like, escape="\\"),
        ))
    rows, meta = paginate(query.order_by(DownloadListing.id.desc()), page, per_page)
    counts = dict(db.query(DownloadListing.status, func.count(DownloadListing.id))
                    .group_by(DownloadListing.status).all())
    registry = source_map(db)
    page_ids = [row.id for row in rows]
    sources = sources_lists(db, page_ids, registry)
    clients = clients_lists(db, page_ids, registry)
    summaries = edition_service.summary_map(db, page_ids)
    games = game_links.game_map(db, rows)
    company_map = _company_map(db, rows)
    return {"items": [_payload(row, include_private=True, registry=registry,
                               sources=sources.get(row.id), clients=clients.get(row.id),
                               summary=summaries.get(row.id), related_game=games.get(row.id),
                               company=company_map.get(row.id)) for row in rows],
            "counts": counts,
            "kinds": [{"value": key, "label": value} for key, value in KIND_LABELS_FA.items()],
            **meta}


@router.get("/admin/downloads/drafts")
def admin_drafts(q: str = "", page: int = 1, per_page: int = DEFAULT_PER_PAGE,
                 limit: int | None = None, user: User = Depends(current_user),
                 db: Session = Depends(get_db)):
    """Every draft of the whole team, newest first (release 50).

    A listing saved as «در انتظار بررسی» is an unfinished page, and it belongs to the team,
    not to the account that typed it: every content admin, admin and owner sees every draft
    here and can open any of them (the detail endpoint already answers a draft to any staff
    account). Nothing is public — the draft page is noindex with a «پیش‌نویس» notice, and a
    signed-out or member visitor still gets the API's 404.

    The author is read from the audit trail (the account that saved it), because a listing
    is no longer tied to an account; the credit name stays beside it.
    """
    if not (has_capability(user, "publish_listings", db)
            or has_capability(user, "moderate_listings", db)):
        raise HTTPException(status_code=403,
                            detail="دیدن پیش‌نویس‌ها برای حساب تو خاموشه؛ از مالک بخواه روشنش کنه.")
    if limit is not None:
        per_page = limit
    query = db.query(DownloadListing).filter(DownloadListing.status == "pending")
    needle = str(q or "").strip()[:100]
    if needle:
        like = "%" + needle.replace("%", "\\%").replace("_", "\\_") + "%"
        query = query.filter(or_(
            DownloadListing.title.ilike(like, escape="\\"),
            DownloadListing.slug.ilike(like, escape="\\"),
            DownloadListing.contributor_name.ilike(like, escape="\\"),
        ))
    rows, meta = paginate(query.order_by(DownloadListing.id.desc()), page, per_page)
    ids = [row.id for row in rows]
    authors: dict[int, dict] = {}
    if ids:
        trail = (db.query(AuditLog)
                   .filter(AuditLog.action.in_(["download.drafted", "download.published"]),
                           AuditLog.detail.in_([f"listing {listing_id}" for listing_id in ids]))
                   .order_by(AuditLog.id.desc()).all())
        wanted = {entry.user_id for entry in trail if entry.user_id}
        people = ({person.id: person for person in
                   db.query(User).filter(User.id.in_(wanted)).all()} if wanted else {})
        for entry in trail:
            try:
                listing_id = int(str(entry.detail).replace("listing ", ""))
            except (TypeError, ValueError):
                continue
            if listing_id in authors or not entry.user_id:
                continue
            person = people.get(entry.user_id)
            if person is None:
                continue
            authors[listing_id] = {"id": person.id, "username": person.username,
                                   "display_name": person.display_name or person.username,
                                   "role": person.role}
    summaries = edition_service.summary_map(db, ids)
    return {
        "items": [{
            "id": row.id,
            "slug": row.slug,
            "title": row.title,
            "kind": row.kind,
            "kind_label": KIND_LABELS_FA.get(row.kind, row.kind),
            "status": row.status,
            "status_label": "پیش‌نویس",
            "author": (authors.get(row.id) or {}).get("display_name") or row.contributor_name or "",
            "author_account": authors.get(row.id),
            "credit_name": row.contributor_name or "",
            "cover": (row.images or [""])[0] if row.images else "",
            "source_site_name": row.source_site_name or "",
            "url": site_urls.listing_path(row),
            "edit_url": f"/admin/downloads?open={row.id}",
            "parts_count": len(row.download_parts or [])
                             or int((summaries.get(row.id) or {}).get("parts_count") or 0),
            "editions_count": int((summaries.get(row.id) or {}).get("editions_count") or 0),
            "dlc_count": int((summaries.get(row.id) or {}).get("dlc_count") or 0),
            "view_count": int(row.view_count or 0),
            "created_at": _iso(row.created_at),
            "updated_at": _iso(row.updated_at),
        } for row in rows],
        "total": int(meta.get("total") or len(rows)),
        **meta,
    }


@router.put("/admin/downloads/{listing_id}")
def admin_update_listing(listing_id: int, data: DownloadAdminUpdateIn, request: Request,
                         background_tasks: BackgroundTasks,
                         user: User = Depends(current_user), db: Session = Depends(get_db)):
    """The full edit form: every field, plus the sources, client logos and editions.

    A save replaces exactly the lists that were sent. A list that is not in the request is
    left as it is, so a panel that only edits the title cannot wipe the editions.
    """
    if not has_capability(user, "publish_listings", db):
        raise HTTPException(status_code=403,
                            detail="ویرایش مطلب برای حساب تو خاموشه؛ از مالک بخواه روشنش کنه.")
    row = db.get(DownloadListing, listing_id)
    if not row:
        raise HTTPException(status_code=404, detail="Listing not found")
    previous_images = list(row.images or [])
    sent = data.model_fields_set
    previous_appearance = dict(row.pro_appearance) if isinstance(row.pro_appearance, dict) else {}
    new_appearance = row.pro_appearance
    if "pro_appearance" in sent:
        # Release 78: only an active Pro account may set the special look, and only on a
        # listing that is its own (a listing credited to another account needs the owner).
        if not pro_service.is_pro(user):
            raise HTTPException(status_code=403, detail=pro_service.PRO_DENIED_FA)
        if row.contributor_id and row.contributor_id != user.id and user.role != "owner":
            raise HTTPException(status_code=403,
                                detail="ظاهر خاص فقط روی مطلب‌های خودت بازه.")
        try:
            new_appearance = pro_service.normalize_appearance(
                data.pro_appearance.model_dump() if data.pro_appearance else None)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from None
        if new_appearance and new_appearance.get("background_image"):
            new_appearance["background_image"] = image_mirror.mirror_optional(
                new_appearance["background_image"]) or new_appearance["background_image"]
    try:
        raw = data.model_dump()
        fallbacks = {
            "title": row.title, "kind": row.kind, "summary": row.summary,
            "description": row.description, "body": row.body,
            "source_site_name": row.source_site_name, "source_site_url": row.source_site_url,
            "source_site_logo": row.source_site_logo, "images": list(row.images or []),
            "gallery_media": list(getattr(row, "gallery_media", None) or []),
            "requirements_min": row.requirements_min,
            "requirements_recommended": row.requirements_recommended,
            "companies": list(row.companies or []),
            "download_parts": list(row.download_parts or []),
            "archive_password": row.archive_password, "tags": dedupe_tags(row.tags or []),
            "contributor_name": row.contributor_name, "file_size_label": row.file_size_label,
            "file_format": row.file_format or "", "version": row.version or "",
            "video_url": row.video_url or "", "game_listing_id": row.game_listing_id,
            "ai_declared": bool(getattr(row, "ai_declared", False)),
            "price_toman": getattr(row, "price_toman", None),
        }
        for key, value in fallbacks.items():
            if key not in sent:
                raw[key] = value
        clean = validate_listing_payload(raw, require_parts=False)
        if "images" in sent:
            try:
                clean["images"] = image_mirror.validate_and_mirror_images(clean.get("images") or [])
            except ValueError as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from None
        new_game_id = row.game_listing_id
        if "game_listing_id" in sent:
            if data.game_listing_id == row.game_listing_id:
                new_game_id = row.game_listing_id
            else:
                try:
                    new_game_id = game_links.resolve_game_listing_id(
                        db, data.game_listing_id, listing_id=row.id)
                except ValueError as exc:
                    raise HTTPException(status_code=422, detail=str(exc)) from None
        sources = clients = None
        if "source_ids" in sent or "source_id" in sent:
            picks = data.source_ids if "source_ids" in sent else ([data.source_id] if data.source_id else [])
            sources, _ignored = _apply_lists(db, clean, source_ids=picks, client_ids=None)
        if "client_ids" in sent:
            _ignored, clients = _apply_lists(db, clean, source_ids=None, client_ids=data.client_ids)
        edition_rows = None
        if "editions" in sent:
            edition_rows = edition_service.normalize_editions(
                [item.model_dump() for item in (data.editions or [])])
    except DownloadValidationError as exc:
        raise field_error(exc.field, exc.message) from None
    previous_tags = list(row.tags or []) + list(row.tags_pending or [])
    clean = _apply_tags(db, clean, user)

    for key, value in clean.items():
        setattr(row, key, value)
    if "pro_appearance" in sent:
        row.pro_appearance = new_appearance
    if "game_listing_id" in sent:
        row.game_listing_id = new_game_id
    if "company_id" in sent or "company_name" in sent or "companies" in sent:
        try:
            company_service.ensure_for_listing(
                db, row,
                company_id=(data.company_id if "company_id" in sent else None),
                company_name=(data.company_name if "company_name" in sent else ""),
            )
        except DownloadValidationError as exc:
            raise field_error(exc.field, exc.message) from None
    if "moderation_note" in sent:
        row.moderation_note = data.moderation_note.strip()[:500]
    if "pinned_related" in sent:
        pinned = []
        for value in data.pinned_related[:10]:
            other = db.get(DownloadListing, int(value)) if str(value).isdigit() or isinstance(value, int) else None
            if other and other.id != row.id:
                pinned.append(other.id)
        row.pinned_related = pinned
    db.flush()
    if sources is not None:
        set_links(db, ListingSource, row.id, sources)
    if clients is not None:
        set_links(db, ListingClient, row.id, clients)
    if edition_rows is not None:
        try:
            edition_service.sync(db, row, [dict(item) for item in edition_rows])
        except DownloadValidationError as exc:
            db.rollback()
            raise field_error(exc.field, exc.message) from None
    db.flush()

    now = datetime.now(timezone.utc)
    if "images" in sent or getattr(row, "adult_checked_at", None) is None:
        # Release 102: a changed gallery (or an unchecked listing) is judged again; a staff
        # manual flag is kept as it is by the service.
        try:
            adult_service.apply_auto_flag(row)
        except Exception:                               # noqa: BLE001 - never block an edit
            log.exception("adult heuristic failed for listing %s", row.id)
    if "images" in sent or "ai_declared" in sent or getattr(row, "ai_checked_at", None) is None:
        # Release 108: the AI-signature check runs again when the gallery changed or the
        # listing was never checked; ai_declared is whatever the form sent (or kept above).
        try:
            ai_service.apply_to_listing(row, fetch_remote=True)
        except Exception:                               # noqa: BLE001 - never block an edit
            log.exception("ai check failed for listing %s", row.id)
    became_approved = False
    if data.status and data.status != row.status:
        problem = _approval_problem(db, row) if data.status == PUBLIC_STATUS else None
        if problem:
            raise HTTPException(status_code=422, detail=problem)
        row.status = data.status
        if data.status == PUBLIC_STATUS:
            row.published_at = row.published_at or now
            became_approved = True
        else:
            row.published_at = None
        row.reviewed_by_id = user.id
    row.updated_at = now
    telegram_queued = (telegram_channel.post_listing(db, row) is not None) if became_approved else False
    # The version may have changed in this edit, so the patch summary is re-derived from the
    # entries themselves (the newest entry still wins over the listing's own label).
    patch_service.recount(db, row)
    recount_tags(db, previous_tags + list(row.tags or []) + list(row.tags_pending or []))
    audit(db, user.id, "download.updated", request, f"listing {row.id}")
    db.commit()
    if "images" in sent:
        # release 46: a mirrored file this edit no longer uses anywhere goes now.
        image_mirror.release_unused(db, previous_images)
    if "pro_appearance" in sent:
        old_bg = previous_appearance.get("background_image") if isinstance(previous_appearance, dict) else ""
        new_bg = (new_appearance or {}).get("background_image") if isinstance(new_appearance, dict) else ""
        if old_bg and old_bg != new_bg:
            image_mirror.release_unused(db, [old_bg])
    if telegram_queued:
        background_tasks.add_task(telegram_channel.flush_outbox_background)
    db.refresh(row)
    registry = source_map(db)
    updated_game = game_links.game_for(db, row)
    return {"listing": _payload(row, include_private=True, registry=registry,
                                sources=listing_sources(db, row.id, registry),
                                clients=listing_clients(db, row.id, registry),
                                summary=edition_service.summary_for(db, row.id),
                                editions=[edition_service.payload(item)
                                          for item in edition_service.list_for(db, row.id)],
                                related_game=game_links.mini_listing(updated_game) if updated_game else None)}


@router.delete("/admin/downloads/{listing_id}")
def admin_delete_listing(listing_id: int, request: Request, user: User = Depends(current_user),
                         db: Session = Depends(get_db)):
    """Delete a listing for good, with everything that hangs off it.

    Owner and admin only: a content admin may withdraw or reject a listing, but a real
    delete is not theirs. One transaction: every child row is removed explicitly (so a
    database whose foreign keys are not enforced still ends clean), the tag counts are
    recounted and an audit row keeps who removed which listing.
    """
    if not has_capability(user, "delete_listings", db):
        raise HTTPException(status_code=403,
                            detail="حذف کامل مطلب برای حساب تو خاموشه؛ از مالک بخواه روشنش کنه.")
    row = db.get(DownloadListing, int(listing_id))
    if not row:
        raise HTTPException(status_code=404, detail="Listing not found")
    listing_pk = row.id
    title = row.title or ""
    previous_tags = list(row.tags or []) + list(row.tags_pending or [])
    try:
        comment_ids = [item[0] for item in
                       db.query(DownloadComment.id).filter(DownloadComment.listing_id == listing_pk).all()]
        if comment_ids:
            db.query(CommentStar).filter(CommentStar.comment_id.in_(comment_ids)).delete(
                synchronize_session=False)
        db.query(DownloadComment).filter(DownloadComment.listing_id == listing_pk).delete(
            synchronize_session=False)
        for model in (ListingPatch, ListingEdition, ListingSource, ListingClient,
                      ListingFavourite, ListingView, ListingRating, ListingReport,
                      TelegramOutbox):
            db.query(model).filter(model.listing_id == listing_pk).delete(synchronize_session=False)
        # Feedback is a visitor's own message: keep it, only unlink it from the listing.
        db.query(Feedback).filter(Feedback.listing_id == listing_pk).update(
            {Feedback.listing_id: None}, synchronize_session=False)
        db.delete(row)
        db.flush()
        recount_tags(db, previous_tags)
        audit(db, user.id, "download.deleted", request,
              f"listing {listing_pk} «{title}» by {user.username}")
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {"ok": True, "deleted": listing_pk}


@router.post("/admin/downloads/{listing_id}/moderate")
def moderate_download(listing_id: int, data: DownloadModerationIn, request: Request,
                      background_tasks: BackgroundTasks,
                      user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not has_capability(user, "moderate_listings", db):
        raise HTTPException(status_code=403,
                            detail="بررسی و تأیید مطلب برای حساب تو خاموشه؛ از مالک بخواه روشنش کنه.")
    row = db.get(DownloadListing, listing_id)
    if not row:
        raise HTTPException(status_code=404, detail="Listing not found")
    if data.action == "reject" and not data.note.strip():
        raise HTTPException(status_code=422, detail="برای رد کردن، دلیل را در یادداشت بنویس.")
    if data.action == "approve":
        problem = _approval_problem(db, row)
        if problem:
            raise HTTPException(status_code=422, detail=problem)

    now = datetime.now(timezone.utc)
    if data.action == "approve":
        row.status = PUBLIC_STATUS
        row.published_at = row.published_at or now
    elif data.action == "reject":
        row.status = "rejected"
        row.published_at = None
    else:
        row.status = "unpublished"
        row.published_at = None
    row.moderation_note = data.note.strip()[:500]
    row.reviewed_by_id = user.id
    row.updated_at = now
    recount_tags(db, list(row.tags or []))
    telegram_queued = (data.action == "approve" and telegram_channel.post_listing(db, row) is not None)
    audit(db, user.id, f"download.{data.action}", request, f"listing {row.id}")
    db.commit()
    if telegram_queued:
        background_tasks.add_task(telegram_channel.flush_outbox_background)
    db.refresh(row)
    registry = source_map(db)
    moderated_game = game_links.game_for(db, row)
    return {"listing": _payload(row, include_private=True, registry=registry,
                                related_game=game_links.mini_listing(moderated_game) if moderated_game else None)}


# --- patch notes («اخبار و تغییرات»), Steam-style: many entries per listing ---

def _patch_listing(db: Session, listing_id: int, user: User) -> DownloadListing:
    row = db.get(DownloadListing, int(listing_id))
    if not row:
        raise HTTPException(status_code=404, detail="Listing not found")
    if not patch_service.can_edit(user, row, db):
        raise HTTPException(status_code=403, detail="اجازهٔ نوشتن تغییرات برای این مطلب را نداری.")
    return row


@router.get("/admin/downloads/{listing_id}/patches")
def admin_list_patches(listing_id: int, user: User = Depends(current_user),
                       db: Session = Depends(get_db)):
    """Every entry of one listing's update feed, newest first, for the editing panel."""
    row = _patch_listing(db, listing_id, user)
    rows = patch_service.newest_first(
        db.query(ListingPatch).filter(ListingPatch.listing_id == row.id)).all()
    return {"items": [patch_service.payload(item) for item in rows], "total": len(rows)}


@router.post("/admin/downloads/{listing_id}/patches", status_code=201)
def admin_create_patch(listing_id: int, data: ListingPatchIn, request: Request,
                       background_tasks: BackgroundTasks,
                       user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Add one entry. Staff, or the listing's own author for their own listing."""
    row = _patch_listing(db, listing_id, user)
    existing_patches = db.query(ListingPatch).filter(ListingPatch.listing_id == row.id).count()
    if existing_patches >= MAX_PATCHES_PER_LISTING:
        raise HTTPException(status_code=422,
                            detail=f"حداکثر {MAX_PATCHES_PER_LISTING} تغییر برای هر مطلب مجاز است.")
    try:
        clean = patch_service.clean_patch(data.model_dump())
    except DownloadValidationError as exc:
        raise field_error(exc.field, exc.message) from None
    patch = ListingPatch(listing_id=row.id, created_by=user.id, **clean)
    db.add(patch)
    db.flush()
    patch_service.recount(db, row)
    telegram_queued = (telegram_channel.enqueue_patch(db, row, patch) is not None)
    audit(db, user.id, "download.patch_added", request, f"listing {row.id} patch {patch.id}")
    db.commit()
    if telegram_queued:
        background_tasks.add_task(telegram_channel.flush_outbox_background)
    db.refresh(patch)
    return {"patch": patch_service.payload(patch), "listing_id": row.id}


@router.patch("/admin/downloads/patches/{patch_id}")
def admin_update_patch(patch_id: int, data: ListingPatchUpdateIn, request: Request,
                       user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Edit one entry in place; only the fields sent are touched."""
    patch = db.get(ListingPatch, int(patch_id))
    if not patch:
        raise HTTPException(status_code=404, detail="Patch not found")
    row = _patch_listing(db, patch.listing_id, user)
    try:
        clean = patch_service.clean_patch(data.model_dump(exclude_unset=True), partial=True)
    except DownloadValidationError as exc:
        raise field_error(exc.field, exc.message) from None
    for key, value in clean.items():
        setattr(patch, key, value)
    sql_now = datetime.now(timezone.utc)
    patch.updated_at = sql_now
    patch_service.recount(db, row)
    audit(db, user.id, "download.patch_updated", request, f"listing {row.id} patch {patch.id}")
    db.commit()
    db.refresh(patch)
    return {"patch": patch_service.payload(patch), "listing_id": row.id}


@router.delete("/admin/downloads/patches/{patch_id}")
def admin_delete_patch(patch_id: int, request: Request, user: User = Depends(current_user),
                       db: Session = Depends(get_db)):
    """Remove one entry. The listing's own summary is recomputed after it."""
    patch = db.get(ListingPatch, int(patch_id))
    if not patch:
        raise HTTPException(status_code=404, detail="Patch not found")
    row = _patch_listing(db, patch.listing_id, user)
    listing_id = row.id
    db.delete(patch)
    db.flush()
    patch_service.recount(db, row)
    audit(db, user.id, "download.patch_deleted", request, f"listing {listing_id} patch {patch_id}")
    db.commit()
    return {"ok": True, "listing_id": listing_id, "patch_count": int(row.patch_count or 0)}


# --- editions and DLCs («نسخه‌ها و DLCها»), many per listing -------------------------------

def _edition_listing(db: Session, listing_id: int, user: User) -> DownloadListing:
    """The listing whose editions are being written, or a refusal the panel can show."""
    if not has_capability(user, "publish_listings", db):
        raise HTTPException(status_code=403,
                            detail="اجازهٔ نوشتن نسخه‌ها برای این مطلب را نداری؛ این قابلیت خاموشه.")
    row = db.get(DownloadListing, int(listing_id))
    if not row:
        raise HTTPException(status_code=404, detail="Listing not found")
    return row


def _assert_default_free(db: Session, listing_id: int, platform: str, kind: str,
                         exclude_id: int | None = None) -> None:
    """At most one default per (platform, kind): the second one is refused, not swapped."""
    query = (db.query(ListingEdition.id)
               .filter(ListingEdition.listing_id == listing_id,
                       ListingEdition.platform == platform,
                       ListingEdition.kind == kind,
                       ListingEdition.is_default.is_(True)))
    if exclude_id is not None:
        query = query.filter(ListingEdition.id != exclude_id)
    if query.first() is not None:
        raise HTTPException(status_code=422,
                            detail="برای هر پلتفرم فقط یک نسخه می‌تواند پیش‌فرض باشد.")


def _editions_payload(db: Session, listing_id: int) -> dict:
    rows = edition_service.list_for(db, listing_id)
    return {"items": [edition_service.payload(row) for row in rows], "total": len(rows),
            "summary": edition_service.summary(rows)}


@router.get("/admin/downloads/{listing_id}/editions")
def admin_list_editions(listing_id: int, user: User = Depends(current_user),
                        db: Session = Depends(get_db)):
    """Every edition and DLC of one listing, in display order, with its parts."""
    row = _edition_listing(db, listing_id, user)
    return _editions_payload(db, row.id)


@router.post("/admin/downloads/{listing_id}/editions", status_code=201)
def admin_create_edition(listing_id: int, data: EditionCreateIn, request: Request,
                         user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Add one edition or DLC. At most MAX_EDITIONS (10) per listing; one default per platform and kind."""
    row = _edition_listing(db, listing_id, user)
    existing = edition_service.list_for(db, row.id)
    if len(existing) >= edition_service.MAX_EDITIONS:
        raise HTTPException(status_code=422,
                            detail=f"حداکثر {edition_service.MAX_EDITIONS} نسخه برای هر مطلب مجاز است.")
    try:
        clean = edition_service.clean_edition(data.model_dump())
    except DownloadValidationError as exc:
        raise field_error(exc.field, exc.message) from None
    if clean["is_default"]:
        _assert_default_free(db, row.id, clean["platform"], clean["kind"])
    clean.pop("id", None)
    edition = ListingEdition(listing_id=row.id, sort_order=len(existing), **clean)
    db.add(edition)
    db.flush()
    audit(db, user.id, "download.edition_added", request, f"listing {row.id} edition {edition.id}")
    db.commit()
    db.refresh(edition)
    return {"edition": edition_service.payload(edition),
            "summary": edition_service.summary_for(db, row.id)}


@router.patch("/admin/downloads/editions/{edition_id}")
def admin_update_edition(edition_id: int, data: EditionUpdateIn, request: Request,
                         user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Edit one edition in place; only the fields sent are touched."""
    edition = db.get(ListingEdition, int(edition_id))
    if not edition:
        raise HTTPException(status_code=404, detail="Edition not found")
    row = _edition_listing(db, edition.listing_id, user)
    merged = {
        "kind": edition.kind, "platform": edition.platform, "title": edition.title,
        "version": edition.version, "size_label": edition.size_label,
        "file_format": edition.file_format, "notes": edition.notes,
        "archive_password": edition.archive_password, "is_default": bool(edition.is_default),
        "download_parts": list(edition.download_parts or []),
    }
    merged.update({key: value for key, value in data.model_dump(exclude_unset=True).items()
                   if value is not None})
    try:
        clean = edition_service.clean_edition(merged)
    except DownloadValidationError as exc:
        raise field_error(exc.field, exc.message) from None
    if clean["is_default"]:
        _assert_default_free(db, row.id, clean["platform"], clean["kind"], exclude_id=edition.id)
    clean.pop("id", None)
    for key, value in clean.items():
        setattr(edition, key, value)
    audit(db, user.id, "download.edition_updated", request, f"listing {row.id} edition {edition.id}")
    db.commit()
    db.refresh(edition)
    return {"edition": edition_service.payload(edition),
            "summary": edition_service.summary_for(db, row.id)}


@router.delete("/admin/downloads/editions/{edition_id}")
def admin_delete_edition(edition_id: int, request: Request, user: User = Depends(current_user),
                         db: Session = Depends(get_db)):
    """Remove one edition. The listing keeps its own parts as the default edition."""
    edition = db.get(ListingEdition, int(edition_id))
    if not edition:
        raise HTTPException(status_code=404, detail="Edition not found")
    row = _edition_listing(db, edition.listing_id, user)
    listing_id = row.id
    db.delete(edition)
    db.flush()
    audit(db, user.id, "download.edition_deleted", request, f"listing {listing_id} edition {edition_id}")
    db.commit()
    return {"ok": True, "listing_id": listing_id,
            "summary": edition_service.summary_for(db, listing_id)}


@router.post("/admin/downloads/{listing_id}/editions/reorder")
def admin_reorder_editions(listing_id: int, data: EditionReorderIn, request: Request,
                           user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Set the display order: the ids in the order the panel shows them, top to bottom."""
    row = _edition_listing(db, listing_id, user)
    rows = {item.id: item for item in edition_service.list_for(db, row.id)}
    for index, edition_id in enumerate(data.ids):
        item = rows.get(int(edition_id))
        if item is not None:
            item.sort_order = index
    audit(db, user.id, "download.editions_reordered", request, f"listing {row.id}")
    db.commit()
    return _editions_payload(db, row.id)


@router.patch("/admin/downloads/{listing_id}/adult")
def set_listing_adult(listing_id: int, data: AdultFlagIn, request: Request,
                      user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Release 102: the staff 18+ toggle of one listing (manual always wins over the heuristic)."""
    if not has_capability(user, "publish_listings", db):
        raise HTTPException(status_code=403,
                            detail="علامت ۱۸+ برای حساب تو خاموشه؛ از مالک بخواه روشنش کنه.")
    row = db.get(DownloadListing, listing_id)
    if not row:
        raise HTTPException(status_code=404, detail="Listing not found")
    row.is_adult = bool(data.is_adult)
    row.adult_source = "manual"
    row.adult_checked_at = datetime.now(timezone.utc)
    audit(db, user.id, "download.adult", request,
          f"listing {row.id} adult={'1' if row.is_adult else '0'}")
    db.commit()
    db.refresh(row)
    return {"id": row.id, "is_adult": bool(row.is_adult),
            "adult_source": row.adult_source,
            "message": "علامت +۱۸ ثبت شد." if row.is_adult else "علامت +۱۸ برداشته شد."}


@router.post("/admin/downloads/adult-scan")
def scan_listings_adult(request: Request, data: AdultScanIn | None = None,
                        user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Release 102: run the local image heuristic over listings that were never checked.

    Returns how many listings and pictures were read and how many were flagged; pass
    ``force: true`` to judge every listing again (manual flags stay manual).
    """
    if not has_capability(user, "publish_listings", db):
        raise HTTPException(status_code=403,
                            detail="اسکن ۱۸+ برای حساب تو خاموشه؛ از مالک بخواه روشنش کنه.")
    payload = data or AdultScanIn()
    result = adult_service.scan(db, limit=payload.limit, force=bool(payload.force))
    audit(db, user.id, "download.adult_scan", request,
          f"checked={result['checked']} flagged={result['flagged']} images={result['images']}")
    db.commit()
    return result


@router.patch("/admin/downloads/{listing_id}/ai")
def set_listing_ai_declared(listing_id: int, data: AIDeclaredIn, request: Request,
                            user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Release 108: staff toggle of the «ساخته شده با هوش مصنوعی» badge of one listing."""
    if not has_capability(user, "publish_listings", db):
        raise HTTPException(status_code=403, detail=CAPABILITY_DENIED_FA)
    row = db.get(DownloadListing, listing_id)
    if not row:
        raise HTTPException(status_code=404, detail="Listing not found")
    row.ai_declared = bool(data.ai_declared)
    audit(db, user.id, "download.ai_declared", request,
          f"listing {row.id} ai_declared={1 if row.ai_declared else 0}")
    db.commit()
    db.refresh(row)
    return {
        "id": row.id,
        "ai_declared": bool(row.ai_declared),
        "ai_detected": bool(getattr(row, "ai_detected", False)),
        "ai_made": bool(row.ai_declared or getattr(row, "ai_detected", False)),
        "message": "علامت «ساخته شده با هوش مصنوعی» ثبت شد." if row.ai_declared
                   else "علامت «ساخته شده با هوش مصنوعی» برداشته شد.",
    }


@router.post("/admin/downloads/{listing_id}/ai-check")
def check_listing_ai(listing_id: int, request: Request,
                     user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Release 108: the panel action «بررسی هوش مصنوعی» — runs on this listing's images."""
    if not has_capability(user, "publish_listings", db):
        raise HTTPException(status_code=403, detail=CAPABILITY_DENIED_FA)
    row = db.get(DownloadListing, listing_id)
    if not row:
        raise HTTPException(status_code=404, detail="Listing not found")
    try:
        result = ai_service.apply_to_listing(row, force=True, fetch_remote=True)
    except Exception:                                   # noqa: BLE001
        log.exception("ai check failed for listing %s", row.id)
        result = {"detected": False, "reasons": [], "images_checked": 0, "images_failed": 0}
    audit(db, user.id, "download.ai_check", request,
          f"listing {row.id} detected={1 if row.ai_detected else 0}")
    db.commit()
    db.refresh(row)
    return {
        "id": row.id,
        "ai_detected": bool(row.ai_detected),
        "ai_declared": bool(getattr(row, "ai_declared", False)),
        "ai_made": bool(row.ai_declared or row.ai_detected),
        "ai_reasons": list(row.ai_reasons or []),
        "ai_checked_at": _iso(row.ai_checked_at),
        "checked": result,
        "message": ("نشانه ساخت با هوش مصنوعی پیدا شد؛ مطلب علامت خورد." if row.ai_detected
                    else "نشانه‌ای از ساخت با هوش مصنوعی پیدا نشد."),
    }


@router.post("/admin/downloads/ai-scan")
def scan_listings_ai(request: Request, data: AIScanIn | None = None,
                     user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Release 108: run the AI-signature check over listings that were never checked."""
    if not has_capability(user, "publish_listings", db):
        raise HTTPException(status_code=403, detail=CAPABILITY_DENIED_FA)
    payload = data or AIScanIn()
    result = ai_service.scan_listings(db, limit=payload.limit, force=bool(payload.force))
    audit(db, user.id, "download.ai_scan", request,
          f"checked={result['checked']} flagged={result['flagged']}")
    db.commit()
    return result
