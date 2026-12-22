"""Shared card payload builder for the public JSON API, creators and collections (release 110).

One listing card shape for every public list: the same fields the homepage feed and the
directory already draw, built in batches so a collection of 50 cards costs the same handful
of queries as the directory page.
"""
from __future__ import annotations

from app.services import feed as feed_service
from app.services import game_links
from app.services.sources import source_map


def cards_for(db, rows, *, favourites: set[int] | None = None) -> list[dict]:
    """Card dicts for a list of DownloadListing rows, in the same order."""
    rows = [row for row in (rows or []) if row is not None]
    if not rows:
        return []
    registry = source_map(db)
    batch = feed_service.batch_for(db, rows, registry)
    games = game_links.game_map(db, rows)
    favs = set(favourites or ())
    return [feed_service.card(row, favs, registry, related_game=games.get(row.id),
                              **batch.get(row.id, {})) for row in rows]
