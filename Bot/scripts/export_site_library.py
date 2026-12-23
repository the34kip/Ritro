#!/usr/bin/env python3
"""Export approved Ritro site listings for the Telegram فارسی‌ساز finder bot.

Runs inside the Ritro API container, so it reads PostgreSQL directly and keeps
working while the public site is in maintenance (no HTTP API involved):

    docker exec -w /app ritro1-api-1 python /tmp/export_site_library.py \
        --out /tmp/bot_listings.json

The output is Bot/data/rit_bot_site_library.json, the file the Rust bot in Bot/
reads through RIT_SYNC_LISTINGS_FILE. Every approved localization listing is
exported with title, kind, summary, tags, size, site URL, a direct link
(post_url: the t.me post when the listing has one, else the site listing page),
cover image on jsDelivr (with a fallback card), source name/URL, flags and publish
time. Channel handles are canonicalized (Archatechfarsisaz -> Archatech_farsisaz).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path("/app") if Path("/app/app").exists() else Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

SITE_BASE = "https://ritrohub.ir"
DEFAULT_KINDS = "localization"
MAX_ITEMS = 2000
CDN_BASE = "https://cdn.jsdelivr.net/gh/the34kip/ritro-images@main/"
FALLBACK_COVER = CDN_BASE + "covers/fallback.webp"
STEAM_COVER_URL = CDN_BASE + "covers/steam/%d.webp"
BOT_ONLY_PREFIX = "bot_only_tg_post"

# Old/typo channel handles that appeared in bot data -> the real channel username.
CHANNEL_ALIASES = {
    "archatehfarsisaz": "Archatech_farsisaz",
    "archatehfarsi_saz": "Archatech_farsisaz",
}

POST_URL_RE = re.compile(
    r"(?:https?://)?(?:t\.me|telegram\.me)/([A-Za-z][A-Za-z0-9_]{2,64})/(\d+)",
    re.IGNORECASE,
)
TME_HANDLE_RE = re.compile(
    r"((?:https?://)?(?:t\.me|telegram\.me)/)([A-Za-z][A-Za-z0-9_]{2,64})",
    re.IGNORECASE,
)
TITLE_PREFIX_RE = re.compile(
    r"^\s*(?:فارسی[\s\u200c]*ساز(?:ی|شده)?|ترجمه(?:\s+فارسی)?|زیرنویس(?:\s+فارسی)?"
    r"|بومی[\s\u200c]*ساز(?:ی|شده)?)\s*(?:موبایل\s*)?(?:بازی\s+)?"
)
FILE_TITLE_NOISE_RE = re.compile(
    r"(?i)(?:\b(?:farsi[\s_-]*saz|farsi[\s_-]*sazi|farsisaz|part\s*\d+|fansub|sub[\s_-]*fa)\b"
    r"|\.(?:rar|zip|7z|exe|pkg|txt|bin|iso)\b)"
)
CRACK_RE = re.compile(
    r"\b(RUNE|CODEX|Goldberg|OnlineFix|FitGirl|ElAmigos|DARKSiDERS|PLAZA|TENOKE|"
    r"SKIDROW|EMPRESS|RELOADED|DODI|GOG)\b",
    re.IGNORECASE,
)


def canonical_channel(handle: str) -> str:
    return CHANNEL_ALIASES.get(str(handle or "").lower(), handle)


def canonical_post_url(match: re.Match) -> str:
    handle = canonical_channel(match.group(1))
    return "https://t.me/%s/%s" % (handle, match.group(2))


def canonical_link(text: str) -> str:
    """Rewrite t.me/telegram.me links with the canonical channel handle."""
    value = str(text or "").strip()
    if not value:
        return ""

    def repl(match: re.Match) -> str:
        handle = canonical_channel(match.group(2))
        return "%s%s" % (match.group(1), handle)

    return TME_HANDLE_RE.sub(repl, value)


def extract_post_urls(parts, source_url: str = "") -> list[str]:
    urls: list[str] = []
    for part in parts or []:
        if isinstance(part, dict):
            urls.append(str(part.get("url") or ""))
    if source_url:
        urls.append(str(source_url))
    found: list[str] = []
    for url in urls:
        for match in POST_URL_RE.finditer(url):
            link = canonical_post_url(match)
            if link not in found:
                found.append(link)
    return found


def clean_title(title: str) -> str:
    """Drop file-name leftovers from channel-post titles (…Farsi Saz.part01.rar)."""
    value = " ".join(str(title or "").split()).strip()
    if not value:
        return ""
    cleaned = FILE_TITLE_NOISE_RE.sub(" ", value)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" -–—_،,:.")
    return cleaned or value


def game_from_title(title: str) -> str:
    value = " ".join(str(title or "").split()).strip()
    stripped = TITLE_PREFIX_RE.sub("", clean_title(value), count=1).strip(" -–—:،,")
    return (stripped or value)[:80]


def map_cover_url(value: str) -> str:
    """Return a Telegram-fetchable cover URL (jsDelivr/GitHub), or empty."""
    url = str(value or "").strip()
    if not url:
        return ""
    if url.startswith("https://cdn.jsdelivr.net/") or url.startswith("https://raw.githubusercontent.com/"):
        return url
    if url.startswith("https://ritrohub.ir/") or url.startswith("http://ritrohub.ir/"):
        rest = url.split("://", 1)[1]
        url = "/" + rest.split("/", 1)[1] if "/" in rest else "/"
    marker = "/data/uploads/"
    if marker in url:
        rel = url.split(marker, 1)[1].lstrip("/")
        if rel and not rel.startswith(".."):
            return CDN_BASE + rel
    marker2 = "/assets/"
    if url.startswith(marker2):
        rel = url.lstrip("/")
        if rel and not rel.startswith(".."):
            return "https://cdn.jsdelivr.net/gh/the34kip/Ritro@main/Ritrohub/ritrohub/RitroHUB.ir/frontend/static/" + rel
    if url.startswith("https://"):
        return url
    return ""


def cover_for(row, rows_by_id: dict) -> str:
    for image in getattr(row, "images", None) or []:
        mapped = map_cover_url(str(image or ""))
        if mapped:
            return mapped
    appid = getattr(row, "steam_appid", None)
    if appid and int(appid) > 0:
        return STEAM_COVER_URL % int(appid)
    game_row = rows_by_id.get(int(getattr(row, "game_listing_id", 0) or 0))
    if game_row is not None:
        for image in getattr(game_row, "images", None) or []:
            mapped = map_cover_url(str(image or ""))
            if mapped:
                return mapped
        gappid = getattr(game_row, "steam_appid", None)
        if gappid and int(gappid) > 0:
            return STEAM_COVER_URL % int(gappid)
    return FALLBACK_COVER


def bot_visible(row, kinds) -> bool:
    """Approved localizations plus bot-only hidden Telegram-post ones."""
    if str(getattr(row, "kind", "") or "") not in kinds:
        return False
    status = str(getattr(row, "status", "") or "")
    note = str(getattr(row, "moderation_note", "") or "")
    return status == "approved" or (status == "unpublished" and note.startswith(BOT_ONLY_PREFIX))


def build_payload(db, kinds: list[str]) -> dict:
    from app.models import DownloadListing, ListingSource, SourceSite
    from app.services import urls as site_urls

    all_rows = db.query(DownloadListing).all()
    rows_by_id = {int(r.id): r for r in all_rows}
    rows = [r for r in all_rows if bot_visible(r, kinds)]
    rows.sort(key=lambda r: (r.published_at.timestamp() if r.published_at else 0, int(r.id or 0)), reverse=True)
    rows = rows[:MAX_ITEMS]

    links_by_listing: dict[int, list[int]] = {}
    for link in db.query(ListingSource).all():
        links_by_listing.setdefault(int(link.listing_id), []).append(int(link.source_id))
    sources = {int(s.id): s for s in db.query(SourceSite).all()}

    items: list[dict] = []
    for row in rows:
        raw_title = " ".join(str(getattr(row, "title", "") or "").split()).strip()
        title = clean_title(raw_title)
        if not title:
            continue
        linked_source = None
        for sid in links_by_listing.get(int(row.id), []):
            candidate = sources.get(sid)
            if candidate is not None and getattr(candidate, "kind", "") == "source":
                linked_source = candidate
                break
        if linked_source is None and getattr(row, "source_id", None) in sources:
            linked_source = sources.get(int(row.source_id))
        source_name = str(getattr(row, "source_site_name", "") or "").strip()
        source_url = canonical_link(getattr(row, "source_site_url", "") or "")
        if linked_source is not None:
            source_name = source_name or str(linked_source.name or "").strip()
            source_url = source_url or canonical_link(linked_source.url or "")
        raw_parts = list(getattr(row, "download_parts", None) or [])
        tme_links = extract_post_urls(raw_parts, source_url)

        try:
            path = site_urls.listing_path(row)
        except Exception:
            path = "/%d" % int(getattr(row, "id", 0) or 0)
        if str(path).startswith("http://") or str(path).startswith("https://"):
            url = str(path)
        else:
            url = SITE_BASE.rstrip("/") + "/" + str(path).lstrip("/")
        direct_link = tme_links[0] if tme_links else url

        summary = str(getattr(row, "summary", "") or getattr(row, "description", "") or "")
        summary = " ".join(summary.split())[:300]
        tags = [str(tag) for tag in (getattr(row, "tags", None) or []) if str(tag).strip()]
        body_text = "%s %s" % (title, getattr(row, "body", "") or "")
        has_file = any(
            "فایل" in str((part or {}).get("label") or "")
            for part in raw_parts
            if isinstance(part, dict)
        )
        published_at = 0
        when = getattr(row, "published_at", None)
        if when is not None:
            try:
                published_at = int(when.timestamp())
            except Exception:
                published_at = 0
        cover = cover_for(row, rows_by_id)
        items.append(
            {
                "id": int(getattr(row, "id", 0) or 0),
                "slug": str(getattr(row, "slug", "") or ""),
                "title": title,
                "kind": str(getattr(row, "kind", "") or "localization"),
                "game": game_from_title(title),
                "summary": summary,
                "tags": tags,
                "size": str(getattr(row, "file_size_label", "") or ""),
                "url": url,
                "link": direct_link,
                "post_url": direct_link,
                "tme_links": tme_links,
                "cover": cover,
                "image": cover,
                "steam_appid": int(getattr(row, "steam_appid", 0) or 0) or None,
                "source": source_name,
                "source_url": source_url,
                "has_link": True,
                "has_file": has_file,
                "has_cracked": bool(CRACK_RE.search(body_text) or "کرک" in body_text),
                "is_release": True,
                "published_at": published_at,
            }
        )
    return {
        "version": 3,
        "updated_at": int(time.time()),
        "generator": "Bot/scripts/export_site_library.py",
        "count": len(items),
        "items": items,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Export approved site listings for the bot.")
    parser.add_argument("--out", default="/tmp/bot_listings.json", help="output JSON path")
    parser.add_argument("--kinds", default=DEFAULT_KINDS, help="comma-separated listing kinds")
    args = parser.parse_args()

    from app.db.session import SessionLocal

    kinds = [k.strip() for k in str(args.kinds or DEFAULT_KINDS).split(",") if k.strip()]
    db = SessionLocal()
    try:
        payload = build_payload(db, kinds or ["localization"])
    finally:
        db.close()

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")

    items = payload["items"]
    by_source: dict[str, int] = {}
    for item in items:
        key = item.get("source") or "?"
        by_source[key] = by_source.get(key, 0) + 1
    summary = {
        "ok": True,
        "out": str(out),
        "count": len(items),
        "with_cover": sum(1 for it in items if it.get("cover") and it.get("cover") != FALLBACK_COVER),
        "fallback_cover": sum(1 for it in items if it.get("cover") == FALLBACK_COVER),
        "with_post_url": sum(1 for it in items if it.get("post_url")),
        "sources": by_source,
        "samples": [
            {
                "title": it["title"],
                "game": it["game"],
                "post_url": it["post_url"],
                "cover": it["cover"],
            }
            for it in items[:5]
        ],
    }
    print(json.dumps(summary, ensure_ascii=False))
    return 0 if items else 3


if __name__ == "__main__":
    sys.exit(main())
