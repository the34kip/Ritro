"""The Telegram bot «ریت» (@Ritro_peak_bot) of RitroHub (release 53).

The owner's plan (19 December 2026): one bot that answers the question his community keeps
asking, «کسی فارسی‌ساز X رو داره؟», with real links — the سایت listings he publishes and
the آرچاتک channel posts he tracks. It reads the channel, never posts there, and in a group
it answers a فارسی‌ساز question only: a game name plus a «کسی … داره» style question. A chat
that is talking about something else never gets a word.

What is here:

* configuration from the environment only — ``RIT_BOT_TOKEN`` (or ``RIT_TELEGRAM_TOKEN``),
  ``RIT_BOT_ENABLED`` (``0`` turns polling off) and an optional ``RIT_BOT_PROXY`` for a host
  inside Iran. A missing token is not an error: the module imports, ``bot_enabled()`` is
  false and nothing polls. The token is never logged, never stored and never returned: any
  error text goes through ``_safe`` before it is shown;
* a Bot API client on the standard library only (``urllib``), the same shape the channel
  poster already uses, so no new dependency enters ``requirements.txt``;
* the pure text work, which is what the tests check: ``normalize`` (ی/ي، ک/ك، نیم‌فاصله،
  Persian digits), ``similarity`` (fuzzy match of a game name against a title, a tag or an
  archive post), ``extract_game`` (the game name out of a group question) and the reply
  builders;
* the database reads: published localizations (``kind = localization`` and the site's own
  public status ``approved``) with their tags and their linked game's title, so «GTA V» finds
  «فارسی‌ساز GTA V» and «فارسی‌ساز سن آندرس» alike;
* the update handler: ``/start``, ``/help``, ``/rit``, ``/rit <query>`` in a private chat and
  in a group, plus the group auto-answer with its two safety valves (one reply per chat per
  25 seconds, and every message id handled once). Release 103: a reply to the bot's own
  message that asks for a game («هالو نایت رو داری؟») is answered too;
* the search engine (release 103): ``similarity`` maps Persian letters to Latin sounds one
  by one and compares consonant skeletons, so any Persian spelling of a Latin title matches
  («هالو نایت», «هالونایت», «هالو نایت انجین» → Hollow Knight); ``search_archive`` reads the
  persistent archive index (``app.services.archive_search.load_index``) first, refetches a
  channel page only when it is stale, ranks exact titles above contained/word matches above
  phonetic ones, prefers a post that carries the file or a download link, and folds the
  channels' own ``?q=`` search results back into the index;
* ``run_poll_loop``: ``getUpdates`` long polling with a 30 second timeout, an offset that
  never goes backwards, and a retry backoff that respects Telegram's own ``retry_after``.
  ``app.main`` starts it in one background thread; ``app.tools.run_rit_bot`` runs it as its
  own process for a host that would rather keep it separate.

The module deliberately imports no app module at import time: the database session, the
models, the URL builder and the settings are read inside the functions that need them. That
keeps the text logic testable with the standard library alone (``tests/test_rit_bot_pure.py``)
and keeps the bot harmless if the database is not reachable yet.
"""
from __future__ import annotations

import json
import logging
import os
import pathlib
import re
import threading
import time
import unicodedata
from collections import deque
from difflib import SequenceMatcher
from functools import lru_cache
from urllib import error as url_error
from urllib import parse as url_parse
from urllib import request as url_request

from app.services import archive_search

log = logging.getLogger("ritro.rit_bot")

# --- what the bot is -------------------------------------------------------------------

BOT_NAME_FA = "ریت"
BOT_USERNAME = "Ritro_peak_bot"
BOT_URL = f"https://t.me/{BOT_USERNAME}"
SITE_NAME_FA = "ریترو"
ARCHIVE_NAME_FA = "ارچاتک"

TOKEN_ENVS = ("RIT_BOT_TOKEN", "RIT_TELEGRAM_TOKEN")
ENABLE_ENV = "RIT_BOT_ENABLED"
PROXY_ENV = "RIT_BOT_PROXY"

API_BASE = "https://api.telegram.org/bot"
POLL_TIMEOUT = 30
RETRY_STEPS = (5, 10, 20, 40, 60)
CALL_TIMEOUT = 20
# sendDocument makes Telegram fetch the link itself, so it can take longer than a text.
DOCUMENT_TIMEOUT = 60

# The site's own words: a listing is public when it is ``approved`` (see
# ``app.services.downloads.PUBLIC_STATUS``), and a فارسی‌ساز is ``kind = localization``.
PUBLIC_STATUS = "approved"
LOCALIZATION_KIND = "localization"
LIST_LIMIT = 20
SEARCH_WINDOW = 200
SITE_LIMIT = 5
ARCHIVE_LIMIT = 3
GROUP_SITE_LIMIT = 3
GROUP_ARCHIVE_LIMIT = 2
GROUP_TEXT_LIMIT = 400
REPLY_COOLDOWN = 25.0
MESSAGE_LIMIT = 3900
MATCH_THRESHOLD = 0.62

# --- Persian text -----------------------------------------------------------------------

_TRANSLATE = str.maketrans({
    "ي": "ی", "ك": "ک", "ة": "ه", "ۀ": "ه", "إ": "ا", "أ": "ا", "ٱ": "ا", "ؤ": "و",
    "٠": "0", "١": "1", "٢": "2", "٣": "3", "٤": "4",
    "٥": "5", "٦": "6", "٧": "7", "٨": "8", "٩": "9",
    "۰": "0", "۱": "1", "۲": "2", "۳": "3", "۴": "4",
    "۵": "5", "۶": "6", "۷": "7", "۸": "8", "۹": "9",
    "٫": ".", "٬": ",", "،": ",", "؛": ";",
})
_PERSIAN_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
COMMAND_RE = re.compile(
    r"^\s*/(?P<cmd>[A-Za-z_][A-Za-z0-9_]{0,31})(?:@(?P<bot>[A-Za-z0-9_]{3,32}))?(?:[ \t]+(?P<args>.*))?$",
    re.DOTALL,
)
_ZERO_WIDTH = re.compile(r"[\u200b\u200c\u200d\u200e\u200f\u0640\u00ad]")
# Arabic harakat and other combining marks: «سَایبِرپانک» and «سایبرپانک» are the same word.
_DIACRITICS = re.compile(r"[\u064b-\u0652\u0670\u06d6-\u06ed]")
_SPACES = re.compile(r"\s+")
_PUNCT = re.compile(
    r"[\-\u2013\u2014\u2018\u2019\u201c\u201d\u00ab\u00bb()\[\]{}<>_*#@/\\|~+=%^&$"
    r"\u060c,;:.?!\"'\u061f\u06d4\u2026]"
)


@lru_cache(maxsize=16384)
def normalize(text) -> str:
    """One spelling for matching: unified ی/ک/ه, Persian digits as ASCII, no نیم‌فاصله.

    «فارسی‌ساز», «فارسی ساز» and «فارسیساز» all come out the same, «GTA V» matches «gta v»,
    and the zero-width non-joiner becomes a space so a phrase with or without it compares
    equal. Dots and punctuation are stripped (a dot between two digits, as in «v1.5», stays)
    and repeated spaces collapse, so «R.E.P.O», «R E P O» and «repo» all fold to «repo».
    """
    value = unicodedata.normalize("NFKC", str(text or "")).lower()
    value = _DIACRITICS.sub("", value)
    value = value.translate(_TRANSLATE)
    value = _ZERO_WIDTH.sub(" ", value)
    value = re.sub(r"(?<=\d)\.(?=\d)", "\u0000", value)
    value = value.replace(".", "")
    value = _PUNCT.sub(" ", value)
    value = value.replace("\u0000", ".")
    value = _SPACES.sub(" ", value)
    return value.strip()


@lru_cache(maxsize=16384)
def compact(text) -> str:
    """The same text with no spaces at all, for «فارسی ساز» vs «فارسی‌ساز»."""
    return _PUNCT.sub("", normalize(text)).replace(" ", "")


def fa_digits(text) -> str:
    """ASCII digits as Persian ones, the way the site prints numbers."""
    return str(text if text is not None else "").translate(_PERSIAN_DIGITS)


# Persian spellings the community uses for English game names and numbers. The query is
# rewritten before comparing, so «رپو» finds «R.E.P.O», «جی تی ای شیش» finds «GTA 6» and
# «gta Vi» finds «gta6».
_NAME_ALIASES = {
    "رپو": "repo",
    "ریپو": "repo",
    "ری پو": "repo",
    "جی تی آی": "gta",
    "جی تی": "gta",
    # Common Persian spellings of English titles (release 86).
    "هالونایت": "hollow knight",
    "هالو نایت": "hollow knight",
    "کانتر استرایک": "counter strike",
    "کانتراسترایک": "counter strike",
    "سایبرپانک": "cyberpunk",
    "الدن رینگ": "elden ring",
    "الدرین رینگ": "elden ring",
    "دارک سولز": "dark souls",
    "دارکسولز": "dark souls",
    "رد دد ریدمپشن": "red dead redemption",
    "رد دد": "red dead",
    "رد دد ریدمپش": "red dead redemption",
    "ماینکرفت": "minecraft",
    "ماین کرافت": "minecraft",
    "فورتنایت": "fortnite",
    "ویچر": "witcher",
    "اسکایریم": "skyrim",
    "فال اوت": "fallout",
    "گاد اف وار": "god of war",
    "لست اف اس": "last of us",
    "سایلنت هیل": "silent hill",
    "رزیدنت اویل": "resident evil",
    "کال اف دیوتی": "call of duty",
    "والورانت": "valorant",
    "پابجی": "pubg",
    "اسپایدرمن": "spider man",
    "بتمن": "batman",
    "سایبر پانک": "cyberpunk",
    "کال آو دیوتی": "call of duty",
    "کالاف دیوتی": "call of duty",
    "کالاف": "call of duty",
    "رد دد ریدمپشن 2": "red dead redemption 2",
    "گرند دفت اتو": "grand theft auto",
    "جی تی ای": "grand theft auto",
    "gta": "grand theft auto",
}
_NUMBER_ALIASES = {
    "شیش": "6",
    "شش": "6",
    "یک": "1",
    "دو": "2",
    "سه": "3",
    "چهار": "4",
    "پنج": "5",
    "هفت": "7",
    "هشت": "8",
    "نه": "9",
}
_ROMAN_NUMBERS = {
    "ii": "2",
    "iii": "3",
    "iv": "4",
    "v": "5",
    "vi": "6",
    "vii": "7",
    "viii": "8",
    "ix": "9",
}


# One compiled alternation of every alias, longest first, so the rewrite is a single pass
# (release 103: the old loop compiled a regex per alias on every comparison).
_ALIAS_RE = re.compile(
    r"(?<!\w)(?:" + "|".join(re.escape(key) for key in sorted(_NAME_ALIASES, key=len, reverse=True))
    + r")(?!\w)")


@lru_cache(maxsize=16384)
def _alias_text(value: str) -> str:
    text = str(value or "")
    if not text:
        return text
    return _ALIAS_RE.sub(lambda match: _NAME_ALIASES[match.group(0)], text)


@lru_cache(maxsize=16384)
def _canonical_text(value: str) -> str:
    # Split «gta6» into «gta 6» before aliases so «gta» expands there too.
    text = re.sub(r"(?<=[a-z])(?=\d)|(?<=\d)(?=[a-z])", " ", str(value or ""))
    text = _alias_text(text)
    tokens = []
    for token in text.split():
        token = _NUMBER_ALIASES.get(token, token)
        token = _ROMAN_NUMBERS.get(token, token)
        tokens.append(token)
    return " ".join(tokens)


# Release 92: words that name an edition, a remaster or the localization itself never
# decide whether two titles are the same game: «GTA V Definitive Edition» is «GTA V».
_EDITION_NOISE = frozenset({
    "edition", "editions", "remaster", "remastered", "remake", "remade", "definitive",
    "deluxe", "ultimate", "complete", "enhanced", "goty", "gold", "special", "anniversary",
    "director", "directors", "cut", "standard", "digital", "collection", "bundle", "update",
    "patch", "version", "ver", "repack", "reloaded", "codex", "plaza", "fitgirl", "dodi",
    "elamigos", "fa", "farsi", "persian", "localization", "localisation", "persianization",
    "subtitle", "subtitles", "dlc", "soundtrack", "ost", "trainer", "crack", "pc", "steam",
    "windows", "online", "multiplayer", "coop", "game", "of", "the", "year",
    # Persian words that surround a game name in the channels.
    "فارسی", "ساز", "فارسیساز", "فارسیسازی", "ترجمه", "نسخه", "بازی", "دانلود",
    "ریمستر", "ریمیک", "ادیشن", "دلوکس", "دیلاکس", "آلتیمیت", "کامل", "ویژه", "گلد",
    "جدید", "آخرین", "اورجینال", "آپدیت", "پچ", "زیرنویس", "بسته", "سازنده", "رمز",
})


def _useful_token(token: str) -> bool:
    return bool(token) and any(
        char.isalnum() or "\u0600" <= char <= "\u06ff" for char in token)


@lru_cache(maxsize=16384)
def _core_text(text: str) -> str:
    """A normalized form with edition noise and symbols removed."""
    tokens = [token for token in str(text or "").split()
              if token not in _EDITION_NOISE and _useful_token(token)]
    return " ".join(tokens)


@lru_cache(maxsize=16384)
def _match_forms(text) -> tuple[str, ...]:
    """Core spellings of a name: as written and in canonical form, edition noise dropped."""
    base = normalize(text)
    if not base:
        return ()
    forms: list[str] = []
    for value in (base, _canonical_text(base)):
        core = _core_text(value)
        if core and core not in forms:
            forms.append(core)
    return tuple(forms)


def _digits_in(text: str) -> str:
    return "".join(sorted(char for char in str(text or "") if char.isdigit()))


# --- Persian-script transliteration (release 103) ---------------------------------------
# The owner's requirement: a title stored as «Hollow Knight» has to be found from any Persian
# spelling of it — «هالو نایت», «هالونایت», even «هالو نایت انجین» — so the matcher maps the
# Persian letters to Latin sounds one by one, folds both sides to consonant sound classes and
# compares them with an LCS coverage score plus a letter-level fuzzy ratio. The known
# spellings in _NAME_ALIASES stay as a fast, exact path on top of that.

# Persian letters to a readable Latin spelling with the vowels written out: «هالونایت» →
# "halvnayt", «سکیرو» → "skiro". Used for the fuzzy letter ratio.
_FA_TO_LATIN = {
    "ا": "a", "آ": "a", "أ": "a", "إ": "a", "ٱ": "a", "ى": "a", "ة": "h",
    "ب": "b", "پ": "p",
    "ت": "t", "ط": "t", "ث": "s", "س": "s", "ص": "s",
    "ج": "j", "چ": "ch",
    "ح": "h", "ه": "h",
    "خ": "kh",
    "د": "d", "ذ": "z", "ز": "z", "ض": "z", "ظ": "z",
    "ر": "r", "ژ": "zh",
    "ش": "sh",
    "ع": "a",
    "غ": "gh", "ق": "gh",
    "ف": "f",
    "ک": "k", "ك": "k", "گ": "g",
    "ل": "l", "م": "m", "ن": "n",
    "و": "v", "ؤ": "v",
    "ی": "y", "ي": "y", "ئ": "y",
}
_PERSIAN_CHAR = re.compile(r"[\u0600-\u06ff]")
_CH_SOUND, _SH_SOUND, _ZH_SOUND = "\u0001", "\u0002", "\u0003"
# Persian consonants to one Latin sound each. The sibilants share one class because Persian
# writers spell an English s/z sound with س ص ث or ز ذ ض ظ interchangeably («سیمز» / «سيمس»),
# and ج shares گ because Persian spells the English letter name "جي" and "GTA" alike.
_FA_CONSONANT = {
    "ب": "b", "پ": "p", "ت": "t", "ط": "t",
    "ث": "s", "س": "s", "ص": "s", "ذ": "s", "ز": "s", "ض": "s", "ظ": "s",
    "ج": "g", "چ": _CH_SOUND, "ح": "h", "خ": "k",
    "د": "d", "ر": "r", "ژ": _ZH_SOUND, "ش": _SH_SOUND,
    "غ": "g", "ق": "g", "ف": "f",
    "ک": "k", "ك": "k", "گ": "g", "ل": "l", "م": "m", "ن": "n",
}
_FA_VOWELS = set("اآأإٱىع")
_TOKEN_RE = re.compile(r"[A-Za-z0-9\u0600-\u06ff]+")


def has_persian_script(text) -> bool:
    """True when the text carries Persian/Arabic script letters."""
    return bool(_PERSIAN_CHAR.search(str(text or "")))


@lru_cache(maxsize=16384)
def transliterate_fa(text) -> str:
    """Letter-by-letter Latin transliteration of a Persian spelling, vowels kept."""
    out: list[str] = []
    for char in str(text or "").lower():
        if char in _FA_TO_LATIN:
            out.append(_FA_TO_LATIN[char])
        elif "a" <= char <= "z" or "0" <= char <= "9":
            out.append(char)
        elif char.isspace():
            out.append(" ")
    return _SPACES.sub(" ", "".join(out)).strip()


@lru_cache(maxsize=16384)
def _latin_word_phonetic(word: str) -> str:
    """One Latin word as a consonant sound skeleton, English spelling rules folded.

    Silent letters (the k of knight, the gh of night), digraphs (ch, sh, th, ph) and the
    letters that stand for the same sound (c/k/q, w/v, j/g, z/s) collapse to one symbol, so
    the skeleton is close to what a Persian letter-by-letter spelling produces.
    """
    s = re.sub(r"[^a-z0-9]", "", str(word or "").lower())
    if not s:
        return ""
    s = re.sub(r"(.)\1+", r"\1", s)
    s = re.sub(r"^kn", "n", s)
    s = re.sub(r"^gn", "n", s)
    s = re.sub(r"^wr", "r", s)
    s = re.sub(r"^ps", "s", s)
    s = re.sub(r"gh(?![aeiou])", "", s)
    s = s.replace("gh", "g")
    s = s.replace("tch", _CH_SOUND).replace("ch", _CH_SOUND)
    s = s.replace("sh", _SH_SOUND).replace("zh", _ZH_SOUND)
    s = s.replace("th", "t").replace("ph", "f").replace("ck", "k").replace("qu", "kv")
    s = s.replace("wh", "v").replace("kh", "k").replace("x", "ks")
    s = re.sub(r"c(?=[eiy])", "s", s)
    s = s.replace("c", "k").replace("q", "k").replace("w", "v")
    s = s.replace("j", "g").replace("z", "s")
    s = re.sub(r"[aeiouy0-9]", "", s)
    s = re.sub(r"([\u0001-\u0003])\1+", r"\1", s)
    return s


@lru_cache(maxsize=16384)
def _persian_word_phonetic(word: str, *, vav: bool) -> str:
    """One Persian word as a consonant sound skeleton.

    و is read as /v/ when ``vav`` is true and as the vowel /o, u/ (dropped) when it is not;
    ی is a vowel/glide (/i/, /e/, /ay) and is dropped; the long-vowel letters and ع (a
    glottal stop) carry no consonant. Short vowels are not written in Persian at all, which
    is exactly why the skeleton ignores vowels on the Latin side too.
    """
    out: list[str] = []
    for char in str(word or "").lower():
        if char in _FA_CONSONANT:
            out.append(_FA_CONSONANT[char])
        elif char == "و":
            out.append("v" if vav else "")
        elif char in "یيئ":
            out.append("")
        elif char == "ه":
            out.append("h")
        elif char in _FA_VOWELS:
            out.append("")
        elif "a" <= char <= "z":
            out.append(char)
    s = "".join(out)
    # Latin letters inside a mixed word («هالو نایت Silksong») follow the Latin rules.
    s = re.sub(r"c(?=[eiy])", "s", s)
    s = s.replace("c", "k").replace("q", "k").replace("w", "v").replace("j", "g")
    s = re.sub(r"[aeiouy0-9]", "", s)
    return s


def _phonetic_tokens(text) -> list[str]:
    return _TOKEN_RE.findall(normalize(text))


def _token_skeleton(token: str, *, vav: bool) -> str:
    if not token:
        return ""
    if _PERSIAN_CHAR.search(token):
        return _persian_word_phonetic(token, vav=vav)
    return _latin_word_phonetic(token)


@lru_cache(maxsize=16384)
def phonetic_skeletons(text) -> tuple[str, ...]:
    """The consonant skeleton(s) of a name: one per reading of و (as /v/ and as a vowel)."""
    tokens = _phonetic_tokens(text)
    out: list[str] = []
    for vav in (True, False):
        skeleton = "".join(_token_skeleton(token, vav=vav) for token in tokens)
        if skeleton and skeleton not in out:
            out.append(skeleton)
    return tuple(out)


def _latin_text(text) -> str:
    """Only Latin letters and digits: Persian letters spelled out in Latin, the rest dropped."""
    return transliterate_fa(text).replace(" ", "")


def _digit_key(text) -> str:
    return "".join(sorted(char for char in str(text or "") if char.isdigit()))


def _lcs_len(left: str, right: str) -> int:
    if not left or not right:
        return 0
    previous = [0] * (len(right) + 1)
    for a in left:
        current = [0]
        for index, b in enumerate(right, 1):
            if a == b:
                current.append(previous[index - 1] + 1)
            else:
                current.append(max(previous[index], current[index - 1]))
        previous = current
    return previous[-1]


def _skeleton_score(left: str, right: str) -> float:
    """How one consonant skeleton sits inside the other (0 to 1).

    A two or three letter skeleton («gt», «sr», «pks») matches only as a prefix of the
    other word — otherwise «zero» (sr) would sit inside «سکیرو» (skr). Four letters and
    up may miss or add a consonant; the LCS has to cover the shorter one almost fully.
    """
    if not left or not right:
        return 0.0
    if left == right:
        return 1.0
    if len(left) < 2 or len(right) < 2:
        return 0.0
    shorter, longer = (left, right) if len(left) <= len(right) else (right, left)
    if len(shorter) / len(longer) < 0.5:
        return 0.0
    if len(shorter) <= 3:
        if longer.startswith(shorter) or shorter.startswith(longer):
            return 0.86 + 0.10 * (len(shorter) / len(longer))
        return 0.0
    lcs = _lcs_len(shorter, longer)
    short_cover = lcs / len(shorter)
    long_cover = lcs / len(longer)
    if short_cover >= 0.999 and long_cover >= 0.5:
        return 0.90 + 0.09 * long_cover
    if short_cover >= 0.75 and long_cover >= 0.6:
        return 0.64 + 0.24 * short_cover * (0.5 + 0.5 * long_cover)
    return 0.0


def _phonetic_similarity(query: str, candidate: str) -> float:
    """Match any Persian spelling of a Latin game title (release 103).

    Only used when at least one side is written in Persian script, so plain Latin pairs keep
    their strictness. Three readings are blended and the best one wins:

    * whole-name consonant skeletons (و as /v/ and as a vowel), compared by LCS coverage and
      length — this tolerates a dropped or added consonant, so misspellings still match;
    * token-by-token skeletons, so one word matches a longer title («سیلکسونگ» → Hollow
      Knight Silksong, «ویچر» → The Witcher 3);
    * the fuzzy letter ratio of the letter-by-letter Latin transliteration, which catches
      vowel-only differences («سکیرو» → skiro ~ sekiro, «لیز اف پی» → Lies of P).
    """
    if not (has_persian_script(query) or has_persian_script(candidate)):
        return 0.0
    best = 0.0
    for left in phonetic_skeletons(query):
        for right in phonetic_skeletons(candidate):
            best = max(best, _skeleton_score(left, right))
    q_tokens = [found for found in (phonetic_skeletons(t) for t in _phonetic_tokens(query)) if found]
    c_tokens = [found for found in (phonetic_skeletons(t) for t in _phonetic_tokens(candidate)) if found]
    if q_tokens and c_tokens:
        def token_match(left, right):
            return max((_skeleton_score(x, y) for x in left for y in right), default=0.0)

        q_cover = sum(max((token_match(q, c) for c in c_tokens), default=0.0) for q in q_tokens) / len(q_tokens)
        c_cover = sum(max((token_match(c, q) for q in q_tokens), default=0.0) for c in c_tokens) / len(c_tokens)
        if q_cover >= 0.6:
            best = max(best, min(0.95, q_cover * (0.72 + 0.25 * c_cover)))
    left_latin = transliterate_fa(query).replace(" ", "")
    right_latin = transliterate_fa(candidate).replace(" ", "")
    if left_latin and right_latin:
        ratio = SequenceMatcher(None, left_latin, right_latin).ratio()
        if ratio >= 0.62:
            best = max(best, min(0.97, 0.35 + 0.62 * ratio))
    return best


def _token_match(query_token: str, candidate_token: str) -> float:
    """How close two single words are; short tokens have to match exactly."""
    if query_token == candidate_token:
        return 1.0
    if len(query_token) < 3 or len(candidate_token) < 3:
        return 0.0
    if query_token in candidate_token or candidate_token in query_token:
        return 0.82
    ratio = SequenceMatcher(None, query_token, candidate_token).ratio()
    return 0.75 * ratio if ratio >= 0.8 else 0.0


def _similarity_pair(a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    flat_a, flat_b = compact(a), compact(b)
    if flat_a and flat_b and flat_a == flat_b:
        return 1.0
    digits_a, digits_b = _digits_in(flat_a), _digits_in(flat_b)
    if digits_a and digits_a != digits_b:
        return 0.0
    if len(flat_a) >= 2 and flat_a in flat_b:
        return 0.94
    if len(flat_b) >= 2 and flat_b in flat_a:
        return 0.9
    tokens_a, tokens_b = a.split(), b.split()
    if not tokens_a or not tokens_b:
        return 0.0
    set_a, set_b = set(tokens_a), set(tokens_b)
    if set_a <= set_b:
        return 0.92
    coverage = sum(max((_token_match(q, c) for c in tokens_b), default=0.0)
                   for q in tokens_a) / len(tokens_a)
    precision = sum(max((_token_match(c, q) for q in tokens_a), default=0.0)
                    for c in tokens_b) / len(tokens_b)
    ratio = SequenceMatcher(None, flat_a, flat_b).ratio()
    blended = 0.5 * coverage + 0.25 * precision + 0.25 * ratio
    return max(blended, ratio * 0.85)


def _forms_best(left_forms, right_forms) -> float:
    """Best score between two spellings of a name: literal first, then phonetic."""
    best = 0.0
    for left in left_forms:
        for right in right_forms:
            best = max(best, _similarity_pair(left, right))
    if best < 1.0:
        for left in left_forms:
            for right in right_forms:
                best = max(best, _phonetic_similarity(left, right))
    return best


_WINDOW_PENALTY = 0.08
_WINDOW_MIN_SCORE = 0.8
_WINDOW_MAX_EXTRA = 2


def _window_best(forms_a, forms_b) -> float:
    """Extra words around a name still find it: «هالو نایت انجین» → «Hollow Knight»."""
    best = 0.0
    for form in forms_a:
        tokens = form.split()
        count = len(tokens)
        if count < 2:
            continue
        # A window of one word is too thin (a two-letter fragment sits inside half the
        # titles), so only a two-word-or-longer part of the query is tried on its own.
        for size in range(count - 1, 1, -1):
            extra = count - size
            if extra > _WINDOW_MAX_EXTRA:
                continue
            for start in range(0, count - size + 1):
                window = " ".join(tokens[start:start + size])
                score = _forms_best([window], forms_b)
                if score >= _WINDOW_MIN_SCORE:
                    best = max(best, score - _WINDOW_PENALTY * extra)
    return best


@lru_cache(maxsize=65536)
def similarity(query, candidate) -> float:
    """How likely ``candidate`` is the thing ``query`` names, from 0 to 1.

    1.0 for the same text, 0.94 when the query sits inside the candidate (a game name in a
    longer page title), 0.92 when every word of the query is a word of the candidate (so a
    partial name like «gta» or «رد دد» still finds «GTA V» and «Red Dead Redemption 2»), and
    otherwise a blend of word coverage and letter-level closeness. Edition and remaster words
    («Definitive Edition», «فارسی‌ساز», «ریمستر») are stripped before comparing, a number in
    the query («gta 6», «2») never matches a different number, and known Persian spellings
    such as «رپو», «جی تی ای» and «هالونایت» are compared against their Latin form too.

    Release 103: when either side is in Persian script the phonetic transliteration is added
    (any Persian spelling of a Latin title matches: «هالو نایت», «هالونایت», «سایبر پانک»,
    «ای‌پکس»), and one or two extra words around the name still find it («هالو نایت انجین»).
    """
    base_query, base_candidate = normalize(query), normalize(candidate)
    if not base_query or not base_candidate:
        return 0.0
    canonical_query = _canonical_text(base_query)
    canonical_candidate = _canonical_text(base_candidate)
    query_digits = _digits_in(canonical_query)
    candidate_digits = _digits_in(canonical_candidate)
    # A numbered title is a different game: «gta 6» never matches «gta 5», and «gta 6» does
    # not fall back to an unnumbered «gta».
    if query_digits and query_digits != candidate_digits:
        return 0.0
    forms_a, forms_b = _match_forms(query), _match_forms(candidate)
    best = _forms_best(forms_a, forms_b)
    if best < 0.95:
        best = max(best, _window_best(forms_a, forms_b))
    return min(1.0, best)

def best_score(query, candidates) -> float:
    """The strongest of ``similarity`` over several haystacks (title, tags, game title)."""
    scores = [similarity(query, item) for item in (candidates or []) if str(item or "").strip()]
    return max(scores) if scores else 0.0


# --- is this a فارسی‌ساز question, and about which game? --------------------------------

FARSISAZ_RE = re.compile(r"فارس\s*ی?\s*ساز[یي]?|فارسساز[یي]?")
TRANSLATE_RE = re.compile(r"ترجمه(?:\s*فارسی)?|فارسی\s*ترجمه")
# The owner's own list, plus «کسی … داره» with words in between («کسی GTA V رو داره؟»).
# Bare «داره» or «هست» is not a question phrase by itself: «هنوز خیلی ایراد داره» is not a
# request for a فارسی‌ساز.
QUESTION_PHRASES = (
    "کسی داره", "کسی نداره", "کسی هست", "کسی نیست", "وجود داره", "وجود دارد",
    "داشته باشه", "پیدا میشه", "پیدا نمیشه", "سراغ داره",
)
_HEAD_FILLERS = (
    "سلام", "درود", "بچه ها", "بچهها", "دوستان", "رفقا", "کسی", "یکی", "از دوستان",
    "از بچه ها", "کسی از بچه ها", "از رفقا", "لطفا", "ممنون", "ببخشید", "یه سوال",
    "اسم بازی", "بازی", "این بازی", "این", "اون", "نسخه", "و", "از", "برای", "برای من",
    "برا", "واسه", "توی", "تو", "با", "در", "درباره", "درباره ی", "مورد", "رو", "را",
    "که", "ها", "های", "ـ",
)
_TAIL_FILLERS = ("رو", "را", "از", "برای", "برای من", "برا", "واسه", "توی", "تو", "با", "در",
                 "و", "بازی", "این بازی", "که", "ها", "های", "ـ", "کسی")
_HEAD_FILLERS_SORTED = tuple(sorted(_HEAD_FILLERS, key=len, reverse=True))
_TAIL_FILLERS_SORTED = tuple(sorted(_TAIL_FILLERS, key=len, reverse=True))
# A question word ends the name; each has to start a word, so «سکیرو» is not cut by «رو».
_CUT_RE = re.compile(
    r"(?:^|\s)(?:رو کسی داره|را کسی داره|رو کسی|را کسی|رو داره|را داره|کسی داره"
    r"|نداره|داره|دارد|داری|دارید|دارین|دارن|دارند|داشته باشه"
    r"|وجود داره|وجود دارد|هست|نیست|پیدا میشه|پیدا نمیشه|سراغ داره"
    r"|رو می خوام|را می خوام|رو میخوام|را میخوام|رو داری|را داری|می خوام|میخوام|می خوای|میخوای"
    r"|کجان|کجاست|کجا|کیه|چیه|چی|کی|لطفا|ممنون|بفرست|بده|بدید|بدم)\b"
)
# A name that is only filler is not a game name.
_ONLY_FILLERS = set(_HEAD_FILLERS) | {"این", "اون", "چی", "کدوم", "چیه"}
# Nor is a fragment that starts with a question word or ends with a verb: «کی نوشته»,
# «به‌روز شد» are sentences about the bot's subject, not a game name.
_NAME_REJECT_HEADS = {"کی", "چی", "چرا", "چطور", "چگونه", "کجا", "چند", "آیا", "کدوم", "چه",
                      "چیه", "کیه", "کیف", "چجوری", "چه جوری"}
_NAME_REJECT_TAILS = {"شد", "شده", "کرد", "کرده", "کن", "کنم", "کنی", "کنید", "بود", "بوده",
                      "میشه", "میشم", "نیست", "ندارم", "داریم", "دارین", "بدم", "بدین",
                      "خوبه", "خوب", "عالیه", "بده", "افتضاح"}


def has_farsisaz_mention(text) -> bool:
    """True when the message names فارسی‌ساز in any spelling, spacing or with نیم‌فاصله."""
    return bool(FARSISAZ_RE.search(normalize(text)))


def has_translation_mention(text) -> bool:
    """True when the message names ترجمه / ترجمه فارسی as the فارسی‌ساز topic."""
    return bool(TRANSLATE_RE.search(normalize(text)))


def has_topic_mention(text) -> bool:
    """True when the message is about a فارسی‌ساز or translation at all."""
    return has_farsisaz_mention(text) or has_translation_mention(text)


def has_question_phrase(text) -> bool:
    """True for the «کسی … داره؟» shapes the owner listed (and «کسی X رو داره»)."""
    flat = _PUNCT.sub(" ", normalize(text))
    flat = _SPACES.sub(" ", flat).strip()
    if not flat:
        return False
    words = set(flat.split())
    for phrase in QUESTION_PHRASES:
        if phrase in flat:
            return True
    if "کسی" in words and ({"داره", "دارد", "دارید", "دارن", "دارند", "هست", "نداره"} & words):
        return True
    return False


def _strip_affixes(text: str) -> str:
    """Drop filler words from both ends again and again until nothing changes."""
    changed = True
    while changed and text:
        changed = False
        for filler in _HEAD_FILLERS_SORTED:
            if text == filler:
                text = ""
                changed = True
                break
            if text.startswith(filler + " "):
                text = text[len(filler) + 1:].strip()
                changed = True
        for filler in _TAIL_FILLERS_SORTED:
            if text == filler:
                text = ""
                changed = True
                break
            if text.endswith(" " + filler):
                text = text[:-len(filler) - 1].strip()
                changed = True
    return text


def _clean_game(fragment: str) -> str:
    """Cut a game name out of a sentence: cut at the question words, drop fillers."""
    text = normalize(fragment)
    text = _SPACES.sub(" ", text).strip()
    if not text:
        return ""
    text = FARSISAZ_RE.sub(" ", text)
    text = TRANSLATE_RE.sub(" ", text)
    text = _SPACES.sub(" ", text).strip()
    if not text:
        return ""
    text = _strip_affixes(text)
    cut = _CUT_RE.search(text)
    if cut is not None:
        text = text[:cut.start()].strip()
    text = _strip_affixes(text)
    text = text.strip(" -,.:;")
    if len(text) < 2 or text in _ONLY_FILLERS:
        return ""
    if text in {"داره", "هست", "بازی", "فارسی ساز", "فارسیساز", "چی", "ترجمه"}:
        return ""
    words = text.split()
    if words[0] in _NAME_REJECT_HEADS or words[-1] in _NAME_REJECT_TAILS:
        return ""
    if not any(char.isalnum() or "\u0600" <= char <= "\u06ff" for char in text):
        return ""
    return text[:60].strip()


def extract_game(text) -> str:
    """The game a message asks about, from either side of «فارسی‌ساز»; empty when unsure.

    «کسی فارسی ساز GTA V رو داره؟» → «gta v»; «فارسی‌ساز سایپربانک هست؟» → «سایپربانک»;
    «کسی Red Dead Redemption 2 رو داره؟» → «red dead redemption 2»; «کسی هست؟» → «».
    """
    raw = str(text or "").strip()
    if not raw:
        return ""
    command, args = parse_command(raw)
    if command == "rit":
        return _clean_game(args) if args else ""
    source = normalize(raw)
    if not source:
        return ""
    match = FARSISAZ_RE.search(source) or TRANSLATE_RE.search(source)
    if match is not None:
        after = _clean_game(source[match.end():])
        if after:
            return after
        # «GTA V فارسی ساز» names the game before the word; only when nothing follows it.
        tail = _SPACES.sub(" ", source[match.end():]).strip()
        if not tail:
            return _clean_game(source[:match.start()])
        return ""
    return _clean_game(source)


def _has_request_intent(text) -> bool:
    """True when the message asks for something rather than just chatting."""
    raw = str(text or "")
    if "?" in raw or "؟" in raw:
        return True
    flat = _SPACES.sub(" ", normalize(raw)).strip()
    if not flat or has_question_phrase(flat):
        return True
    words = set(flat.split())
    strong = {
        "کسی", "میخوام", "میخوای", "لطفا", "پیدا", "سراغ", "کجا", "کجاست", "کجان",
        "بفرست", "بده", "بدید", "بدم", "لینک", "دانلود", "هست", "نیست", "وجود",
        "داشته", "باشه", "نداره", "داره", "دارد", "داری", "دارید", "دارن", "دارند",
        "میخواستم",
    }
    for phrase in ("می خوام", "می خوای", "پیدا میشه", "پیدا نمیشه", "وجود داره",
                   "وجود دارد", "داشته باشه"):
        if phrase in flat:
            return True
    return bool(words & strong)


def _has_kasi_pattern(text) -> bool:
    """The «کسی <game> رو داره» shape without mentioning فارسی‌ساز at all."""
    flat = _SPACES.sub(" ", normalize(text)).strip()
    words = set(flat.split())
    if "کسی" not in words:
        return False
    return bool(words & {"داره", "دارد", "دارید", "دارن", "دارند", "هست", "نداره",
                         "پیدا", "میشه"})


def analyse_message(text) -> tuple[bool, str]:
    """``(is_request, game)``: a reply is only allowed when both are true and honest.

    A message triggers only when it is really a فارسی‌ساز request: it names فارسی‌ساز /
    فارسیسازی / ترجمه (or is a /rit command) and asks for something, or it has the
    «کسی <game> رو داره» shape without the topic word. Ordinary group chatter never
    matches, and a game name has to survive extraction.
    """
    raw = str(text or "").strip()
    if not raw:
        return False, ""
    command, args = parse_command(raw)
    if command == "rit":
        game = _clean_game(args) if args else ""
        return bool(game), game
    game = extract_game(raw)
    if not game:
        return False, ""
    if has_topic_mention(raw):
        if _has_request_intent(raw):
            return True, game
        # A message that is only «فارسی ساز <game>» is a search query too.
        stripped = normalize(raw)
        stripped = FARSISAZ_RE.sub(" ", stripped)
        stripped = TRANSLATE_RE.sub(" ", stripped)
        stripped = _SPACES.sub(" ", stripped).strip()
        if stripped == game:
            return True, game
        return False, ""
    if _has_kasi_pattern(raw) and has_question_phrase(raw):
        return True, game
    return False, ""


# --- small talk about the bot (release 92) ----------------------------------------------

SMALL_TALK_NAME = "اسمم ریته"
SMALL_TALK_WHAT = "ربات فارسی ساز یاب ریتروهاب؛ فارسی سازها را در آرشیو و سایت پیدا می‌کند."
_NAME_QUESTION_RE = re.compile(
    r"^(?:اسم|نوم)(?:ت|تون|تو|شما|ش)?\s*(?:چیه|چیست|چی هست|چی|رو بگو|بگو)?$"
)
_WHAT_QUESTION_RE = re.compile(
    r"^(?:تو\s+)?(?:چی|چه|کی)\s*(?:هستی|هستی تو|رباتی هستی|ربات هستی|کار می کنی|کار میکنی)$"
    r"|^(?:تو\s+)?چه\s*رباتی\s*هستی$|^کارت\s*چیه$|^چیکار\s*می کنی$|^خودت\s*کی\s*هستی$"
)
_SOURCE_QUESTION_RE = re.compile(
    r"^(?:منابع|منبعت|منابعت|منابعتون|منابع شما)(?:\s+(?:چیان|چیه|چیست|چی هست|چی هستن|"
    r"چی اند|کیه|کجان|کدامند|شما))*$|^منابعت$|^منابع$|^منابعت\s+چیان$"
)


def _strip_bot_mention(text) -> str:
    """The message without an @Ritro_peak_bot mention, normalized for small talk."""
    value = normalize(text)
    value = re.sub(r"@?\s*" + re.escape(BOT_USERNAME.lower()), " ", value)
    value = re.sub(r"@?\s*ritro\s*peak\s*bot", " ", value)
    return _SPACES.sub(" ", value).strip(" ?!.,،؟")


def small_talk_sources() -> str:
    """The archive channels and the site, listed under the answer."""
    lines = ["منابع من اینها هستن:"]
    for name in archive_search.archive_channels():
        lines.append(f"@{name}")
    lines.append("سایت: ritrohub.ir")
    return "\n".join(lines)


def small_talk_answer(text) -> str:
    """Small talk is off (owner, release 92): the bot answers only فارسی‌ساز requests and
    its commands, so the servers are not loaded by ordinary chatter."""
    return ""


_SPAM_LOCK = threading.Lock()
_SPAM_STATE: dict = {}
SPAM_WINDOW_SECONDS = 10.0
SPAM_MAX_MESSAGES = 4
SPAM_BLOCK_SECONDS = 10.0


def spam_blocked(user_id, *, now=None) -> bool:
    """True while this sender is in a short anti-spam block (release 92)."""
    if user_id is None:
        return False
    moment = float(time.time() if now is None else now)
    with _SPAM_LOCK:
        entry = _SPAM_STATE.get(user_id)
        if not entry:
            return False
        return moment < float(entry.get("blocked_until") or 0)


def note_message(user_id, *, now=None) -> bool:
    """Count one message from this sender; returns True when it starts a spam block."""
    if user_id is None:
        return False
    moment = float(time.time() if now is None else now)
    with _SPAM_LOCK:
        entry = _SPAM_STATE.get(user_id)
        if not entry or moment - float(entry.get("window_start") or 0) > SPAM_WINDOW_SECONDS:
            entry = {"window_start": moment, "count": 0, "blocked_until": 0.0}
        entry["count"] = int(entry.get("count") or 0) + 1
        blocked = False
        if entry["count"] > SPAM_MAX_MESSAGES:
            entry["blocked_until"] = moment + SPAM_BLOCK_SECONDS
            entry["count"] = 0
            entry["window_start"] = moment
            blocked = True
        _SPAM_STATE[user_id] = entry
    return blocked


def _reply_to_bot(message) -> bool:
    """True when the message replies to a message the bot itself sent."""
    reply = (message or {}).get("reply_to_message") or {}
    author = reply.get("from") or {}
    if not author.get("is_bot"):
        return False
    username = str(author.get("username") or "").strip().lower()
    return not username or username == BOT_USERNAME.lower()


def _addressed_to_bot(message, text) -> bool:
    """True for a reply to the bot, or an explicit @Ritro_peak_bot mention in a group."""
    if _reply_to_bot(message):
        return True
    raw = str(text or "").lower()
    return f"@{BOT_USERNAME.lower()}" in raw


def parse_command(text) -> tuple[str, str]:
    """``('/rit', 'gta v')`` for «/rit gta v», «/rit@Ritro_peak_bot gta v»."""
    match = COMMAND_RE.match(str(text or ""))
    if match is None:
        return "", ""
    return match.group("cmd").lower(), (match.group("args") or "").strip()


# --- the site's own data ----------------------------------------------------------------

def site_base_url() -> str:
    """The site's public address, read from settings when they are importable."""
    try:
        from app.core.config import settings
        base = str(getattr(settings, "public_base_url", "") or "").strip().rstrip("/")
    except Exception:  # settings are optional for the pure text work
        base = ""
    return base or "https://ritrohub.ir"


def listing_path(row) -> str:
    """The canonical ``/<slug>/<Kind>/<id>`` address of a listing."""
    try:
        from app.services import urls as site_urls
        return site_urls.listing_path(row)
    except Exception:
        return f"/{int(getattr(row, 'id', 0) or 0)}"


def listing_url(row) -> str:
    if str(getattr(row, "moderation_note", "") or "").startswith("bot_only_tg_post"):
        try:
            for part in (getattr(row, "download_parts", None) or []):
                u = str((part or {}).get("url") if isinstance(part, dict) else part or "")
                tail = u.rstrip("/").split("/")[-1]
                if "t.me/" in u and tail.isdigit():
                    return u
        except Exception:
            pass
        src_url = str(getattr(row, "source_site_url", "") or "")
        if "t.me/" in src_url:
            return src_url
    preset = str(getattr(row, "url", "") or "").strip()
    if preset.startswith(("http://", "https://")):
        return preset
    return site_base_url() + listing_path(row)


def localization_rows(db, limit: int = SEARCH_WINDOW):
    """The newest published فارسی‌ساز listings, newest first, at most ``limit``.

    On a bot host with no database (the foreign server, release 103) the listings come
    from the last sync with the site instead.
    """
    if db is None:
        return synced_listing_rows(limit)
    from app.models import DownloadListing
    from sqlalchemy import and_, or_
    return (db.query(DownloadListing)
              .filter(or_(DownloadListing.status == PUBLIC_STATUS,
                          and_(DownloadListing.status == "unpublished",
                               DownloadListing.moderation_note.like("bot_only_tg_post%"))),
                      DownloadListing.kind == LOCALIZATION_KIND)
              .order_by(DownloadListing.published_at.desc().nullslast(),
                        DownloadListing.id.desc())
              .limit(max(1, int(limit))).all())


def _game_titles(db, rows) -> dict:
    """Each localization's linked game title (the explicit relation the panel writes)."""
    rows = list(rows or [])
    if db is None or not rows:
        return {}
    try:
        from app.services import game_links
        mapped = game_links.game_map(db, rows) or {}
    except Exception:
        log.debug("game link lookup unavailable", exc_info=True)
        return {}
    return {int(key): str((value or {}).get("title") or "") for key, value in mapped.items()}


def _row_haystacks(row, game_title: str = "") -> list[str]:
    haystacks = [str(getattr(row, "title", "") or "")]
    haystacks += [str(tag) for tag in (getattr(row, "tags", None) or [])]
    if game_title:
        haystacks.append(game_title)
    return [item for item in haystacks if item.strip()]


def _published_key(row) -> float:
    when = getattr(row, "published_at", None)
    try:
        return float(when.timestamp()) if when is not None else 0.0
    except Exception:
        return 0.0


def hit_payload(row, game_title: str = "") -> dict:
    return {
        "id": int(getattr(row, "id", 0) or 0),
        "title": str(getattr(row, "title", "") or "").strip(),
        "size": str(getattr(row, "file_size_label", "") or "").strip(),
        "url": listing_url(row),
        "game": game_title,
    }


def _has_query_letters(text) -> bool:
    """True when a query carries a real word: a letter, not only a number or emoji."""
    core = _core_text(normalize(text))
    return any(char.isalpha() or "\u0600" <= char <= "\u06ff" for char in core)


def search_site(db, query, *, limit: int = SITE_LIMIT, rows=None) -> list[dict]:
    """Published localizations whose title, tags or game title match ``query``."""
    needle = normalize(query)
    if not needle or not _has_query_letters(query):
        return []
    pool = list(rows) if rows is not None else localization_rows(db)
    games = _game_titles(db, pool)
    scored = []
    for row in pool:
        title = str(getattr(row, "title", "") or "")
        game = games.get(int(getattr(row, "id", 0)), "") or str(getattr(row, "game", "") or "")
        score = best_score(needle, _row_haystacks(row, game))
        # A page whose own title carries the whole query outranks one that matched a tag.
        if similarity(needle, title) >= 0.9:
            score = max(score, similarity(needle, title))
        if score >= MATCH_THRESHOLD:
            scored.append((round(score, 4), _published_key(row), row))
    scored.sort(key=lambda item: (-item[0], -item[1]))
    return [hit_payload(row, games.get(int(getattr(row, "id", 0)), "") or str(getattr(row, "game", "") or ""))
            for _, _, row in scored[:max(1, int(limit))]]


_BRACKET_TITLE = re.compile(r"⊰\s*(.+?)\s*⊱")


_SKIP_HINT_LINE = re.compile(r"^\s*(?:@[A-Za-z0-9_]+|https?://|t\.me/)\S*\s*$")
# Release 103: the other title shapes the archive channels use.
_FOR_PC_TAIL = re.compile(
    r"\s*(?:برای|واسه|برا|for)\s+(?:pc|ps\d?|x(?:box)?(?:\s*(?:one|series\s*x))?|کامپیوتر|ویندوز"
    r"|موبایل|اندروید|لینوکس|مک)\b.*$",
    re.IGNORECASE,
)
_DOWNLOAD_GAME_LINE = re.compile(
    r"(?:دانلود|دریافت)\s+(?:رایگان\s+)?(?:بازی|فارسی[\s\u200c]*ساز(?:ی|شده)?|ترجمه(?:\s+فارسی)?)"
    r"\s*[:\-–]?\s*(.+)$",
    re.IGNORECASE,
)
_GAME_LINE = re.compile(r"^[\W_]*بازی\s+(?:کاملاً\s+)?(?:فارسی[\s\u200c]*(?:شده|سازی|ساز)\s+)?(.+)$")
_LOCALIZATION_LINE = re.compile(
    r"^[\W_]*(?:فارسی[\s\u200c]*ساز(?:ی|شده)?|ترجمه(?:\s+فارسی)?)\s*[:\-–]?\s*(.+)$",
    re.IGNORECASE,
)
_HINT_NOISE_WORDS = {
    "ربات", "کانال", "ما", "از", "در", "با", "این", "ادامه", "بزنید", "ببینید", "داخل",
    "تو", "توی", "برو", "اینجا", "اینجاست", "کلیک", "کنید", "کن", "شوید", "شو", "بیشتر",
    "مطلب", "پست", "لینک", "دانلود", "کن", "رایگان",
}


def _hint_line(line: str) -> str:
    return line.replace("🎮", " ").replace("—", " ").strip(" _*:-")


def _clean_hint(text: str) -> str:
    value = str(text or "")
    value = value.replace("🎮", " ").replace("—", " ").replace("–", " ")
    value = value.strip(" _*:-،,")
    value = _FOR_PC_TAIL.sub("", value).strip(" _*:-،,")
    value = re.sub(r"^[^0-9A-Za-z\u0600-\u06ff]+", "", value).strip(" _*:-،,")
    return value[:60].strip()


def _is_noise_hint(text: str) -> bool:
    """True for a line that names no game: only filler words, or a sentence about the bot."""
    words = normalize(text).split()
    if not words:
        return True
    if words[0] in _NAME_REJECT_HEADS or words[-1] in _NAME_REJECT_TAILS:
        return True
    return all(word in _EDITION_NOISE or word in _HINT_NOISE_WORDS for word in words)


def _post_game_hint(text: str) -> str:
    """The game of an archive post, from the title shapes the channels use.

    «⁺₊ بازی کاملاً فارسی‌شده ⊰ Angel Engine ⊱» → Angel Engine; «🎮 Hollow Knight» → Hollow
    Knight; «دانلود بازی Hollow Knight برای PC» → Hollow Knight; «فارسی ساز Dark Souls
    Remastered» → Dark Souls Remastered; else the first real line of the post.
    """
    lines = [line.strip() for line in str(text or "").split("\n") if line.strip()]
    for line in lines:
        match = _BRACKET_TITLE.search(line)
        if match:
            cleaned = _clean_hint(match.group(1))
            if cleaned and not _is_noise_hint(cleaned):
                return cleaned
    for line in lines:
        if "🎮" in line:
            cleaned = _clean_hint(_hint_line(line))
            if cleaned and not _is_noise_hint(cleaned):
                return cleaned
    for pattern in (_DOWNLOAD_GAME_LINE, _GAME_LINE, _LOCALIZATION_LINE):
        for line in lines:
            if _BRACKET_TITLE.search(line):
                continue
            match = pattern.search(line)
            if not match:
                continue
            cleaned = _clean_hint(match.group(1))
            if cleaned and _has_query_letters(cleaned) and not _is_noise_hint(cleaned):
                return cleaned
    for line in lines:
        if _SKIP_HINT_LINE.match(line):
            continue
        cleaned = _clean_hint(line)
        if cleaned and _has_query_letters(cleaned) and not _is_noise_hint(cleaned):
            return cleaned
    return ""


def _merge_with_extras(base_posts) -> list:
    """The posts plus the private extra source (the owner's t.me/c post and the extra file)."""
    try:
        merged: list = []
        seen_urls: set[str] = set()
        for post in list(base_posts or []) + list(archive_search.extra_posts() or []):
            if not isinstance(post, dict):
                continue
            url = str(post.get("url") or "")
            key = url or f"{post.get('id')}:{str(post.get('text') or '')[:40]}"
            if key in seen_urls:
                continue
            seen_urls.add(key)
            merged.append(post)
        return merged
    except Exception:
        log.debug("extra archive posts unavailable", exc_info=True)
        return list(base_posts or [])


def archive_posts_with_extras(*, posts=None, fetch=None, now=None, proxy=None,
                              use_index=None) -> tuple[list, str, bool]:
    """``(posts, error, stale)``: the public archive posts plus the private extra source.

    Release 103: with no explicit ``posts``/``fetch`` the persistent index answers first
    (and is built once when empty), so a listing does not refetch every channel page.
    """
    error, stale = "", False
    if posts is not None:
        base_posts = list(posts or [])
    elif use_index is None and fetch is None and not archive_search.index_disabled():
        index = archive_search.load_index()
        if not archive_search.index_posts(index):
            archive_search.refresh_index(index, now=now, proxy=proxy or "", save=True)
        base_posts = archive_search.index_posts(index)
        stale = archive_search.index_stale(index, now=now)
        if not base_posts:
            error = archive_search.index_last_error(index)
    else:
        proxy_value = proxy if proxy is not None else (resolve_proxy() if fetch is None else "")
        cached = archive_search.cached_posts(fetch=fetch, now=now, proxy=proxy_value)
        base_posts = list(cached.get("posts") or [])
        error = cached.get("error") or ""
        stale = bool(cached.get("stale"))
    return _merge_with_extras(base_posts), error, stale

# Release 86: a post whose title line says edit/trailer/video/music/clip is not a
# localization post (the owner saw «🎬ادیت از red dead redemption» for Red Dead).
_EDIT_POST_RE = re.compile(
    r"ادیت|تریلر|ویدیو|موزیک|کلیپ|\b(?:edit|edits|trailer|video|clip|music|montage)\b",
    re.IGNORECASE,
)
_BODY_MATCH_THRESHOLD = 0.78


def _is_edit_post(text) -> bool:
    """True for an edit/trailer/clip post rather than a فارسی‌ساز file post."""
    return bool(_EDIT_POST_RE.search(str(text or "")))


def _dedupe_key(hint: str, url: str) -> str:
    """The same game posted in two channels is one result: key on its canonical name."""
    core = _core_text(_canonical_text(normalize(hint)))
    return compact(core) or str(url or "")


def _archive_search_term(query) -> str:
    """The phrase sent to a channel's own search: the Latin spelling when one is known."""
    base = normalize(query)
    if not base:
        return ""
    canonical = _canonical_text(base)
    core = _core_text(canonical)
    return (core or canonical or base).strip()


def _is_private_post_url(url) -> bool:
    return bool(re.match(r"^https?://t\.me/c/", str(url or "").strip()))


def _post_id_from_url(url) -> int:
    match = re.search(r"/(\d+)(?:[?#].*)?$", str(url or "").strip())
    try:
        return int(match.group(1)) if match else 0
    except (TypeError, ValueError):
        return 0


_DOWNLOAD_HINT = re.compile(
    r"https?://|t\.me/|\.(?:zip|rar|7z|tar\.gz|tar|gz|exe|apk)\b", re.IGNORECASE)


def _post_download_rank(post) -> int:
    """2 for a post with a document/archive file, 1 for a link-only post, else 0."""
    if not isinstance(post, dict):
        return 0
    if post.get("file"):
        return 2
    if post.get("link"):
        return 1
    if post.get("entries") or post.get("list"):
        return 0
    return 1 if _DOWNLOAD_HINT.search(str(post.get("text") or "")) else 0


def _alias_expansions(candidate) -> list[str]:
    """Known Persian spellings of a Latin title («Hollow Knight» → «هالونایت», «هالو نایت»)."""
    core = _core_text(_canonical_text(normalize(candidate)))
    if not core:
        return []
    out: list[str] = []
    for persian, latin in _NAME_ALIASES.items():
        if not _PERSIAN_CHAR.search(persian):
            continue
        target = _core_text(_canonical_text(normalize(latin)))
        # Only an alias for exactly this title: «هالونایت» is Hollow Knight, never
        # Hollow Knight Silksong.
        if target and target == core:
            out.append(persian)
    return out


def _title_match(query, candidates) -> tuple[float, int]:
    """``(score, tier)`` of the best candidate title for ``query``.

    Tier 3 is the same name once case, ی/ک, spacing, edition words and the known Persian
    aliases are folded; tier 2 is the name contained in the title, or every word of it in
    the title (a partial name like «gta» or «دارک سولز»); tier 1 is a fuzzy/phonetic match.
    Ranking sorts by tier first, so an exact title always beats a phonetic lookalike.
    """
    q_core = _core_text(_canonical_text(normalize(query)))
    q_flat = compact(q_core)
    q_words = set(q_core.split())
    best, best_tier = 0.0, 0
    for candidate in candidates or []:
        text = str(candidate or "").strip()
        if not text:
            continue
        score = similarity(query, text)
        if score <= 0:
            continue
        tier = 1
        c_core = _core_text(_canonical_text(normalize(text)))
        c_flat = compact(c_core)
        c_words = set(c_core.split())
        if q_core and c_core:
            if q_core == c_core or (q_flat and q_flat == c_flat):
                tier = 3
            elif (len(q_flat) >= 2 and q_flat in c_flat) or (len(c_flat) >= 2 and c_flat in q_flat):
                tier = 2
            elif q_words and q_words <= c_words:
                tier = 2
            elif c_words and c_words <= q_words:
                tier = 2
        if score > best + 0.005 or (abs(score - best) <= 0.005 and tier > best_tier):
            best, best_tier = score, tier
    return best, best_tier


def _archive_candidate_rows(query, posts):
    """Score archive posts and index-post entries against ``query``."""
    rows: list[dict] = []
    for order, post in enumerate(posts or []):
        if not isinstance(post, dict):
            continue
        url = str(post.get("url") or "")
        post_id = int(post.get("id") or 0)
        if post.get("entries") or post.get("list"):
            # An archive index post (A-Z list of game -> post links): every listed game is
            # its own result pointing at the post the channel linked, not at the list.
            for index, entry in enumerate(post.get("entries") or []):
                game = str((entry or {}).get("game") or "").strip()
                target = str((entry or {}).get("url") or "").strip()
                if not game or not target:
                    continue
                score, tier = _title_match(query, [game, *_alias_expansions(game)])
                if score < MATCH_THRESHOLD:
                    continue
                target_id = _post_id_from_url(target) or post_id
                row_post = {"id": target_id, "url": target, "text": game, "game": game}
                rows.append({"score": round(score, 4), "tier": tier, "post": row_post,
                             "game": game, "url": target, "post_id": target_id,
                             "file_rank": 0, "index": index, "order": order})
            continue
        body = str(post.get("text") or "")
        hint = _post_game_hint(body)
        if not hint:
            continue
        localized = archive_search.has_localization_marker(body)
        if _is_edit_post(body) and not localized:
            continue
        lines = [line.strip() for line in body.split("\n") if line.strip()]
        title_candidates = [hint]
        title_candidates += [line for line in lines if "⊰" in line and line != hint]
        title_candidates += _alias_expansions(hint)
        score, tier = _title_match(query, title_candidates)
        if score < MATCH_THRESHOLD and body and body != hint and not _is_edit_post(hint):
            body_score, body_tier = _title_match(query, [body])
            line_scores = [_title_match(query, [line]) for line in lines if line != hint]
            line_score, line_tier = max(line_scores, key=lambda item: item[0], default=(0.0, 0))
            if line_score > body_score:
                extra_score, extra_tier = line_score, line_tier
            else:
                extra_score, extra_tier = body_score, body_tier
            if extra_score >= _BODY_MATCH_THRESHOLD:
                score, tier = extra_score, extra_tier
        if score >= MATCH_THRESHOLD:
            rows.append({"score": round(score, 4), "tier": tier, "post": post, "game": hint,
                         "url": url, "post_id": post_id,
                         "file_rank": _post_download_rank(post), "index": 0, "order": order})
    return rows


def _select_archive_rows(rows, limit) -> list[dict]:
    """Best rows first: exact title, then contains/word match, then fuzzy; a download wins
    a tie, a public link wins a tie, then the newer post."""
    cap = max(1, min(int(limit), 3))
    ordered = sorted(rows, key=lambda row: (
        -int(row.get("tier") or 1),
        -round(float(row.get("score") or 0.0), 2),
        -int(row.get("file_rank") or 0),
        1 if _is_private_post_url(row.get("url")) else 0,
        -int(row.get("post_id") or 0),
        -int(row.get("index") or 0),
        -int(row.get("order") or 0),
    ))
    selected: list[dict] = []
    seen: set[str] = set()
    for row in ordered:
        if len(selected) >= cap:
            break
        key = _dedupe_key(row["game"], row["url"])
        if key in seen:
            continue
        seen.add(key)
        selected.append(row)
    return selected


def _rank_archive_rows(rows, limit):
    """The selected rows as the reply's post dicts (id, url, game, channel)."""
    return [{"id": row["post_id"], "url": row["url"], "game": row["game"],
             "channel": _archive_channel(row["url"])}
            for row in _select_archive_rows(rows, limit)]


def _has_strong_public(rows) -> bool:
    """True when a public exact/word match was found (no need to refetch right now)."""
    for row in rows or []:
        if _is_private_post_url(row.get("url")):
            continue
        if int(row.get("tier") or 1) >= 2 or float(row.get("score") or 0.0) >= 0.85:
            return True
    return False


def _search_archive_indexed(query, *, limit, now, proxy, index_path, allow_bg,
                            fetch=None) -> dict:
    """Answer from the persistent index; refetch channels only when the index is old or
    holds no good public match, then ask the channels' own ``?q=`` search for an old post."""
    result = {"posts": [], "error": "", "stale": False, "source": "index"}
    stamp = archive_search._now(now)
    index = archive_search.load_index(path=index_path)
    extras = list(archive_search.extra_posts() or [])

    def current_posts():
        return archive_search.index_posts(index) + extras

    def search_now():
        return _select_archive_rows(_archive_candidate_rows(query, current_posts()), limit)

    selected = search_now()
    request_refresh = bool(index.get("refresh_requested"))
    stale = archive_search.index_stale(index, now=stamp)
    if request_refresh or (stale and not _has_strong_public(selected)):
        archive_search.refresh_index(index, now=now, fetch=fetch, force=request_refresh,
                                     proxy=proxy or "", path=index_path, save=True)
        selected = search_now()
        stale = archive_search.index_stale(index, now=stamp)
    has_public = any(not _is_private_post_url(row["url"]) for row in selected)
    # When every channel failed and neither the index nor the extra posts hold anything,
    # there is nobody to ask again.
    unreachable = (not archive_search.index_posts(index) and not extras
                   and bool(archive_search.index_last_error(index)))
    if not has_public and not unreachable:
        term = _archive_search_term(query)
        if term and archive_search.index_should_query(index, term, now=stamp):
            try:
                searched = archive_search.query_posts(term, now=now, fetch=fetch,
                                                      proxy=proxy or "")
            except Exception:
                log.debug("archive query search unavailable", exc_info=True)
                searched = []
            added = archive_search.index_merge_posts(index, searched) if searched else 0
            archive_search.index_mark_search(index, term, now=stamp, found=bool(searched))
            archive_search.save_index(index, path=index_path)
            if added or searched:
                selected = search_now()
    if allow_bg and archive_search.index_stale(index, now=stamp):
        # Answer now from the index; the fresh pages arrive on a worker thread.
        archive_search.refresh_index_in_background(path=index_path, proxy=proxy or "")
    result["posts"] = [{"id": row["post_id"], "url": row["url"], "game": row["game"],
                        "channel": _archive_channel(row["url"])} for row in selected]
    result["stale"] = bool(stale)
    if not selected and not archive_search.index_posts(index):
        result["error"] = archive_search.index_last_error(index)
    return result


def search_archive(query, *, limit: int = ARCHIVE_LIMIT, posts=None, fetch=None, now=None,
                   proxy=None, use_index=None, index_path=None) -> dict:
    """Up to ``limit`` (best 2-3) archive posts whose title or index entry matches ``query``.

    Release 86: edit/trailer/video posts are skipped, the match is scored on the post's
    title line (the «🎮 Game» line or first line), the full body only counts when it is a
    strong match, and results with almost no title similarity are dropped.
    Release 92: results are ranked by score, weak hits are dropped, duplicates of the same
    game across the archive channels are collapsed into one, and each result carries its
    channel username.
    Release 99: an archive index post (an A-Z list of game links) is searched through its
    entries, public posts outrank private t.me/c links on a tie, and when the latest
    preview pages have no public match the channels' own search (``?q=``) is asked so old
    posts are found too.
    Release 103: reads the persistent index first (the file under data/, or ``index_path``),
    refetches a channel page only when it is older than ``INDEX_TTL``, ranks an exact title
    above a contained/word match above a phonetic one, prefers a post that carries the file
    or a download link, and merges ``?q=`` results into the index for the next search.
    """
    result = {"posts": [], "error": "", "stale": False, "source": ""}
    if not normalize(query) or not _has_query_letters(query):
        return result
    _explicit_index_flag = use_index is not None
    if use_index is None:
        use_index = posts is None and fetch is None and not archive_search.index_disabled()
    if use_index:
        return _search_archive_indexed(
            query, limit=limit, now=now, proxy=proxy, index_path=index_path, fetch=fetch,
            allow_bg=(posts is None and fetch is None and not _explicit_index_flag))
    base_posts, error, stale = archive_posts_with_extras(
        posts=posts, fetch=fetch, now=now, proxy=proxy, use_index=False)
    result["error"] = error
    result["stale"] = stale
    result["source"] = "live"
    rows = _archive_candidate_rows(query, base_posts)
    ranked = _rank_archive_rows(rows, limit)
    has_public = any(not _is_private_post_url(item["url"]) for item in ranked)
    if not has_public and posts is None and not (error and not base_posts):
        term = _archive_search_term(query)
        proxy_value = proxy if proxy is not None else (resolve_proxy() if fetch is None else "")
        try:
            searched = archive_search.query_posts(term, now=now, fetch=fetch,
                                                  proxy=proxy_value)
        except Exception:
            log.debug("archive query search unavailable", exc_info=True)
            searched = []
        if searched:
            known = {str((post or {}).get("url") or "") for post in base_posts
                     if isinstance(post, dict)}
            merged = list(base_posts) + [
                post for post in searched
                if str((post or {}).get("url") or "") not in known]
            ranked = _rank_archive_rows(_archive_candidate_rows(query, merged), limit)
            if ranked:
                # The channel search answered what the latest preview pages could not,
                # so the archive is reachable and the "unavailable" line would be wrong.
                result["error"] = ""
                result["stale"] = False
    result["posts"] = ranked
    return result

# --- replies ---------------------------------------------------------------------------

WELCOME_FA = "\n".join([
    f"سلام! من «{BOT_NAME_FA}» هستم، ربات {SITE_NAME_FA}.",
    "",
    "فارسی‌ساز بازی‌ها رو برات پیدا می‌کنم:",
    "/rit — فهرست فارسی‌سازهای سایت",
    "/rit نام بازی — فایل فارسی‌ساز رو می‌فرسته؛ اگه نبود، لینک سایت و آرشیو " + ARCHIVE_NAME_FA,
    "",
    f"سایت: {site_base_url()}",
])

HELP_FA = "\n".join([
    f"کار {BOT_NAME_FA} فقط فارسی‌ساز پیدا کردنه:",
    "/rit — فهرست فارسی‌سازهای منتشرشده در سایت",
    "/rit نام بازی — هم در سایت می‌گرده هم در آرشیو " + ARCHIVE_NAME_FA,
    "",
    f"در گروه هم اگه کسی فارسی‌ساز یه بازی رو خواست، خودم جواب می‌دم. {site_base_url()}",
])

PRIVATE_HINT_FA = "\n".join([
    "برای فهرست فارسی‌سازها /rit رو بزن،",
    "یا بنویس «/rit نام بازی» تا هم در سایت بگردم هم در آرشیو " + ARCHIVE_NAME_FA + ".",
])

NO_LISTINGS_FA = "هنوز فارسی‌سازی در سایت منتشر نشده. به‌زودی اضافه می‌شود."
SIZE_PLACEHOLDER = "—"


def _short(text: str, limit: int) -> str:
    text = str(text or "").strip()
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def format_localization_list(rows, *, base_url: str = "") -> str:
    """«عنوان — حجم — لینک صفحه», one per line; a row with no size keeps two parts."""
    rows = list(rows or [])
    if not rows:
        return NO_LISTINGS_FA
    base = (base_url or site_base_url()).rstrip("/")
    lines = [f"فهرست فارسی‌سازهای {SITE_NAME_FA} ({fa_digits(len(rows))} مورد)", ""]
    for row in rows:
        title = _short(str(getattr(row, "title", "") or "").strip() or "بدون عنوان", 90)
        size = fa_digits(str(getattr(row, "file_size_label", "") or "").strip())
        parts = [title] + ([size] if size else []) + [base + listing_path(row)]
        lines.append("• " + " — ".join(parts))
    return "\n".join(lines)


# Release 91: the reply lists plain placeholders («جای یک», «جای دو» …) as links,
# never the post title or text.
PLACEHOLDER_WORDS = ("یک", "دو", "سه", "چهار", "پنج", "شش", "هفت", "هشت", "نه", "ده")


def _placeholder(index: int) -> str:
    if index < len(PLACEHOLDER_WORDS):
        return "جای " + PLACEHOLDER_WORDS[index]
    return "جای " + fa_digits(str(index + 1))


def _placeholder_line(index: int, url) -> str:
    return f"• [{_placeholder(index)}]({url})"


def _archive_placeholder_line(index: int, url) -> str:
    """Release 96 (owner): «جای یک» placeholder, then the post URL alone on its own line.

    Telegram builds its web preview card from a plain URL in the text, so the post link is
    not wrapped in a markdown link; the placeholder format stays the same.
    """
    return f"• {_placeholder(index)}\n{url}"


def _archive_channel(username_url) -> str:
    """The public channel username of a t.me post link, empty for a private t.me/c link."""
    match = re.match(r"^https?://t\.me/(?!c/)([A-Za-z0-9_]+)/\d+", str(username_url or "").strip())
    return match.group(1) if match else ""


def _archive_source_name(url) -> str:
    """The section name of an archive post, from its channel link."""
    channel = _archive_channel(url)
    if channel:
        if channel.lower() == "archatech_farsisaz":
            return "Archatech"
        if channel.lower() == "nexusgamesir":
            return "Nexus Games"
        if channel.lower() == "ritro_peak":
            return "Ritro Peak"
        return channel
    return "Archatech"


def _archive_source_label(url) -> str:
    """The section label with the channel's @username, e.g. «Archatech (@Archatech_farsisaz)».

    Release 92: every archive group shows which Telegram channel its posts come from. A
    private t.me/c link belongs to the owner's Archatech archive, so it gets Archatech too.
    """
    name = _archive_source_name(url)
    username = _archive_channel(url)
    if not username:
        username = "Archatech_farsisaz" if name == "Archatech" else name
    return f"{name} (@{username})"


def _site_lines(hits) -> list[str]:
    base = site_base_url().rstrip("/")
    lines = []
    for index, hit in enumerate(hits):
        url = str(hit.get("url") or "").strip()
        if url and not url.startswith(("http://", "https://")):
            url = base + (url if url.startswith("/") else "/" + url)
        lines.append(_placeholder_line(index, url or base))
    return lines


# Release 94 (owner): in a group, the source of that same group comes first.
GROUP_SOURCE_FIRST = {
    "farsisazgap": ("nexusgamesir",),
    "archatechgp": ("archatech",),
}


def _archive_sections(posts, prefer=None) -> list[str]:
    """Archive results grouped by channel, each channel a «Name (@username):» section."""
    groups: dict[str, list[str]] = {}
    for post in posts:
        label = _archive_source_label(post.get("url"))
        groups.setdefault(label, []).append(str(post.get("url") or ""))
    keys = GROUP_SOURCE_FIRST.get(str(prefer or "").strip().lower().lstrip("@"), ())

    def _order(item):
        label = item[0].lower()
        return 0 if any(key in label for key in keys) else 1

    lines: list[str] = []
    for label, urls in sorted(groups.items(), key=_order):
        lines.append(f"{label}:")
        lines += [_archive_placeholder_line(index, url) for index, url in enumerate(urls)]
    return lines


_PUBLIC_POST_URL = re.compile(
    r"https?://t\.me/(?!c/)[A-Za-z][A-Za-z0-9_]{2,64}/\d+(?:[?&#]\S*)?")


def _preview_url_from_body(body, site_hits=()) -> str:
    """The one link Telegram should preview: the first public post link in the reply text.

    The reply lists archive posts grouped by channel (and, in a group, the group's own
    source first), so the first *rendered* public t.me post link is the post the reader sees
    first. A private t.me/c/... link cannot be previewed and is skipped. When the reply has
    no archive post but has a site result, the first listing page is previewed instead.
    """
    match = _PUBLIC_POST_URL.search(str(body or ""))
    if match:
        return match.group(0)
    for hit in site_hits or ():
        url = str((hit or {}).get("url") or "").strip()
        if url.startswith(("http://", "https://")):
            return url
    return ""


# Release 92 (owner's wording): the top line is a link titled «بات فارسی ساز یاب» that opens
# the bot's own explanation page on the site (release 93).
SEARCH_CHANNEL_USERNAME = "@Ritro_peak"
SEARCH_CHANNEL_URL = "https://ritrohub.ir/bot"
SEARCH_HEADER = f"[بات فارسی ساز یاب]({SEARCH_CHANNEL_URL})"
# Release 92: one ad line at the top of every reply the bot sends in a private chat.
PRIVATE_AD_FA = "📢 تبلیغ: فارسی‌سازهای بیشتر در {site}"
def private_ad_line() -> str:
    return PRIVATE_AD_FA.format(site=site_base_url())


def private_reply(body: str, *, in_group: bool) -> str:
    """Add the private-chat ad line on top; group replies stay without it."""
    if in_group or not str(body or "").strip():
        return body
    return private_ad_line() + "\n" + str(body)
SEARCH_INTRO = "چند تا جا پیدا کردم ببین کدوم به کارت میاد:"
ARCHIVE_SECTION = "Archatech:"
SITE_SECTION = "RitroHub:"
SEARCH_FOOTER = "🍗 چیز دیگه ای میخوای ؟"


def _answer_sections(site_hits, archive_posts, *, archive_error: str = "", prefer=None) -> list[str]:
    """The release 91 answer body: archive channels first, then the site, then the ask-back."""
    lines = [SEARCH_HEADER, "", SEARCH_INTRO]
    if archive_posts:
        lines += _archive_sections(archive_posts, prefer=prefer)
    if site_hits:
        lines.append(SITE_SECTION)
        lines += _site_lines(site_hits)
    if not archive_posts and not site_hits:
        lines.append("چیزی پیدا نشد.")
    if archive_error:
        lines.append(f"آرشیو {ARCHIVE_NAME_FA} الان در دسترس نیست.")
    lines += ["", SEARCH_FOOTER]
    return lines


def format_search_reply(db, query, *, fetch=None, now=None, posts=None, hits=None,
                        archive=None) -> str:
    """The answer to «/rit <game>» in the release 85 format."""
    query = str(query or "").strip()
    hits = search_site(db, query) if hits is None else hits
    if archive is None:
        archive = search_archive(query, fetch=fetch, now=now, posts=posts)
    lines = _answer_sections(hits, archive["posts"], archive_error=archive.get("error") or "")
    if not hits and not archive["posts"]:
        lines.insert(len(lines) - 2, "اسم بازی رو انگلیسی یا کامل‌تر بنویس؛ مثلاً /rit Red Dead Redemption 2")
    return "\n".join(line for line in lines if line is not None)


def format_group_answer(game, site_hits, archive_posts, *, archive_error: str = "", prefer=None) -> str:
    """The reply under a group question in the release 85 format."""
    del game  # the format no longer echoes the game name
    lines = _answer_sections(site_hits, archive_posts, archive_error=archive_error, prefer=prefer)
    return "\n".join(lines)


def group_answer(db, game, *, fetch=None, now=None, posts=None) -> str:
    site_hits = search_site(db, game, limit=GROUP_SITE_LIMIT)
    archive = search_archive(game, limit=GROUP_ARCHIVE_LIMIT, fetch=fetch, now=now, posts=posts)
    return format_group_answer(game, site_hits, archive["posts"], archive_error=archive.get("error") or "")


def format_command_overview(db, *, fetch=None, now=None, posts=None) -> str:
    """Bare /rit: site listings, the Telegram library and the archive, in one answer."""
    rows = localization_rows(db, LIST_LIMIT)
    lines = [format_localization_list(rows)]
    entries = library_entries()
    if entries:
        lines += ["", "در کتابخانه تلگرام:"]
        shown = 0
        for entry in reversed(entries):
            if shown >= LIST_LIMIT:
                break
            title = str(entry.get("file_name") or "").strip()
            if not title:
                names = entry.get("names") or []
                title = str(names[0]).strip() if names else "فایل"
            lines.append("• " + _short(title, 90))
            shown += 1
    archive_list, archive_error, _ = archive_posts_with_extras(
        posts=posts, fetch=fetch, now=now)
    if archive_list:
        lines += ["", f"در آرشیو {ARCHIVE_NAME_FA}:"]
        shown = 0
        for post in reversed(archive_list):
            if shown >= LIST_LIMIT:
                break
            label = _short(_post_game_hint(post.get("text") or "") or "پست آرشیو", 70)
            lines.append(f"• {label} — {post.get('url')}")
            shown += 1
    if archive_error:
        if archive_list:
            lines.append("")
        lines.append(f"آرشیو {ARCHIVE_NAME_FA} الان در دسترس نیست.")
    return "\n".join(lines)


# --- the Telegram library chat (a channel that holds the فارسی‌ساز files) ----------------

# The owner keeps the files on Telegram itself: a library channel (a private channel where
# the bot is an admin) gets one message per فارسی‌ساز, and the bot posts nothing there. No
# database table and no file on the site: the bot sees each file as a ``channel_post``
# update, keeps its file_id, filename and caption in memory, and saves a small JSON index
# in the app's data folder so a restart remembers the messages it has already seen.
LIBRARY_ENV = "RIT_BOT_LIBRARY_CHAT"
LIBRARY_FILE_ENV = "RIT_BOT_LIBRARY_FILE"
LIBRARY_LIMIT = 2000
LIBRARY_NAME_LIMIT = 160

library_lock = threading.Lock()
_library: list[dict] = []
_library_loaded = False

_LIBRARY_NOISE = re.compile(
    r"(?i)(فارسی\s*ساز|فارسی\s*سازی|فارسیساز|پارسی\s*ساز|persian|farsi|localization|"
    r"subtitle|زیرنویس|ترجمه|\bmod\b|\bv?\d+(\.\d+)*\b|\.(zip|rar|7z|exe|apk|ipa|xapk|tar|gz)$)"
)
_GAME_ALIASES = {}


def library_chat_id() -> str:
    """The library channel the owner configured (empty: the feature is off)."""
    return _env(LIBRARY_ENV)


def library_path():
    """The small JSON index under the app data folder."""
    explicit = _env(LIBRARY_FILE_ENV)
    if explicit:
        return pathlib.Path(explicit)
    root = pathlib.Path(os.getenv("FRONTEND_DIR") or "/app/site")
    return root / "data" / "rit_bot_library.json"


def _same_chat(a, b) -> bool:
    left, right = str(a or "").strip(), str(b or "").strip()
    if not left or not right:
        return False
    if left == right:
        return True
    return left.lstrip("@").lower() == right.lstrip("@").lower()


def _clean_game_name(text) -> str:
    value = normalize(text)
    value = _LIBRARY_NOISE.sub(" ", value)
    value = re.sub(r"\s+", " ", value).strip(" -_.،,")
    return value[:80]


def library_entry_names(file_name: str, caption: str) -> list[str]:
    """The names a library file answers to: its filename stem and the caption lines."""
    stem = pathlib.Path(str(file_name or "").replace("\\", "/")).name
    stem = re.sub(r"\.(zip|rar|7z|exe|apk|ipa|xapk|tar\.gz|tar|gz)$", "", stem, flags=re.I)
    names: list[str] = []
    for raw in [stem] + [line for line in str(caption or "").split("\n")[:3]]:
        candidate = str(raw or "").strip()
        if not candidate:
            continue
        for value in (candidate, _clean_game_name(candidate)):
            value = value.strip()[:LIBRARY_NAME_LIMIT]
            if value and value.lower() not in {item.lower() for item in names}:
                names.append(value)
    return names


def _document_of(message: dict) -> dict:
    # Release 85: only a real document/attachment is a library file; video, audio, animation
    # and photo messages are not indexed.
    item = (message or {}).get("document")
    if isinstance(item, dict) and str(item.get("file_id") or "").strip():
        return item
    return {}


def library_add(message: dict, *, chat_id=None) -> dict | None:
    """Remember one library post (file_id, name and caption); returns the new entry or None."""
    if not isinstance(message, dict):
        return None
    chat = message.get("chat") or {}
    source_chat = chat_id if chat_id is not None else chat.get("id")
    document = _document_of(message)
    file_id = str(document.get("file_id") or "").strip()
    if not file_id:
        return None
    caption = str(message.get("caption") or "").strip()[:1000]
    file_name = str(document.get("file_name") or "").strip()[:200]
    names = library_entry_names(file_name, caption)
    if not names:
        return None
    entry = {
        "file_id": file_id,
        "file_name": file_name,
        "caption": caption,
        "names": names,
        "chat_id": source_chat,
        "message_id": message.get("message_id"),
        "kind": str(document.get("mime_type") or ""),
        "added_at": int(time.time()),
    }
    with library_lock:
        existing = {item.get("file_id") for item in _library}
        if file_id in existing:
            _library[:] = [entry if item.get("file_id") == file_id else item for item in _library]
        else:
            _library.append(entry)
            while len(_library) > LIBRARY_LIMIT:
                _library.pop(0)
    _save_library()
    return entry


def library_count() -> int:
    with library_lock:
        return len(_library)


def library_entries() -> list[dict]:
    with library_lock:
        return [dict(item) for item in _library]


def _save_library() -> bool:
    target = library_path()
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with library_lock:
            payload = {"version": 1, "updated_at": int(time.time()), "items": list(_library)}
        tmp = target.with_name(target.name + ".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        tmp.replace(target)
        return True
    except Exception:
        log.debug("rit bot library file could not be written", exc_info=True)
        return False


def load_library(*, force: bool = False) -> int:
    """Read the saved index from disk once (or again on /rit reload)."""
    global _library_loaded
    if _library_loaded and not force:
        return library_count()
    target = library_path()
    items: list[dict] = []
    try:
        if target.exists():
            raw = json.loads(target.read_text(encoding="utf-8"))
            loaded = raw.get("items") if isinstance(raw, dict) else raw
            for item in loaded or []:
                if isinstance(item, dict) and str(item.get("file_id") or "").strip():
                    names = [str(name) for name in (item.get("names") or []) if str(name).strip()]
                    if not names:
                        names = library_entry_names(item.get("file_name") or "", item.get("caption") or "")
                    if not names:
                        continue
                    items.append({
                        "file_id": str(item.get("file_id") or "").strip(),
                        "file_name": str(item.get("file_name") or "")[:200],
                        "caption": str(item.get("caption") or "")[:1000],
                        "names": names[:20],
                        "chat_id": item.get("chat_id"),
                        "message_id": item.get("message_id"),
                        "kind": str(item.get("kind") or ""),
                        "added_at": int(item.get("added_at") or 0),
                    })
    except Exception:
        log.debug("rit bot library file could not be read", exc_info=True)
        items = []
    with library_lock:
        if items or not _library:
            _library[:] = items[:LIBRARY_LIMIT]
        _library_loaded = True
        return len(_library)


def match_library_file(query, *, entries=None) -> dict | None:
    """The best library file for a game query, or None when nothing is close enough."""
    needle = normalize(query)
    if not needle:
        return None
    pool = list(entries) if entries is not None else library_entries()
    best_entry, best_key = None, None
    for entry in pool:
        if not str(entry.get("file_id") or "").strip():
            continue
        score = best_score(needle, list(entry.get("names") or []))
        if score < MATCH_THRESHOLD:
            continue
        key = (round(score, 4), -int(entry.get("added_at") or 0))
        if best_key is None or key > best_key:
            best_key, best_entry = key, entry
    return best_entry


def library_is_from(message: dict) -> bool:
    """True when this message is a post of the configured library channel."""
    wanted = library_chat_id()
    if not wanted:
        return False
    chat = (message or {}).get("chat") or {}
    sender = (message or {}).get("sender_chat") or {}
    candidates = [chat.get("id"), chat.get("username"), sender.get("id"), sender.get("username")]
    return any(_same_chat(wanted, value) for value in candidates if value not in (None, ""))


def library_sent_text(game, entry) -> str:
    """The one-line caption beside a file sent from the library."""
    caption = str((entry or {}).get("caption") or "").strip()
    first = caption.split("\n")[0].strip() if caption else ""
    title = _short(first or str((entry or {}).get("file_name") or "") or game, 90)
    return f"فارسی‌ساز «{_short(game, 60)}»: {title}"


def send_library_file(api, entry, chat_id, *, reply_to=None, caption: str = "") -> dict:
    """Send one library file into a chat: by its file_id, or copied from the library message.

    ``copyMessage`` keeps the original document without quoting «forwarded from» and lets the
    caption be replaced; ``sendDocument`` with the cached file_id is the fallback (a file_id
    from a bot's own chat works in every chat that bot is in). Never raises.
    """
    result = {"sent": False, "source": "library", "file_id": "", "error": ""}
    if api is None or not isinstance(entry, dict):
        return result
    file_id = str(entry.get("file_id") or "").strip()
    result["file_id"] = file_id
    if not file_id:
        result["error"] = "file_id_empty"
        return result
    line = caption or library_sent_text("", entry)
    if hasattr(api, "copy_message") and entry.get("message_id") is not None and entry.get("chat_id") not in (None, ""):
        outcome = api.copy_message(chat_id, entry.get("chat_id"), entry.get("message_id"),
                                   caption=line, reply_to=reply_to)
        if outcome.get("ok"):
            result["sent"] = True
            return result
        result["error"] = str(outcome.get("error") or "")
    if hasattr(api, "send_document"):
        outcome = api.send_document(chat_id, file_id, caption=line, reply_to=reply_to)
        result["sent"] = bool(outcome.get("ok"))
        result["error"] = "" if result["sent"] else str(outcome.get("error") or result["error"] or "")
    if not result["sent"]:
        log.warning("rit bot could not send library file %s: %s", file_id[:24], result["error"])
    return result


def deliver_file(api, db, chat_id, game, site_hits, *, reply_to=None) -> dict:
    """The file for a question: the Telegram library first, then a site listing's own link.

    Returns ``{"sent", "source", "error", ...}``; ``source`` is ``library``, ``site`` or
    empty. The caller keeps the site/archive links as the text answer either way.
    """
    entry = match_library_file(game)
    if entry is not None:
        sent = send_library_file(api, entry, chat_id, reply_to=reply_to)
        if sent.get("sent"):
            return sent
    if site_hits:
        site_sent = send_listing_file(api, db, chat_id, site_hits, reply_to=reply_to,
                                      caption=file_caption(site_hits[0], game))
        if site_sent.get("sent"):
            return {"sent": True, "source": "site", "error": ""}
        return {"sent": False, "source": "", "error": site_sent.get("error") or ""}
    return {"sent": False, "source": "", "error": ""}


# --- syncing with the site server (release 103) ----------------------------------------

# The owner moves the bot to a server outside Iran. That host has no database, so the bot
# trades data with this site on a schedule: it pushes the archive posts it collected and
# the Telegram file library it indexed, and it pulls the site's archive index, the merged
# file library and the published فارسی‌ساز listings. The endpoint is ``POST /api/bot/sync``
# (``app.api.bot_sync``); the key is the one the owner generated in the panel.
#
# Environment on the bot host:
#   RIT_SYNC_URL       full endpoint, e.g. https://ritrohub.ir/api/bot/sync
#   RIT_SYNC_KEY       the sync key from the owner panel
#   RIT_SYNC_INTERVAL  seconds between syncs (default 300, minimum 30)
#   RIT_SYNC_LISTINGS_FILE  optional path for the listings cache (default: beside the library file)

SYNC_URL_ENV = "RIT_SYNC_URL"
SYNC_KEY_ENV = "RIT_SYNC_KEY"
SYNC_INTERVAL_ENV = "RIT_SYNC_INTERVAL"
SYNC_LISTINGS_FILE_ENV = "RIT_SYNC_LISTINGS_FILE"
SYNC_INTERVAL_DEFAULT = 300
SYNC_MIN_INTERVAL = 30
SYNC_TIMEOUT = 25
SYNC_PUSH_POSTS_LIMIT = 5000
SYNC_PUSH_LIBRARY_LIMIT = 2000
SYNC_LISTINGS_LIMIT = 500

_synced_lock = threading.Lock()
_synced_listings: list[dict] = []
_synced_listings_loaded = False


class SyncedListing(dict):
    """A listing sent by the site on sync, read with attribute access like a row."""

    def __getattr__(self, name):
        return self.get(name)


def sync_url() -> str:
    return _env(SYNC_URL_ENV)


def sync_key() -> str:
    return _env(SYNC_KEY_ENV)


def sync_enabled() -> bool:
    """True only when both the endpoint and the key are in the environment."""
    return bool(sync_url() and sync_key())


def sync_interval() -> int:
    raw = _env(SYNC_INTERVAL_ENV)
    try:
        value = int(raw) if raw else SYNC_INTERVAL_DEFAULT
    except ValueError:
        value = SYNC_INTERVAL_DEFAULT
    return max(SYNC_MIN_INTERVAL, value)


def sync_listings_path():
    explicit = _env(SYNC_LISTINGS_FILE_ENV)
    if explicit:
        return pathlib.Path(explicit)
    return library_path().with_name("rit_bot_site_library.json")


def _save_synced_listings(items) -> bool:
    global _synced_listings_loaded
    clean = []
    for item in items or []:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "").strip()
        if not title:
            continue
        clean.append({key: item.get(key) for key in
                      ("id", "title", "tags", "game", "size", "url", "kind")})
        if len(clean) >= SYNC_LISTINGS_LIMIT:
            break
    target = sync_listings_path()
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = {"version": 1, "updated_at": int(time.time()), "items": clean}
        tmp = target.with_name(target.name + ".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        tmp.replace(target)
    except Exception:
        log.debug("rit bot synced listings file could not be written", exc_info=True)
        return False
    with _synced_lock:
        _synced_listings[:] = clean
        _synced_listings_loaded = True
    return True


def synced_listings(*, force: bool = False) -> list[dict]:
    """The listings the site last sent, read from the cache file once."""
    global _synced_listings_loaded
    with _synced_lock:
        if _synced_listings_loaded and not force:
            return [dict(item) for item in _synced_listings]
    items: list[dict] = []
    try:
        target = sync_listings_path()
        if target.exists():
            raw = json.loads(target.read_text(encoding="utf-8"))
            loaded = raw.get("items") if isinstance(raw, dict) else raw
            items = [dict(item) for item in (loaded or []) if isinstance(item, dict)]
    except Exception:
        log.debug("rit bot synced listings file could not be read", exc_info=True)
        items = []
    with _synced_lock:
        _synced_listings[:] = items[:SYNC_LISTINGS_LIMIT]
        _synced_listings_loaded = True
        return [dict(item) for item in _synced_listings]


def synced_listing_rows(limit: int = SEARCH_WINDOW) -> list["SyncedListing"]:
    """The cached listings as row-like objects, newest first as the site sent them."""
    out = []
    for item in synced_listings():
        row = SyncedListing(item)
        row.setdefault("kind", "localization")
        row.setdefault("tags", [])
        row.setdefault("file_size_label", row.get("size") or "")
        out.append(row)
        if len(out) >= max(1, int(limit)):
            break
    return out


def build_sync_payload(*, archive_posts=None, library_items=None, since=0) -> dict:
    """The body of one sync call: what this bot has to offer the site."""
    posts = archive_search.index_posts() if archive_posts is None else list(archive_posts)
    items = library_entries() if library_items is None else list(library_items)
    return {
        "bot": "rit",
        "since": float(since or 0.0),
        "archive": [post for post in posts[:SYNC_PUSH_POSTS_LIMIT] if isinstance(post, dict)],
        "library": [item for item in items[:SYNC_PUSH_LIBRARY_LIMIT] if isinstance(item, dict)],
    }


def _merge_into_library(pool: list, incoming, limit: int) -> int:
    """Merge incoming entries into ``pool`` by file_id; newer added_at wins. Returns changes."""
    by_id: dict = {}
    order: list = []
    for item in pool:
        if isinstance(item, dict) and str(item.get("file_id") or "").strip():
            if item["file_id"] not in by_id:
                order.append(item["file_id"])
            by_id[item["file_id"]] = item
    changed = 0
    for item in incoming or []:
        if not isinstance(item, dict):
            continue
        file_id = str(item.get("file_id") or "").strip()
        if not file_id:
            continue
        names = [str(name).strip() for name in (item.get("names") or []) if str(name).strip()]
        if not names:
            names = library_entry_names(item.get("file_name") or "", item.get("caption") or "")
        if not names:
            continue
        entry = {
            "file_id": file_id,
            "file_name": str(item.get("file_name") or "")[:200],
            "caption": str(item.get("caption") or "")[:1000],
            "names": names[:20],
            "chat_id": item.get("chat_id"),
            "message_id": item.get("message_id"),
            "kind": str(item.get("kind") or ""),
            "added_at": int(item.get("added_at") or 0),
        }
        old = by_id.get(file_id)
        if old is None:
            order.append(file_id)
            by_id[file_id] = entry
            changed += 1
        elif entry["added_at"] >= int(old.get("added_at") or 0) and entry != old:
            by_id[file_id] = entry
            changed += 1
    if changed:
        merged = [by_id[key] for key in order]
        merged.sort(key=lambda item: int(item.get("added_at") or 0))
        if len(merged) > max(1, int(limit)):
            merged = merged[-max(1, int(limit)):]
        pool[:] = merged
    return changed


def merge_library_entries(incoming, *, target=None) -> int:
    """Fold library entries from a sync answer into the bot's library (and save it)."""
    if target is not None:
        return _merge_into_library(target, incoming, LIBRARY_LIMIT)
    with library_lock:
        changed = _merge_into_library(_library, incoming, LIBRARY_LIMIT)
    if changed:
        _save_library()
    return changed


def apply_sync_response(data, *, path=None) -> dict:
    """Apply one sync answer from the site: archive index, file library, listings cache."""
    summary = {"archive": 0, "library": 0, "listings": 0}
    if not isinstance(data, dict):
        return summary
    archive = data.get("archive")
    if isinstance(archive, dict) and isinstance(archive.get("channels"), dict):
        index = archive_search.load_index(path=path)
        merged = 0
        for name, entry in archive["channels"].items():
            posts = entry.get("posts") if isinstance(entry, dict) else None
            if name and isinstance(posts, list) and posts:
                archive_search.index_merge(index, str(name), posts)
                merged += len(posts)
        stamp = float(archive.get("updated_at") or 0.0)
        if stamp > float(index.get("updated_at") or 0.0):
            index["updated_at"] = stamp
        if merged:
            archive_search.save_index(index, path=path)
        summary["archive"] = merged
    library = data.get("library")
    incoming = library.get("items") if isinstance(library, dict) else (library or [])
    if isinstance(incoming, list) and incoming:
        summary["library"] = merge_library_entries(incoming)
    listings = data.get("listings")
    if isinstance(listings, list):
        if _save_synced_listings(listings):
            summary["listings"] = len(synced_listings())
    return summary


def _redact(text, secret: str) -> str:
    out = str(text or "")
    if secret:
        out = out.replace(secret, "***")
    return out[:300]


def sync_with_site(*, url: str | None = None, key: str | None = None, payload=None,
                   timeout: int = SYNC_TIMEOUT, opener=None) -> dict:
    """One sync round-trip with the site server; never raises.

    Sends ``build_sync_payload()`` (unless ``payload`` is given) as JSON with
    ``Authorization: Bearer <key>`` and applies the answer through ``apply_sync_response``.
    Returns ``{"ok", "error", "archive", "library", "listings", "server_time"}``.
    """
    target = str(url if url is not None else sync_url()).strip()
    secret = str(key if key is not None else sync_key()).strip()
    result = {"ok": False, "error": "", "archive": 0, "library": 0, "listings": 0,
              "server_time": 0.0}
    if not target or not secret:
        result["error"] = "همگام‌سازی تنظیم نشده: RIT_SYNC_URL یا RIT_SYNC_KEY خالی است."
        return result
    body = payload if isinstance(payload, dict) else build_sync_payload()
    data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    request = url_request.Request(target, data=data, method="POST", headers={
        "Content-Type": "application/json; charset=utf-8",
        "Authorization": f"Bearer {secret}",
        "User-Agent": "RitroBot/1.0",
    })
    try:
        client = opener or url_request.build_opener()
        with client.open(request, timeout=int(timeout)) as response:
            raw = response.read().decode("utf-8", errors="replace")
    except url_error.HTTPError as exc:
        detail = ""
        try:
            answer = json.loads(exc.read().decode("utf-8", errors="replace"))
            detail = str(answer.get("detail") or answer.get("error") or "")
        except Exception:
            detail = ""
        result["error"] = _redact(detail or f"HTTP {exc.code}", secret)
        return result
    except Exception as exc:
        reason = getattr(exc, "reason", exc)
        result["error"] = _redact(f"اتصال به سرور سایت برقرار نشد: {reason}", secret)
        return result
    try:
        answer = json.loads(raw)
    except ValueError:
        result["error"] = "پاسخ سرور سایت خوانده نشد."
        return result
    if not isinstance(answer, dict) or not answer.get("ok"):
        detail = answer.get("error") if isinstance(answer, dict) else ""
        result["error"] = _redact(detail or "سرور سایت درخواست را رد کرد.", secret)
        return result
    applied = apply_sync_response(answer)
    result.update(applied)
    result["ok"] = True
    result["server_time"] = float(answer.get("server_time") or 0.0)
    return result


def start_sync_thread(stop_event: threading.Event, *, logger=None,
                      api_opener=None) -> threading.Thread | None:
    """Start the scheduled sync thread when RIT_SYNC_URL and RIT_SYNC_KEY are set."""
    if not sync_enabled():
        return None
    log_ = logger or log

    def _loop():
        interval = sync_interval()
        while not stop_event.is_set():
            try:
                report = sync_with_site(opener=api_opener)
                with _state_lock:
                    if report.get("ok"):
                        _health_state["last_sync_at"] = time.time()
                        _health_state["last_sync_error"] = ""
                        _health_state["sync_ok"] = int(_health_state.get("sync_ok") or 0) + 1
                    else:
                        _health_state["last_sync_error"] = str(report.get("error") or "")[:300]
                if report.get("ok"):
                    log_.info("rit bot sync ok: archive=%s library=%s listings=%s",
                              report.get("archive"), report.get("library"),
                              report.get("listings"))
                else:
                    log_.warning("rit bot sync failed: %s", report.get("error"))
            except Exception:
                log_.exception("rit bot sync crashed")
            if stop_event.wait(interval):
                break

    thread = threading.Thread(target=_loop, name="rit-bot-sync", daemon=True)
    try:
        thread.start()
    except Exception:
        log_.exception("rit bot sync thread could not start")
        return None
    return thread


# --- one reply per chat, one per message -------------------------------------------------

_cooldown_lock = threading.Lock()
_last_reply_at: dict = {}
_answered: deque = deque(maxlen=800)


def allow_reply(chat_id, message_id, *, now=None, cooldown: float = REPLY_COOLDOWN) -> bool:
    """True once per message id and at most once per chat per ``cooldown`` seconds."""
    stamp = float(time.time() if now is None else now)
    key = f"{chat_id}:{message_id}"
    with _cooldown_lock:
        if key in _answered:
            return False
        previous = _last_reply_at.get(chat_id)
        if previous is not None and stamp - previous < cooldown:
            return False
        _answered.append(key)
        _last_reply_at[chat_id] = stamp
        return True


def reset_state() -> None:
    """Forget the cooldown and the answered ids (tests, and a fresh start)."""
    with _cooldown_lock:
        _last_reply_at.clear()
        _answered.clear()
    with _file_lock:
        _file_ids.clear()
    with _SPAM_LOCK:
        _SPAM_STATE.clear()


# --- sending the file itself (no storage: a file_id or the listing's own link) -----------

_file_ids: dict[str, str] = {}
_file_lock = threading.Lock()
FILE_ID_CAP = 400
_TELEGRAM_HOSTS = ("t.me", "telegram.me", "telegram.dog")


def cached_file_id(url) -> str:
    with _file_lock:
        return _file_ids.get(str(url or ""), "")


def _remember_file_id(url: str, result) -> str:
    """Keep the Telegram file_id of a file the bot just sent, so the next chat gets it at once."""
    document = result.get("document") if isinstance(result, dict) else None
    file_id = str((document or {}).get("file_id") or "") if isinstance(document, dict) else ""
    if not url or not file_id:
        return file_id
    with _file_lock:
        _file_ids.pop(url, None)
        _file_ids[url] = file_id
        while len(_file_ids) > FILE_ID_CAP:
            _file_ids.pop(next(iter(_file_ids)))
    return file_id


def sendable_file_url(url) -> str:
    """A download link Telegram can fetch as a file: http(s), and not a Telegram post page."""
    text = str(url or "").strip()
    if not text.lower().startswith(("http://", "https://")):
        return ""
    host = url_parse.urlsplit(text).hostname or ""
    host = host.lower()
    if not host or any(host == item or host.endswith("." + item) for item in _TELEGRAM_HOSTS):
        return ""
    return text


def listing_file_url(db, listing_id) -> str:
    """The best downloadable file of one listing: its own first part, else an edition's."""
    if db is None:
        return ""
    try:
        from app.models import DownloadListing
        row = db.get(DownloadListing, int(listing_id))
    except Exception:
        return ""
    if row is None:
        return ""
    for part in (getattr(row, "download_parts", None) or []):
        value = sendable_file_url((part or {}).get("url") if isinstance(part, dict) else part)
        if value:
            return value
    try:
        from app.services import editions as edition_service
        editions = list(edition_service.list_for(db, row.id) or [])
    except Exception:
        editions = []
    editions.sort(key=lambda item: (not bool(getattr(item, "is_default", False)),
                                    int(getattr(item, "sort_order", 0) or 0)))
    for edition in editions:
        for part in (getattr(edition, "download_parts", None) or []):
            value = sendable_file_url((part or {}).get("url") if isinstance(part, dict) else part)
            if value:
                return value
    return ""


def send_listing_file(api, db, chat_id, hits, *, reply_to=None, caption: str = "") -> dict:
    """Send the file of the first hit that has one into ``chat_id``; never raises.

    A link is sent as the document when Telegram has not seen it yet; after a successful
    send the file_id Telegram answered with is remembered in memory, so every other group
    gets the same file straight from Telegram. Nothing is stored in the database.
    """
    result = {"sent": False, "listing_id": 0, "url": "", "from_file_id": False, "error": ""}
    if api is None or not hasattr(api, "send_document"):
        return result
    for hit in list(hits or []):
        listing_id = int((hit or {}).get("id") or 0)
        url = str((hit or {}).get("file_url") or "") or listing_file_url(db, listing_id)
        if not url:
            continue
        file_id = cached_file_id(url)
        outcome = api.send_document(chat_id, file_id or url, caption=caption, reply_to=reply_to)
        if outcome.get("ok"):
            _remember_file_id(url, outcome.get("result"))
            return {"sent": True, "listing_id": listing_id, "url": url,
                    "from_file_id": bool(file_id), "error": ""}
        result = {"sent": False, "listing_id": listing_id, "url": url,
                  "from_file_id": False, "error": str(outcome.get("error") or "")}
        log.warning("rit bot sendDocument failed for listing %s: %s", listing_id, result["error"])
    return result


def file_caption(hit, game: str = "") -> str:
    title = _short(str((hit or {}).get("title") or ""), 90) or "فارسی‌ساز"
    url = str((hit or {}).get("url") or "")
    lines = [title]
    if game:
        lines.append(f"برای «{_short(game, 60)}»")
    if url:
        lines.append(url)
    return "\n".join(lines)


# --- the Bot API ------------------------------------------------------------------------

def _markdown_rejected(error) -> bool:
    """True when Telegram refused the message's Markdown entities (not the chat or token)."""
    text = str(error or "").lower()
    return ("parse" in text and ("entit" in text or "markdown" in text)) or "can't find end" in text


class BotAPI:
    """The two Bot API calls the bot needs, on the standard library only."""

    def __init__(self, token: str, *, proxy: str = "", timeout: int = CALL_TIMEOUT):
        self.token = str(token or "").strip()
        self.proxy = str(proxy or "").strip()
        self.timeout = int(timeout)

    def _safe(self, text) -> str:
        out = str(text or "")
        if self.token:
            out = out.replace(self.token, "***")
            out = out.replace(url_parse.quote(self.token, safe=""), "***")
        return out[:400]

    def _opener(self):
        if not self.proxy:
            return url_request.build_opener()
        return url_request.build_opener(
            url_request.ProxyHandler({"http": self.proxy, "https": self.proxy}))

    def call(self, method: str, params: dict | None = None, *, timeout: int | None = None) -> dict:
        """One Bot API method: ``{"ok", "result", "error", "retry_after"}``; never raises."""
        if not self.token:
            return {"ok": False, "result": None, "error": "توکن ربات تنظیم نشده.", "retry_after": 0}
        url = f"{API_BASE}{self.token}/{method}"
        body = url_parse.urlencode({key: ("" if value is None else str(value))
                                    for key, value in (params or {}).items()}).encode("utf-8")
        request = url_request.Request(url, data=body, method="POST", headers={
            "Content-Type": "application/x-www-form-urlencoded"})
        try:
            with self._opener().open(request, timeout=int(timeout or self.timeout)) as response:
                raw = response.read().decode("utf-8", errors="replace")
        except url_error.HTTPError as exc:
            detail, retry_after = "", 0
            try:
                payload = json.loads(exc.read().decode("utf-8", errors="replace"))
                detail = str(payload.get("description") or "")
                retry_after = int((payload.get("parameters") or {}).get("retry_after") or 0)
            except Exception:
                detail = ""
            return {"ok": False, "result": None,
                    "error": self._safe(detail or f"HTTP {exc.code}"), "retry_after": retry_after}
        except Exception as exc:  # URLError, timeouts, http.client errors: never raise to the poller
            reason = getattr(exc, "reason", exc)
            return {"ok": False, "result": None,
                    "error": self._safe(f"اتصال به تلگرام برقرار نشد: {reason}"), "retry_after": 0}
        try:
            payload = json.loads(raw)
        except ValueError:
            return {"ok": False, "result": None, "error": "پاسخ تلگرام خوانده نشد.", "retry_after": 0}
        if not payload.get("ok"):
            retry_after = int((payload.get("parameters") or {}).get("retry_after") or 0)
            return {"ok": False, "result": None,
                    "error": self._safe(payload.get("description") or "تلگرام درخواست را رد کرد."),
                    "retry_after": retry_after}
        return {"ok": True, "result": payload.get("result"), "error": "", "retry_after": 0}

    def send_message(self, chat_id, text: str, *, reply_to=None,
                     disable_preview: bool = True, preview_url: str = "",
                     timeout: int | None = None) -> dict:
        """Send text. Release 96: ``preview_url`` asks Telegram for a link preview card of
        that exact URL (the matched archive post), even when other links sit above it.

        The reply text carries markdown links (the header and «[جای یک](url)»), which
        Telegram only renders with parse_mode. If it rejects the entities (a stray _ or *
        in the text), the same text goes out once more without parse_mode.
        """
        params = {"chat_id": chat_id, "text": _short(text, MESSAGE_LIMIT)}
        if reply_to:
            params["reply_to_message_id"] = int(reply_to)
        target = str(preview_url or "").strip()
        if target:
            params["link_preview_options"] = json.dumps(
                {"url": target, "prefer_large_media": True}, ensure_ascii=False)
        elif disable_preview:
            params["disable_web_page_preview"] = "true"
        outcome = self.call("sendMessage", dict(params, parse_mode="Markdown"),
                            timeout=timeout or CALL_TIMEOUT)
        if outcome.get("ok"):
            return outcome
        if _markdown_rejected(outcome.get("error")):
            return self.call("sendMessage", params, timeout=timeout or CALL_TIMEOUT)
        return outcome

    def copy_message(self, chat_id, from_chat_id, message_id, *, caption: str = "", reply_to=None,
                     timeout: int | None = None) -> dict:
        """Copy one message (its file) from the library chat into another chat, with our caption."""
        params = {"chat_id": chat_id, "from_chat_id": from_chat_id, "message_id": int(message_id)}
        if caption:
            params["caption"] = _short(caption, 1000)
        if reply_to:
            params["reply_to_message_id"] = int(reply_to)
        return self.call("copyMessage", params, timeout=timeout or DOCUMENT_TIMEOUT)

    def send_document(self, chat_id, document: str, *, caption: str = "", reply_to=None,
                      timeout: int | None = None) -> dict:
        """Send a file into a chat: a Telegram file_id the bot already holds, or an http(s)
        link Telegram fetches itself. Nothing is uploaded or stored by us."""
        params = {"chat_id": chat_id, "document": str(document or "").strip()}
        if caption:
            params["caption"] = _short(caption, 1000)
        if reply_to:
            params["reply_to_message_id"] = int(reply_to)
        return self.call("sendDocument", params, timeout=timeout or DOCUMENT_TIMEOUT)


# --- configuration ----------------------------------------------------------------------

def _env(name: str) -> str:
    return str(os.environ.get(name) or "").strip()


def bot_token() -> str:
    """The token from the environment; the first non-empty name wins."""
    for name in TOKEN_ENVS:
        value = _env(name)
        if value:
            return value
    return ""


def bot_proxy() -> str:
    return _env(PROXY_ENV)


def stored_bot_settings() -> dict:
    """Token and proxy the owner saved in the panel (the same row the channel poster uses).

    The owner configures the bot token once, at /admin/owner → «پست خودکار کانال تلگرام»,
    and the panel's test connection shows the bot online from that row. The poller used to
    read only the environment, so a token pasted in the panel left the bot answering
    nothing. Read here, lazily, and only when a database is actually there: the pure text
    tests and a host without a database never touch SQLAlchemy.
    """
    try:
        from app.core.config import settings as app_settings
        url = str(getattr(app_settings, "database_url", "") or "")
        if url.startswith("sqlite"):
            path = url.split("sqlite:///", 1)[-1]
            if not path or path == ":memory:" or not os.path.exists(path):
                return {}
        from app.db.session import SessionLocal
        from app.services import telegram_channel
        with SessionLocal() as db:
            cfg = telegram_channel.get_config(db)
        return {"token": str(cfg.get("token") or "").strip(),
                "proxy": str(cfg.get("proxy") or "").strip()}
    except Exception:
        return {}


def resolve_token() -> tuple[str, str]:
    """``(token, source)``: the environment first, then the panel's saved token."""
    for name in TOKEN_ENVS:
        value = _env(name)
        if value:
            return value, f"env:{name}"
    token = str(stored_bot_settings().get("token") or "").strip()
    return token, ("panel" if token else "")


def resolve_proxy() -> str:
    """The proxy: RIT_BOT_PROXY first, else the one saved beside the token in the panel."""
    return _env(PROXY_ENV) or str(stored_bot_settings().get("proxy") or "").strip()


def bot_enabled() -> bool:
    """A token is set (environment or panel) and RIT_BOT_ENABLED is not ``0``/``false``/``off``."""
    if _env(ENABLE_ENV).lower() in {"0", "false", "no", "off"}:
        return False
    return bool(resolve_token()[0])


COMMANDS_FA = [
    {"command": "rit", "description": "فهرست فارسی‌سازها؛ با نام بازی هم می‌گردد"},
    {"command": "start", "description": "شروع و معرفی ریت"},
    {"command": "help", "description": "راهنمای ریت"},
]
DESCRIPTION_FA = ("ریت، ربات ریترو: فارسی‌ساز بازی‌ها را در سایت ریترو و آرشیو ارچاتک "
                  "پیدا می‌کند و در گروه هم جواب می‌دهد.")
SHORT_DESCRIPTION_FA = "پیداکنندهٔ فارسی‌ساز بازی‌ها"


def register_commands(api: BotAPI) -> dict:
    """setMyCommands + setMyDescription + setMyShortDescription, best effort."""
    report = {"ok": False, "steps": {}}
    steps = (
        ("setMyCommands", {"commands": json.dumps(COMMANDS_FA, ensure_ascii=False)}),
        ("setMyDescription", {"description": DESCRIPTION_FA}),
        ("setMyShortDescription", {"short_description": SHORT_DESCRIPTION_FA}),
    )
    for method, params in steps:
        outcome = api.call(method, params, timeout=15)
        report["steps"][method] = bool(outcome.get("ok"))
        if not outcome.get("ok"):
            log.warning("rit bot %s failed: %s", method, outcome.get("error"))
    report["ok"] = all(report["steps"].values())
    return report


# --- handling one update ----------------------------------------------------------------

def _chat_type(chat: dict) -> str:
    return str(chat.get("type") or "private")


def handle_update(db, update, api=None, *, now=None, fetch=None, posts=None) -> dict:
    """Do whatever one update asks for and say what happened (for logs and tests)."""
    update = update if isinstance(update, dict) else {}
    message = update.get("message") or update.get("channel_post") or {}
    if not message:
        return {"action": "ignored", "reason": "no_message"}
    # A file posted in the library channel is remembered (file_id, name, caption) and never
    # answered: the bot is only an admin there to read the files.
    if library_is_from(message):
        entry = library_add(message)
        if entry is not None:
            return {"action": "library_indexed", "file_id": entry.get("file_id"), "names": entry.get("names")}
        chat_type = _chat_type(message.get("chat") or {})
        has_text = bool(str(message.get("text") or "").strip())
        if has_text and chat_type != "private":
            return {"action": "ignored", "reason": "library_text"}
        if not has_text:
            return {"action": "ignored", "reason": "library_no_file"}
        # Private text (commands / help) falls through; ordinary text is ignored below.
    chat = message.get("chat") or {}
    chat_id = chat.get("id")
    if chat_id is None:
        return {"action": "ignored", "reason": "no_chat"}
    sender = message.get("from") or {}
    if sender.get("is_bot"):
        return {"action": "ignored", "reason": "from_bot"}
    if spam_blocked(sender.get("id"), now=now):
        return {"action": "ignored", "reason": "spam_blocked"}
    note_message(sender.get("id"), now=now)
    text = str(message.get("text") or "")
    chat_type = _chat_type(chat)
    in_group = chat_type in {"group", "supergroup"}
    message_id = message.get("message_id")

    command, args = parse_command(text)
    if command in {"start", "help"}:
        body = WELCOME_FA if command == "start" else HELP_FA
        body = private_reply(body, in_group=in_group)
        outcome = api.send_message(chat_id, body, reply_to=message_id) if api else {"ok": False}
        return {"action": f"command_{command}", "chat_id": chat_id, "message_id": message_id,
                "ok": bool(outcome.get("ok")), "error": outcome.get("error") or ""}
    if command == "rit":
        if args.strip().lower() == "reload":
            count = load_library(force=True)
            archive_search.reset_cache()
            archive_search.request_index_refresh()
            body = (f"فهرست فایل‌های کتابخانه دوباره خونده شد: {fa_digits(count)} فایل. "
                    "کش آرشیو هم پاک شد و آرشیو تو جست‌وجوی بعدی از نو خونده می‌شه.")
            body = private_reply(body, in_group=in_group)
            outcome = api.send_message(chat_id, body, reply_to=message_id) if api else {"ok": False}
            return {"action": "command_rit_reload", "chat_id": chat_id, "message_id": message_id,
                    "ok": bool(outcome.get("ok")), "error": outcome.get("error") or "",
                    "library": count}
        hits = search_site(db, args) if args else []
        preview_url = ""
        if args:
            archive = search_archive(args, fetch=fetch, now=now, posts=posts)
            body = format_search_reply(db, args, fetch=fetch, now=now, posts=posts,
                                       hits=hits, archive=archive)
            preview_url = _preview_url_from_body(body, hits)
            sent = deliver_file(api, db, chat_id, args, hits[:1], reply_to=message_id)
            entry = match_library_file(args) if sent.get("source") == "library" else None
            if entry is not None:
                body = library_sent_text(args, entry)
                preview_url = ""
        else:
            body = format_command_overview(db, fetch=fetch, now=now, posts=posts)
            sent = {"sent": False, "source": "", "error": ""}
        body = private_reply(body, in_group=in_group)
        outcome = (api.send_message(chat_id, body, reply_to=message_id,
                                    preview_url=preview_url) if api else {"ok": False})
        return {"action": "command_rit", "chat_id": chat_id, "message_id": message_id,
                "query": args, "ok": bool(outcome.get("ok")), "error": outcome.get("error") or "",
                "file_sent": bool(sent.get("sent")), "file_source": sent.get("source") or "",
                "file_error": sent.get("error") or ""}
    if command:
        return {"action": "ignored", "reason": "unknown_command", "command": command}
    if not in_group:
        document = _document_of(message)
        if document:
            entry = library_add(message, chat_id=chat_id)
            if entry is not None:
                label = entry.get("file_name") or (entry.get("names") or [""])[0] or "فایل"
                body = f"فایل «{_short(label, 80)}» در کتابخانه ثبت شد."
                body = private_reply(body, in_group=in_group)
                outcome = api.send_message(chat_id, body, reply_to=message_id) if api else {"ok": False}
                return {"action": "library_indexed", "chat_id": chat_id, "message_id": message_id,
                        "file_id": entry.get("file_id"), "names": entry.get("names"),
                        "ok": bool(outcome.get("ok")), "error": outcome.get("error") or ""}
    if not text.strip():
        return {"action": "ignored", "reason": "no_text"}

    if in_group:
        if len(text) > GROUP_TEXT_LIMIT:
            return {"action": "ignored", "reason": "too_long"}
        is_request, game = analyse_message(text)
        if (not is_request or not game) and _reply_to_bot(message) and _has_request_intent(text):
            # A reply to the bot's own message that asks for a game («هالو نایت رو داری؟»)
            # is a فارسی‌ساز request too, even without the word کسی or فارسی‌ساز.
            reply_text = _strip_bot_mention(text)
            reply_game = extract_game(reply_text) if reply_text else ""
            if reply_game and _has_query_letters(reply_game):
                is_request, game = True, reply_game
        if not is_request or not game:
            if _addressed_to_bot(message, text):
                answer = small_talk_answer(text)
                if answer:
                    if not allow_reply(chat_id, message_id, now=now):
                        return {"action": "ignored", "reason": "rate_limited"}
                    outcome = api.send_message(chat_id, answer, reply_to=message_id) if api else {"ok": False}
                    return {"action": "small_talk", "chat_id": chat_id, "message_id": message_id,
                            "text": answer, "ok": bool(outcome.get("ok")),
                            "error": outcome.get("error") or ""}
            return {"action": "ignored", "reason": "not_a_request"}
        if not allow_reply(chat_id, message_id, now=now):
            return {"action": "ignored", "reason": "rate_limited", "game": game}
        site_hits = search_site(db, game, limit=GROUP_SITE_LIMIT)
        archive = search_archive(game, limit=GROUP_ARCHIVE_LIMIT, fetch=fetch, now=now, posts=posts)
        sent = deliver_file(api, db, chat_id, game, site_hits, reply_to=message_id)
        preview_url = ""
        if sent.get("source") == "library":
            entry = match_library_file(game)
            body = library_sent_text(game, entry) if entry is not None else ""
        else:
            body = format_group_answer(game, site_hits, archive["posts"],
                                       archive_error=archive.get("error") or "",
                                       prefer=chat.get("username") or "")
            preview_url = _preview_url_from_body(body, site_hits)
        if not body:
            return {"action": "ignored", "reason": "empty_answer", "game": game}
        outcome = (api.send_message(chat_id, body, reply_to=message_id,
                                    preview_url=preview_url) if api else {"ok": False})
        return {"action": "group_reply", "chat_id": chat_id, "message_id": message_id,
                "game": game, "text": body, "ok": bool(outcome.get("ok")),
                "error": outcome.get("error") or "", "file_sent": bool(sent.get("sent")),
                "file_source": sent.get("source") or "", "file_error": sent.get("error") or ""}

    # Release 92: in a private chat a small-talk question about the bot (name, what it is,
    # its sources) gets a short answer; any other ordinary text is still left alone.
    talk = small_talk_answer(text)
    if talk:
        talk = private_reply(talk, in_group=in_group)
        outcome = api.send_message(chat_id, talk, reply_to=message_id) if api else {"ok": False}
        return {"action": "small_talk", "chat_id": chat_id, "message_id": message_id,
                "text": talk, "ok": bool(outcome.get("ok")), "error": outcome.get("error") or ""}
    # Release 83: in a private chat the bot answers commands only (/start, /help, /rit
    # above); ordinary text, even a game name, is left alone instead of guessing a search.
    return {"action": "ignored", "reason": "private_not_command"}


def _process_update(update, api, *, fetch=None) -> dict:
    """One update on its own database session; nothing it does can stop the loop."""
    session = None
    try:
        from app.db.session import SessionLocal
        session = SessionLocal()
    except Exception:
        # A bot host outside Iran has no database (release 103): the synced listings,
        # archive index and library file are enough to answer.
        session = None
    try:
        record = handle_update(session, update, api, fetch=fetch)
    except Exception:
        log.exception("rit bot update %s failed", (update or {}).get("update_id"))
        record = {"action": "failed"}
        if session is not None:
            try:
                session.rollback()
            except Exception:
                pass
    finally:
        if session is not None:
            try:
                session.close()
            except Exception:
                pass
    return record


# --- long polling -----------------------------------------------------------------------

_STOP = threading.Event()
_running = threading.Lock()
_restart_requested = threading.Event()
_thread: threading.Thread | None = None
_state_lock = threading.Lock()
_health_state: dict = {
    "running": False, "started_at": 0.0, "last_poll_at": 0.0, "last_ok_at": 0.0,
    "last_error": "", "last_error_at": 0.0, "polls_ok": 0, "updates": 0,
    "replies": 0, "files_sent": 0, "library_indexed": 0, "webhook_cleared": False,
    "bot_username": "", "token_source": "",
    "last_sync_at": 0.0, "last_sync_error": "", "sync_ok": 0,
}


def request_stop() -> None:
    """Ask a running poller to finish the update it holds and stop."""
    _STOP.set()


def clear_stop() -> None:
    _STOP.clear()


def _iso(value) -> str:
    try:
        stamp = float(value or 0)
    except (TypeError, ValueError):
        return ""
    if stamp <= 0:
        return ""
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(stamp))


def health() -> dict:
    """The real state of the poller, for the admin panel: running and last answer, not just a token."""
    with _state_lock:
        snapshot = dict(_health_state)
    thread = _thread
    snapshot["alive"] = bool(thread is not None and thread.is_alive())
    snapshot["running"] = bool(snapshot.get("running") and snapshot["alive"])
    snapshot["started_iso"] = _iso(snapshot.get("started_at"))
    snapshot["last_poll_iso"] = _iso(snapshot.get("last_poll_at"))
    snapshot["last_ok_iso"] = _iso(snapshot.get("last_ok_at"))
    snapshot["last_error_iso"] = _iso(snapshot.get("last_error_at"))
    snapshot["last_sync_iso"] = _iso(snapshot.get("last_sync_at"))
    snapshot["sync_enabled"] = sync_enabled()
    token, source = resolve_token()
    snapshot["token_configured"] = bool(token)
    snapshot["token_source"] = snapshot.get("token_source") or source
    snapshot["enabled"] = bot_enabled()
    snapshot["bot_username"] = snapshot.get("bot_username") or BOT_USERNAME
    snapshot["library_chat"] = library_chat_id()
    snapshot["library_files"] = library_count()
    return snapshot


def start_poller(*, logger=None) -> threading.Thread | None:
    """Start the poller in one background thread when a token is set and none is running."""
    global _thread
    log_ = logger or log
    token, source = resolve_token()
    if not token:
        log_.info("rit bot is off (no %s and no token saved in the panel).", "/".join(TOKEN_ENVS))
        return None
    if _env(ENABLE_ENV).lower() in {"0", "false", "no", "off"}:
        log_.info("rit bot is off (%s).", ENABLE_ENV)
        return None
    if _thread is not None and _thread.is_alive():
        return _thread
    clear_stop()
    _restart_requested.clear()
    thread = threading.Thread(target=run_poll_loop, name="rit-bot", daemon=True)
    _thread = thread
    try:
        thread.start()
    except Exception:
        _thread = None
        log_.exception("Rit bot could not start; the site keeps running without it.")
        return None
    log_.info("Rit bot polling started (@%s, token from %s).", BOT_USERNAME, source or "?")
    return thread


def restart_poller(*, logger=None) -> dict:
    """Re-read the token from the panel: start a dead poller, or ask a live one to restart.

    A live poller may be waiting inside getUpdates (up to the poll timeout); it re-reads the
    token and proxy after that wait, so the panel does not have to restart the API.
    """
    log_ = logger or log
    if _thread is not None and _thread.is_alive():
        _restart_requested.set()
        request_stop()
        log_.info("rit bot restart requested")
        return {"ok": True, "restarted": True, "pending": True}
    thread = start_poller(logger=log_)
    return {"ok": bool(thread), "restarted": bool(thread), "pending": False}


def _should_exit(stop: threading.Event) -> bool:
    """True when the poller must end; a restart request clears the stop and keeps it running."""
    if not stop.is_set():
        return False
    if _restart_requested.is_set():
        _restart_requested.clear()
        stop.clear()
        return False
    return True


def _webhook_conflict(error: str) -> bool:
    text = str(error or "").lower()
    return "webhook" in text and ("getupdates" in text or "conflict" in text or "delete" in text)


def delete_webhook(api, log_=None) -> bool:
    """Telegram refuses getUpdates (409) while a webhook is set: drop it once before polling."""
    outcome = api.call("deleteWebhook", {"drop_pending_updates": "false"}, timeout=15)
    ok = bool(outcome.get("ok"))
    with _state_lock:
        _health_state["webhook_cleared"] = ok
    if not ok and log_ is not None:
        log_.warning("rit bot deleteWebhook failed: %s", outcome.get("error"))
    return ok


def run_poll_loop(*, stop_event: threading.Event | None = None, api: BotAPI | None = None,
                  poll_timeout: int = POLL_TIMEOUT, fetch=None, logger=None) -> None:
    """Poll getUpdates until stopped. One caller at a time, whatever starts it.

    Telegram refuses two pollers of the same token with 409, so a second call returns at
    once: ``app.main`` starts one thread, and ``app.tools.run_rit_bot`` is for the host that
    would rather run the bot alone. A leftover webhook is deleted first, a start-up step
    that fails is logged and never ends the loop, and every poll iteration is guarded so a
    single bad answer can not kill the thread silently.
    """
    log_ = logger or log
    stop = stop_event or _STOP
    token, source = resolve_token()
    if not token:
        log_.warning("rit bot: %s is empty and the panel has no token, nothing to poll",
                     "/".join(TOKEN_ENVS))
        return
    if not _running.acquire(blocking=False):
        log_.warning("rit bot: a poller is already running in this process")
        return
    with _state_lock:
        _health_state.update({"running": True, "started_at": time.time(), "last_error": "",
                              "last_error_at": 0.0, "token_source": source, "webhook_cleared": False})
    try:
        api = api or BotAPI(token, proxy=resolve_proxy())
        try:
            delete_webhook(api, log_)
        except Exception:
            log_.exception("rit bot deleteWebhook crashed; polling anyway")
        try:
            me = api.call("getMe", {}, timeout=15)
            if me.get("ok"):
                account = me.get("result") or {}
                with _state_lock:
                    _health_state["bot_username"] = str(account.get("username") or BOT_USERNAME)
                log_.info("rit bot on @%s", account.get("username") or BOT_USERNAME)
            else:
                log_.warning("rit bot getMe failed: %s", me.get("error"))
        except Exception:
            log_.exception("rit bot getMe crashed; polling anyway")
        try:
            register_commands(api)
        except Exception:
            log_.exception("rit bot register_commands crashed; polling anyway")
        try:
            archive_search.start_index_refresher(stop, logger=log_)
        except Exception:
            log_.exception("rit bot archive index refresher could not start; searches still refresh the index")
        try:
            start_sync_thread(stop, logger=log_)
        except Exception:
            log_.exception("rit bot sync thread could not start; searches still use the local files")
        try:
            count = load_library()
            log_.info("rit bot library: %s file(s) indexed (chat %s)", count, library_chat_id() or "-")
        except Exception:
            log_.exception("rit bot library could not be loaded")
        offset = 0
        failure = 0
        while not _should_exit(stop):
            try:
                payload = {"timeout": int(poll_timeout), "allowed_updates": json.dumps(["message", "channel_post"])}
                if offset:
                    payload["offset"] = offset
                outcome = api.call("getUpdates", payload, timeout=int(poll_timeout) + 15)
                stamp = time.time()
                with _state_lock:
                    _health_state["last_poll_at"] = stamp
                if not outcome.get("ok"):
                    error = str(outcome.get("error") or "")
                    with _state_lock:
                        _health_state["last_error"] = error[:300]
                        _health_state["last_error_at"] = stamp
                    if _webhook_conflict(error):
                        log_.warning("rit bot getUpdates refused by a webhook; deleting it: %s", error)
                        if delete_webhook(api, log_):
                            continue
                    wait = int(outcome.get("retry_after") or 0) or RETRY_STEPS[min(failure, len(RETRY_STEPS) - 1)]
                    failure += 1
                    log_.warning("rit bot getUpdates failed: %s (retry in %ss)", error, wait)
                    stop.wait(wait)
                    if _should_exit(stop):
                        return
                    continue
                failure = 0
                with _state_lock:
                    _health_state["last_ok_at"] = stamp
                    _health_state["polls_ok"] = int(_health_state.get("polls_ok") or 0) + 1
                    _health_state["last_error"] = ""
                for update in outcome.get("result") or []:
                    try:
                        offset = max(offset, int(update.get("update_id") or 0) + 1)
                    except (TypeError, ValueError):
                        continue
                    record = _process_update(update, api, fetch=fetch)
                    with _state_lock:
                        _health_state["updates"] = int(_health_state.get("updates") or 0) + 1
                        if record.get("action") not in {"ignored", "failed"}:
                            _health_state["replies"] = int(_health_state.get("replies") or 0) + 1
                        if record.get("file_sent"):
                            _health_state["files_sent"] = int(_health_state.get("files_sent") or 0) + 1
                        if record.get("action") == "library_indexed":
                            _health_state["library_indexed"] = int(_health_state.get("library_indexed") or 0) + 1
                    if record.get("action") not in {"ignored", "failed"}:
                        log_.info("rit bot %s chat=%s ok=%s file=%s", record.get("action"),
                                  record.get("chat_id"), record.get("ok"), bool(record.get("file_sent")))
            except Exception:
                failure += 1
                log_.exception("rit bot poll iteration failed")
                stop.wait(RETRY_STEPS[min(failure, len(RETRY_STEPS) - 1)])
    finally:
        with _state_lock:
            _health_state["running"] = False
        _running.release()
        log_.info("rit bot poller stopped")
