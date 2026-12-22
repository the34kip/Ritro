"""Video links on a listing and in a comment — آپارات and یوتیوب only.

The owner's rule, in his words: «فقط یوتیوب و آپارات، اگه چیز دیگه‌ای بود باید پاک شه».
So this module is a whitelist, not a parser of the open web:

* A listing's video field accepts exactly two providers. آپارات becomes
  ``https://www.aparat.com/video/video/embed/videohash/<hash>/vt/frame`` and یوتیوب becomes
  ``https://www.youtube-nocookie.com/embed/<11-char id>``. Every other host is refused with
  «فقط لینک آپارات یا یوتیوب قبول می‌شه» — and nothing is ever embedded from unvalidated
  text: the embed address is built here from the checked id, never copied from the input,
  and every query string the visitor added is dropped.
* A comment body keeps its original text in the database, but what is DISPLAYED is
  ``sanitize_comment``'s output: the first valid آپارات/یوتیوب link becomes the one player,
  any other link that looks like a video (a known video host, or a video file extension) is
  replaced with «[لینک حذف شد]», and an ordinary link (a wiki page, a forum post) stays as
  plain text — never a raw ``href``. No HTML or markdown is parsed anywhere.

Pure Python, no network, so it is unit-testable without a database.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import parse_qs, urlsplit

APARAT_LABEL = "آپارات"
YOUTUBE_LABEL = "یوتیوب"
PROVIDER_LABELS = {"aparat": APARAT_LABEL, "youtube": YOUTUBE_LABEL}
PROVIDERS = tuple(PROVIDER_LABELS)

APARAT_HOSTS = {"aparat.com", "www.aparat.com", "m.aparat.com"}
YOUTUBE_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com",
                 "youtube-nocookie.com", "www.youtube-nocookie.com"}
SHORT_HOSTS = {"youtu.be", "www.youtu.be"}

APARAT_HASH = re.compile(r"^[A-Za-z0-9]{4,32}$")
YOUTUBE_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")

MAX_VIDEO_URL = 500
REMOVED_MARKER = "[لینک حذف شد]"
REFUSED_FA = "فقط لینک آپارات یا یوتیوب قبول می‌شه"

# Hosts that are unmistakably video, even though they are not ours to embed. A link to one
# of these in a comment is removed from the display instead of being left as text.
VIDEO_HOSTS = (
    "vimeo.com", "dailymotion.com", "dai.ly", "twitch.tv", "streamable.com", "rutube.ru",
    "ok.ru", "vk.com", "bilibili.com", "tiktok.com", "instagram.com", "facebook.com",
    "fb.watch", "twitter.com", "x.com", "reddit.com", "pinterest.com", "tumblr.com",
    "vidio.com", "veoh.com", "metacafe.com", "break.com", "liveleak.com", "nicovideo.jp",
    "rumble.com", "odysee.com", "lbry.tv", "brighteon.com", "bitchute.com", "archive.org",
    "googlevideo.com", "ytimg.com", "aparatchi.com", "namasha.com", "filimo.com",
    "digikala.com", "yektanet.com", "shenoto.com", "videocdn.ir", "mediafire.com",
)
VIDEO_EXTENSIONS = (".mp4", ".webm", ".mkv", ".mov", ".avi", ".m3u8", ".mpd", ".flv",
                    ".wmv", ".ogv", ".ts")

_URL_RE = re.compile(r"https?://[^\s<>\"'«»‌]+|www\.[^\s<>\"'«»‌]+", re.IGNORECASE)
_TRAILING = ".,;:!?)]}»«،؛؟…"


class VideoLinkError(ValueError):
    """A message that is safe to show the admin who typed the link."""

    def __init__(self, message: str = REFUSED_FA):
        super().__init__(message)
        self.message = message


@dataclass(frozen=True)
class Video:
    url: str          # the address as typed, trimmed
    provider: str     # aparat | youtube
    embed: str        # built here, from the checked id only
    video_id: str

    @property
    def provider_label(self) -> str:
        return PROVIDER_LABELS.get(self.provider, self.provider)

    def as_dict(self) -> dict:
        return {"url": self.url, "provider": self.provider,
                "provider_label": self.provider_label, "embed": self.embed,
                "video_id": self.video_id}


def _host_of(text: str) -> str:
    try:
        return (urlsplit(text).hostname or "").strip().lower().rstrip(".")
    except ValueError:
        return ""


def _segments(path: str) -> list[str]:
    return [part for part in (path or "").split("/") if part]


def _aparat(url: str, path: str) -> Video | None:
    parts = _segments(path)
    video_id = ""
    if len(parts) >= 2 and parts[0] == "v":
        video_id = parts[1]
    elif len(parts) >= 5 and parts[0] == "video" and parts[1] == "video" and parts[2] == "embed" \
            and parts[3] == "videohash":
        video_id = parts[4]
    if not APARAT_HASH.match(video_id or ""):
        return None
    embed = f"https://www.aparat.com/video/video/embed/videohash/{video_id}/vt/frame"
    return Video(url=url, provider="aparat", embed=embed, video_id=video_id)


def _youtube(url: str, host: str, parts: list[str], query: str) -> Video | None:
    video_id = ""
    if host in SHORT_HOSTS:
        video_id = parts[0] if parts else ""
    elif parts and parts[0] == "watch":
        video_id = (parse_qs(query).get("v") or [""])[0]
    elif len(parts) >= 2 and parts[0] in {"shorts", "embed", "live", "v", "e"}:
        video_id = parts[1]
    if not YOUTUBE_ID.match(video_id or ""):
        return None
    embed = f"https://www.youtube-nocookie.com/embed/{video_id}"
    return Video(url=url, provider="youtube", embed=embed, video_id=video_id)


def resolve_video(raw: str | None) -> Video | None:
    """The checked video for this address, or None when the address is empty.

    Raises :class:`VideoLinkError` for anything that is not a valid آپارات/یوتیوب link —
    a foreign host, a wrong scheme (``javascript:`` included), a broken path, a too-long
    address. The embed address is always rebuilt from the extracted id.
    """
    text = str(raw or "").strip()
    if not text:
        return None
    if len(text) > MAX_VIDEO_URL:
        raise VideoLinkError(f"لینک ویدیو نباید بیشتر از {MAX_VIDEO_URL} کاراکتر باشه.")
    if any(ch.isspace() for ch in text):
        raise VideoLinkError("لینک ویدیو نباید فاصله داشته باشه.")
    try:
        parts = urlsplit(text)
    except ValueError:
        raise VideoLinkError("ساختار لینک ویدیو درست نیست.") from None
    scheme = (parts.scheme or "").lower()
    if scheme not in {"http", "https"}:
        raise VideoLinkError(REFUSED_FA)
    if parts.username or parts.password:
        raise VideoLinkError(REFUSED_FA)
    host = (parts.hostname or "").strip().lower().rstrip(".")
    if not host:
        raise VideoLinkError(REFUSED_FA)
    segments = _segments(parts.path)
    found: Video | None = None
    if host in APARAT_HOSTS:
        found = _aparat(text, parts.path)
    elif host in YOUTUBE_HOSTS or host in SHORT_HOSTS:
        found = _youtube(text, host, segments, parts.query)
    if found is None:
        raise VideoLinkError(REFUSED_FA)
    return found


def try_resolve(raw: str | None) -> Video | None:
    """resolve_video for a comment: never raises, None means «not one of ours»."""
    try:
        return resolve_video(raw)
    except VideoLinkError:
        return None


def looks_like_video(url: str) -> bool:
    """Is this address a video link we do not embed? (Used to remove it from a comment.)

    A known video host (including our own two) or a video file extension counts. An
    ordinary page — a wiki, a store, a forum post — does not.
    """
    host = _host_of(url)
    if not host:
        return False
    if host in APARAT_HOSTS or host in YOUTUBE_HOSTS or host in SHORT_HOSTS:
        return True
    for known in VIDEO_HOSTS:
        if host == known or host.endswith("." + known):
            return True
    try:
        path = (urlsplit(url).path or "").lower()
    except ValueError:
        return False
    return path.endswith(VIDEO_EXTENSIONS)


def sanitize_comment(body: str) -> dict:
    """What a comment looks like on the page, plus its one player (if it has a valid link).

    Returns ``{"text", "video", "images", "removed"}``: ``text`` is the body with
    non-whitelisted video links replaced by «[لینک حذف شد]», ``video`` is the first valid
    آپارات/یوتیوب link as a Video (or None), ``images`` is up to three safe image/GIF
    addresses found in the text (the links stay in ``text``), and ``removed`` counts the
    video links that were taken out.
    """
    text = str(body or "")
    player: Video | None = None
    removed = 0
    out: list[str] = []
    cursor = 0
    for match in _URL_RE.finditer(text):
        raw = match.group(0)
        trimmed = raw.rstrip(_TRAILING)
        tail = raw[len(trimmed):]
        if trimmed.lower().startswith("www."):
            candidate = "https://" + trimmed
        else:
            candidate = trimmed
        video = try_resolve(candidate)
        out.append(text[cursor:match.start()])
        if video is not None:
            # Keep the typed link as plain text; the first valid one also becomes the player.
            out.append(raw)
            if player is None:
                player = video
        elif looks_like_video(candidate):
            out.append(REMOVED_MARKER + tail)
            removed += 1
        else:
            out.append(raw)
        cursor = match.end()
    out.append(text[cursor:])
    shown = "".join(out)
    # Images on their own line under the text: the same safe extraction the community
    # uses. The address stays in the text too, exactly as typed.
    try:
        from app.services.community_text import extract_images
        images = extract_images(shown)
    except Exception:
        images = []
    return {"text": shown, "video": player, "images": images, "removed": removed}
