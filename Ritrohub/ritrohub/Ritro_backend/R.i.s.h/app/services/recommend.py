"""«اگه اینو دوست داشتی» — a small, explainable similarity ranking (release 110).

Pure scoring only: the API gives each listing a plain dict of the facts that matter
(tags, kind, company, game relation, rating) and this module ranks the candidates. Shared
tags (which include the genres the Steam import adds as tags) weigh most, then the explicit
game relation, company, kind and a small quality tiebreak. Nothing here touches the database
or the request, so the scoring is easy to test and never changes the stored order.

The ranker returns at most ``limit`` candidates with a positive score, best first, with the
listing itself and any ids in ``exclude`` left out.
"""
from __future__ import annotations

from app.services.downloads import tag_key

# A mod or a localization belongs with the game it is for, and games belong with their mods.
_RELATED_KINDS = {
    "game": {"game", "featured", "mod", "localization", "tool"},
    "featured": {"game", "featured", "mod", "localization", "tool"},
    "mod": {"mod", "game", "featured", "localization"},
    "localization": {"localization", "game", "featured", "mod"},
    "tool": {"tool", "game", "featured"},
}


def _get(obj, key, default=None):
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _tags(obj) -> set[str]:
    raw = _get(obj, "tags", None) or []
    if isinstance(raw, str):
        raw = [raw]
    return {tag_key(tag) for tag in raw if tag_key(tag)}


def _company_key(obj) -> str:
    """A comparable company key: linked id first, else its slug, else its cleaned name."""
    company = _get(obj, "company", None)
    if isinstance(company, dict):
        cid = company.get("id")
        if cid:
            return f"id:{cid}"
        slug = str(company.get("slug") or "").strip().lower()
        if slug:
            return f"slug:{slug}"
        name = str(company.get("name") or "").strip().lower()
        if name:
            return f"name:{name}"
    cid = _get(obj, "company_id", None)
    if cid:
        return f"id:{cid}"
    for item in (_get(obj, "companies", None) or []):
        if isinstance(item, dict) and str(item.get("name") or "").strip():
            return f"name:{str(item['name']).strip().lower()}"
    return ""


def _rating(obj) -> tuple[float, int]:
    try:
        avg = float(_get(obj, "rating_avg", 0) or 0)
    except (TypeError, ValueError):
        avg = 0.0
    try:
        count = int(_get(obj, "rating_count", 0) or 0)
    except (TypeError, ValueError):
        count = 0
    return max(0.0, min(5.0, avg)), max(0, count)


def score_similar(target, candidate) -> float:
    """How similar one candidate is to the target listing. Bigger is closer."""
    target_id = int(_get(target, "id", 0) or 0)
    candidate_id = int(_get(candidate, "id", 0) or 0)
    if target_id and candidate_id and target_id == candidate_id:
        return -1.0

    score = 0.0

    # Shared tags (genre tags live here too): each shared tag counts, with a soft cap so
    # one listing with ten tags cannot drown a precise two-tag match.
    shared = _tags(target) & _tags(candidate)
    if shared:
        score += min(len(shared), 5) * 3.0
        if len(shared) > 5:
            score += (len(shared) - 5) * 0.25

    # The explicit game relation: a mod for this game, or this game's mods.
    game_id = _get(target, "game_listing_id", None)
    cand_game_id = _get(candidate, "game_listing_id", None)
    if candidate_id and game_id and int(game_id) == candidate_id:
        score += 6.0
    if target_id and cand_game_id and int(cand_game_id) == target_id:
        score += 6.0
    if game_id and cand_game_id and int(game_id) == int(cand_game_id):
        score += 4.0

    # Same company / publisher.
    target_company = _company_key(target)
    if target_company and target_company == _company_key(candidate):
        score += 4.0

    # Kind: same kind is a small boost; adjacent kinds (a game and its mods) a smaller one.
    target_kind = str(_get(target, "kind", "") or "")
    cand_kind = str(_get(candidate, "kind", "") or "")
    if target_kind and target_kind == cand_kind:
        score += 2.0
    elif cand_kind and cand_kind in _RELATED_KINDS.get(target_kind, set()):
        score += 1.0

    # Small quality tiebreak so two equally related cards put the better-rated first.
    avg, count = _rating(candidate)
    score += round(avg * 0.25 + min(count, 20) * 0.02, 3)
    return round(score, 3)


def rank_similar(target, candidates, *, limit: int = 6, exclude=()) -> list:
    """The best ``limit`` candidates for ``target``, closest first (ties by id, newest first)."""
    try:
        cap = max(1, min(int(limit or 6), 24))
    except (TypeError, ValueError):
        cap = 6
    target_id = int(_get(target, "id", 0) or 0)
    skipped = {int(value) for value in exclude if str(value).isdigit()}
    if target_id:
        skipped.add(target_id)

    scored: list[tuple[float, int, int, object]] = []
    for candidate in candidates or []:
        cid = _get(candidate, "id", None)
        try:
            cid_int = int(cid)
        except (TypeError, ValueError):
            continue
        if cid_int in skipped:
            continue
        value = score_similar(target, candidate)
        if value <= 0:
            continue
        _avg, count = _rating(candidate)
        scored.append((value, count, cid_int, candidate))
    scored.sort(key=lambda item: (-item[0], -item[1], -item[2]))
    return [item[3] for item in scored[:cap]]
