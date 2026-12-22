"""The آرچاتک فارسی‌ساز channel archive, read through its public web preview (release 53).

The owner's bot («ریت») has to answer «کسی فارسی‌ساز X رو داره؟» with links to the channel
that publishes them. The bot is not a member of that channel and must not be: Telegram's
public preview ``https://t.me/s/<channel>`` serves the same posts to anyone, as plain HTML,
without a token, a login or a membership.

This module is only the fetching and parsing half:

* ``fetch_page`` reads the preview page once (a short timeout, stdlib ``urllib``, an
  optional http/https proxy for hosts inside Iran where Telegram is blocked); every request
  start goes through a small rate gate;
* ``parse_posts`` turns that HTML into ``[{"id", "url", "text"}]`` — the channel's own text
  of each post, tags and entities resolved, ``<br>`` kept as a line break. Release 85: posts
  that carry a file (a Telegram document or a link to an archive file) are kept; release 96
  also keeps a public channel's text announcement of a فارسی‌ساز that carries a download
  link (no document), while plain text-only posts, polls, photo/video-only posts and news
  posts with no فارسی‌ساز title never enter the search index. Release 103 marks each post
  with whether it carries a document (``file``) or only a link (``link``) so ranking can
  prefer a real download;
* ``cached_posts`` remembers the parsed list for ten minutes in memory, so a busy group
  costs one request per ten minutes, and a failed fetch serves the last good list instead
  of an error (marked ``stale``). Nothing here raises into a request path: every failure
  comes back as ``ok: False`` with the last good posts beside it;
* release 103: a small persistent index (``data/rit_bot_index.json``, ``RIT_BOT_INDEX_FILE``
  to move it) keeps every channel's posts on disk between restarts, so a search reads the
  index first and only refetches a channel whose page is older than ``INDEX_TTL``; a refresh
  of every channel runs on a schedule (``start_index_refresher``) and on ``/rit reload``
  (``request_index_refresh``). Channels are fetched in parallel with an overall deadline
  (``FETCH_DEADLINE``) and a channel that just failed is skipped for ``FAIL_COOLDOWN``
  seconds, so one dead channel never holds the reply back.

Matching a query against the posts is the bot's job (``app.services.rit_bot``): this module
never decides what is a match, it only returns what the channel says.
"""
from __future__ import annotations

import concurrent.futures
import html as html_lib
import json
import logging
import os
import pathlib
import re
import threading
import time
from urllib import error as url_error
from urllib import parse as url_parse
from urllib import request as url_request

log = logging.getLogger("ritro.archive")

CHANNEL = "Archatech_farsisaz"
PREVIEW_URL = f"https://t.me/s/{CHANNEL}"
CACHE_SECONDS = 300
# Release 103: a short timeout per request (the channels are read in parallel, and the
# overall deadline in ``_fetch_all`` is what bounds a search), a small gap between request
# starts, and a cool-down for a channel that just failed.
TIMEOUT = 6
MIRROR_TIMEOUT = 6
FETCH_DEADLINE = 14
MAX_PARALLEL = 6
RATE_MIN_INTERVAL = 0.15
FAIL_COOLDOWN = 120
MAX_BYTES = 2 * 1024 * 1024
# Release 83: more public preview channels can be listed in the environment (comma
# separated usernames). Private chats (t.me/c/<chat>/<message>) have no public preview;
# their known posts live in the extra archive list below or in RIT_BOT_ARCHIVE_EXTRA.
CHANNELS_ENV = "RIT_BOT_ARCHIVE_CHANNELS"
EXTRA_FILE_ENV = "RIT_BOT_ARCHIVE_EXTRA"
# Release 92: every public archive channel the owner has is searched, in this order.
PUBLIC_CHANNELS = (
    "RitroPeakArchive",
    "Ritro_peak",
    CHANNEL,
    "FarsiSazWorld",
    "farsisazgap",
    "NexusGamesIR",
    "bazi_pars",
)
# Release 103: the persistent index of channel posts (see ``load_index``).
INDEX_VERSION = 1
INDEX_FILE_ENV = "RIT_BOT_INDEX_FILE"
INDEX_OFF_ENV = "RIT_BOT_INDEX"
INDEX_TTL = 900                 # seconds an index counts as fresh for a search
INDEX_REFRESH_SECONDS = 600     # how often the background refresher looks at the index
INDEX_QUERY_TTL = 6 * 3600      # a channel search (?q=) is not repeated within this window
INDEX_MAX_POSTS_PER_CHANNEL = 500
INDEX_MAX_SEARCHES = 300
PRIVATE_CHAT_ID = "4463316472"
PRIVATE_CHATS = (PRIVATE_CHAT_ID,)
ARCHIVE_SOURCES = tuple(
    {"kind": "public", "channel": name} for name in PUBLIC_CHANNELS
) + (
    {"kind": "private", "chat_id": PRIVATE_CHAT_ID, "message_id": 13},
)
# The owner's post in the private chat t.me/c/4463316472/13 (the archive reader cannot
# read a private chat through the public preview, so the source and its post are listed
# here and searched beside the public channel).
BUILTIN_EXTRA_POSTS = (
    {
        "id": 13,
        "url": f"https://t.me/c/{PRIVATE_CHAT_ID}/13",
        "text": "\n".join((
            "🎮 R.E.P.O",
            "📦 فارسی‌ساز: R.E.P.O" + " v1.0",
            "🛠 سازنده: فارسی پلی",
            "نسخه: v3",
            "🔑 رمز: archatech",
        )),
    },
)
USER_AGENT = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/124.0 Safari/537.36 RitroBot/1.0")

_POST_ANCHOR = re.compile(r'data-post="([A-Za-z0-9_]+)/(\d+)"')
_DOC_MARK = re.compile(r'class="[^"]*tgme_widget_message_document(?:[_-][a-z]+)?[^"]*"', re.IGNORECASE)
_FILE_LINK = re.compile(
    r'href="[^"]+\.(?:zip|rar|7z|tar\.gz|tar|gz|exe|apk|ipa|xapk)(?:[?#][^"]*)?"',
    re.IGNORECASE,
)
_DOC_TITLE = re.compile(r'class="tgme_widget_message_document_title[^"]*"', re.IGNORECASE)
# Release 86: a post that is a video/voice/audio/animation (an edit or clip) is not a
# localization file post, and a title naming edit/trailer/video/music/clip is skipped.
_MEDIA_MARK = re.compile(
    r'class="[^"]*tgme_widget_message_(?:video_player|video_wrap|roundvideo|voice|audio'
    r'|animation)(?:[_-][a-z]+)?"',
    re.IGNORECASE,
)
_EDIT_TITLE = re.compile(
    r"ادیت|تریلر|ویدیو|موزیک|کلیپ|\b(?:edit|edits|trailer|video|clip|music|montage)\b",
    re.IGNORECASE,
)
_FILE_NAME_TEXT = re.compile(
    r'(?:\.(?:zip|rar|7z|tar\.gz|tar|gz|exe|apk|ipa|xapk)\b)',
    re.IGNORECASE,
)
_TME_POST_LINK = re.compile(r't\.me/(?:[A-Za-z][A-Za-z0-9_]{2,64}|c/\d+)/\d+', re.IGNORECASE)
_LINK_MARK = re.compile(r'href="https?://[^"]+"|https?://\S+|t\.me/\S+', re.IGNORECASE)
# Release 96: a post that is only a poll, and the Persian wording of a فارسی‌ساز
# announcement (normalised for Arabic ي/ك, نیم‌فاصله and spacing).
_POLL_MARK = re.compile(r'class="[^"]*tgme_widget_message_poll(?:[_-][a-z]+)?"', re.IGNORECASE)
# A real Telegram post link inside a block (public t.me/<channel>/<id> or private t.me/c/<chat>/<id>).
_TME_ANY_POST = re.compile(
    r"https?://t\.me/(?:c/\d+|[A-Za-z][A-Za-z0-9_]{2,64})/\d+(?:[?#][^\s\"<]*)?",
    re.IGNORECASE,
)
_ANCHOR_HREF = re.compile(r'<a\b[^>]*href="([^"]+)"[^>]*>(.*?)</a>', re.IGNORECASE | re.DOTALL)
_DATE_LINK = re.compile(
    r'<a\b[^>]*class="[^"]*tgme_widget_message_date[^"]*"[^>]*>.*?</a>',
    re.IGNORECASE | re.DOTALL,
)
_ENTRY_LEAD = re.compile(r"^[^0-9A-Za-z\u0600-\u06ff]+")
_PHOTO_MARK = re.compile(r'class="[^"]*tgme_widget_message_photo_wrap(?:[_-][a-z]+)?"', re.IGNORECASE)
_FA_LOCALIZATION_TITLE = re.compile(
    r"فارسی[\s\u200b-\u200f\u0640]*(?:ساز|سازی|شده)", re.IGNORECASE)
LINK_COLLECTION_LIMIT = 5
_DIV_TAG = re.compile(r"<\s*(/?)\s*div\b[^>]*>", re.IGNORECASE)
_BR_TAG = re.compile(r"<\s*br\s*/?\s*>", re.IGNORECASE)
_BLOCK_END = re.compile(r"<\s*/\s*(p|div|li|blockquote)\s*>", re.IGNORECASE)
_ANY_TAG = re.compile(r"<[^>]+>")
_SOCKS = re.compile(r"^socks[45h]?://", re.IGNORECASE)


class ArchiveError(Exception):
    """The preview page could not be read or did not look like a page."""


_rate_lock = threading.Lock()
_rate_last = 0.0


def _throttle(gap: float | None = None) -> None:
    """Space the start of two archive requests: a small, polite request rate.

    All worker threads share one gate, so seven channels read in parallel still send
    their requests one after another with a short pause between them instead of a burst.
    """
    global _rate_last
    wait_gap = RATE_MIN_INTERVAL if gap is None else float(gap)
    if wait_gap <= 0:
        return
    with _rate_lock:
        now = time.monotonic()
        wait = _rate_last + wait_gap - now
        if wait > 0:
            time.sleep(wait)
            now = time.monotonic()
        _rate_last = now


# --- fetching --------------------------------------------------------------------------

def _opener(proxy: str = ""):
    """A urllib opener, honouring an optional http(s) proxy (``RIT_BOT_PROXY``)."""
    proxy = str(proxy or "").strip()
    if not proxy:
        return url_request.build_opener()
    if _SOCKS.match(proxy):
        raise ArchiveError("فقط پروکسی http یا https پشتیبانی می‌شود.")
    return url_request.build_opener(url_request.ProxyHandler({"http": proxy, "https": proxy}))


def fetch_page(url: str = PREVIEW_URL, *, timeout: int = TIMEOUT, proxy: str = "",
               opener=None) -> str:
    """Read the public preview page as text. Raises ArchiveError on any failure."""
    request = url_request.Request(url, headers={
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml",
        "Accept-Language": "fa,en;q=0.8",
        "Cache-Control": "no-cache",
    })
    try:
        _throttle()
        open_page = (opener or _opener(proxy)).open
        with open_page(request, timeout=timeout) as response:
            raw = response.read(MAX_BYTES)
    except ArchiveError:
        raise
    except url_error.HTTPError as exc:
        raise ArchiveError(f"HTTP {exc.code} from {url}") from None
    except (url_error.URLError, TimeoutError, OSError) as exc:
        reason = getattr(exc, "reason", exc)
        raise ArchiveError(f"{url}: {reason}") from None
    if not raw:
        raise ArchiveError(f"{url}: empty response")
    return raw.decode("utf-8", errors="replace")


def fetch_page_with_fallback(url: str = PREVIEW_URL, *, timeout: int = TIMEOUT, proxy: str = "",
                             opener=None) -> str:
    """fetch_page, then the text mirror r.jina.ai when Telegram itself times out or is blocked
    (release 97: t.me hangs from the server network for some channels)."""
    try:
        return fetch_page(url, timeout=max(timeout, 1), proxy=proxy, opener=opener)
    except ArchiveError:
        mirror = "https://r.jina.ai/" + str(url)
        request = url_request.Request(mirror, headers={"User-Agent": USER_AGENT, "Accept": "text/html", "X-Return-Format": "html"})
        try:
            _throttle()
            open_page = (opener or _opener(proxy)).open
            with open_page(request, timeout=max(int(MIRROR_TIMEOUT), 1)) as response:
                raw = response.read(MAX_BYTES * 4)
        except Exception as exc:
            raise ArchiveError(f"{url}: {getattr(exc, 'reason', exc)}") from None
        text = raw.decode("utf-8", errors="replace")
        if not text.strip():
            raise ArchiveError(f"{url}: empty response")
        return text


# --- parsing ---------------------------------------------------------------------------

def strip_tags(fragment: str) -> str:
    """Fragment HTML as the text a reader sees: <br> is a newline, entities resolved."""
    text = _BR_TAG.sub("\n", str(fragment or ""))
    text = _BLOCK_END.sub("\n", text)
    text = _ANY_TAG.sub("", text)
    text = html_lib.unescape(text).replace("\r", "")
    lines = [" ".join(line.split()) for line in text.split("\n")]
    out: list[str] = []
    for line in lines:
        if not line and (not out or not out[-1]):
            continue
        out.append(line)
    return "\n".join(out).strip()


def _div_inner(block: str, marker: str) -> str:
    """The inner HTML of the element whose opening tag carries ``marker``.

    The message text sits in ``<div class="tgme_widget_message_text">``, whose own text may
    carry inline tags; the matching ``</div>`` is found by counting ``<div`` opens, so a
    nested block never cuts the text short.
    """
    start = block.find(marker)
    if start < 0:
        return ""
    open_end = block.find(">", start)
    if open_end < 0:
        return ""
    body = block[open_end + 1:]
    depth = 1
    for tag in _DIV_TAG.finditer(body):
        depth += -1 if tag.group(1) else 1
        if depth == 0:
            return body[:tag.start()]
    return body


def message_text(block: str) -> str:
    """A post's own words: its ``js-message_text`` div, else its whole text block."""
    for marker in ('class="tgme_widget_message_text', "js-message_text"):
        inner = _div_inner(block, marker)
        if inner.strip():
            return strip_tags(inner)
    return ""


def has_document_wrapper(block: str) -> bool:
    """True when a post block carries a real Telegram document attachment wrapper."""
    return bool(_DOC_MARK.search(str(block or "")))


def has_document(block: str) -> bool:
    """True when a preview post block carries an attached file (document wrapper/file link)."""
    block = str(block or "")
    return bool(has_document_wrapper(block) or _FILE_LINK.search(block))


def link_count(block: str) -> int:
    """How many distinct links a post block carries (for spotting link-list posts)."""
    return len(set(match.group(0).lower() for match in _LINK_MARK.finditer(str(block or ""))))


def is_link_collection(block: str) -> bool:
    """True for a post that is just a list of many links (not a file post)."""
    return link_count(block) >= LINK_COLLECTION_LIMIT and not has_document_wrapper(block)


def is_media_only(block: str) -> bool:
    """True for a video/voice/audio/animation post with no attached document (an edit)."""
    block = str(block or "")
    return bool(_MEDIA_MARK.search(block)) and not has_document_wrapper(block)


def _fa_fold(text: str) -> str:
    """Unify Arabic ي/ك to Persian ی/ک so فارسی‌ساز / فارسي ساز alike match."""
    return str(text or "").replace("ي", "ی").replace("ك", "ک")


def message_text_html(block: str) -> str:
    """The inner HTML of a post's own message text div (links intact), else empty."""
    block = str(block or "")
    inner = _div_inner(block, 'class="tgme_widget_message_text')
    if not inner.strip():
        inner = _div_inner(block, "js-message_text")
    return inner


def has_text_link(block: str) -> bool:
    """True when the post's own message text carries a link (a bot start link, mega.nz…).

    Only the text div is checked, so the post's own date link or reply anchor outside the
    text never counts as a download link.
    """
    return bool(_LINK_MARK.search(message_text_html(block)))


def is_poll_post(block: str) -> bool:
    return bool(_POLL_MARK.search(str(block or "")))


def is_photo_only(block: str) -> bool:
    """True for a photo post with no text and no document (just a picture)."""
    block = str(block or "")
    return (bool(_PHOTO_MARK.search(block)) and not has_document_wrapper(block)
            and not message_text(block))


def has_localization_marker(text: str) -> bool:
    """True when a post's text names a فارسی‌ساز / فارسی‌شده game (after ي/ك fold)."""
    return bool(_FA_LOCALIZATION_TITLE.search(_fa_fold(text)))


def is_localization_announcement(block: str) -> bool:
    """Release 96: a public channel's text announcement of a فارسی‌ساز with a link, no file.

    Channels like NexusGamesIR publish «⁺₊ بازی کاملاً فارسی‌شده ⊰ Angel Engine ⊱ … 📥 دانلود
    فارسی‌ساز از ربات (t.me/…bot?start=…)» without an attached document, so the document-only
    rule dropped them. Such a post is kept when its own text names a فارسی‌ساز (or a
    فارسی‌شده game) and carries a link. Video/audio edits, link-list spam, polls, photo-only
    posts and news posts without a فارسی‌ساز-like title stay out.
    """
    block = str(block or "")
    if has_document(block) or is_media_only(block):
        return False
    if is_poll_post(block) or is_photo_only(block):
        return False
    text = message_text(block)
    if not text or not has_localization_marker(text):
        return False
    return has_text_link(block)


def list_entries(block: str) -> list[dict]:
    """The ``{"game", "url"}`` rows of a channel's A-Z archive index post.

    Channels like Archatech_farsisaz and FarsiSazWorld keep one post that lists every
    فارسی‌ساز they have as «🧧 [Game Name](https://t.me/...)» lines. Those posts are link
    collections (many links, no document); each line is its own searchable result that
    points at the post the channel links to, not at the index post.
    """
    inner = message_text_html(block)
    if not inner:
        return []
    entries: list[dict] = []
    seen: set[tuple[str, str]] = set()
    for match in _ANCHOR_HREF.finditer(inner):
        href = html_lib.unescape(match.group(1)).strip()
        if not _TME_ANY_POST.match(href):
            continue
        label = strip_tags(match.group(2))
        label = _ENTRY_LEAD.sub("", label)
        label = " ".join(label.split()).strip()
        if not label or len(label) > 80:
            continue
        if not any(char.isalpha() or "\u0600" <= char <= "\u06ff" for char in label):
            continue
        key = (label.lower(), href.lower())
        if key in seen:
            continue
        seen.add(key)
        entries.append({"game": label, "url": href})
    return entries


def has_file_reference(block: str) -> bool:
    """True when a post is a file post or points at/mentions a file nearby.

    Release 85 broadened rule: the attached document itself, a post that links to or names
    a file, or a post that links to another Telegram post (the file post) all qualify. A
    post that is only a long list of links is skipped unless it carries a document.
    Release 86: a media-only post (video/audio edit) is never a file post.
    Release 99 fix: a t.me post link anywhere in the block except the post's own date
    anchor counts again (a reply quote, a link preview, a linked file post), so a channel
    post that points at another post is not lost.
    """
    block = str(block or "")
    if has_document_wrapper(block):
        return True
    if is_media_only(block):
        return False
    if is_link_collection(block):
        return False
    if has_document(block):
        return True
    if _FILE_NAME_TEXT.search(strip_tags(block)):
        return True
    # The post's own date anchor (https://t.me/<channel>/<own id>) is on every post and is
    # not a reference to a file; every other t.me post link in the block is.
    without_date = _DATE_LINK.sub("", block)
    return bool(_TME_POST_LINK.search(without_date))


def document_title(block: str) -> str:
    """The attached file's name from the preview's document title div, else empty."""
    marker = _DOC_TITLE.search(str(block or ""))
    if not marker:
        return ""
    start = marker.start()
    open_end = block.find(">", start)
    if open_end < 0:
        return ""
    body = block[open_end + 1:]
    depth = 1
    for tag in _DIV_TAG.finditer(body):
        depth += -1 if tag.group(1) else 1
        if depth == 0:
            return strip_tags(body[:tag.start()])
    return ""


def post_url(channel: str, post_id: int | str) -> str:
    return f"https://t.me/{channel}/{int(post_id)}"


def parse_posts(page: str, *, channel: str = CHANNEL) -> list[dict]:
    """Every post of a preview page: ``[{"id": int, "url": str, "text": str}]``, oldest first.

    Each post begins with ``data-post="<channel>/<id>"``; the block between two of those
    anchors is one post. Release 85: a post is kept when it carries an attached file, points
    at or names a file nearby, or links to a Telegram post; a plain link-list collection is
    skipped, and text-only posts with no file reference are dropped. Release 96: a public
    channel's فارسی‌ساز announcement whose text names the game/localization and carries a
    download link (but has no attached document) is kept too.
    """
    page = str(page or "")
    anchors = list(_POST_ANCHOR.finditer(page))
    posts: list[dict] = []
    seen: set[int] = set()
    for index, anchor in enumerate(anchors):
        name, raw_id = anchor.group(1), anchor.group(2)
        if name.lower() != str(channel).lower():
            continue
        try:
            post_id = int(raw_id)
        except (TypeError, ValueError):
            continue
        if post_id in seen:
            continue
        end = anchors[index + 1].start() if index + 1 < len(anchors) else len(page)
        block = page[anchor.start():end]
        entries = list_entries(block)
        is_index = len(entries) >= LINK_COLLECTION_LIMIT
        if not (has_file_reference(block) or is_localization_announcement(block) or is_index):
            continue
        text = message_text(block) or document_title(block)
        if not text:
            continue
        if (_EDIT_TITLE.search(text) and not has_document_wrapper(block)
                and not is_localization_announcement(block)):
            continue
        seen.add(post_id)
        post = {"id": post_id, "url": post_url(channel, post_id), "text": text}
        # Release 103: remember what the post offers — an attached document (or archive file
        # link) ranks above a post that only announces a download link elsewhere.
        if has_document(block):
            post["file"] = True
        elif has_text_link(block):
            post["link"] = True
        if is_index:
            # An archive index post (a list of game -> post links): search uses its rows.
            post["entries"] = entries
            post["list"] = True
        posts.append(post)
    posts.sort(key=lambda item: item["id"])
    return posts


# --- cache -----------------------------------------------------------------------------

_cache: dict[str, tuple[float, list[dict]]] = {}
_cache_lock = threading.Lock()
# Release 103: when a URL last failed, so a dead channel is skipped for a cool-down
# instead of making every search wait for its timeout again.
_failed_at: dict[str, float] = {}


def reset_cache() -> None:
    """Forget every cached page (tests, and the ``--refresh`` flag of the CLI)."""
    with _cache_lock:
        _cache.clear()
        _failed_at.clear()


def _now(now: float | None = None) -> float:
    return float(time.time() if now is None else now)


def archive_channels() -> list[str]:
    """Public preview channels to read: the default one plus RIT_BOT_ARCHIVE_CHANNELS."""
    names: list[str] = []
    for raw in (*PUBLIC_CHANNELS, *str(os.environ.get(CHANNELS_ENV) or "").split(",")):
        name = str(raw or "").strip().lstrip("@")
        if not name or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{2,64}", name):
            continue
        if name.lower() not in {item.lower() for item in names}:
            names.append(name)
    return names or [CHANNEL]


def _channel_of_url(url: str) -> str:
    match = re.match(r"^https?://t\.me/s/([A-Za-z0-9_]+)(?:[/?].*)?$", str(url or "").strip())
    return match.group(1) if match else ""


def query_url(channel: str, query: str) -> str:
    """The public preview page filtered to ``query``: the channel's own post search."""
    return f"https://t.me/s/{channel}?q={url_parse.quote_plus(str(query or '').strip())}"


def extra_posts(*, path=None) -> list[dict]:
    """Known posts from sources the public preview cannot read (private chats).

    The built-in list carries the owner's R.E.P.O post from t.me/c/4463316472/13. An
    optional JSON file (RIT_BOT_ARCHIVE_EXTRA, or data/rit_bot_archive.json) can add
    more: a list of ``{"id", "url", "text"}`` objects or ``{"items": [...]}``.
    """
    posts: list[dict] = []
    seen: set[str] = set()

    def add(item) -> None:
        if not isinstance(item, dict):
            return
        url = str(item.get("url") or "").strip()
        text = str(item.get("text") or "").strip()
        if not url or not text:
            return
        if url in seen:
            return
        seen.add(url)
        try:
            post_id = int(item.get("id") or 0)
        except (TypeError, ValueError):
            post_id = 0
        posts.append({"id": post_id, "url": url, "text": text})

    for item in BUILTIN_EXTRA_POSTS:
        add(item)
    target = pathlib.Path(path) if path else None
    if target is None:
        explicit = str(os.environ.get(EXTRA_FILE_ENV) or "").strip()
        if explicit:
            target = pathlib.Path(explicit)
        else:
            root = pathlib.Path(os.environ.get("FRONTEND_DIR") or "/app/site")
            target = root / "data" / "rit_bot_archive.json"
    try:
        if target.exists():
            raw = json.loads(target.read_text(encoding="utf-8"))
            items = raw.get("items") if isinstance(raw, dict) else raw
            for item in items or []:
                add(item)
    except Exception:
        log.debug("extra archive file could not be read", exc_info=True)
    return posts


def _cached_one(channel: str, url: str, *, stamp: float, fetch, ttl: int, force: bool,
                timeout: int, proxy: str, empty_ok: bool = False) -> dict:
    with _cache_lock:
        cached = _cache.get(url)
        failed_at = float(_failed_at.get(url) or 0.0)
    if cached is not None and not force and stamp - cached[0] < max(1, int(ttl)):
        return {"channel": channel, "ok": True, "posts": list(cached[1]), "fetched_at": cached[0],
                "stale": False, "error": ""}
    if cached is not None and not force and failed_at and 0 <= stamp - failed_at < FAIL_COOLDOWN:
        # This channel failed moments ago: do not wait on its timeout again, answer with
        # the last good list (stale) and let the background refresher try later.
        posts = list(cached[1]) if cached else []
        return {"channel": channel, "ok": False, "posts": posts,
                "fetched_at": cached[0] if cached else 0.0,
                "stale": bool(posts), "error": "cooling down after a recent failure"}
    try:
        page = (fetch(url) if fetch is not None
                else fetch_page_with_fallback(url, timeout=timeout, proxy=proxy))
        posts = parse_posts(page, channel=channel)
        if not posts and not empty_ok:
            raise ArchiveError("no posts in the preview page")
    except ArchiveError as exc:
        log.warning("archive fetch failed: %s", exc)
        with _cache_lock:
            cached = _cache.get(url)
            _failed_at[url] = stamp
        posts = list(cached[1]) if cached else []
        return {"channel": channel, "ok": False, "posts": posts,
                "fetched_at": cached[0] if cached else 0.0,
                "stale": bool(posts), "error": str(exc)}
    except Exception as exc:  # a fetch callable of the caller's own, or a broken page
        log.warning("archive fetch crashed: %s", exc)
        with _cache_lock:
            cached = _cache.get(url)
            _failed_at[url] = stamp
        posts = list(cached[1]) if cached else []
        return {"channel": channel, "ok": False, "posts": posts,
                "fetched_at": cached[0] if cached else 0.0,
                "stale": bool(posts), "error": f"{type(exc).__name__}: {exc}"}
    with _cache_lock:
        _cache[url] = (stamp, posts)
        _failed_at.pop(url, None)
    return {"channel": channel, "ok": True, "posts": list(posts), "fetched_at": stamp,
            "stale": False, "error": ""}


def _timeout_result(channel: str, url: str, *, deadline: float) -> dict:
    """The result for a channel whose fetch was still running at the overall deadline."""
    with _cache_lock:
        cached = _cache.get(url)
    posts = list(cached[1]) if cached else []
    return {"channel": channel, "ok": False, "posts": posts,
            "fetched_at": cached[0] if cached else 0.0, "stale": bool(posts),
            "error": f"deadline {deadline:g}s reached"}


def _fetch_all(targets: list[tuple[str, str]], *, stamp: float, fetch, ttl: int,
               force: bool, timeout: int, proxy: str, empty_ok: bool = False,
               deadline: float | None = None) -> list[dict]:
    """Read every channel; more than one channel is fetched in parallel.

    A blocked or slow t.me used to add up across six channels while the bot's poll loop
    waited. The per-channel result order is kept (the same order as ``PUBLIC_CHANNELS``),
    each channel's failure still stays its own, and release 103 adds an overall deadline:
    a channel that has not answered by then is reported as failed (with its last good
    posts, marked stale) while the healthy channels' answers are returned at once.
    """
    def one(target: tuple[str, str]) -> dict:
        channel, target_url = target
        return _cached_one(channel, target_url, stamp=stamp, fetch=fetch, ttl=ttl,
                           force=force, timeout=timeout, proxy=proxy, empty_ok=empty_ok)

    if len(targets) <= 1 or fetch is not None:
        # A caller-supplied fetch is a test or a single page read: keep it sequential so
        # its call log stays predictable.
        return [one(target) for target in targets]
    if deadline is None:
        deadline = FETCH_DEADLINE
    pool = concurrent.futures.ThreadPoolExecutor(
        max_workers=max(1, min(MAX_PARALLEL, len(targets))), thread_name_prefix="archive-fetch")
    try:
        futures = {pool.submit(one, target): target for target in targets}
        done, pending = concurrent.futures.wait(futures, timeout=max(0.05, float(deadline)))
        results: dict[str, dict] = {}
        for future in done:
            channel, target_url = futures[future]
            try:
                results[channel] = future.result()
            except Exception as exc:  # a crash inside one worker stays that channel's
                with _cache_lock:
                    cached = _cache.get(target_url)
                posts = list(cached[1]) if cached else []
                results[channel] = {"channel": channel, "ok": False, "posts": posts,
                                    "fetched_at": cached[0] if cached else 0.0,
                                    "stale": bool(posts), "error": f"{type(exc).__name__}: {exc}"}
        for future in pending:
            future.cancel()
            channel, target_url = futures[future]
            results[channel] = _timeout_result(channel, target_url, deadline=float(deadline))
        return [results[target[0]] for target in targets]
    finally:
        try:
            pool.shutdown(wait=False, cancel_futures=True)
        except TypeError:  # pragma: no cover - Python < 3.9
            pool.shutdown(wait=False)


def cached_channels(*, now: float | None = None, fetch=None, ttl: int = CACHE_SECONDS,
                    force: bool = False, timeout: int = TIMEOUT, proxy: str = "",
                    channels=None, deadline: float | None = None) -> list[dict]:
    """Every archive channel's own read result, in ``archive_channels()`` order.

    Each item is ``{"channel", "ok", "posts", "fetched_at", "stale", "error"}`` — the
    per-channel half of ``cached_posts``, which the persistent index stores one channel at
    a time (release 103).
    """
    stamp = _now(now)
    names = list(channels or archive_channels())
    targets = [(name, f"https://t.me/s/{name}") for name in names]
    return _fetch_all(targets, stamp=stamp, fetch=fetch, ttl=ttl, force=force,
                      timeout=timeout, proxy=proxy, deadline=deadline)


def cached_posts(*, now: float | None = None, fetch=None, ttl: int = CACHE_SECONDS,
                 force: bool = False, url: str = PREVIEW_URL, timeout: int = TIMEOUT,
                 proxy: str = "") -> dict:
    """The channels' posts, cached ten minutes in memory.

    Returns ``{"ok", "posts", "fetched_at", "stale", "error"}``. A failed refresh keeps the
    last good list and answers ``ok: False`` with ``stale: True``; with nothing cached it
    answers ``ok: False`` and an empty list. Never raises. The default URL reads every
    public channel in ``archive_channels()``; an explicit channel URL reads that one.
    """
    stamp = _now(now)
    if str(url or "").strip() in ("", PREVIEW_URL):
        targets = [(name, f"https://t.me/s/{name}") for name in archive_channels()]
    else:
        targets = [(_channel_of_url(url) or CHANNEL, url)]
    results = _fetch_all(targets, stamp=stamp, fetch=fetch, ttl=ttl, force=force,
                         timeout=timeout, proxy=proxy)
    posts: list[dict] = []
    errors: list[str] = []
    failed: list[str] = []
    healthy = 0
    for result in results:
        posts.extend(result.get("posts") or [])
        if result.get("ok"):
            healthy += 1
        else:
            failed.append(str(result.get("channel") or ""))
            if result.get("error"):
                errors.append(str(result["error"]))
    ok = bool(results) and healthy > 0
    return {
        "ok": ok,
        "posts": posts,
        "fetched_at": max((float(result.get("fetched_at") or 0.0) for result in results), default=0.0),
        "stale": any(bool(result.get("stale")) for result in results),
        # One broken channel never hides the posts of the healthy ones: the error text is
        # only set when every channel failed, and `failed_channels` names the broken ones.
        "error": "" if ok else "; ".join(errors),
        "failed_channels": [name for name in failed if name],
    }


def query_posts(query: str, *, now: float | None = None, fetch=None, ttl: int = CACHE_SECONDS,
                force: bool = False, timeout: int = TIMEOUT, proxy: str = "",
                channels=None) -> list[dict]:
    """Posts of every archive channel that match ``query`` — the channel's own search.

    The public preview page (``t.me/s/<channel>``) only shows the channel's latest posts,
    so a فارسی‌ساز posted weeks ago (Archatech's Hollow Knight post 56, FarsiSazWorld's
    Dark Souls post 929) is not on it. Telegram serves the filtered preview
    ``t.me/s/<channel>?q=<query>`` publicly, which does include old posts. Each
    channel+query page is cached like the main preview (ten minutes), an empty result is a
    normal answer and is cached too, and no failure raises: a broken channel is skipped.
    """
    term = str(query or "").strip()
    if not term:
        return []
    stamp = _now(now)
    names = list(channels or archive_channels())
    targets = [(name, query_url(name, term)) for name in names]
    results = _fetch_all(targets, stamp=stamp, fetch=fetch, ttl=ttl, force=force,
                         timeout=timeout, proxy=proxy, empty_ok=True)
    posts: list[dict] = []
    seen: set[str] = set()
    for result in results:
        for post in result.get("posts") or []:
            url = str(post.get("url") or "")
            if url and url in seen:
                continue
            if url:
                seen.add(url)
            posts.append(post)
    return posts


# --- the persistent archive index (release 103) ----------------------------------------

# Searching used to refetch every channel's preview page on every query (or serve whatever
# the ten minute memory cache had). The index below keeps each channel's parsed posts in
# one small JSON file, so a search reads them straight from memory/disk, a channel page is
# only refetched when it is older than INDEX_TTL, and the channels' own ``?q=`` search
# results and link-only announcements are kept too. The background refresher
# (``start_index_refresher``) sweeps older channels on a schedule and ``/rit reload``
# (``request_index_refresh``) asks for a fresh read on the next search.

_edge_lock = threading.RLock()
_refresh_lock = threading.Lock()
_index_mem: dict[str, dict] = {}
_refresher_thread: threading.Thread | None = None
_refresher_lock = threading.Lock()


def index_disabled() -> bool:
    """True when RIT_BOT_INDEX=0 turns the on-disk index off (live reads only)."""
    return str(os.environ.get(INDEX_OFF_ENV) or "").strip().lower() in {"0", "false", "no", "off"}


def index_path() -> pathlib.Path:
    """The index file: RIT_BOT_INDEX_FILE, else data/rit_bot_index.json under the site."""
    explicit = str(os.environ.get(INDEX_FILE_ENV) or "").strip()
    if explicit:
        return pathlib.Path(explicit)
    root = pathlib.Path(os.environ.get("FRONTEND_DIR") or "/app/site")
    return root / "data" / "rit_bot_index.json"


def empty_index() -> dict:
    return {"version": INDEX_VERSION, "updated_at": 0.0, "channels": {}, "searches": {}}


def _clean_post(item) -> dict | None:
    """One stored post, cut down to the fields search needs (or None when unusable)."""
    if not isinstance(item, dict):
        return None
    url = str(item.get("url") or "").strip()
    text = str(item.get("text") or "").strip()
    if not url or not text:
        return None
    try:
        post_id = int(item.get("id") or 0)
    except (TypeError, ValueError):
        post_id = 0
    post: dict = {"id": post_id, "url": url, "text": text[:4000]}
    if item.get("file"):
        post["file"] = True
    if item.get("link"):
        post["link"] = True
    entries = []
    for entry in item.get("entries") or []:
        if not isinstance(entry, dict):
            continue
        game = str(entry.get("game") or "").strip()[:120]
        target = str(entry.get("url") or "").strip()
        if game and target:
            entries.append({"game": game, "url": target})
        if len(entries) >= LINK_COLLECTION_LIMIT * 40:
            break
    if entries:
        post["entries"] = entries
        post["list"] = True
    return post


def _clean_channel_entry(raw) -> dict:
    if not isinstance(raw, dict):
        return {"fetched_at": 0.0, "checked_at": 0.0, "error": "", "posts": []}
    posts = []
    for item in raw.get("posts") or []:
        cleaned = _clean_post(item)
        if cleaned is not None:
            posts.append(cleaned)
    try:
        fetched_at = float(raw.get("fetched_at") or 0.0)
        checked_at = float(raw.get("checked_at") or fetched_at or 0.0)
    except (TypeError, ValueError):
        fetched_at = checked_at = 0.0
    return {"fetched_at": fetched_at, "checked_at": checked_at,
            "error": str(raw.get("error") or "")[:200], "posts": posts}


def load_index(*, path=None, force: bool = False) -> dict:
    """The index from memory, reading the JSON file once (``force`` re-reads it)."""
    target = pathlib.Path(path) if path else index_path()
    key = str(target)
    with _edge_lock:
        if not force and key in _index_mem:
            return _index_mem[key]
        data = empty_index()
        try:
            if target.exists():
                raw = json.loads(target.read_text(encoding="utf-8"))
                if isinstance(raw, dict) and int(raw.get("version") or 0) == INDEX_VERSION:
                    data["channels"] = {
                        str(name): _clean_channel_entry(entry)
                        for name, entry in (raw.get("channels") or {}).items()
                        if isinstance(entry, dict)
                    }
                    data["searches"] = {
                        str(term): {"at": float(rec.get("at") or 0.0), "found": bool(rec.get("found"))}
                        for term, rec in (raw.get("searches") or {}).items()
                        if isinstance(rec, dict)
                    }
                    data["updated_at"] = float(raw.get("updated_at") or 0.0)
                    if raw.get("refresh_requested"):
                        data["refresh_requested"] = True
        except Exception:
            log.debug("archive index could not be read", exc_info=True)
        _index_mem[key] = data
        return data


def clear_index_memory() -> None:
    """Forget every in-memory index copy (tests; the files on disk stay)."""
    with _edge_lock:
        _index_mem.clear()


def save_index(index: dict | None = None, *, path=None) -> bool:
    """Write the index atomically (tmp file + rename); never raises."""
    target = pathlib.Path(path) if path else index_path()
    data = index if index is not None else load_index(path=target)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": INDEX_VERSION,
            "updated_at": float(data.get("updated_at") or 0.0),
            "channels": data.get("channels") or {},
            "searches": data.get("searches") or {},
        }
        if data.get("refresh_requested"):
            payload["refresh_requested"] = True
        tmp = target.with_name(target.name + ".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        tmp.replace(target)
        return True
    except Exception:
        log.debug("archive index could not be written", exc_info=True)
        return False


def index_channel_of_url(url) -> str:
    """The public channel username of a post URL (empty for a private t.me/c link)."""
    match = re.match(r"^https?://t\.me/(?!c/)([A-Za-z0-9_]+)/\d+", str(url or "").strip())
    return match.group(1) if match else ""


def index_merge(index: dict, channel: str, posts: list[dict]) -> int:
    """Add/refresh posts of one channel in the index; dedupes by URL and caps the count."""
    name = str(channel or "").strip()
    if not name or not posts:
        return 0
    entry = index.setdefault("channels", {}).setdefault(
        name, {"fetched_at": 0.0, "checked_at": 0.0, "error": "", "posts": []})
    by_url: dict[str, dict] = {}
    for post in entry.get("posts") or []:
        cleaned = _clean_post(post)
        if cleaned is not None:
            by_url[cleaned["url"]] = cleaned
    added = 0
    for post in posts:
        cleaned = _clean_post(post)
        if cleaned is None:
            continue
        if cleaned["url"] not in by_url:
            added += 1
        # A newer read may know more about the post (file flag, entries): the new one wins,
        # unless the old one carried entries the new one lost.
        old = by_url.get(cleaned["url"])
        if old and old.get("entries") and not cleaned.get("entries"):
            cleaned = dict(cleaned)
            cleaned["entries"] = old["entries"]
            cleaned["list"] = True
        by_url[cleaned["url"]] = cleaned
    merged = sorted(by_url.values(), key=lambda item: int(item.get("id") or 0))
    limit = max(1, int(INDEX_MAX_POSTS_PER_CHANNEL))
    if len(merged) > limit:
        merged = merged[-limit:]
    entry["posts"] = merged
    return added


def index_merge_posts(index: dict, posts: list[dict]) -> int:
    """Fold posts from any source into the index, one channel per post URL.

    The channels' own ``?q=`` search results carry no channel field, so it is read from
    each post's ``t.me/<channel>/<id>`` link; a private t.me/c link is not indexed.
    """
    added = 0
    for post in posts or []:
        if not isinstance(post, dict):
            continue
        channel = str(post.get("channel") or "") or index_channel_of_url(post.get("url"))
        if not channel:
            continue
        added += index_merge(index, channel, [post])
    return added


def index_posts(index: dict | None = None) -> list[dict]:
    """Every indexed post across channels, each with its ``channel`` field set."""
    index = index if isinstance(index, dict) else load_index()
    out: list[dict] = []
    for name, entry in (index.get("channels") or {}).items():
        for post in (entry or {}).get("posts") or []:
            item = dict(post)
            item.setdefault("channel", name)
            out.append(item)
    return out


def index_empty(index: dict | None = None) -> bool:
    return not index_posts(index)


def index_stale(index: dict, *, now: float | None = None, ttl: int | None = None) -> bool:
    """True when no channel page in the index was read within ``ttl`` seconds."""
    stamp = _now(now)
    limit = INDEX_TTL if ttl is None else int(ttl)
    entries = [entry for entry in (index.get("channels") or {}).values() if entry.get("posts")]
    if not entries:
        return True
    freshest = max(float(entry.get("fetched_at") or 0.0) for entry in entries)
    return (stamp - freshest) >= max(1, limit)


def index_channels_due(index: dict, *, now: float | None = None,
                       max_age: int | None = None, channels=None) -> list[str]:
    """Channels whose last check is older than ``max_age`` (or that have no page yet)."""
    stamp = _now(now)
    limit = INDEX_REFRESH_SECONDS if max_age is None else int(max_age)
    names = list(channels or archive_channels())
    entries = index.get("channels") or {}
    due = []
    for name in names:
        entry = entries.get(name)
        last = float((entry or {}).get("checked_at") or (entry or {}).get("fetched_at") or 0.0)
        if not entry or not entry.get("posts") or (stamp - last) >= limit:
            due.append(name)
    return due


def index_mark_search(index: dict, term: str, *, now: float | None = None, found: bool = False) -> None:
    """Remember when a channel ``?q=`` search ran and whether it found anything."""
    key = str(term or "").strip().lower()
    if not key:
        return
    searches = index.setdefault("searches", {})
    searches[key] = {"at": _now(now), "found": bool(found)}
    if len(searches) > INDEX_MAX_SEARCHES:
        ordered = sorted(searches.items(), key=lambda item: float(item[1].get("at") or 0.0))
        for old_key, _ in ordered[: len(searches) - INDEX_MAX_SEARCHES]:
            searches.pop(old_key, None)


def index_should_query(index: dict, term: str, *, now: float | None = None,
                       ttl: int | None = None) -> bool:
    """Whether a channel ``?q=`` search for this term is worth asking again."""
    key = str(term or "").strip().lower()
    if not key:
        return False
    record = (index.get("searches") or {}).get(key)
    if not record:
        return True
    limit = INDEX_QUERY_TTL if ttl is None else int(ttl)
    return (_now(now) - float(record.get("at") or 0.0)) >= max(1, limit)


def index_last_error(index: dict) -> str:
    """The newest error text among channels that have no posts, else empty."""
    errors = []
    for entry in (index.get("channels") or {}).values():
        if entry.get("error") and not entry.get("posts"):
            errors.append(str(entry.get("error")))
    return "; ".join(errors)[:300]


def refresh_index(index: dict | None = None, *, now: float | None = None, fetch=None,
                  force: bool = False, proxy: str = "", channels=None, path=None,
                  save: bool = True, timeout: int = TIMEOUT,
                  deadline: float | None = None) -> dict:
    """Read the channels (parallel, with the deadline) and fold their pages into the index.

    A channel that fails keeps its old posts (marked by ``error``), so a stale index still
    answers. Returns a small summary; never raises.
    """
    index = index if isinstance(index, dict) else load_index(path=path)
    stamp = _now(now)
    try:
        results = cached_channels(now=now, fetch=fetch, force=force, proxy=proxy,
                                  channels=channels, timeout=timeout, deadline=deadline)
    except Exception as exc:  # pragma: no cover - defensive
        log.warning("archive index refresh crashed: %s", exc)
        return {"ok": False, "channels": 0, "healthy": 0, "failed": [], "posts": 0, "error": str(exc)}
    healthy, failed, errors = 0, [], []
    total = 0
    for result in results:
        name = str(result.get("channel") or "")
        if not name:
            continue
        entry = index.setdefault("channels", {}).setdefault(
            name, {"fetched_at": 0.0, "checked_at": 0.0, "error": "", "posts": []})
        entry["checked_at"] = stamp
        posts = result.get("posts") or []
        if result.get("ok"):
            healthy += 1
            index_merge(index, name, posts)
            entry["fetched_at"] = float(result.get("fetched_at") or stamp)
            entry["error"] = ""
        else:
            failed.append(name)
            entry["error"] = str(result.get("error") or "")[:200]
            if result.get("error"):
                errors.append(f"{name}: {result.get('error')}")
            if posts:
                index_merge(index, name, posts)
        total += len(posts)
    index["updated_at"] = stamp
    if healthy:
        index.pop("refresh_requested", None)
    if save:
        save_index(index, path=path)
    return {"ok": healthy > 0, "channels": len(results), "healthy": healthy,
            "failed": failed, "errors": errors, "posts": total}


def reset_index(*, path=None, save: bool = True) -> None:
    """Forget the channel-search memory and mark every page for a fresh read.

    The indexed posts stay (so a failed refresh still has something to answer with); the
    next search or the background refresher refetches the channels.
    """
    index = load_index(path=path)
    index["searches"] = {}
    for entry in (index.get("channels") or {}).values():
        entry["fetched_at"] = 0.0
        entry["checked_at"] = 0.0
    index["refresh_requested"] = True
    if save:
        save_index(index, path=path)


def request_index_refresh(*, path=None) -> bool:
    """``/rit reload``: the next search reads the channels fresh (and saves the result)."""
    index = load_index(path=path)
    index["searches"] = {}
    index["refresh_requested"] = True
    return save_index(index, path=path)


def _refresher_loop(stop_event: threading.Event, interval: float, logger) -> None:
    step = max(5.0, min(60.0, float(interval or INDEX_REFRESH_SECONDS)))
    while not stop_event.wait(step):
        try:
            if index_disabled():
                continue
            index = load_index()
            due = index_channels_due(index)
            if not due:
                continue
            summary = refresh_index(index, channels=due, save=True)
            if summary.get("healthy") or summary.get("posts"):
                logger.info("archive index refreshed: %s/%s channels, %s posts read",
                            summary.get("healthy"), summary.get("channels"), summary.get("posts"))
        except Exception:
            logger.exception("archive index refresh failed")


def start_index_refresher(stop_event: threading.Event | None = None, *,
                          logger=None, interval: float | None = None) -> threading.Thread | None:
    """Start the background index refresher once; it stops when ``stop_event`` is set."""
    global _refresher_thread
    if index_disabled():
        return None
    with _refresher_lock:
        if _refresher_thread is not None and _refresher_thread.is_alive():
            return _refresher_thread
        event = stop_event or threading.Event()
        gap = INDEX_REFRESH_SECONDS if interval is None else float(interval)
        thread = threading.Thread(target=_refresher_loop, args=(event, gap, logger or log),
                                  name="archive-index", daemon=True)
        _refresher_thread = thread
        try:
            thread.start()
        except Exception:  # pragma: no cover
            _refresher_thread = None
            log.exception("archive index refresher could not start")
            return None
        return thread


def refresh_index_in_background(*, path=None, proxy: str = "", now: float | None = None) -> bool:
    """Refresh the index on a worker thread (stale-while-revalidate); one at a time."""
    if index_disabled():
        return False

    def work() -> None:
        if not _refresh_lock.acquire(blocking=False):
            return
        try:
            index = load_index(path=path)
            refresh_index(index, now=now, proxy=proxy, path=path, save=True)
        except Exception:
            log.exception("background archive index refresh failed")
        finally:
            _refresh_lock.release()

    try:
        threading.Thread(target=work, name="archive-index-bg", daemon=True).start()
        return True
    except Exception:  # pragma: no cover
        return False
