"""One query-string paging rule for every admin list.

``page`` starts at 1; ``per_page`` defaults to 30 and is capped at 100 so one request can
never ask the database for an unbounded table. The helpers never slice in Python: the
database counts the matching rows and returns only the requested window.
"""
from __future__ import annotations

import math

DEFAULT_PER_PAGE = 30
MAX_PER_PAGE = 100


def clean_page(value, default: int = 1) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        number = default
    return max(1, number)


def clean_per_page(value, default: int = DEFAULT_PER_PAGE, maximum: int = MAX_PER_PAGE) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        number = default
    return max(1, min(number, maximum))


def paginate(query, page=1, per_page=DEFAULT_PER_PAGE, *, maximum: int = MAX_PER_PAGE) -> tuple[list, dict]:
    """Return ``(rows, meta)`` for one page of ``query``.

    ``meta`` carries ``page``, ``per_page``, ``total`` and ``pages``. A page past the end
    is clamped to the last page so the panel never lands on an empty page by a stale link.
    """
    per_page = clean_per_page(per_page, maximum=maximum)
    total = int(query.order_by(None).count() or 0)
    pages = max(1, math.ceil(total / per_page)) if total else 1
    current = min(clean_page(page), pages)
    rows = query.offset((current - 1) * per_page).limit(per_page).all()
    return rows, {"page": current, "per_page": per_page, "total": total, "pages": pages}
