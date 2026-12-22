"""The site's public addresses, built in one place (R1-lite23).

The owner asked for exactly one shape:

    /<title-slug>/<Kind>/<id>        → /Deadlock/Mod/5739194
    /member/<public_id>              → /member/48120773

``Kind`` is the capitalised token of the listing's kind (``Mod``, ``Game``, ``Tool``,
``Localization``, ``Featured``) and the numeric id is what the API serves by, so a listing
keeps one address even when its title is edited: the old address then redirects (301) to
the new one, because the slug is re-derived from the current title on every read.

Nothing in this module touches the database or the request; it is pure string work, so the
API, the sitemap, the feed and the share card all name a listing the same way. Python is the
only place the slug rule lives: the frontend reads ``url`` from the payload instead of
re-implementing it, which is the one way two implementations could ever disagree.

The slug is URL-encoded per segment (spaces already became ``-``), so a Persian title
becomes a readable percent-encoded segment rather than a broken link.
"""
from __future__ import annotations

import re
import unicodedata
from urllib.parse import quote, unquote

# mod → Mod, localization → Localization … one token per kind, as the owner wrote it.
KIND_TOKENS = {
    "mod": "Mod",
    "game": "Game",
    "localization": "Localization",
    "featured": "Featured",
    "tool": "Tool",
}
DEFAULT_KIND_TOKEN = "Mod"

# Everything that is not a letter, a digit or an underscore is a separator: spaces, the
# Persian zero-width non-joiner, punctuation, emoji. Two or more separators collapse.
_TOKEN_SEPARATORS = re.compile(r"[^\w]+", re.UNICODE)
_MULTI_DASH = re.compile(r"-{2,}")
SLUG_LIMIT = 70


def kind_token(kind: str | None) -> str:
    """The capitalised kind token of a listing's URL segment («Mod»)."""
    return KIND_TOKENS.get(str(kind or "").strip().lower(), DEFAULT_KIND_TOKEN)


def title_token(title: str | None, *, limit: int = SLUG_LIMIT) -> str:
    """The title as one URL segment: «Deadlock» from «Deadlock», «فارسی-ساز» from «فارسی‌ساز».

    Case is kept (the owner's example is ``/Deadlock/Mod/5739194``), the Persian
    zero-width non-joiner becomes a dash, and an empty or punctuation-only title still
    yields a usable token (``item``) because the id is what actually identifies the page.
    """
    text = unicodedata.normalize("NFKC", str(title or "")).strip()
    text = unicodedata.normalize("NFC", text)
    text = _TOKEN_SEPARATORS.sub("-", text)
    text = _MULTI_DASH.sub("-", text).strip("-_")
    if len(text) > limit:
        cut = text[:limit]
        if "-" in cut:
            cut = cut[: cut.rfind("-")]
        text = cut.strip("-_")
    return text or "item"


def listing_path(row) -> str:
    """``/Deadlock/Mod/5739194`` — the canonical address of one listing."""
    return "/{slug}/{kind}/{id}".format(
        slug=quote(title_token(getattr(row, "title", "")), safe=""),
        kind=kind_token(getattr(row, "kind", "")),
        id=int(getattr(row, "id", 0) or 0),
    )


def listing_path_for(title: str | None, kind: str | None, listing_id: int | None) -> str:
    """The same address from loose values, for a row that is not an ORM object."""
    return "/{slug}/{kind}/{id}".format(
        slug=quote(title_token(title), safe=""),
        kind=kind_token(kind),
        id=int(listing_id or 0),
    )


def updates_path(row) -> str:
    """``/Deadlock/Mod/5739194/updates`` — the full patch feed of one listing."""
    return f"{listing_path(row)}/updates"


def member_path(public_id: str | None) -> str:
    """``/member/<public_id>`` — the public profile of an account (never its numeric id)."""
    value = str(public_id or "").strip()
    return f"/member/{quote(value, safe='')}" if value else "/member"


def share_path(listing_id: int | None) -> str:
    """``/share/<id>.png`` — the social card of one listing."""
    return f"/share/{int(listing_id or 0)}.png"


def _nfc(value: str | None) -> str:
    """NFC form of a decoded path segment, so NFD and NFC spellings compare equal."""
    return unicodedata.normalize("NFC", str(value or ""))


def canonical_parts(path: str | None) -> tuple[str, str, str] | None:
    """Split a canonical ``/<slug>/<Kind>/<id>`` address into decoded slug, kind, id."""
    raw = str(path or "").strip()
    if not raw:
        return None
    parts = [part for part in raw.split("?", 1)[0].split("/") if part]
    if len(parts) < 3:
        return None
    return _nfc(unquote(parts[0])), parts[1], parts[2]


def listing_address_matches(path: str | None, slug: str | None, kind: str | None,
                            listing_id: int | str | None) -> bool:
    """True when the opened address is already the API's canonical one.

    The id identifies the row; a different slug or kind is never a 404, it is a 301 to the
    canonical address (the route only 404s when the API itself says 404).  Slug is decoded
    once and compared in NFC (percent-encoded Persian equals decoded; NFD equals NFC);
    kind is compared case-insensitively; id is its decimal string.
    """
    parsed = canonical_parts(path)
    if parsed is None:
        return False
    wanted_slug, wanted_kind, wanted_id = parsed
    given_slug = _nfc(unquote(str(slug or "")))
    given_kind = str(kind or "")
    given_id = str(listing_id or "").strip()
    return (given_slug == wanted_slug
            and given_kind.lower() == wanted_kind.lower()
            and given_id == str(wanted_id))


def canonical_listing_path(path: str | None, search: str = "") -> str:
    """The address to 301 to: the API path with its leading slash plus the query string."""
    raw = str(path or "").strip()
    if not raw:
        return "/"
    target = raw if raw.startswith("/") else f"/{raw}"
    query = str(search or "")
    if query and not query.startswith("?"):
        query = "?" + query
    return target + query
