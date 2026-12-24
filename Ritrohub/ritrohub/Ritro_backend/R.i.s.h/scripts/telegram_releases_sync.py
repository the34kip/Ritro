"""Sync Persian localization releases from Telegram channel previews into the site."""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path("/app") if Path("/app/app").exists() else Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _fold(text) -> str:
    value = unicodedata.normalize("NFKC", str(text or ""))
    return (value.replace("ي", "ی").replace("ك", "ک").replace("ة", "ه")
                 .replace("\u200c", " "))


def _norm_key(text) -> str:
    value = _fold(text).lower()
    value = value.replace("\u200c", " ").replace("\u200f", " ").replace("\u200e", " ")
    value = re.sub(r"[^\w\u0600-\u06ff]+", " ", value)
    return " ".join(value.split())


LOC_WORDS = re.compile(
    r"(فارسی\s*[ ]?(?:ساز|سازی|سازى|شده)|ترجمه\s*فارسی|زیرنویس\s*فارسی|دوبله\s*فارسی"
    r"|بومی\s*[ ]?(?:ساز|سازی|شده)|فارسی\s*شده|localization|farsi\s*saz)",
    re.IGNORECASE,
)
PROMO_WORDS = re.compile(
    r"(تریلر|تیزر|موزیک|کلیپ|ادیت\b|ویدیو\b|اطلاعیه|اخبار|قرعه\s*کشی|نظرسنجی|تبلیغ"
    r"|رپورتاژ|فهرست\s+(?:کامل|بازی|آرشیو)|آرشیو\s+کامل|به\s*زودی|پیش\s*نمایش"
    r"|پشت\s*صحنه|آموزش\s+نصب|معرفی\s+بازی|کانال\s+ما|عضویت\s+در\s+کانال)",
    re.IGNORECASE,
)
GENERIC_GAMES = {
    "بازی", "فارسی ساز", "فارسی‌ساز", "فارسی سازی", "ترجمه", "ترجمه فارسی",
    "زیرنویس", "زیرنویس فارسی", "بومی ساز", "بومی‌ساز", "موبایل", "کامل", "کانال",
    "ربات", "تلگرام", "دانلود", "دانلود بازی", "نسخه جدید", "آپدیت",
}
URL_RE = re.compile(r"https?://[^\s<>\"']+|t\.me/[A-Za-z0-9_]+(?:/\d+)?", re.IGNORECASE)
POST_URL_RE = re.compile(r"https?://t\.me/([A-Za-z][A-Za-z0-9_]{2,64})/(\d+)")
CHANNEL_URL_RE = re.compile(r"^https?://t\.me/([A-Za-z][A-Za-z0-9_]{2,64})/?$", re.IGNORECASE)
CRACK_RE = re.compile(
    r"\b(RUNE|CODEX|Goldberg|OnlineFix|FitGirl|ElAmigos|DARKSiDERS|PLAZA|TENOKE|SKIDROW|EMPRESS|RELOADED|DODI|GOG)\b",
    re.IGNORECASE,
)
VERSION_RE = re.compile(r"(?:\bv(?:ersion)?\s*\d+(?:\.\d+)*|نسخه\s*[0-9۰-۹]+(?:[.٫][0-9۰-۹]+)*|Update\s*\d+|Build\s*\d+)", re.IGNORECASE)
SIZE_RE = re.compile(r"(\d+(?:[.,]\d+)?\s*(?:MB|GB|مگابایت|گیگابایت))", re.IGNORECASE)

BRACKET_RE = re.compile(r"⊰\s*(.+?)\s*⊱")
TAIL_RE = re.compile(
    r"\s*(?:(?:برای|واسه|برا|for)\s+(?:pc|ps\d?|xbox(?:\s*(?:one|series\s*x))?|کامپیوتر|ویندوز"
    r"|موبایل|اندروید|لینوکس|مک)\b|(?:توسط|از\s+طرف)\s+).*$",
    re.IGNORECASE,
)
DOWNLOAD_LINE_RE = re.compile(
    r"(?:دانلود|دریافت)\s+(?:رایگان\s+)?(?:بازی|فارسی\s*ساز(?:ی|شده)?|ترجمه(?:\s+فارسی)?|زیرنویس(?:\s+فارسی)?|بومی\s*ساز)\s*[:\-–]?\s*(.+)$",
    re.IGNORECASE,
)
GAME_LINE_RE = re.compile(r"^[\W_]*بازی\s+(?:کاملاً\s+)?(?:فارسی\s*(?:شده|سازی|ساز)\s+)?(.+)$")
LOC_LINE_RE = re.compile(
    r"^[\W_]*(?:فارسی\s*ساز(?:ی|شده)?(?:\s*کامل)?|ترجمه(?:\s+فارسی)?|زیرنویس(?:\s+فارسی)?|بومی\s*ساز(?:\s*کامل)?)\s*(?:موبایل\s+)?[:\-–]?\s*(.+)$",
    re.IGNORECASE,
)
NOISE_WORDS = {
    "بازی", "فارسی", "ساز", "سازی", "شده", "کامل", "موبایل", "برای", "کامپیوتر", "پی", "سی",
    "کانال", "ربات", "سازنده", "نگارش", "تلگرام", "دانلود", "رایگان", "نسخه", "جدید", "های", "ما", "در", "از",
    "با", "این", "را", "و", "به", "توی", "تو", "رو", "که", "یه", "یک",
}


def clean_fragment(value: str) -> str:
    text = _fold(value)
    text = text.replace("🎮", " ").replace("—", " ").replace("–", " ")
    text = BRACKET_RE.sub(lambda m: " " + m.group(1) + " ", text)
    text = TAIL_RE.sub("", text)
    text = re.sub(r"^[\W_]*بازی\s+", " ", text)
    text = re.sub(r"[\U0001F000-\U0001FAFF\u2600-\u27BF]+", " ", text)
    text = text.strip(" _*:-–—،,.()[]{}\"'«»")
    text = re.sub(r"\s+", " ", text)
    return text[:90].strip()


def noisy(value: str) -> bool:
    key = _norm_key(value)
    if not key or len(key) < 2:
        return True
    if key in GENERIC_GAMES:
        return True
    words = key.split()
    if not words:
        return True
    return all(word in NOISE_WORDS for word in words)


def extract_game(text: str, *, title_hint: str = "") -> str:
    source = _fold(title_hint) if title_hint and LOC_WORDS.search(_fold(title_hint)) else _fold(text)
    lines = [line.strip() for line in source.split("\n") if line.strip()]
    for line in lines:
        match = BRACKET_RE.search(line)
        if match:
            cleaned = clean_fragment(match.group(1))
            if cleaned and not noisy(cleaned):
                return cleaned
    for line in lines:
        if "🎮" in line:
            cleaned = clean_fragment(line)
            if cleaned and not noisy(cleaned):
                return cleaned
    for pattern in (GAME_LINE_RE, LOC_LINE_RE, DOWNLOAD_LINE_RE):
        for line in lines:
            if BRACKET_RE.search(line):
                continue
            match = pattern.search(line)
            if not match:
                continue
            cleaned = clean_fragment(match.group(1))
            if cleaned and not noisy(cleaned):
                return cleaned
    for line in lines:
        if line.startswith(("@", "http", "t.me/")):
            continue
        cleaned = clean_fragment(line)
        if cleaned and not noisy(cleaned) and any(ch.isalpha() for ch in cleaned):
            return cleaned
    return ""


def clean_body(text: str, game: str, source_name: str) -> str:
    lines = []
    for raw in _fold(text).split("\n"):
        line = " ".join(raw.split()).strip()
        if not line:
            continue
        if line.startswith(("@", "http://", "https://", "t.me/")):
            continue
        if re.search(r"(تبلیغ|رپورتاژ|عضویت|کانال ما|جوین|تگ دوستان|حمایت)", line) and len(line) < 80:
            continue
        lines.append(line)
    body = "\n".join(lines).strip()
    if len(body) < 25:
        body = (f"فارسی‌ساز بازی {game} از {source_name}. "
                f"این نسخه در پست کانال تلگرام {source_name} منتشر شده؛ پست منبع را برای دانلود باز کنید.")
    return body[:3000]


def title_for(game: str, text: str) -> str:
    folded = _fold(text)
    prefix = "فارسی‌ساز"
    if re.search(r"زیرنویس\s*فارسی", folded, re.IGNORECASE):
        prefix = "زیرنویس فارسی"
    elif re.search(r"بومی\s*ساز", folded, re.IGNORECASE):
        prefix = "بومی‌ساز"
    elif re.search(r"ترجمه\s*فارسی", folded, re.IGNORECASE) and not re.search(r"فارسی\s*ساز", folded):
        prefix = "ترجمه فارسی"
    if re.search(r"موبایل|اندروید|android|mobile", folded, re.IGNORECASE) and "موبایل" not in game:
        title = f"{prefix} موبایل {game}"
    else:
        title = f"{prefix} {game}"
    return title[:120]


def is_release(post: dict) -> bool:
    if post.get("list") or post.get("entries"):
        return False
    text = _fold(post.get("text") or "")
    if len(text.strip()) < 12:
        return False
    if not LOC_WORDS.search(text):
        return False
    has_file = bool(post.get("file"))
    has_link = bool(post.get("link")) or bool(URL_RE.search(text)) or "دانلود" in text or "ربات" in text
    if not (has_file or has_link):
        return False
    if PROMO_WORDS.search(text) and not has_file:
        return False
    if PROMO_WORDS.search(text) and not re.search(r"دانلود|دریافت", text, re.IGNORECASE):
        return False
    game = extract_game(text)
    if not game or len(game) < 2:
        return False
    return True


def part_for(post_url: str, has_file: bool) -> dict:
    label = "فایل در کانال تلگرام" if has_file else "پست در کانال تلگرام"
    return {"label": label, "url": post_url}


def post_url_of_row(row, known_by_title: dict) -> str:
    for part in (row.download_parts or []):
        url = str((part or {}).get("url") or "")
        if POST_URL_RE.match(url):
            return url
    url = str(getattr(row, "source_site_url", "") or "")
    if POST_URL_RE.match(url):
        return url
    key = _norm_key(getattr(row, "title", ""))
    known = known_by_title.get(key)
    if known:
        return str(known.get("post_url") or "")
    return ""


def handle_of_post_url(url: str) -> str:
    match = POST_URL_RE.match(str(url or ""))
    return match.group(1) if match else ""


def handle_of_source_url(url: str) -> str:
    match = CHANNEL_URL_RE.match(str(url or "").strip())
    return match.group(1) if match else ""


def has_farsi_tag(tags) -> bool:
    for tag in tags or []:
        if "فارسی" in _fold(tag) or "ترجمه" in _fold(tag) or "زیرنویس" in _fold(tag):
            return True
    return False


def main() -> int:
    parser = argparse.ArgumentParser(description="Sync Telegram farsi-saz releases into the site.")
    parser.add_argument("--input", default="", help="JSON file of fetched channel pages")
    parser.add_argument("--publish-pending", action="store_true", help="approve pending channel listings")
    parser.add_argument("--export", default="", help="write the bot listings JSON here")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--max-create", type=int, default=80)
    args = parser.parse_args()

    from app.db.session import SessionLocal
    from sqlalchemy import func
    from app.models import DownloadListing, ListingSource, SourceSite, User
    from app.services import archive_search, urls as site_urls
    from app.services.downloads import DownloadValidationError, validate_listing_payload
    from app.services.tags import recount_tags
    from app.api.downloads import _create_listing

    known_path = Path(__file__).resolve().parent / "telegram_known_posts.json"
    if not known_path.is_file():
        known_path = ROOT / "scripts" / "telegram_known_posts.json"
    known = []
    if known_path.is_file():
        try:
            known = json.loads(known_path.read_text(encoding="utf-8"))
        except ValueError:
            known = []
    known_by_title = {_norm_key(item.get("title")): item for item in known if isinstance(item, dict)}
    known_by_post = {str(item.get("post_url")): item for item in known if isinstance(item, dict)}

    payload = {"channels": {}}
    if args.input and Path(args.input).is_file():
        payload = json.loads(Path(args.input).read_text(encoding="utf-8"))
    channel_pages = payload.get("channels") or {}

    parsed_by_channel: dict[str, list[dict]] = {}
    for channel, pages in channel_pages.items():
        if isinstance(pages, str):
            pages = [pages]
        seen: dict[int, dict] = {}
        for html in pages or []:
            try:
                posts = archive_search.parse_posts(str(html or ""), channel=channel)
            except Exception:
                posts = []
            for post in posts:
                pid = int(post.get("id") or 0)
                if pid and pid not in seen:
                    seen[pid] = post
        parsed_by_channel[channel] = sorted(seen.values(), key=lambda p: int(p.get("id") or 0))

    db = SessionLocal()
    now = datetime.now(timezone.utc)
    try:
        actor = db.query(User).filter(func.lower(User.username) == "pally").first()
        if actor is None or not getattr(actor, "is_active", True):
            actor = db.query(User).filter(User.role.in_(("owner", "admin"))).order_by(User.id.asc()).first()
        if actor is None:
            print(json.dumps({"ok": False, "error": "no admin account"}))
            return 2
        actor_id = actor.id

        sources = db.query(SourceSite).filter(SourceSite.kind == "source").all()
        source_by_handle: dict[str, SourceSite] = {}
        for src in sources:
            handle = handle_of_source_url(src.url or "")
            if handle and handle.lower() not in source_by_handle:
                source_by_handle[handle.lower()] = src

        def resolve_source(handle: str):
            if not handle:
                return None
            return source_by_handle.get(handle.strip().lower())

        candidates: list[dict] = []
        post_meta: dict[str, dict] = {}
        for channel, posts in parsed_by_channel.items():
            for post in posts:
                post_url = str(post.get("url") or "")
                text = str(post.get("text") or "")
                has_file = bool(post.get("file"))
                if is_release(post):
                    game = extract_game(text)
                    post_meta[post_url] = {"has_file": has_file, "channel": channel}
                    candidates.append({
                        "channel": channel, "post_url": post_url, "post_id": int(post.get("id") or 0),
                        "text": text, "game": game, "has_file": has_file,
                        "has_link": bool(post.get("link")) or bool(URL_RE.search(text)),
                        "title": title_for(game, text),
                    })

        candidates.sort(key=lambda c: int(c.get("post_id") or 0), reverse=True)
        existing_rows = db.query(DownloadListing).filter(DownloadListing.kind == "localization").all()
        for item in known:
            if isinstance(item, dict) and item.get("post_url"):
                post_meta.setdefault(str(item.get("post_url")), {"has_file": False, "channel": str(item.get("handle") or "")})
        links_by_listing: dict[int, list[int]] = {}
        for link in db.query(ListingSource).all():
            links_by_listing.setdefault(link.listing_id, []).append(link.source_id)
        source_by_id = {s.id: s for s in sources}

        existing_by_post: dict[str, DownloadListing] = {}
        existing_by_key: dict[tuple[str, str], DownloadListing] = {}
        for row in existing_rows:
            post_url = post_url_of_row(row, known_by_title)
            if post_url:
                existing_by_post[post_url] = row
            handle = ""
            for sid in links_by_listing.get(row.id, []):
                src = source_by_id.get(sid)
                if src is not None:
                    handle = handle_of_source_url(src.url or "") or ""
                    if handle:
                        break
            if not handle and post_url:
                handle = handle_of_post_url(post_url)
            game_key = _norm_key(extract_game(row.title or "") or row.title or "")
            if handle and game_key:
                existing_by_key[(handle.lower(), game_key)] = row

        summary = {
            "ok": True, "channels_fetched": len(channel_pages), "channels_with_posts": len(parsed_by_channel),
            "posts_total": sum(len(v) for v in parsed_by_channel.values()),
            "releases_found": len(candidates),
            "pending_published": 0, "pending_skipped": 0,
            "created": 0, "updated": 0, "skipped_existing": 0, "errors": [],
        }

        def ensure_source_link(row: DownloadListing, src: SourceSite) -> bool:
            changed = False
            has = db.query(ListingSource).filter(
                ListingSource.listing_id == row.id, ListingSource.source_id == src.id).first()
            if has is None:
                if not args.dry_run:
                    db.add(ListingSource(listing_id=row.id, source_id=src.id, sort_order=0))
                changed = True
            if row.source_id != src.id:
                row.source_id = src.id
                changed = True
            if (row.source_site_name or "") != (src.name or ""):
                row.source_site_name = src.name or ""
                changed = True
            return changed

        if args.publish_pending:
            pending = db.query(DownloadListing).filter(DownloadListing.status == "pending").all()
            channel_sources = {s.id for s in sources if handle_of_source_url(s.url or "")}
            for row in pending:
                is_tg = (row.kind == "localization" or 37 <= row.id <= 107
                         or any(sid in channel_sources for sid in links_by_listing.get(row.id, []))
                         or POST_URL_RE.match(str(row.source_site_url or "")))
                if not is_tg:
                    continue
                post_url = post_url_of_row(row, known_by_title)
                known_item = known_by_post.get(post_url) or known_by_title.get(_norm_key(row.title))
                handle = handle_of_post_url(post_url)
                if not handle and known_item:
                    handle = str(known_item.get("handle") or "")
                if not handle:
                    for sid in links_by_listing.get(row.id, []):
                        src = source_by_id.get(sid)
                        if src is not None:
                            handle = handle_of_source_url(src.url or "") or ""
                            if handle:
                                break
                src = resolve_source(handle)
                if src is None:
                    summary["pending_skipped"] += 1
                    continue
                game = extract_game(row.title or "", title_hint=row.title or "") or extract_game(row.title or "")
                title = " ".join(str(row.title or "").split()).strip() or title_for(game, row.body or "")
                body = clean_body(row.body or "", game, src.name)
                parts = list(row.download_parts or [])
                if post_url and not any(str((p or {}).get("url") or "") == post_url for p in parts):
                    parts.insert(0, part_for(post_url, bool(post_meta.get(post_url, {}).get("has_file"))))
                if not parts and post_url:
                    parts = [part_for(post_url, False)]
                if not parts:
                    parts = [{"label": "کانال تلگرام", "url": src.url or ""}]
                tags = list(row.tags or [])
                if not has_farsi_tag(tags):
                    tags.insert(0, "فارسی‌ساز")
                if game and game not in tags and len(game) <= 40:
                    tags.append(game)
                if args.dry_run:
                    summary["pending_published"] += 1
                    continue
                row.title = title[:120]
                row.kind = "localization"
                row.body = body
                row.description = row.description or body[:600]
                row.summary = row.summary or body[:240]
                row.download_parts = parts
                row.tags = tags
                row.tags_pending = [t for t in (row.tags_pending or []) if t not in tags]
                row.status = "approved"
                row.published_at = row.published_at or now
                row.reviewed_by_id = actor_id
                row.updated_at = now
                row.source_site_url = row.source_site_url or (src.url or "")
                ensure_source_link(row, src)
                if not (row.moderation_note or "").strip():
                    row.moderation_note = "انتشار خودکار فارسی‌سازهای تلگرام"
                summary["pending_published"] += 1
            if not args.dry_run and summary["pending_published"]:
                try:
                    recount_tags(db)
                except Exception:
                    pass
                db.commit()

        created_count = 0
        for cand in candidates:
            post_url = cand["post_url"]
            handle = cand["channel"]
            src = resolve_source(handle)
            if src is None:
                continue
            game_key = _norm_key(cand["game"])
            row = existing_by_post.get(post_url) or existing_by_key.get((handle.lower(), game_key))
            if row is not None and row.status != "pending":
                changed = False
                parts = list(row.download_parts or [])
                if not any(str((p or {}).get("url") or "") == post_url for p in parts):
                    parts.append(part_for(post_url, cand["has_file"]))
                    row.download_parts = parts
                    changed = True
                if len(str(row.body or "").strip()) < 25:
                    row.body = clean_body(cand["text"], cand["game"], src.name)
                    changed = True
                if ensure_source_link(row, src):
                    changed = True
                if changed:
                    summary["updated"] += 1
                else:
                    summary["skipped_existing"] += 1
                continue
            if row is not None and row.status == "pending":
                summary["skipped_existing"] += 1
                continue
            if created_count >= max(1, args.max_create):
                summary["skipped_existing"] += 1
                continue
            body = clean_body(cand["text"], cand["game"], src.name)
            title = cand["title"]
            if not title or len(title) < 3:
                continue
            version_match = VERSION_RE.search(cand["text"])
            crack_match = CRACK_RE.search(cand["text"])
            size_match = SIZE_RE.search(cand["text"])
            tags = ["فارسی‌ساز"]
            if cand["game"] and len(cand["game"]) <= 40:
                tags.append(cand["game"])
            if re.search(r"موبایل|اندروید|android", cand["text"], re.IGNORECASE):
                tags.append("موبایل")
            if crack_match:
                tags.append("کرک")
            payload_item = {
                "title": title,
                "kind": "localization",
                "summary": body[:240],
                "description": body[:600],
                "body": body,
                "source_site_name": src.name,
                "source_site_url": src.url or "",
                "source_site_logo": src.logo or "",
                "download_parts": [part_for(post_url, cand["has_file"])],
                "tags": tags,
                "contributor_name": "Pally",
                "file_size_label": size_match.group(1) if size_match else "",
                "version": (version_match.group(0) if version_match else "")[:40],
            }
            try:
                clean = validate_listing_payload(payload_item, require_parts=True)
            except DownloadValidationError as exc:
                summary["errors"].append(f"{title}: {exc.field}: {exc.message}")
                continue
            if args.dry_run:
                summary["created"] += 1
                created_count += 1
                continue
            try:
                row_obj = _create_listing(db, None, actor, clean, status="approved",
                                          sources=[src], clients=[])
                db.flush()
                existing_by_post[post_url] = row_obj
                existing_by_key[(handle.lower(), game_key)] = row_obj
                created_count += 1
                summary["created"] += 1
            except Exception as exc:
                db.rollback()
                summary["errors"].append(f"{title}: {exc}")
                continue

        if not args.dry_run:
            try:
                recount_tags(db)
            except Exception:
                pass
            db.commit()

        def build_export() -> dict:
            rows = (db.query(DownloadListing)
                      .filter(DownloadListing.status == "approved", DownloadListing.kind == "localization")
                      .order_by(DownloadListing.id.desc()).limit(1000).all())
            all_links: dict[int, list[int]] = {}
            for link in db.query(ListingSource).all():
                all_links.setdefault(link.listing_id, []).append(link.source_id)
            src_map = {s.id: s for s in db.query(SourceSite).all()}
            items = []
            for row in rows:
                post_url = post_url_of_row(row, known_by_title)
                if not post_url:
                    continue
                game = extract_game(row.title or "")
                if not game:
                    game = re.sub(r"^(?:فارسی\s*ساز|فارسی‌ساز|ترجمه\s*فارسی|زیرنویس\s*فارسی|بومی\s*ساز)\s*(?:موبایل\s*)?", "", _fold(row.title or "")).strip()
                src = None
                for sid in all_links.get(row.id, []):
                    candidate_src = src_map.get(sid)
                    if candidate_src is not None and candidate_src.kind == "source":
                        src = candidate_src
                        break
                if src is None and row.source_id in src_map:
                    src = src_map[row.source_id]
                source_name = src.name if src is not None else (row.source_site_name or "")
                source_url = src.url if src is not None else (row.source_site_url or "")
                parts = list(row.download_parts or [])
                has_file = any("فایل" in str((p or {}).get("label") or "") for p in parts) or bool(post_meta.get(post_url, {}).get("has_file"))
                body_text = f"{row.title} {row.body or ''}"
                has_cracked = bool(CRACK_RE.search(body_text) or "کرک" in body_text)
                items.append({
                    "id": int(row.id),
                    "title": str(row.title or "").strip(),
                    "game": game,
                    "tags": list(row.tags or []),
                    "size": str(row.file_size_label or ""),
                    "url": "https://ritrohub.ir" + site_urls.listing_path(row),
                    "post_url": post_url,
                    "source": source_name,
                    "source_url": source_url,
                    "has_link": True,
                    "has_file": has_file,
                    "has_cracked": has_cracked,
                    "is_release": True,
                    "published_at": int(row.published_at.timestamp()) if row.published_at else 0,
                })
            return {"version": 2, "updated_at": int(time.time()), "count": len(items), "items": items}

        export = build_export()
        summary["exported"] = export["count"]
        summary["export_samples"] = [
            {"title": item["title"], "game": item["game"], "post_url": item["post_url"], "source": item["source"]}
            for item in export["items"][:5]
        ]
        if args.export:
            Path(args.export).write_text(json.dumps(export, ensure_ascii=False, indent=1), encoding="utf-8")
        print(json.dumps(summary, ensure_ascii=False))
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
