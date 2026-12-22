"""Explicit and fallback links between a mod and the game it is for (R1-final11).

Before this pass the only link was implicit: a mod and a game shared a tag, or an admin
pinned listing ids in ``pinned_related``. This module keeps that working as a fallback and
adds the explicit ``download_listings.game_listing_id`` relation the panel now writes.

``mini_listing`` is the small shape cards and rows read: id, slug, title, kind, url, cover,
summary and version. ``game_map`` resolves each mod row in a page to its game in one or two
queries; the detail route uses ``game_for`` plus ``mods_for_game`` for the two directions.
"""
from __future__ import annotations

from app.models import DownloadListing
from app.services import urls as site_urls

MOD_KINDS = ("mod", "localization", "tool")
GAME_KINDS = ("game", "featured")
PUBLIC_STATUS = "approved"


def _tag_key(tag: str) -> str:
    return str(tag or "").strip().rstrip("#").strip().lower()


def mini_listing(other: DownloadListing) -> dict:
    """The small game/mod block a card, a related row or a game's mod list reads."""
    return {
        "id": other.id,
        "slug": other.slug,
        "title": other.title,
        "kind": other.kind,
        "url": site_urls.listing_path(other),
        "cover": (other.images or [""])[0] if other.images else "",
        "summary": other.summary or "",
        "version": other.version or "",
        # Release 102: related cards blur the cover of a flagged listing too.
        "is_adult": bool(getattr(other, "is_adult", False)),
    }


# Genre/boilerplate tags that never identify a game on their own (without this every
# crawled localization matched the newest approved game through the tag "Action").
GENERIC_TAGS = {
    "action", "adventure", "indie", "rpg", "strategy", "simulation", "casual", "racing",
    "sports", "early access", "free to play", "massively multiplayer", "mmo",
    "metroidvania", "souls-like", "soulslike", "game", "game update",
    "اکشن", "ماجراجویی", "ماجراجویانه", "ایندی", "ترسناک", "معمایی", "منابع", "بقا",
    "استراتژی", "شبیه سازی", "ورزشی", "مسابقه ای", "ارکید", "تفننی", "پازل",
    "سولز لایک", "سولزلایک", "مترویدوانیا", "متروییدوانیا", "اول شخص", "تیراندازی",
    "بازی", "فارسی ساز", "فارسیساز", "زیرنویس فارسی", "دوبله فارسی",
    "دانلود بازی", "دانلود بازی جدید", "دانلود بازی کامپیوتر",
}

def _fallback_game(row: DownloadListing, candidates: list[DownloadListing],
                   by_id: dict[int, DownloadListing]) -> DownloadListing | None:
    """Pinned related game first, else a game whose title matches this listing."""
    for value in (row.pinned_related or []):
        if isinstance(value, int) or (isinstance(value, str) and value.isdigit()):
            found = by_id.get(int(value))
            if found is not None:
                return found
    title = _tag_key(getattr(row, "title", "") or "")
    wanted = {_tag_key(tag) for tag in (row.tags or []) if _tag_key(tag)}
    meaningful = wanted - GENERIC_TAGS
    for game in candidates:
        gtitle = _tag_key(getattr(game, "title", "") or "")
        if not gtitle:
            continue
        if (title and gtitle in title) or (meaningful and gtitle in meaningful):
            return game
    if meaningful:
        for game in candidates:
            game_tags = {_tag_key(tag) for tag in (game.tags or []) if _tag_key(tag)} - GENERIC_TAGS
            if meaningful & game_tags:
                return game
    return None


def _candidates(db, *, games: dict[int, DownloadListing]):
    rows = (db.query(DownloadListing)
              .filter(DownloadListing.status == PUBLIC_STATUS,
                      DownloadListing.kind.in_(GAME_KINDS))
              .order_by(DownloadListing.published_at.desc().nullslast(),
                        DownloadListing.id.desc())
              .limit(200).all())
    by_id = {game.id: game for game in rows}
    by_id.update(games)
    return rows, by_id


def game_map(db, rows) -> dict[int, dict]:
    """Map each mod-row id in ``rows`` to its game's mini block, explicit link first."""
    rows = list(rows or [])
    mods = [row for row in rows if (row.kind or "") in MOD_KINDS]
    if not mods:
        return {}
    wanted = {int(row.game_listing_id) for row in mods
              if getattr(row, "game_listing_id", None)}
    explicit: dict[int, DownloadListing] = {}
    if wanted:
        for game in (db.query(DownloadListing)
                       .filter(DownloadListing.id.in_(wanted),
                               DownloadListing.status == PUBLIC_STATUS,
                               DownloadListing.kind.in_(GAME_KINDS)).all()):
            explicit[game.id] = game
    resolved: dict[int, DownloadListing] = {}
    for row in mods:
        gid = int(row.game_listing_id) if getattr(row, "game_listing_id", None) else None
        if gid and gid in explicit:
            resolved[row.id] = explicit[gid]
    unresolved = [row for row in mods if row.id not in resolved]
    if unresolved:
        candidates, by_id = _candidates(db, games=explicit)
        for row in unresolved:
            picked = _fallback_game(row, candidates, by_id)
            if picked is not None:
                resolved[row.id] = picked
    return {row_id: mini_listing(game) for row_id, game in resolved.items()}


def game_for(db, row: DownloadListing) -> DownloadListing | None:
    """The one game a mod/localization/tool row belongs to, or None."""
    if (row.kind or "") not in MOD_KINDS:
        return None
    gid = getattr(row, "game_listing_id", None)
    if gid:
        game = db.get(DownloadListing, int(gid))
        if game and game.id != row.id and game.status == PUBLIC_STATUS and game.kind in GAME_KINDS:
            return game
    explicit: dict[int, DownloadListing] = {}
    candidates, by_id = _candidates(db, games=explicit)
    picked = _fallback_game(row, candidates, by_id)
    return picked if picked and picked.id != row.id else None


def mods_for_game(db, game_row: DownloadListing) -> list[DownloadListing]:
    """Approved mods explicitly attached to this game, newest first."""
    return (db.query(DownloadListing)
              .filter(DownloadListing.game_listing_id == game_row.id,
                      DownloadListing.status == PUBLIC_STATUS,
                      DownloadListing.kind.in_(MOD_KINDS),
                      DownloadListing.id != game_row.id)
              .order_by(DownloadListing.published_at.desc().nullslast(),
                        DownloadListing.id.desc())
              .all())


def resolve_game_listing_id(db, value, *, listing_id: int | None = None) -> int | None:
    """Validate the panel's picked game id: an approved game/featured listing, not itself."""
    if value in (None, "", 0, "0"):
        return None
    try:
        gid = int(value)
    except (TypeError, ValueError):
        raise ValueError("شناسهٔ بازی معتبر نیست.") from None
    if listing_id is not None and gid == int(listing_id):
        raise ValueError("یک مطلب نمی‌تونه بازیِ خودش باشه.")
    game = db.get(DownloadListing, gid)
    if not game or game.kind not in GAME_KINDS or game.status != PUBLIC_STATUS:
        raise ValueError("این بازی پیدا نشد یا هنوز منتشر نشده.")
    return game.id
