"""Release 114: the daily «بازی‌های ویژه» / top-picks selection.

Before this release the homepage «بازی‌های برتر» strip was computed on every request as a
fixed ranking (kind quotas 4 games / 2 mods / 1 فارسی‌ساز / 1 tool, ordered by views +
downloads), so the same cards stayed on top every day.

Now the selection is refreshed once a day and stored in ``app_settings`` under the key
``daily_top_picks`` as one JSON document:

    {"day": "2026-12-22", "picked_at": "...", "limit": 8, "ids": [...],
     "cards": [{"rank", "id", "title", "kind", "slug"}],
     "history": [{"day": "2026-12-21", "ids": [...]}, ...]}   # last 14 days

A GitHub Actions workflow (``.github/workflows/daily-top-picks.yml``) runs at 06:00
Tehran (02:30 UTC) and executes ``ops/top_picks.py`` inside the API container, which
calls :func:`refresh`. The feed (:func:`current_ids`) reads today's stored selection,
and when the stored day is stale (the workflow missed) it computes the same
date-seeded selection on the fly, so the strip still changes once a day.

The picker is deterministic for a Tehran day: ``sha256`` of the day seeds
``random.Random``, and every approved listing gets a weight from

* engagement — ``views + downloads``, log-scaled,
* its star rating — average times a confidence factor (votes / (votes + 2)),
* freshness — listed in the last 14 days gets +4, in the last 30 days +2, so newly
  added games get in,
* cooldown — a listing picked yesterday weighs ×0.02, 2–3 days ago ×0.15, 4–7 days ago
  ×0.45, so the mix turns over instead of repeating the same set,

then weighted sampling without replacement fills each kind's quota and any leftover
slots from the overall pool.
"""
from __future__ import annotations

import hashlib
import json
import math
import random
from datetime import date, datetime, time, timedelta, timezone

from app.services.visit_rules import TEHRAN_TZ, tehran_day

SETTING_KEY = "daily_top_picks"
PUBLIC = "approved"

GAME_KINDS = ("game", "featured")
MOD_KINDS = ("mod",)
TOOL_KINDS = ("tool",)

# Release 101 kept: the top-picks strip is up to 8 cards across kinds — 4 games, 2 mods,
# 1 فارسی‌ساز and 1 tool. A kind with nothing approved passes its slots to the overall
# ranking, so the strip still reaches TOP_PICKS_LIMIT when it can.
TOP_PICKS_LIMIT = 8
TOP_PICKS_QUOTAS = (
    (GAME_KINDS, 4),
    (MOD_KINDS, 2),
    (("localization",), 1),
    (TOOL_KINDS, 1),
)

NEW_WINDOW_DAYS = 14     # listed this recently => +4 weight
FRESH_WINDOW_DAYS = 30   # listed this recently => +2 weight
HISTORY_DAYS = 14        # days of previous picks kept for the cooldown
COOLDOWN_MULTIPLIERS = (0.02, 0.15, 0.45)  # yesterday, 2-3 days ago, 4-7 days ago
COOLDOWN_SPANS = (1, 3, 7)


def current_day(now: datetime | None = None) -> str:
    """The Tehran calendar day as ``YYYY-MM-DD``."""
    return tehran_day(now).isoformat()


def _utc(value) -> datetime | None:
    """A datetime (or ISO string) as aware UTC, or None when missing/unparseable."""
    if value is None or value == "":
        return None
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    if not isinstance(value, datetime):
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _day_start(day: str) -> datetime:
    moment = date.fromisoformat(day)
    return datetime.combine(moment, time(0, 0), TEHRAN_TZ).astimezone(timezone.utc)


def _ids_of(values) -> list[int]:
    out: list[int] = []
    for value in values or []:
        try:
            out.append(int(value))
        except (TypeError, ValueError):
            continue
    return out


def seed_for(day: str) -> int:
    """The deterministic seed of a Tehran day."""
    return int(hashlib.sha256(f"daily-top-picks:{day}".encode("utf-8")).hexdigest()[:16], 16)


def _cooldown_map(history) -> dict[int, float]:
    """listing id -> multiplier, from history newest first (yesterday at index 0)."""
    cooldown: dict[int, float] = {}
    for index, entry in enumerate(history or []):
        ids = entry.get("ids") if isinstance(entry, dict) else entry
        if not isinstance(ids, (list, tuple)):
            continue
        multiplier = 1.0
        for span, value in zip(COOLDOWN_SPANS, COOLDOWN_MULTIPLIERS):
            if index < span:
                multiplier = value
                break
        if multiplier >= 1.0:
            continue
        for ident in _ids_of(ids):
            cooldown[ident] = min(cooldown.get(ident, 1.0), multiplier)
    return cooldown


def weight_for(candidate: dict, day: str, cooldown: dict[int, float] | None = None) -> float:
    """One approved listing's pick weight for a day (see the module docstring)."""
    views = max(0, int(candidate.get("view_count") or 0))
    downloads = max(0, int(candidate.get("download_count") or 0))
    weight = 1.0 + 0.5 * math.log1p(views + downloads)

    avg = float(candidate.get("rating_avg") or 0.0)
    votes = max(0, int(candidate.get("rating_count") or 0))
    weight += 2.0 * max(0.0, min(5.0, avg)) * (votes / (votes + 2.0))

    published = _utc(candidate.get("published_at") or candidate.get("created_at"))
    if published is not None:
        age_days = (_day_start(day) - published).total_seconds() / 86400.0
        if age_days <= NEW_WINDOW_DAYS:
            weight += 4.0
        elif age_days <= FRESH_WINDOW_DAYS:
            weight += 2.0

    if cooldown:
        try:
            weight *= float(cooldown.get(int(candidate.get("id")), 1.0))
        except (TypeError, ValueError):
            pass
    return max(weight, 1e-6)


def _weighted_pick(weights: list[tuple[int, float]], rng: random.Random, count: int) -> list[int]:
    """Weighted sampling without replacement (Efraimidis–Spirakis keys, deterministic)."""
    if count <= 0 or not weights:
        return []
    keyed: list[tuple[float, int]] = []
    for ident, weight in weights:
        draw = rng.random() or 1e-12
        keyed.append((draw ** (1.0 / max(weight, 1e-6)), ident))
    keyed.sort(key=lambda pair: (-pair[0], pair[1]))
    return [ident for _key, ident in keyed[:count]]


def choose_ids(candidates, day: str, history=(), *, limit: int = TOP_PICKS_LIMIT,
               quotas=TOP_PICKS_QUOTAS) -> list[int]:
    """The day's picked listing ids in rank order, deterministic for the day.

    ``candidates`` is an iterable of dicts with id, kind, view_count, download_count,
    rating_avg, rating_count and published_at/created_at. ``history`` is the previous
    days' picks newest first, each ``{"day": ..., "ids": [...]}`` (or a bare id list).
    """
    date.fromisoformat(day)  # fail loudly on a bad day string
    rng = random.Random(seed_for(day))
    cooldown = _cooldown_map(history)
    pool = sorted(
        (dict(c) for c in candidates if c.get("id") is not None),
        key=lambda c: int(c["id"]),
    )
    picked: list[int] = []
    seen: set[int] = set()

    for kinds, quota in quotas:
        room = min(int(quota), limit - len(picked))
        if room <= 0:
            break
        group = [c for c in pool if (c.get("kind") or "") in kinds and int(c["id"]) not in seen]
        if not group:
            continue
        weights = [(int(c["id"]), weight_for(c, day, cooldown)) for c in group]
        for ident in _weighted_pick(weights, rng, room):
            if ident in seen:
                continue
            seen.add(ident)
            picked.append(ident)

    if len(picked) < limit:
        rest = [c for c in pool if int(c["id"]) not in seen]
        if rest:
            weights = [(int(c["id"]), weight_for(c, day, cooldown)) for c in rest]
            for ident in _weighted_pick(weights, rng, limit - len(picked)):
                if ident in seen:
                    continue
                seen.add(ident)
                picked.append(ident)

    return picked[:limit]


def read_state(db) -> dict | None:
    """The stored selection document, or None when missing/unreadable."""
    from app.models import AppSetting

    row = db.get(AppSetting, SETTING_KEY)
    if row is None or not (row.value or "").strip():
        return None
    try:
        data = json.loads(row.value)
    except (TypeError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _previous_history(state: dict | None, day: str) -> list[dict]:
    """Earlier days' picks, newest first, at most HISTORY_DAYS (today excluded)."""
    entries: dict[str, list[int]] = {}
    if isinstance(state, dict):
        for item in state.get("history") or []:
            if not isinstance(item, dict):
                continue
            item_day = str(item.get("day") or "")
            if item_day and item_day < day and isinstance(item.get("ids"), list):
                entries[item_day] = _ids_of(item["ids"])
        state_day = str(state.get("day") or "")
        if state_day and state_day < day and isinstance(state.get("ids"), list):
            entries[state_day] = _ids_of(state["ids"])
    ordered = sorted(entries.items(), key=lambda pair: pair[0], reverse=True)
    return [{"day": key, "ids": ids} for key, ids in ordered[:HISTORY_DAYS]]


def _candidates(db) -> list[dict]:
    """Every approved listing, reduced to the fields the picker needs."""
    from app.models import DownloadListing

    rows = (db.query(
        DownloadListing.id,
        DownloadListing.kind,
        DownloadListing.view_count,
        DownloadListing.download_count,
        DownloadListing.rating_avg,
        DownloadListing.rating_count,
        DownloadListing.published_at,
        DownloadListing.created_at,
    ).filter(DownloadListing.status == PUBLIC).all())
    return [
        {
            "id": int(row[0]),
            "kind": row[1] or "",
            "view_count": int(row[2] or 0),
            "download_count": int(row[3] or 0),
            "rating_avg": float(row[4] or 0.0),
            "rating_count": int(row[5] or 0),
            "published_at": row[6],
            "created_at": row[7],
        }
        for row in rows
    ]


def _snapshot(db, ids: list[int]) -> list[dict]:
    """Rank, id, title, kind and slug of the picked listings for the stored record."""
    from app.models import DownloadListing

    if not ids:
        return []
    rows = (db.query(DownloadListing.id, DownloadListing.title, DownloadListing.kind,
                     DownloadListing.slug)
              .filter(DownloadListing.id.in_(tuple(ids))).all())
    by_id = {int(row[0]): row for row in rows}
    out: list[dict] = []
    for rank, ident in enumerate(ids, start=1):
        row = by_id.get(int(ident))
        if row is None:
            continue
        out.append({"rank": rank, "id": int(ident), "title": row[1] or "",
                    "kind": row[2] or "", "slug": row[3] or ""})
    return out


def refresh(db, *, day: str | None = None, now: datetime | None = None,
            limit: int = TOP_PICKS_LIMIT) -> dict:
    """Recompute the day's selection, store it in app_settings and return a summary."""
    moment = now or datetime.now(timezone.utc)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    target = day or tehran_day(moment).isoformat()
    date.fromisoformat(target)

    state = read_state(db)
    history = _previous_history(state, target)
    previous_ids = _ids_of((state or {}).get("ids")) if state else []
    previous_day = str((state or {}).get("day") or "")

    candidates = _candidates(db)
    ids = choose_ids(candidates, target, history, limit=limit)
    cards = _snapshot(db, ids)
    picked_at = datetime.now(timezone.utc)
    payload = {
        "day": target,
        "picked_at": picked_at.isoformat(),
        "limit": int(limit),
        "ids": ids,
        "cards": cards,
        "history": history[:HISTORY_DAYS],
    }
    from app.models import AppSetting

    value = json.dumps(payload, ensure_ascii=False)
    row = db.get(AppSetting, SETTING_KEY)
    if row is None:
        db.add(AppSetting(key=SETTING_KEY, value=value, updated_at=picked_at))
    else:
        row.value = value
        row.updated_at = picked_at
    db.commit()

    same_as_previous = len(set(ids) & set(previous_ids[:limit])) if previous_ids else 0
    return {
        "ok": True,
        "day": target,
        "ids": ids,
        "cards": cards,
        "limit": int(limit),
        "picked_at": payload["picked_at"],
        "previous_day": previous_day or None,
        "same_as_previous": same_as_previous,
        "history_days": len(payload["history"]),
        "candidates": len(candidates),
    }


def current_ids(db, *, day: str | None = None, limit: int = TOP_PICKS_LIMIT) -> tuple[list[int], dict]:
    """Today's picked ids (stored, else computed on the fly) and where they came from."""
    target = day or current_day()
    state = read_state(db)
    if isinstance(state, dict) and str(state.get("day") or "") == target:
        ids = _ids_of(state.get("ids"))[:limit]
        if ids:
            return ids, {"day": target, "source": "stored"}
    history = _previous_history(state, target)
    ids = choose_ids(_candidates(db), target, history, limit=limit)
    return ids, {"day": target, "source": "computed"}


def status(db, *, day: str | None = None) -> dict:
    """What the admin panel shows: today's selection, its source and the stored record."""
    target = day or current_day()
    ids, info = current_ids(db, day=target)
    return {
        "day": target,
        "source": info.get("source"),
        "ids": ids,
        "titles": _snapshot(db, ids),
        "limit": TOP_PICKS_LIMIT,
        "quotas": [{"kinds": list(kinds), "quota": quota} for kinds, quota in TOP_PICKS_QUOTAS],
        "stored": read_state(db),
    }
