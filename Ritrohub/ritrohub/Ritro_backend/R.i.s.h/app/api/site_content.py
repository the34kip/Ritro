"""Public identity delivery and owner-only immutable draft/publish/restore workflow."""
import copy
import logging
import os
import json
import re
from pathlib import Path
from uuid import uuid4
from datetime import datetime, timezone
from urllib.parse import urlparse
from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile, File
from fastapi.responses import Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session
from app.api.deps import require_capability
from app.db.session import get_db
from app.models import SiteContentVersion, User
from app.services.accounts import audit
from app.services import image_mirror
from app.services import webp_media
from app.services import sharecards

log = logging.getLogger("ritro.site_content")
router = APIRouter(tags=["website identity"])
DEFAULT_CONTENT = {
    "brand": {"name": "Ritrohub", "tagline": "دنیای مود و فارسی‌ساز", "description": "یه جای مستقل برای جامعهٔ بازی.", "logo": "/assets/brand/website/ritrohub-tile-512.webp?v=4"},
    "navigation": [
        {"label": "خانه", "href": "/"}, {"label": "دانلودها", "href": "/downloads"},
        {"label": "بازی‌ها", "href": "/games"}, {"label": "مودها", "href": "/mods"},
        {"label": "فارسی‌سازها", "href": "/localizations"}, {"label": "ابزار", "href": "/tools"},
        {"label": "برچسب‌ها", "href": "/tags"},
        {"label": "جست‌وجو", "href": "/search"},
        {"label": "وبلاگ", "href": "/weblog"}, {"label": "راهنما", "href": "/guides"}, {"label": "پشتیبانی", "href": "/support"}
    ],
    "home": {"eyebrow": "RITRO / GAMING ECOSYSTEM", "title": "دنیای بازی‌هات رو\nبه زبون خودت ببین.", "description": "بازی، مود و فارسی‌ساز از سایت‌های مختلف، همه یه جا؛ پیدا کن و دانلود کن.", "primaryCta": "دیدن دانلودها", "secondaryCta": "Ritro چیه؟"},
    "footer": {"description": "یه جای مستقل برای پیدا کردن و دانلود بازی، مود و فارسی‌ساز.", "motto": "منبع هر مطلب رو نشون بده؛ قبل از انتشار بررسی‌اش کن."},
    "labels": {"downloads": "دانلودها", "featured": "پیشنهادی", "games": "بازی‌ها", "mods": "مودها",
               "tools": "ابزارها"},
    "donation": {"url": "https://donito.me/ritro", "label": "حمایت از Ritro", "enabled": True},
    "links": {"telegram": "https://t.me/ritro_peak", "support": "", "contactEmail": ""},
    # Optional e-trust badge (نماد اعتماد) for the footer: an image and the page it opens.
    # Empty means the slot stays hidden. Both are set in /admin/identity.
    "trust_badge_image": "",
    "trust_badge_url": "",
    "appearance": {"background": "plain", "surface": "black", "textureOpacity": 0, "radius": 12,
                   "background_image": "", "background_opacity": 40, "pixelated": True,
                   "background_preset": "image", "accent": "#EAEAEA"},
}

HEX_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")

# Background presets the admin page offers (same list as frontend BG_PRESETS).
BACKGROUND_PRESETS = {"plain", "checker", "dots", "scanlines", "grid", "glow", "image", "noise"}


def _clean_hex(value, fallback: str, field: str) -> str:
    """A 6-digit hex colour, normalised to lower case; empty falls back to the default."""
    if value is None or value == "":
        return fallback
    if not isinstance(value, str) or not HEX_COLOR.match(value.strip()):
        raise ValueError(f"{field} must be a hex colour like #ffffff")
    return value.strip().lower()


def _clean_media_path(value, field: str, *, max_length: int = 2048) -> str:
    """An /assets, /data/uploads or http(s) address; empty is allowed."""
    if value is None:
        return ""
    if not isinstance(value, str) or len(value) > max_length:
        raise ValueError(f"Invalid {field}")
    text = value.strip()
    if not text:
        return ""
    parsed = urlparse(text)
    local = text.startswith("/assets/") or text.startswith("/data/uploads/")
    remote = parsed.scheme in {"http", "https"} and bool(parsed.netloc)
    unsafe = any(ch in text for ch in "\"'()<> \t\r\n")
    if text.startswith("//") or unsafe or not (local or remote):
        raise ValueError(f"Invalid {field}")
    return text


# The channel and the contact address are the owner's to set. Nothing invents a second one:
# every value that goes on the page comes from ``links`` in this content, and an empty value
# hides its block instead of falling back to a made-up handle.
TELEGRAM_HOSTS = {"t.me", "telegram.me", "telegram.dog"}
EMAIL_SHAPE = re.compile(r"^[^@\s]{1,64}@[^@\s.]+(?:\.[^@\s.]+)+$")

class DraftIn(BaseModel):
    content: dict = Field(min_length=1)
    note: str = Field(default="", max_length=240)

    @field_validator("content")
    @classmethod
    def validate_size(cls, value):
        if len(json.dumps(value, ensure_ascii=False)) > 100_000:
            raise ValueError("Website content must be smaller than 100 KB")
        required = {"brand": dict, "navigation": list, "home": dict, "footer": dict, "labels": dict}
        for key, expected in required.items():
            if not isinstance(value.get(key), expected):
                raise ValueError(f"Content requires a valid {key} section")
        brand = value["brand"]
        for key in ("name", "tagline", "description", "logo"):
            if not isinstance(brand.get(key), str) or len(brand[key]) > 500:
                raise ValueError(f"Invalid brand.{key}")
        logo = urlparse(brand["logo"])
        if brand["logo"] and not (brand["logo"].startswith("/assets/")
                                  or brand["logo"].startswith("/data/uploads/")
                                  or (logo.scheme in {"http", "https"} and logo.netloc)):
            raise ValueError("Logo must be an /assets or /data/uploads path or an http(s) URL")
        appearance = value.get("appearance", {})
        if not isinstance(appearance, dict):
            raise ValueError("appearance must be an object")
        if appearance:
            if appearance.get("background", "plain") not in {"plain", "grid", "scanline"}:
                raise ValueError("Unsupported appearance.background")
            if appearance.get("surface", "black") not in {"dark", "black"}:
                raise ValueError("Unsupported appearance.surface")
            opacity = appearance.get("textureOpacity", 0)
            if isinstance(opacity, bool) or not isinstance(opacity, (int, float)) or not 0 <= opacity <= 0.35:
                raise ValueError("appearance.textureOpacity must be between 0 and 0.35")
            radius = appearance.get("radius", 12)
            if isinstance(radius, bool) or not isinstance(radius, int) or not 8 <= radius <= 24:
                raise ValueError("appearance.radius must be an integer between 8 and 24")
            preset = appearance.get("background_preset", "image")
            if not isinstance(preset, str) or preset not in BACKGROUND_PRESETS:
                raise ValueError("Unsupported appearance.background_preset")
            background_image = appearance.get("background_image", "")
            if not isinstance(background_image, str) or len(background_image) > 2048:
                raise ValueError("Invalid appearance.background_image")
            background_image = background_image.strip()
            if background_image:
                parsed_background = urlparse(background_image)
                local_path = (background_image.startswith("/assets/") or background_image.startswith("/data/uploads/"))
                remote_path = parsed_background.scheme in {"http", "https"} and bool(parsed_background.netloc)
                unsafe_chars = any(ch in background_image for ch in "\"'()<> \t\r\n")
                if background_image.startswith("//") or unsafe_chars or not (local_path or remote_path):
                    raise ValueError("Background image must be an /assets or /data/uploads path or an http(s) URL")
            background_opacity = appearance.get("background_opacity", 40)
            if isinstance(background_opacity, bool) or not isinstance(background_opacity, int) or not 0 <= background_opacity <= 60:
                raise ValueError("appearance.background_opacity must be an integer between 0 and 60")
            if not isinstance(appearance.get("pixelated", True), bool):
                raise ValueError("appearance.pixelated must be boolean")
            appearance["accent"] = _clean_hex(appearance.get("accent"), "#EAEAEA", "appearance.accent")
        # Ads removed from the site (owner 2026-12-23); an old draft ads key is dropped.
        value.pop("ads", None)
        donation = value.get("donation", {})
        if not isinstance(donation, dict):
            raise ValueError("donation must be an object")
        donation_url = donation.get("url", "")
        parsed_donation = urlparse(donation_url) if isinstance(donation_url, str) else None
        if donation_url and (not parsed_donation or parsed_donation.scheme != "https" or not parsed_donation.netloc):
            raise ValueError("Donation link must be a valid HTTPS URL")
        if not isinstance(donation.get("enabled", False), bool):
            raise ValueError("donation.enabled must be boolean")
        if not isinstance(donation.get("label", ""), str) or len(donation.get("label", "")) > 60:
            raise ValueError("Donation label must be at most 60 characters")
        links = value.get("links", {})
        if not isinstance(links, dict):
            raise ValueError("links must be an object")
        for key in ("telegram", "support", "contactEmail"):
            field = links.get(key)
            if isinstance(field, str):
                links[key] = field.strip()
        telegram = links.get("telegram", "")
        if telegram:
            parsed_telegram = urlparse(telegram) if isinstance(telegram, str) else None
            if (not isinstance(telegram, str) or len(telegram) > 200 or not parsed_telegram
                    or parsed_telegram.scheme != "https"
                    or parsed_telegram.netloc.lower() not in TELEGRAM_HOSTS
                    or len(parsed_telegram.path.strip("/")) < 2):
                raise ValueError("links.telegram must be an https://t.me/<channel> address")
        support = links.get("support", "")
        if support:
            parsed_support = urlparse(support) if isinstance(support, str) else None
            if (not isinstance(support, str) or len(support) > 500 or not parsed_support
                    or parsed_support.scheme != "https" or not parsed_support.netloc):
                raise ValueError("links.support must be a valid HTTPS URL")
        contact_email = links.get("contactEmail", "")
        if contact_email:
            if not isinstance(contact_email, str) or len(contact_email) > 200 or not EMAIL_SHAPE.match(contact_email):
                raise ValueError("links.contactEmail must be an email address")
        badge_image = value.get("trust_badge_image", "")
        if not isinstance(badge_image, str) or len(badge_image) > 500:
            raise ValueError("Invalid trust_badge_image")
        badge_image = badge_image.strip()
        if badge_image:
            parsed_badge = urlparse(badge_image)
            local_badge = badge_image.startswith("/assets/") or badge_image.startswith("/data/uploads/")
            remote_badge = parsed_badge.scheme in {"http", "https"} and bool(parsed_badge.netloc)
            unsafe_badge = any(ch in badge_image for ch in "\"'()<> \t\r\n")
            if badge_image.startswith("//") or unsafe_badge or not (local_badge or remote_badge):
                raise ValueError("Trust badge image must be an /assets or /data/uploads path or an http(s) URL")
        value["trust_badge_image"] = badge_image
        badge_url = value.get("trust_badge_url", "")
        if not isinstance(badge_url, str) or len(badge_url) > 500:
            raise ValueError("Invalid trust_badge_url")
        badge_url = badge_url.strip()
        if badge_url:
            parsed_badge_url = urlparse(badge_url)
            if parsed_badge_url.scheme not in {"http", "https"} or not parsed_badge_url.netloc:
                raise ValueError("Trust badge link must be a valid http(s) URL")
        value["trust_badge_url"] = badge_url
        if len(value["navigation"]) > 30:
            raise ValueError("Navigation can contain at most 30 items")
        for item in value["navigation"]:
            if not isinstance(item, dict) or not isinstance(item.get("label"), str) or not isinstance(item.get("href"), str):
                raise ValueError("Every navigation item requires label and href")
            href = item["href"].strip()
            parsed = urlparse(href)
            if not (href.startswith("/") and not href.startswith("//") or parsed.scheme == "https" and parsed.netloc):
                raise ValueError("Navigation links must be internal paths or HTTPS URLs")
        for section, keys in {"home": ("eyebrow", "title", "description", "primaryCta", "secondaryCta"), "footer": ("description", "motto")}.items():
            for key in keys:
                if not isinstance(value[section].get(key), str) or len(value[section][key]) > 3000:
                    raise ValueError(f"Invalid {section}.{key}")
        # Release 88: the homepage hero is automatic again; any saved manual pin is dropped.
        value.pop("hero", None)
        value.pop("gatto", None)
        return value


def _with_defaults(content):
    """Fill a stored version's missing sections from the defaults, one level deep.

    A version saved before ``links`` existed has no channel block at all; without this, the
    About page would draw nothing on a site that already published its identity once. Only a
    key that is *absent* is filled: a section the owner saved with an empty value keeps that
    empty value, so clearing the Telegram field really hides the block.
    """
    if not isinstance(content, dict):
        return content
    merged = dict(content)
    for key, default in DEFAULT_CONTENT.items():
        if key not in merged:
            merged[key] = copy.deepcopy(default)
        elif isinstance(default, dict) and isinstance(merged.get(key), dict):
            filled = dict(merged[key])
            for inner, value in default.items():
                filled.setdefault(inner, copy.deepcopy(value))
            merged[key] = filled
    # Release 87: the removed page's stored section from an older version is dropped.
    merged.pop("gatto", None)
    # Release 88: the manual homepage hero pin is gone; the feed picks the hero itself.
    merged.pop("hero", None)
    # Ads removed from the site (owner 2026-12-23).
    merged.pop("ads", None)
    return merged


def _payload(row):
    return {"id": row.id, "status": row.status, "content": _with_defaults(row.content), "created_by": row.created_by,
            "restored_from_id": row.restored_from_id,
            "created_at": row.created_at.isoformat() if row.created_at else None,
            "published_at": row.published_at.isoformat() if row.published_at else None}


MAX_BRAND_LOGO_BYTES = 256 * 1024


async def _store_brand_image(file: UploadFile) -> dict:
    """Validate and store one brand-tree image (PNG or SVG, size-capped).

    Both the brand logo and the trust badge (نماد اعتماد) go through here and land in
    ``data/uploads/brand`` so they share one public path, one size cap and one check.
    """
    raw = await file.read(MAX_BRAND_LOGO_BYTES + 1)
    if not raw:
        raise HTTPException(status_code=422, detail="فایل لوگو خالی است.")
    if len(raw) > MAX_BRAND_LOGO_BYTES:
        raise HTTPException(status_code=413, detail="حجم لوگو باید حداکثر ۲۵۶ کیلوبایت باشد.")
    name_hint = (file.filename or "").lower()
    content_type = (file.content_type or "").lower()
    stored = raw
    is_svg = (name_hint.endswith(".svg") or "svg" in content_type) and b"<svg" in raw[:4096].lower()
    if is_svg:
        try:
            text_value = raw.decode("utf-8")
        except UnicodeDecodeError:
            raise HTTPException(status_code=415, detail="فایل SVG باید متن UTF-8 باشد.") from None
        lowered = text_value.lower()
        if "<script" in lowered or "javascript:" in lowered or "onload=" in lowered:
            raise HTTPException(status_code=415, detail="این SVG اسکریپت دارد و پذیرفته نمی‌شود.")
        extension, media = "svg", "image/svg+xml"
    else:
        # Release 49/75: every raster logo or badge (PNG, JPG, WebP, GIF) is stored as WebP
        # with alpha kept; an animated GIF stays GIF; anything Pillow cannot open is refused.
        try:
            converted = webp_media.to_webp(raw, max_side=webp_media.BRAND_MAX_SIDE)
        except webp_media.ImageConvertError:
            raise HTTPException(status_code=415, detail="فقط تصویر PNG، JPG، WebP یا SVG پذیرفته می‌شود.") from None
        stored, extension, media = converted.data, converted.extension, "image/webp"
    target_root = Path(os.getenv("FRONTEND_DIR") or "/app/site") / "data" / "uploads" / "brand"
    target_root.mkdir(parents=True, exist_ok=True)
    name = f"{uuid4().hex}.{extension}"
    (target_root / name).write_bytes(stored)
    return {"ok": True, "image_url": f"/data/uploads/brand/{name}", "media_type": media,
            "bytes": len(stored)}


@router.post("/api/admin/site-content/brand-logo")
async def upload_brand_logo(file: UploadFile = File(...),
                            actor: User = Depends(require_capability("manage_ads"))):
    """Store the site's brand logo (PNG or SVG, size-capped) and return its URL."""
    return await _store_brand_image(file)


@router.post("/api/admin/site-content/trust-badge")
async def upload_trust_badge(file: UploadFile = File(...),
                             actor: User = Depends(require_capability("manage_ads"))):
    """Store the optional trust badge (نماد اعتماد) image in the same brand upload path."""
    return await _store_brand_image(file)


MAX_BACKGROUND_IMAGE_BYTES = 1 * 1024 * 1024


@router.post("/api/admin/site-content/bg-image")
async def upload_background_image(file: UploadFile = File(...),
                                  actor: User = Depends(require_capability("manage_ads"))):
    """Store the site-wide background image (PNG, JPEG or WebP, max 5 MB) under /data/uploads/bg/."""
    raw = await file.read(MAX_BACKGROUND_IMAGE_BYTES + 1)
    if not raw:
        raise HTTPException(status_code=422, detail="فایل پس‌زمینه خالی است.")
    if len(raw) > MAX_BACKGROUND_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="حجم تصویر پس‌زمینه باید حداکثر ۱ مگابایت باشد.")
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        source_kind = "png"
    elif raw.startswith(b"\xff\xd8\xff"):
        source_kind = "jpg"
    elif raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        source_kind = "webp"
    else:
        raise HTTPException(status_code=415, detail="فقط تصویر PNG، JPG یا WebP پذیرفته می‌شود.")
    # Release 49: every stored background is WebP (quality 82, method 6, alpha kept).
    try:
        converted = webp_media.to_webp(raw, max_side=webp_media.BACKGROUND_MAX_SIDE)
    except webp_media.ImageConvertError:
        raise HTTPException(status_code=415, detail="فایل تصویر معتبر نیست.") from None
    extension, media = converted.extension, "image/webp"
    target_root = Path(os.getenv("FRONTEND_DIR") or "/app/site") / "data" / "uploads" / "bg"
    target_root.mkdir(parents=True, exist_ok=True)
    name = f"{uuid4().hex}.{extension}"
    (target_root / name).write_bytes(converted.data)
    return {"ok": True, "image_url": f"/data/uploads/bg/{name}", "media_type": media,
            "bytes": len(converted.data), "source_format": source_kind}


@router.get("/api/site-content")
def public_site_content(db: Session = Depends(get_db)):
    row = db.query(SiteContentVersion).filter(SiteContentVersion.status == "published").order_by(SiteContentVersion.id.desc()).first()
    content = _with_defaults(row.content) if row else DEFAULT_CONTENT
    return content


@router.get("/api/admin/site-content")
def get_site_content(_: User = Depends(require_capability("manage_ads")), db: Session = Depends(get_db)):
    published = db.query(SiteContentVersion).filter(SiteContentVersion.status == "published").order_by(SiteContentVersion.id.desc()).first()
    draft = db.query(SiteContentVersion).filter(SiteContentVersion.status == "draft").order_by(SiteContentVersion.id.desc()).first()
    history = db.query(SiteContentVersion).order_by(SiteContentVersion.id.desc()).limit(30).all()
    return {"published": _payload(published) if published else None, "draft": _payload(draft) if draft else None,
            "default_content": DEFAULT_CONTENT, "history": [_payload(row) for row in history]}


def _mirror_identity_images(content: dict) -> dict:
    """Release 48: the trust badge image follows the same mirror rule as the logo."""
    if image_mirror.is_remote_url(content.get("trust_badge_image")):
        content = {**content, "trust_badge_image": image_mirror.mirror_optional(content["trust_badge_image"])}
    return _mirror_brand_images(content)


def _mirror_brand_images(content: dict) -> dict:
    """Release 46: an external brand logo or background is copied onto this server.

    A remote http(s) address becomes /data/uploads/mirrored/<sha256>.<ext> in the saved
    content, so the site never depends on the other host. A failed download leaves the
    original address in place instead of failing the save.
    """
    brand = content.get("brand")
    if isinstance(brand, dict) and image_mirror.is_remote_url(brand.get("logo")):
        brand = dict(brand)
        brand["logo"] = image_mirror.mirror_optional(brand["logo"])
        content = {**content, "brand": brand}
    appearance = content.get("appearance")
    if isinstance(appearance, dict) and image_mirror.is_remote_url(appearance.get("background_image")):
        appearance = dict(appearance)
        appearance["background_image"] = image_mirror.mirror_optional(appearance["background_image"])
        content = {**content, "appearance": appearance}
    return content


@router.post("/api/admin/site-content/drafts", status_code=201)
def save_site_content_draft(data: DraftIn, request: Request, actor: User = Depends(require_capability("manage_ads")), db: Session = Depends(get_db)):
    data.content = _mirror_identity_images(data.content)
    row = SiteContentVersion(status="draft", content=data.content, created_by=actor.id)
    db.add(row); db.flush()
    audit(db, actor.id, "site_content.draft", request, f"draft {row.id}; {data.note.strip()}")
    db.commit(); db.refresh(row)
    return _payload(row)


@router.post("/api/admin/site-content/{version_id}/publish")
def publish_site_content(version_id: int, request: Request, actor: User = Depends(require_capability("manage_ads")), db: Session = Depends(get_db)):
    row = db.query(SiteContentVersion).filter(SiteContentVersion.id == version_id).with_for_update().first()
    if not row or row.status != "draft":
        raise HTTPException(status_code=404, detail="Draft version not found")
    db.query(SiteContentVersion).filter(SiteContentVersion.status == "published").update({"status": "archived"}, synchronize_session=False)
    row.status = "published"; row.published_at = datetime.now(timezone.utc)
    audit(db, actor.id, "site_content.publish", request, f"published version {row.id}")
    db.commit(); db.refresh(row)
    # release 46: mirrored files nothing references any more are deleted after publishing.
    image_mirror.cleanup_unreferenced(db)
    return _payload(row)


@router.api_route("/share/site.webp", methods=["GET", "HEAD"])
def site_share_card_webp(db: Session = Depends(get_db)):
    """The site card as WebP (release 52)."""
    row = db.query(SiteContentVersion).filter(SiteContentVersion.status == "published").order_by(SiteContentVersion.id.desc()).first()
    content = _with_defaults(row.content) if row else DEFAULT_CONTENT
    try:
        data = sharecards.site_card_webp_bytes(content)
    except Exception:  # noqa: BLE001
        log.exception("site share webp failed")
        raise HTTPException(status_code=503, detail="کارت اشتراک‌گذاری سایت ساخته نشد.") from None
    return Response(content=data, media_type="image/webp", headers={
        "Cache-Control": f"public, max-age={sharecards.CACHE_SECONDS}",
    })


@router.api_route("/share/site.png", methods=["GET", "HEAD"])
def site_share_card(db: Session = Depends(get_db)):
    """The site-wide social card: one 1200×630 PNG drawn from the brand logo and background.

    Every page that is not a listing names this as its og:image, so the share card is always
    a real 1200×630 PNG on this server (nginx proxies /share/ here), never a cover or a 1024
    square. The bytes are cached per published content revision.
    """
    row = db.query(SiteContentVersion).filter(SiteContentVersion.status == "published").order_by(SiteContentVersion.id.desc()).first()
    content = _with_defaults(row.content) if row else DEFAULT_CONTENT
    try:
        data = sharecards.site_card_bytes(content)
    except Exception:  # noqa: BLE001 - a share card must never 500 the site
        log.exception("site share card failed")
        raise HTTPException(status_code=503, detail="کارت اشتراک‌گذاری سایت ساخته نشد.") from None
    return Response(content=data, media_type="image/png", headers={
        "Cache-Control": f"public, max-age={sharecards.CACHE_SECONDS}",
    })


@router.post("/api/admin/site-content/{version_id}/restore", status_code=201)
def restore_site_content(version_id: int, request: Request, actor: User = Depends(require_capability("manage_ads")), db: Session = Depends(get_db)):
    source = db.query(SiteContentVersion).filter(SiteContentVersion.id == version_id).first()
    if not source or source.status not in {"published", "archived"}:
        raise HTTPException(status_code=404, detail="Published history version not found")
    draft = SiteContentVersion(status="draft", content=source.content, created_by=actor.id, restored_from_id=source.id)
    db.add(draft); db.flush()
    audit(db, actor.id, "site_content.restore_draft", request, f"draft {draft.id} restored from {source.id}")
    db.commit(); db.refresh(draft)
    return _payload(draft)
