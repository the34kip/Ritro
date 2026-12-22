"""RSS 2.0 feed builder for the latest public listings (release 110).

Pure string work: the API route reads the same approved listings the public JSON answers
with and hands plain dicts here. The feed is capped at 50 entries, newest first. Every value
is XML-escaped and the dates are RFC 822 (the format RSS 2.0 requires), falling back to the
listing's publish/created time.
"""
from __future__ import annotations

from datetime import datetime, timezone
from email.utils import format_datetime
from xml.sax.saxutils import escape

RSS_LIMIT = 50
SITE_ORIGIN = "https://ritrohub.ir"
FEED_TITLE = "تازه‌های ریتروهاب — بازی، مود و فارسی‌ساز"
FEED_DESCRIPTION = "آخرین بازی‌ها، مودها، فارسی‌سازها و ابزارهای تأییدشدهٔ ریتروهاب."


def _esc(value) -> str:
    return escape(str(value or ""), {'"': "&quot;", "'": "&apos;"})


def _parse_time(value) -> datetime | None:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    text = str(value or "").strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _rfc822(value, fallback: datetime | None = None) -> str:
    when = _parse_time(value) or fallback or datetime.now(timezone.utc)
    return format_datetime(when)


def entry_time(item: dict) -> datetime | None:
    """The newest timestamp an item carries: last update, publish, then creation."""
    for key in ("last_update_at", "published_at", "created_at"):
        parsed = _parse_time(item.get(key))
        if parsed is not None:
            return parsed
    return None


def build_rss(items, *, origin: str = SITE_ORIGIN, limit: int = RSS_LIMIT) -> str:
    """The RSS 2.0 document for the given listing dicts (already newest first)."""
    base = str(origin or SITE_ORIGIN).rstrip("/")
    rows = [row for row in (items or []) if isinstance(row, dict)][:max(1, min(int(limit or 50), 200))]
    now = datetime.now(timezone.utc)
    latest = max((entry_time(row) or now for row in rows), default=now)

    parts: list[str] = []
    for row in rows:
        title = str(row.get("title") or "").strip()
        kind_label = str(row.get("kind_label") or "").strip()
        link = str(row.get("url") or "").strip()
        if link.startswith("http://") or link.startswith("https://"):
            absolute = link
        else:
            if not link.startswith("/"):
                slug = str(row.get("slug") or "").strip()
                link = f"/downloads/{slug}" if slug else "/downloads"
            absolute = f"{base}{link}"
        summary = str(row.get("summary") or "").strip()
        item_title = f"{title} — {kind_label}" if kind_label and title else (title or kind_label)
        when = _rfc822(entry_time(row), fallback=latest)
        guid = f"ritro-listing-{row.get('id')}" if row.get("id") else absolute
        body = [
            "    <item>",
            f"      <title>{_esc(item_title)}</title>",
            f"      <link>{_esc(absolute)}</link>",
            f'      <guid isPermaLink="false">{_esc(guid)}</guid>',
            f"      <pubDate>{_esc(when)}</pubDate>",
        ]
        if kind_label:
            body.append(f"      <category>{_esc(kind_label)}</category>")
        if summary:
            body.append(f"      <description>{_esc(summary)}</description>")
        cover = str(row.get("cover") or "").strip()
        if cover:
            body.append(f'      <enclosure url="{_esc(cover)}" type="image/webp" length="0"/>')
        body.append("    </item>")
        parts.append("\n".join(body))

    lines = [
        '<?xml version="1.0" encoding="utf-8"?>',
        '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">',
        "  <channel>",
        f"    <title>{_esc(FEED_TITLE)}</title>",
        f"    <link>{_esc(base + '/downloads')}</link>",
        f"    <description>{_esc(FEED_DESCRIPTION)}</description>",
        "    <language>fa-IR</language>",
        f"    <lastBuildDate>{_esc(_rfc822(latest))}</lastBuildDate>",
        f'    <atom:link href="{_esc(base + "/rss.xml")}" rel="self" type="application/rss+xml"/>',
    ]
    lines.extend(parts)
    lines.extend(["  </channel>", "</rss>", ""])
    return "\n".join(lines)
