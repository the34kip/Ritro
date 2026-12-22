"""Player level from the Windows launcher (R1-final11).

The launcher computes the level from experience and sends it with its Bearer token; the
site re-checks it with the same curve so a wrong or edited number is refused instead of
stored. The curve (as the launcher draws it):

* level 1: 0 .. 49 xp
* level 2: 50 .. 199 xp
* level 3: 200 .. 449 xp
* level 4: 450 .. 799 xp
* in general level = 1 + largest k with 50 * k^2 <= xp

So level L starts at 50 * (L-1)^2 and the next one starts at 50 * L^2. The account can
never go down: the server keeps the larger xp and counts, and recomputes the level from
the stored xp. Every role (member, content_admin, admin, owner) uses the same endpoint and
the same curve; nothing special is done for staff.
"""
from __future__ import annotations

from math import isqrt


def level_for_xp(xp: int) -> int:
    """Level for an xp total: 1 + largest k with 50 * k^2 <= xp (never below 1)."""
    value = max(0, int(xp or 0))
    return 1 + isqrt(value // 50)


def level_start_xp(level: int) -> int:
    """The first xp of this level: 50 * (level - 1)^2."""
    n = max(1, int(level or 1))
    return 50 * (n - 1) * (n - 1)


def next_level_xp(level: int) -> int:
    """The first xp of the next level: 50 * level^2."""
    n = max(1, int(level or 1))
    return 50 * n * n


def payload(user) -> dict:
    """The signed-in account's level block; ``show_level`` drives the /account toggle."""
    xp = max(0, int(getattr(user, "xp", 0) or 0))
    level = max(1, int(getattr(user, "level", 1) or 1))
    return {
        "xp": xp,
        "level": level,
        "achievements": max(0, int(getattr(user, "achievements_count", 0) or 0)),
        "games": max(0, int(getattr(user, "games_count", 0) or 0)),
        "show_level": bool(getattr(user, "show_level", True)),
        "level_start_xp": level_start_xp(level),
        "next_level_xp": next_level_xp(level),
    }
