"""The homepage discovery feed.

One request returns every row of the page in order, so the homepage is a single round
trip: new items, «محبوب‌ترین‌ها» ranked by the star rating, "maybe you like" rows scored from
the tags of what the visitor rated highly, saved to the library and opened, the newest row,
the localizations row, the tools row and the popular localization groups.

Tools («ابزار»: a localization maker, a mod manager, a patcher) are a kind of their own: they
never leak into the games or the mods rows, and the tools row draws only ``kind = "tool"``.

Two different things, kept apart: a star (1–5) is a rating and builds the average a card
shows; the bookmark is a save into the library. «محبوب‌ترین‌ها» sorts by ``rating_avg`` with
``rating_count`` next, then views + downloads as the last tiebreak, so an unrated listing
never jumps a rated one.

Scoring is plain and explainable, no ML: every tag of a listing rated 4 or 5 adds that
rating's value, every tag of a library item adds 3 and every tag of a viewed listing adds 1;
a candidate is the sum of its tags' weights, and the rating/popularity order breaks ties and
fills the row. Guests get the popularity fallback. Every row is at most ROW_LIMIT cards and
is built with a fixed number of queries.
"""
from __future__ import annotations

from urllib.parse import quote

from sqlalchemy import case, func

from app.models import DownloadListing, ListingFavourite, ListingRating, ListingView
from app.services import editions as edition_service
from app.services import urls as site_urls
from app.services import game_links
from app.services import companies as company_service
from app.services import steam_sync as steam_sync_service
from app.services import daily_top_picks
from app.services.daily_top_picks import (
    GAME_KINDS,
    MOD_KINDS,
    TOOL_KINDS,
    TOP_PICKS_LIMIT,
    TOP_PICKS_QUOTAS,
)
from app.services.downloads import KIND_LABELS_FA, tag_key
from app.services.tags import canonical_tag_key, preferred_tag_label
from app.services.ratings import strong_signals
from app.services.sources import clients_lists, resolve, sources_lists, source_map

ROW_LIMIT = 12
MAX_HOME_ROWS = 8
PUBLIC = "approved"
CANDIDATE_POOL = 180
FAVOURITE_WEIGHT = 3   # a listing saved to the library
VIEW_WEIGHT = 1        # a listing merely opened
RATING_WEIGHT = 1      # multiplies the star value (4 or 5) of a strong rating

# Release 101: «بازی‌های برتر» / «ویژه» — the homepage top-picks strip (up to 8 cards across
# 4 games, 2 mods, 1 فارسی‌ساز and 1 tool). Release 114: the selection is refreshed once a
# day by app.services.daily_top_picks (stored in app_settings); the constants live there.


def _engagement():
    return (func.coalesce(DownloadListing.view_count, 0) + func.coalesce(DownloadListing.download_count, 0))


def _rating_order():
    """«محبوب‌ترین‌ها»: the star average first, then how many votes it rests on, then views.

    Both columns are denormalised on the listing and indexed together, so this ordering
    needs no join on listing_ratings and stays index-friendly on a large table.
    """
    return (func.coalesce(DownloadListing.rating_avg, 0).desc(),
            func.coalesce(DownloadListing.rating_count, 0).desc(),
            _engagement().desc(),
            DownloadListing.published_at.desc().nullslast(),
            DownloadListing.id.desc())


def _steam_then_rating_order():
    """Steam's own popularity first (steam_rank ascending), then star rating and views.

    Release 79: a game whose Steam App ID is known follows Steam's ordering; listings
    with no Steam rank keep exactly the old «محبوب‌ترین‌ها» order after them.
    """
    return (case((DownloadListing.steam_rank.is_(None), 1), else_=0).asc(),
            DownloadListing.steam_rank.asc().nullslast(),
            *_rating_order())


def _top_order():
    """Release 101: rank order for «بازی‌های برتر»: the most views plus downloads first.

    Ties go to the better star rating (average, then vote count), then the newest listing.
    """
    return (_engagement().desc(),
            func.coalesce(DownloadListing.rating_avg, 0).desc(),
            func.coalesce(DownloadListing.rating_count, 0).desc(),
            func.coalesce(DownloadListing.published_at, DownloadListing.created_at).desc(),
            DownloadListing.id.desc())


def _popular(db, *, kinds=None, limit=ROW_LIMIT, exclude=()):
    """The «محبوب‌ترین‌ها» candidates: Steam rank first, then rating, views and downloads."""
    query = db.query(DownloadListing).filter(DownloadListing.status == PUBLIC)
    if kinds:
        query = query.filter(DownloadListing.kind.in_(tuple(kinds)))
    if exclude:
        query = query.filter(~DownloadListing.id.in_(tuple(exclude)))
    return query.order_by(*_steam_then_rating_order()).limit(limit).all()


def _newest(db, *, kinds=None, limit=ROW_LIMIT):
    query = db.query(DownloadListing).filter(DownloadListing.status == PUBLIC)
    if kinds:
        query = query.filter(DownloadListing.kind.in_(tuple(kinds)))
    return (query.order_by(DownloadListing.published_at.desc().nullslast(), DownloadListing.id.desc())
            .limit(limit).all())


def _publisher(row: DownloadListing) -> str:
    """The publisher line under the title: the listing's first company, uppercased."""
    for company in (row.companies or []):
        name = str((company or {}).get("name") or "").strip() if isinstance(company, dict) else ""
        if name:
            return name.upper()[:80]
    return ""


def _company(row: DownloadListing) -> dict | None:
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


def card(row: DownloadListing, favourites: set[int], registry: dict, *,
         sources: list | None = None, clients: list | None = None,
         summary: dict | None = None, related_game: dict | None = None) -> dict:
    """One feed card: cover, title, kind badge, source logos, rating number and save state.

    The registry lists and the editions summary are passed in for a whole page at once, so a
    section of twelve cards costs one query each rather than thirty-six.
    """
    from app.services.tags import dedupe_tags
    summary = summary or {}
    out = {
        "id": row.id,
        "slug": row.slug,
        # The canonical address (/<title-slug>/<Kind>/<id>) and its social card.
        "url": site_urls.listing_path(row),
        "share_image": site_urls.share_path(row.id),
        "title": row.title,
        "kind": row.kind,
        "kind_label": KIND_LABELS_FA.get(row.kind, row.kind),
        "game_listing_id": int(row.game_listing_id) if getattr(row, "game_listing_id", None) else None,
        "related_game": related_game,
        "cover": (row.images or [""])[0] if row.images else "",
        "steam_appid": getattr(row, "steam_appid", None),
        "tags": dedupe_tags(row.tags or [])[:3],
        "view_count": row.view_count or 0,
        "download_count": row.download_count or 0,
        "file_format": row.file_format or "",
        "file_size_label": row.file_size_label or "",
        "rating_avg": round(float(row.rating_avg or 0), 2),
        "rating_count": int(row.rating_count or 0),
        # Release 102: the 18+ flag the homepage cards check before drawing a cover.
        "is_adult": bool(getattr(row, "is_adult", False)),
        # Release 108: AI-made badge (declared by the uploader or found by the checker).
        "ai_made": bool(getattr(row, "ai_declared", False) or getattr(row, "ai_detected", False)),
        "ai_declared": bool(getattr(row, "ai_declared", False)),
        "ai_detected": bool(getattr(row, "ai_detected", False)),
        # Release 117: paid listing badge («پولی — N تومان»).
        "price_toman": int(row.price_toman) if getattr(row, "price_toman", None) else None,
        "is_paid": bool(getattr(row, "price_toman", None)),
        "favourite": row.id in favourites,
        "in_library": row.id in favourites,
        # The mock-like card header: publisher (first company, uppercased), the version label
        # and the patch-notes summary. Empty strings mean the line is not drawn.
        "publisher": _publisher(row),
        "company": _company(row),
        "company_id": int(row.company_id) if getattr(row, "company_id", None) else None,
        "version": row.version or "",
        "latest_version": row.latest_version or row.version or "",
        "patch_count": int(row.patch_count or 0),
        "last_update_at": row.last_update_at.isoformat() if row.last_update_at else None,
        "published_at": row.published_at.isoformat() if row.published_at else None,
        # The source sites of this card («از P30Day، گیم‌بانانا») and the client/platform
        # logos that sit under its cover, both already resolved from the registry.
        "sources": list(sources or []),
        "clients": list(clients or []),
        "platforms": [str(value) for value in (summary.get("platforms") or [])],
        "editions_count": int(summary.get("editions_count") or 0),
        "dlc_count": int(summary.get("dlc_count") or 0),
    }
    out.update(resolve(row, registry))
    return out


def top_tags(db, *, limit: int = 14, kind: str | None = None) -> list[dict]:
    """The tag strip: approved registry tags that real approved listings actually carry.

    Counts are recounted from the listings themselves (not trusted from a stale
    usage_count), bilingual duplicates are merged to one Persian label, and hash-like
    junk tags are left out. The strip is capped at ``limit`` (default 14).
    """
    import re
    from app.models import Tag, DownloadListing as DL
    from app.services.tags import (
        canonical_tag_key, preferred_tag_label, tag_slug, recounted_counts
    )
    from app.services.downloads import tag_key

    limit = max(1, min(int(limit or 14), 24))
    junk = re.compile(r"^(?:[0-9a-f]{8,}|[0-9]+|[a-z0-9]{16,})$", re.I)
    counts = recounted_counts(db)
    rows = db.query(Tag).filter(Tag.approved.is_(True)).all()
    picked: dict[str, dict] = {}
    for row in rows:
        name = str(row.name or "").strip()
        if not name or junk.match(name) or len(name) > 40:
            continue
        c = int(counts.get(tag_key(name), 0) or 0)
        if c <= 0:
            for alias in (row.aliases or []):
                c += int(counts.get(tag_key(str(alias)), 0) or 0)
        if c <= 0:
            continue
        key = canonical_tag_key(name)
        label = preferred_tag_label(name)
        prev = picked.get(key)
        if prev is None or c > prev["count"]:
            picked[key] = {"tag": label, "slug": row.slug or tag_slug(label), "count": c}
    if picked:
        out = sorted(picked.values(), key=lambda item: (-item["count"], item["tag"]))
        return out[:limit]

    query = db.query(DL.tags).filter(DL.status == PUBLIC)
    if kind:
        query = query.filter(DL.kind == kind)
    counts2: dict[str, int] = {}
    labels: dict[str, str] = {}
    for (tags,) in query.limit(400).all():
        for tag in tags or []:
            key = canonical_tag_key(tag)
            if not key:
                continue
            counts2[key] = counts2.get(key, 0) + 1
            labels.setdefault(key, preferred_tag_label(tag))
    ordered = sorted(counts2, key=lambda key: -counts2[key])[:limit]
    return [{"tag": labels[key], "slug": tag_slug(labels[key]), "count": counts2[key]}
            for key in ordered if labels.get(key) and not junk.match(labels[key])]

def _library_rows(db, user) -> list[tuple[int, str]]:
    """The account's library as (listing_id, kind), newest save first."""
    rows = (db.query(ListingFavourite.listing_id, DownloadListing.kind)
              .join(DownloadListing, DownloadListing.id == ListingFavourite.listing_id)
              .filter(ListingFavourite.user_id == user.id, DownloadListing.status == PUBLIC)
              .order_by(ListingFavourite.created_at.desc()).limit(60).all())
    return [(int(listing_id), kind) for listing_id, kind in rows]


def _interest_weights(db, user) -> dict[str, int]:
    """Tag -> weight, from what this account rated highly, saved and opened.

    A star of 4 or 5 is the strongest signal and weighs its own value (so a 5 beats a 4);
    a library save weighs 3 and a plain view weighs 1. One listing's tags are summed into
    every one of these buckets, so a rated *and* saved listing counts for both.
    """
    signals: dict[int, int] = {}
    for listing_id, value in strong_signals(db, user.id):
        signals[listing_id] = signals.get(listing_id, 0) + max(0, value) * RATING_WEIGHT
    for listing_id, _kind in _library_rows(db, user):
        signals[listing_id] = signals.get(listing_id, 0) + FAVOURITE_WEIGHT
    for listing_id, _ in (db.query(ListingView.listing_id, ListingView.updated_at)
                            .filter(ListingView.user_id == user.id)
                            .order_by(ListingView.updated_at.desc()).limit(60).all()):
        signals[int(listing_id)] = signals.get(int(listing_id), 0) + VIEW_WEIGHT
    if not signals:
        return {}
    weights: dict[str, int] = {}
    for listing_id, tags in (db.query(DownloadListing.id, DownloadListing.tags)
                               .filter(DownloadListing.id.in_(list(signals))).all()):
        weight = signals.get(int(listing_id), 0)
        for tag in tags or []:
            key = tag_key(tag)
            if key:
                weights[key] = weights.get(key, 0) + weight
    return weights


def batch_for(db, rows, registry: dict) -> dict[int, dict]:
    """Everything a card needs beyond its own columns, for a whole list at once."""
    ids = [row.id for row in rows]
    if not ids:
        return {}
    sources = sources_lists(db, ids, registry)
    clients = clients_lists(db, ids, registry)
    summaries = edition_service.summary_map(db, ids)
    return {row.id: {"sources": sources.get(row.id, []),
                     "clients": clients.get(row.id, []),
                     "summary": summaries.get(row.id, {})} for row in rows}


def _popular_with_favourites(db, *, kinds, favourites: list[int], limit=ROW_LIMIT) -> list[DownloadListing]:
    picked: list[DownloadListing] = []
    if favourites:
        rows = (db.query(DownloadListing)
                  .filter(DownloadListing.id.in_(favourites[:limit]), DownloadListing.status == PUBLIC)
                  .all())
        by_id = {row.id: row for row in rows}
        picked = [by_id[listing_id] for listing_id in favourites if listing_id in by_id][:limit]
    rest = _popular(db, kinds=kinds, limit=limit, exclude=[row.id for row in picked])
    final: list[DownloadListing] = []
    seen: set[int] = set()
    for row in [*picked, *rest]:
        if row.id in seen:
            continue
        seen.add(row.id)
        final.append(row)
        if len(final) >= limit:
            break
    return final


def _for_you(db, user, *, kinds, favourites: set[int], registry: dict, weights: dict[str, int]):
    candidates = _popular(db, kinds=kinds, limit=CANDIDATE_POOL)

    def draw(rows):
        data = batch_for(db, rows, registry)
        games = game_links.game_map(db, rows)
        return [card(row, favourites, registry, related_game=games.get(row.id), **data.get(row.id, {}))
                for row in rows]

    if not weights:
        return draw(candidates[:ROW_LIMIT]), False
    scored = []
    for rank, row in enumerate(candidates):
        score = 0
        for tag in row.tags or []:
            score += weights.get(tag_key(tag), 0)
        if score > 0:
            scored.append((score, rank, row))
    scored.sort(key=lambda item: (-item[0], item[1]))
    picked = [row for _score, _rank, row in scored[:ROW_LIMIT]]
    if len(picked) < ROW_LIMIT:
        have = {row.id for row in picked}
        for row in candidates:
            if len(picked) >= ROW_LIMIT:
                break
            if row.id not in have:
                picked.append(row)
                have.add(row.id)
    return draw(picked), True


def _localization_groups(db, *, limit: int = 8) -> list[dict]:
    rows = (db.query(DownloadListing.tags, DownloadListing.images)
              .filter(DownloadListing.status == PUBLIC, DownloadListing.kind == "localization")
              .order_by(_engagement().desc(), DownloadListing.published_at.desc().nullslast())
              .limit(200).all())
    groups: dict[str, dict] = {}
    for tags, images in rows:
        cover = (images or [""])[0] if images else ""
        for tag in tags or []:
            key = tag_key(tag)
            if not key:
                continue
            group = groups.setdefault(key, {"tag": str(tag).strip(), "count": 0, "covers": []})
            group["count"] += 1
            if cover and len(group["covers"]) < 3 and cover not in group["covers"]:
                group["covers"].append(cover)
    ordered = sorted(groups.values(), key=lambda group: (-group["count"], group["tag"]))
    with_two = [group for group in ordered if group["count"] >= 2]
    return (with_two or ordered)[:limit]


def _ranked_top_picks(db, *, limit: int) -> list[DownloadListing]:
    """The pre-114 fixed ranking: kind quotas first, then the overall views+downloads order."""
    picked: list[DownloadListing] = []
    seen: set[int] = set()
    for kinds, quota in TOP_PICKS_QUOTAS:
        room = min(quota, limit - len(picked))
        if room <= 0:
            break
        query = (db.query(DownloadListing)
                   .filter(DownloadListing.status == PUBLIC, DownloadListing.kind.in_(tuple(kinds))))
        if seen:
            query = query.filter(~DownloadListing.id.in_(tuple(seen)))
        rows = query.order_by(*_top_order()).limit(room).all()
        for row in rows:
            if row.id in seen:
                continue
            seen.add(row.id)
            picked.append(row)
    if len(picked) < limit:
        query = db.query(DownloadListing).filter(DownloadListing.status == PUBLIC)
        if seen:
            query = query.filter(~DownloadListing.id.in_(tuple(seen)))
        rows = query.order_by(*_top_order()).limit(limit - len(picked)).all()
        for row in rows:
            if row.id in seen:
                continue
            seen.add(row.id)
            picked.append(row)
            if len(picked) >= limit:
                break
    return picked[:limit]


def _top_picks(db, registry: dict, favourites: set[int], *, limit: int = TOP_PICKS_LIMIT) -> list[dict]:
    """«بازی‌های برتر» / «ویژه»: the day's top picks across kinds, in rank order.

    Release 114: the day's selection comes from app.services.daily_top_picks (stored in
    app_settings, computed on the fly for today when the daily workflow missed), so the
    strip turns over once a day and new listings get in. If any stored pick is no longer
    approved the strip is topped up in rank order, and if the picker itself fails the
    pre-114 fixed ranking still fills it. Each card is the ordinary feed card plus a
    1-based ``rank``. Empty when nothing approved exists.
    """
    picked: list[DownloadListing] = []
    seen: set[int] = set()
    daily_ids: list[int] = []
    try:
        daily_ids, _info = daily_top_picks.current_ids(db, limit=limit)
    except Exception:  # noqa: BLE001 - the strip must never break the homepage
        daily_ids = []
    if daily_ids:
        rows = (db.query(DownloadListing)
                  .filter(DownloadListing.id.in_(tuple(daily_ids)),
                          DownloadListing.status == PUBLIC)
                  .all())
        by_id = {row.id: row for row in rows}
        for listing_id in daily_ids:
            row = by_id.get(int(listing_id))
            if row is None or row.id in seen:
                continue
            seen.add(row.id)
            picked.append(row)
            if len(picked) >= limit:
                break
    if not picked:
        picked = _ranked_top_picks(db, limit=limit)
        seen = {row.id for row in picked}
    elif len(picked) < limit:
        query = (db.query(DownloadListing)
                   .filter(DownloadListing.status == PUBLIC,
                           ~DownloadListing.id.in_(tuple(seen))))
        for row in query.order_by(*_top_order()).limit(limit - len(picked)).all():
            if row.id in seen:
                continue
            seen.add(row.id)
            picked.append(row)
            if len(picked) >= limit:
                break
    if not picked:
        return []
    data = batch_for(db, picked, registry)
    games = game_links.game_map(db, picked)
    out: list[dict] = []
    for rank, row in enumerate(picked[:limit], start=1):
        item = card(row, favourites, registry, related_game=games.get(row.id), **data.get(row.id, {}))
        item["rank"] = rank
        out.append(item)
    return out


def build_feed(db, user=None) -> dict:
    """Every homepage section, in page order, for one visitor."""
    registry = source_map(db)
    library_rows = _library_rows(db, user) if user else []
    favourites = {listing_id for listing_id, _kind in library_rows}
    library_games = [listing_id for listing_id, kind in library_rows if kind in GAME_KINDS]
    library_mods = [listing_id for listing_id, kind in library_rows if kind in MOD_KINDS]
    weights = _interest_weights(db, user) if user else {}

    for_you_games, games_personalised = _for_you(db, user, kinds=GAME_KINDS, favourites=favourites,
                                                 registry=registry, weights=weights)
    for_you_mods, mods_personalised = _for_you(db, user, kinds=MOD_KINDS, favourites=favourites,
                                               registry=registry, weights=weights)

    # The plain rows of each section first, so every card's sources, client logos and
    # editions summary come from one batch (three queries) for the whole homepage.
    listed = {
        "new_items": _newest(db, limit=6),
        "top_games": _popular_with_favourites(db, kinds=GAME_KINDS, favourites=library_games),
        "top_mods": _popular_with_favourites(db, kinds=MOD_KINDS, favourites=library_mods),
        "new_items_row": _newest(db),
        "localizations": _popular_with_favourites(db, kinds=("localization",), favourites=[]),
        "tools": _popular_with_favourites(db, kinds=TOOL_KINDS, favourites=[]),
    }
    all_listed = [row for rows in listed.values() for row in rows]
    batch = batch_for(db, all_listed, registry)
    games = game_links.game_map(db, all_listed)
    sections = {name: [card(row, favourites, registry, related_game=games.get(row.id),
                            **batch.get(row.id, {})) for row in rows]
                for name, rows in listed.items()}
    sections["for_you_games"] = for_you_games
    sections["for_you_mods"] = for_you_mods
    sections["localization_groups"] = _localization_groups(db)

    # --- Release 79: up to 30 Steam-style horizontal rows -----------------------------
    # Each row is a HomeRow strip built from the existing feed plus the Steam-synced
    # lists. A game may sit in more than one row (Steam repeats games across rows), but
    # never twice inside the same row. Only rows that actually have approved items are
    # returned, and the whole list is capped at MAX_HOME_ROWS.
    lists = steam_sync_service.latest_lists(db)

    def _dup_free(rows: list[DownloadListing]) -> list[DownloadListing]:
        out: list[DownloadListing] = []
        seen_ids: set[int] = set()
        for row in rows:
            if row is None or row.id in seen_ids:
                continue
            seen_ids.add(row.id)
            out.append(row)
        return out

    def _cards(rows: list[DownloadListing]) -> list[dict]:
        rows = _dup_free(rows)[:ROW_LIMIT]
        if not rows:
            return []
        data = batch_for(db, rows, registry)
        games_map = game_links.game_map(db, rows)
        return [card(row, favourites, registry, related_game=games_map.get(row.id),
                     **data.get(row.id, {})) for row in rows]

    steam_rows: dict[str, list[DownloadListing]] = {}
    steam_rows["steam_popular"] = (db.query(DownloadListing)
        .filter(DownloadListing.status == PUBLIC, DownloadListing.steam_rank.isnot(None))
        .order_by(*_steam_then_rating_order()).limit(ROW_LIMIT).all())
    steam_rows["steam_top_sellers"] = steam_sync_service.steam_row_order(
        db, lists.get("top_sellers") or [], limit=ROW_LIMIT)
    steam_rows["steam_new_releases"] = steam_sync_service.steam_row_order(
        db, lists.get("new_releases") or [], limit=ROW_LIMIT)

    # Genre rows: the most used tags among approved games, each list ordered the same
    # Steam-then-rating way; an open tag row with at least one game is returned.
    games_pool = (db.query(DownloadListing)
                    .filter(DownloadListing.status == PUBLIC,
                            DownloadListing.kind.in_(GAME_KINDS))
                    .order_by(*_steam_then_rating_order()).limit(200).all())
    # Canonical genre key + Persian label (Action/اکشن, Adventure/ماجراجویی, Indie/ایندی
    # merge into one bucket so the Browse-by-category row never repeats a genre).
    tag_counts: dict[str, int] = {}
    tag_labels: dict[str, str] = {}
    row_keys: dict[int, set[str]] = {}
    for row in games_pool:
        keys_for_row: set[str] = set()
        for tag in row.tags or []:
            key = canonical_tag_key(tag)
            if not key:
                continue
            keys_for_row.add(key)
            tag_counts[key] = tag_counts.get(key, 0) + 1
            if key not in tag_labels:
                tag_labels[key] = preferred_tag_label(tag)
        row_keys[int(row.id)] = keys_for_row
    genre_keys = sorted(tag_counts, key=lambda key: (-tag_counts[key], tag_labels.get(key, '')))[:8]
    genre_rows: list[tuple[str, list[DownloadListing]]] = []
    for key in genre_keys:
        rows_for_tag = [row for row in games_pool if key in row_keys.get(int(row.id), set())]
        if rows_for_tag:
            genre_rows.append((tag_labels[key], rows_for_tag[:ROW_LIMIT]))

    # Our own server: mods/localizations always, games when their source is Ritro itself.
    own_pool = (db.query(DownloadListing)
                  .filter(DownloadListing.status == PUBLIC,
                          DownloadListing.kind.in_(("mod", "localization", "game", "featured")))
                  .order_by(*_steam_then_rating_order()).limit(200).all())

    def _is_own(row: DownloadListing) -> bool:
        if row.kind in ("mod", "localization"):
            return True
        url = str(row.source_site_url or "").lower()
        name = str(row.source_site_name or "")
        return "ritrohub.ir" in url or "ریترو" in name or "ritro" in name.lower()

    own_rows = [row for row in own_pool if _is_own(row)][:ROW_LIMIT]

    def _add(name: str, title: str, rows: list[DownloadListing], more_href: str,
             eyebrow: str = "") -> None:
        if len(rows_final) >= MAX_HOME_ROWS:
            return
        items = _cards(rows)
        if not items:
            return
        rows_final.append({
            "key": name, "title": title, "eyebrow": eyebrow,
            "more_href": more_href, "items": items,
        })

    def _add_cards(name: str, title: str, cards: list[dict], more_href: str,
                   eyebrow: str = "") -> None:
        if len(rows_final) >= MAX_HOME_ROWS:
            return
        seen_cards: set[str] = set()
        picked: list[dict] = []
        for item in cards or []:
            key = str(item.get("slug") or item.get("id") or "")
            if not key or key in seen_cards:
                continue
            seen_cards.add(key)
            picked.append(item)
            if len(picked) >= ROW_LIMIT:
                break
        if not picked:
            return
        rows_final.append({
            "key": name, "title": title, "eyebrow": eyebrow,
            "more_href": more_href, "items": picked,
        })

    rows_final: list[dict] = []
    # Release 80: the owner asked for at most 8 rows, the most important first:
    # Steam popular, top sellers, new releases, games, mods, Persian localizations, ours,
    # then tools / suggestions / genres / newest while an empty one leaves room.
    _add("steam_popular", "محبوب در استیم", steam_rows["steam_popular"],
         "/downloads?kind=game&sort=popular", "STEAM")
    _add("steam_top_sellers", "پرفروش‌های استیم", steam_rows["steam_top_sellers"],
         "/downloads?kind=game&sort=popular", "STEAM")
    _add("steam_new_releases", "تازه‌های استیم", steam_rows["steam_new_releases"],
         "/downloads?kind=game&sort=newest", "STEAM")
    _add("top_games", "بازی‌ها", listed.get("top_games") or [],
         "/downloads?kind=game&sort=rating", "GAMES")
    _add("top_mods", "مودها", listed.get("top_mods") or [],
         "/downloads?kind=mod&sort=rating", "MODS")
    _add("localizations", "فارسی‌سازها", listed.get("localizations") or [],
         "/downloads?kind=localization&sort=rating", "LOCALIZATION")
    _add("own", "خودمون", own_rows, "/downloads", "RITRO")
    _add("tools", "ابزارها", listed.get("tools") or [],
         "/downloads?kind=tool&sort=rating", "TOOLS")
    _add_cards("for_you_games", "بازی‌های پیشنهادی برای تو", for_you_games,
               "/downloads?kind=game&sort=rating", "FOR YOU")
    _add_cards("for_you_mods", "مودهای پیشنهادی برای تو", for_you_mods,
               "/downloads?kind=mod&sort=rating", "FOR YOU")
    _add("new_items_row", "تازه‌ترین‌ها", listed.get("new_items_row") or [],
         "/downloads?sort=newest", "NEW")
    for index, (label, rows_for_tag) in enumerate(genre_rows):
        _add(f"genre_{index + 1}", f"بازی‌های {label}", rows_for_tag,
             f"/downloads?kind=game&tag={quote(label)}", "GENRE")
    # Localization groups as extra rows while there is room under the 30-row cap.
    for index, group in enumerate(sections.get("localization_groups") or []):
        if len(rows_final) >= MAX_HOME_ROWS:
            break
        group_rows = [row for row in (db.query(DownloadListing)
                        .filter(DownloadListing.status == PUBLIC,
                                DownloadListing.kind == "localization")
                        .order_by(*_steam_then_rating_order()).limit(200).all())
                      if tag_key(group.get("tag") or "") in
                      {tag_key(tag) for tag in (row.tags or [])}]
        _add(f"loc_group_{index + 1}", f"فارسی‌سازهای {group.get('tag') or ''}",
             group_rows, f"/downloads?kind=localization&tag={quote(str(group.get('tag') or ''))}",
             "LOCALIZATION")

    # Release 101: the single most-popular-game hero is replaced by «بازی‌های برتر», an
    # automatic strip of up to 8 top picks: games, mods, فارسی‌سازها and tools ranked by views
    # plus downloads, then rating and newest. No manual pin is read.
    try:
        top_picks = _top_picks(db, registry, favourites)
    except Exception:
        top_picks = []
    try:
        top_picks_day = daily_top_picks.current_day()
    except Exception:
        top_picks_day = ""

    # Release 105: the Steam-store-shaped homepage rows — newest, most popular, the
    # genre rows and the localization collections — plus the real counts behind the
    # genre/category chips. Each list is built from approved listings only.
    newest_cards = _cards(listed.get("new_items_row") or listed.get("new_items") or [])
    popular_source = steam_rows["steam_popular"] or listed.get("top_games") or listed.get("new_items") or []
    popular_cards = _cards(popular_source)
    genre_rows_payload: list[dict] = []
    for index, (label, rows_for_tag) in enumerate(genre_rows):
        items = _cards(rows_for_tag)
        if not items:
            continue
        covers: list[str] = []
        for g_row in rows_for_tag:
            g_cover = (g_row.images or [""])[0] if g_row.images else ""
            if g_cover and g_cover not in covers:
                covers.append(str(g_cover))
            if len(covers) >= 12:
                break
        genre_rows_payload.append({
            "key": f"genre_{index + 1}",
            "title": f"بازی‌های {label}",
            "eyebrow": "GENRE",
            "more_href": f"/downloads?kind=game&tag={quote(label)}",
            "items": items,
            "covers": covers,
        })
    kind_covers: dict[str, list[str]] = {}
    for kind_key in ("game", "featured", "mod", "localization", "tool"):
        bucket: list[str] = []
        shown = (db.query(DownloadListing.images)
                 .filter(DownloadListing.status == PUBLIC, DownloadListing.kind == kind_key)
                 .order_by(*_steam_then_rating_order()).limit(60).all())
        for (images,) in shown:
            cover = (images or [""])[0] if images else ""
            if cover and cover not in bucket:
                bucket.append(str(cover))
            if len(bucket) >= 12:
                break
        kind_covers[kind_key] = bucket
    kind_counts = dict((db.query(DownloadListing.kind, func.count(DownloadListing.id))
                        .filter(DownloadListing.status == PUBLIC)
                        .group_by(DownloadListing.kind).all()))
    kinds_payload = [
        {"kind": key, "label": KIND_LABELS_FA.get(key, key), "count": int(kind_counts.get(key, 0)),
         "covers": kind_covers.get(key, [])}
        for key in ("game", "featured", "mod", "localization", "tool")
        if int(kind_counts.get(key, 0)) > 0
    ]
    genres_payload = [
        {"tag": tag_labels[key], "count": int(tag_counts[key])}
        for key in genre_keys if tag_counts.get(key)
    ]
    collections = [
        {"tag": str(group.get("tag") or ""), "count": int(group.get("count") or 0),
         "covers": list(group.get("covers") or [])[:3]}
        for group in (sections.get("localization_groups") or [])
        if str(group.get("tag") or "").strip()
    ]

    return {
        "top_picks": top_picks,
        "top_picks_day": top_picks_day,
        "sections": sections,
        "rows": rows_final[:MAX_HOME_ROWS],
        "newest": newest_cards,
        "popular": popular_cards,
        "genre_rows": genre_rows_payload,
        "collections": collections,
        "kinds": kinds_payload,
        "genres": genres_payload,
        "total": int(sum(kind_counts.values())),
        "tags": top_tags(db),
        "personalised": bool(weights) and (games_personalised or mods_personalised),
        "signed_in": user is not None,
        "counts": {
            "favourites": len(favourites),
            "library": len(favourites),
            "new_items": len(sections["new_items"]),
        },
    }
