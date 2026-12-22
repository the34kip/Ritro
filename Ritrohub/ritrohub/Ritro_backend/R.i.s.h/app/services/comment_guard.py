"""Comment rules: who may write and how fast (release35, owner's softened set).

No captcha service and no third-party widget: everything below runs on our own server with
the server clock. The owner asked for the walls to come down, so only these remain —

* any non-empty text up to 2000 characters / 300 words is accepted: no minimum length or
  word count, no link count, no mostly-a-link refusal, no repeated-letter/word heuristics;
* only the exact same full text posted again within a few seconds is refused;
* a hidden honeypot field;
* a muted account is refused with 403 while a content admin keeps the flag on;
* a very high hourly and daily cap (600 / 3000) per account and per IP+device;
* a new account (first 24 hours) gets the same high hourly cap — no tighter wall.

Every refusal is a Persian message; a 429 also carries ``retry_after`` seconds so the page
can count down and disable its button.
"""
from __future__ import annotations

import re
import time
import unicodedata
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from threading import Lock

from fastapi import HTTPException, Request
from itsdangerous import BadSignature, URLSafeTimedSerializer
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.rate_limit import limiter
from app.models import DownloadComment, User

COMMENT_MIN = 2
COMMENT_MAX = 2000
MIN_WORDS = 2
MAX_WORDS = 300
MAX_LINKS = 3
MIN_FORM_SECONDS = 1
MAX_FORM_SECONDS = 7200
# Only an exact repeat within a few seconds is stopped now; near-identical text is allowed.
DUPLICATE_WINDOW_SECONDS = 10
# The community guard (app/services/community.py) also refuses a near-identical post made
# within its own short window; the ratio lives here so the two guards share one number.
DUPLICATE_RATIO = 0.92

PER_5_SECONDS = 1
FAST_WINDOW_SECONDS = 5
PER_HOUR = 600
PER_DAY = 3000
NEW_ACCOUNT_HOURS = 24
# Same gentle cap for a new account as for everyone else (the owner asked for no wall).
NEW_ACCOUNT_PER_HOUR = PER_HOUR
# One account may press a comment's star 60 times an hour; a toggle is cheap but not free.
STAR_PER_HOUR = 60
# The listing's 1–5 rating has no extra budget: any signed-in account may rate freely.
# The old RATING_PER_HOUR constant stays only so an older import never breaks.
RATING_PER_HOUR = None

FORM_COOKIE = "ritro_comment_form"
_signer = lambda: URLSafeTimedSerializer(settings.secret_key, salt="ritro-comment-form")

_URL_RE = re.compile(r"https?://[^\s<>\"'«»]+|www\.[^\s<>\"'«»]+", re.IGNORECASE)
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_RUN = re.compile(r"(.)\1{14,}", re.DOTALL)
_SPACES = re.compile(r"[ \t\u00a0]+")
# A word is a run between spaces that holds at least one letter or digit. Emoji, a bare
# «...» or a lone «!» are not words; a Persian word held together by ZWNJ stays one word.
_WORD_SPLIT = re.compile(r"\s+")
_WORD_HAS_LETTER = re.compile(r"[0-9A-Za-z\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]")
_NORMALIZE = re.compile(r"[^\w\u0600-\u06FF]+", re.UNICODE)

FAST_MESSAGE = "یه بار دیگه بفرست؛ این‌قدر سریع ثبت نمی‌شه."
STAR_MESSAGE = "تو یه ساعت ستارهٔ زیادی زدی؛ کمی بعد دوباره بزن."
SHORT_WORDS_MESSAGE = "نظرت خیلی کوتاهه؛ حداقل دو کلمه بنویس."
LONG_WORDS_MESSAGE = "نظرت طولانیه؛ حداکثر ۳۰۰ کلمه."
SPAM_MESSAGE = "این نظر شبیه تبلیغه؛ یه کم کوتاه‌تر و روشن‌تر بنویس."
DUPLICATE_MESSAGE = "همین نظر رو چند لحظه پیش فرستادی؛ اگه چیز تازه‌ای داری بنویس."
MUTE_MESSAGE = "نوشتن نظر برای این حساب موقتاً بسته شده."
NEW_ACCOUNT_MESSAGE = "حساب تازه‌ست؛ همین سقف همه ساعتی ۶۰۰ نظر داری. یه کم بعد دوباره بیا."
EMPTY_MESSAGE = "متن نظر خالی است؛ یه چیزی بنویس."


def now() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def is_new_account(user: User) -> bool:
    created = _as_utc(user.created_at)
    return bool(created and now() - created < timedelta(hours=NEW_ACCOUNT_HOURS))


def issue_form_token() -> str:
    return _signer().dumps({"t": int(now().timestamp())})


def form_age(token: str) -> int | None:
    """Seconds since the form was drawn; None when the token is missing or forged."""
    if not token:
        return None
    try:
        payload = _signer().loads(token, max_age=MAX_FORM_SECONDS)
    except BadSignature:
        return None
    if not isinstance(payload, dict):
        return None
    try:
        return max(0, int(now().timestamp()) - int(payload.get("t") or 0))
    except (TypeError, ValueError):
        return None


_star_hits: dict[int, deque] = defaultdict(deque)
_star_lock = Lock()


def check_star_budget(user_id: int, *, limit: int = STAR_PER_HOUR, window: int = 3600) -> None:
    """One account's own star toggles: 60 in an hour, counted on the server's clock.

    The shared limiter counts an IP or a device; this one counts the account, because the
    star is a small courtesy action and an account is the thing that can loop it. Storage is
    in-process, like the non-Redis limiter — one uvicorn worker is the documented setup.
    """
    stamp = time.monotonic()
    with _star_lock:
        hits = _star_hits[int(user_id)]
        while hits and stamp - hits[0] > window:
            hits.popleft()
        if len(hits) >= limit:
            wait = int(window - (stamp - hits[0])) if hits else window
            raise _too_many(STAR_MESSAGE, wait)
        hits.append(stamp)


def _too_many(message: str, retry: int) -> HTTPException:
    return HTTPException(status_code=429,
                         detail={"message": message, "retry_after": max(1, int(retry))},
                         headers={"Retry-After": str(max(1, int(retry)))})


def clean_body(raw: str) -> str:
    """Normalize to what is stored: NFC, no control characters, single spaces, trimmed.

    Links are kept exactly as typed (the display strips the ones we do not embed); only
    whitespace and control characters are normalized.
    """
    text = unicodedata.normalize("NFC", str(raw or ""))
    text = _CONTROL.sub(" ", text)
    lines = [_SPACES.sub(" ", line).strip() for line in text.replace("\r\n", "\n").split("\n")]
    return "\n".join(lines).strip()


def word_count(text: str) -> int:
    """How many words a comment holds, by the same rule the form's counter shows.

    ZWNJ is dropped first so «می‌شه» counts as one word, then the text splits on whitespace
    and a token counts only when it holds a letter or a digit — an emoji or a bare «...» is
    not a word.
    """
    plain = (text or "").replace("\u200c", "")
    return sum(1 for token in _WORD_SPLIT.split(plain) if token and _WORD_HAS_LETTER.search(token))


def check_shape(body: str) -> str:
    """Only an empty body, over-long text and too many words are refused here.

    No minimum length or word floor, no link count, no mostly-a-link refusal and no
    repeated-letter or repeated-word heuristics: the owner asked that a visitor can write
    almost anything, and only the exact-duplicate check below stands in the way of spam.
    """
    if not (body or "").strip():
        raise HTTPException(status_code=422, detail=EMPTY_MESSAGE)
    if len(body) > COMMENT_MAX:
        raise HTTPException(status_code=422, detail=f"نظرت بلندتر از {COMMENT_MAX} کاراکتره؛ کوتاه‌ترش کن.")
    if word_count(body) > MAX_WORDS:
        raise HTTPException(status_code=422, detail=LONG_WORDS_MESSAGE)
    return body


def _recent(db: Session, user_id: int, listing_id: int, hours: int) -> list[DownloadComment]:
    cutoff = now() - timedelta(hours=hours)
    return (db.query(DownloadComment)
              .filter(DownloadComment.author_id == user_id, DownloadComment.listing_id == listing_id,
                      DownloadComment.created_at >= cutoff)
              .order_by(DownloadComment.created_at.desc()).limit(40).all())


def _normal(text: str) -> str:
    return _NORMALIZE.sub(" ", text.lower()).strip()


def check_duplicate(db: Session, user_id: int, listing_id: int, body: str) -> None:
    """Only the exact same text posted again within a few seconds is refused."""
    wanted = _normal(body)
    if len(wanted) < 4:
        return
    cutoff = now() - timedelta(seconds=DUPLICATE_WINDOW_SECONDS)
    rows = (db.query(DownloadComment)
              .filter(DownloadComment.author_id == user_id, DownloadComment.listing_id == listing_id,
                      DownloadComment.created_at >= cutoff)
              .order_by(DownloadComment.created_at.desc()).limit(5).all())
    for row in rows:
        if _normal(row.body) == wanted:
            raise HTTPException(status_code=409, detail=DUPLICATE_MESSAGE)


def _account_limits(db: Session, user: User, listing_id: int) -> None:
    """Server-clock limits from this account's own comment rows (no client timestamps)."""
    stamp = now()
    rows = _recent(db, user.id, listing_id, 48)
    hour_ago = stamp - timedelta(hours=1)
    in_hour = [row for row in rows if (_as_utc(row.created_at) or stamp) >= hour_ago]
    limit_hour = NEW_ACCOUNT_PER_HOUR if is_new_account(user) else PER_HOUR
    if len(in_hour) >= limit_hour:
        oldest = min((_as_utc(row.created_at) or stamp) for row in in_hour)
        wait = int((oldest + timedelta(hours=1) - stamp).total_seconds())
        raise _too_many(NEW_ACCOUNT_MESSAGE if is_new_account(user) else "تعداد نظرهای این ساعت پره؛ کمی بعد دوباره بفرست.", wait)
    day_ago = stamp - timedelta(hours=24)
    in_day = [row for row in rows if (_as_utc(row.created_at) or stamp) >= day_ago]
    if len(in_day) >= PER_DAY:
        oldest = min((_as_utc(row.created_at) or stamp) for row in in_day)
        wait = int((oldest + timedelta(hours=24) - stamp).total_seconds())
        raise _too_many("سقف نظرهای روزانه پر شده؛ فردا دوباره بیا.", wait)


def check_request(request: Request, *, device: str, user: User, bucket: str = "comment") -> None:
    """The per-IP and per-device budgets, shared by comments and the star rating."""
    limiter.check(request, bucket=f"{bucket}-hour", limit=PER_HOUR, window_seconds=3600,
                  message="از این دستگاه تو یه ساعت زیاد ثبت شد؛ کمی بعد دوباره بفرست.", device=device)
    limiter.check(request, bucket=f"{bucket}-day", limit=PER_DAY, window_seconds=86400,
                  message="سقف ثبت روزانهٔ این دستگاه پر شده؛ فردا دوباره بیا.", device=device)


def guard_comment(db: Session, request: Request, user: User, listing_id: int, raw_body: str,
                  form_token: str, honeypot: str) -> str:
    """The whole check in the order a visitor meets it; returns the body to store."""
    if (honeypot or "").strip():
        raise HTTPException(status_code=422, detail=FAST_MESSAGE)
    if bool(getattr(user, "comment_muted", False)):
        raise HTTPException(status_code=403, detail=MUTE_MESSAGE)
    body = check_shape(clean_body(raw_body))
    from app.services.sessions import request_device_id
    check_request(request, device=request_device_id(request), user=user)
    _account_limits(db, user, listing_id)
    check_duplicate(db, user.id, listing_id, body)
    return body
