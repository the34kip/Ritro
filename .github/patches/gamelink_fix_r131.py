#!/usr/bin/env python3
"""R131: fix game-link Gateway Timeout / Bad Gateway on RitroHub.

1. Listing detail (`/api/listings/<id>`, the API call every /<slug>/<Kind>/<id> page
   makes over SSR) no longer performs blocking outbound HTTP/DNS while holding a DB
   connection:
     - source_promo.public_promo(..., background=True) serves the in-memory cache and
       queues a refresh on 2 background daemon threads (DNS resolution bounded by a
       deadline too); the request path never waits on a source site.
     - steam_sync.public_steam(..., allow_fetch=False) reads only the cached
       steam_profiles row and refreshes stale/missing rows on a background thread with
       its own DB session.
   Source sites and Steam are slow/blocked from the Iran server; each listing view used
   to hold one of the 10 DB-pool connections for seconds, so ~10 page opens (card
   hovers/preloads) exhausted the pool and every API call queued past nginx's 60s
   timeout -> 504 Gateway Timeout on the page.

2. scripts/self_update.sh (v131):
     - builds the frontend in a staging directory ($DEPLOY/frontend-build with
       node_modules bind-mounted) and swaps build/ into place only after a complete
       successful build, then restarts ritro1-web. It no longer runs `npm run build`
       inside the live bind mount the running server serves from (missing dynamic
       chunks -> 500s like `nodes/52.js-...` and crashes/502 windows).
     - hashes the staged frontend/backend trees into the state file (FE_HASH/BE_HASH);
       commits that change none of the site files (workflow/Bot/Launcher-only pushes,
       e.g. the VPN relay commits) skip copy/alembic/build/restart entirely, so they no
       longer cause a 502 window while someone opens a game link.
"""
from __future__ import annotations

import os
import shutil
import stat
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
BE = os.path.join(ROOT, "Ritrohub/ritrohub/Ritro_backend/R.i.s.h")


def rd(path: str) -> str:
    with open(path, encoding="utf-8") as f:
        return f.read()


def wr(path: str, text: str) -> None:
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def rep(text: str, old: str, new: str, name: str) -> str:
    if new in text:
        return text  # already applied
    if old not in text:
        raise SystemExit(f"anchor missing: {name}")
    return text.replace(old, new, 1)


# ---------------- app/services/source_promo.py ----------------
p = os.path.join(BE, "app/services/source_promo.py")
t = rd(p)
t = rep(t, "import os\nimport re\nimport socket\nimport threading\n",
        "import os\nimport queue\nimport re\nimport socket\nimport threading\n", "sp-imports")
t = rep(t, 'PROMO_PREFIX = "/data/uploads/promos/"\n',
        'PROMO_PREFIX = "/data/uploads/promos/"\nDNS_TIMEOUT_SECONDS = 3.0\nMAX_BACKGROUND_PENDING = 48\n',
        "sp-consts")
t = rep(t, "_cache: dict[str, tuple[float, dict | None]] = {}\n_lock = threading.Lock()\n",
        "_cache: dict[str, tuple[float, dict | None]] = {}\n_lock = threading.Lock()\n"
        "_pending: set[str] = set()\n_refresh_queue: \"queue.Queue[str]\" = queue.Queue()\n"
        "_workers_started = False\n", "sp-state")
t = rep(t, '''def _is_public_host(url: str) -> bool:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return False
    host = parsed.hostname.lower()
    if host in {"localhost", "localhost.localdomain"} or host.endswith(".local"):
        return False
    try:
        infos = socket.getaddrinfo(host, None)
    except OSError:
        return False
''', '''def _resolve_infos(host: str, timeout: float = DNS_TIMEOUT_SECONDS):
    """getaddrinfo with a hard deadline: blocked/poisoned DNS must never hang a worker."""
    box: list = []

    def run() -> None:
        try:
            box.append(socket.getaddrinfo(host, None))
        except OSError:
            box.append([])

    thread = threading.Thread(target=run, name="promo-dns", daemon=True)
    thread.start()
    thread.join(timeout)
    return box[0] if box else []


def _is_public_host(url: str) -> bool:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return False
    host = parsed.hostname.lower()
    if host in {"localhost", "localhost.localdomain"} or host.endswith(".local"):
        return False
    infos = _resolve_infos(host)
    if not infos:
        return False
''', "sp-host")

new_tail = '''def _fetch_and_store(url: str, *, fetch_html=None, download=None, now=None, should_fetch=None):
    stamp = now if now is not None else time.time()
    get_html = fetch_html or _fetch_html
    get_image = download or _download_webp
    result = None
    try:
        if should_fetch is None or should_fetch(url):
            page = get_html(url)
            image_url = extract_promo_image(page, url)
            if image_url:
                local = get_image(image_url)
                if isinstance(local, str) and local.startswith(PROMO_PREFIX):
                    result = {"image": local, "url": url, "label": "تبلیغ"}
    except Exception:
        result = None
    with _lock:
        _cache[url] = (stamp, result)
    return result


def _refresh_worker() -> None:
    while True:
        url = _refresh_queue.get()
        try:
            _fetch_and_store(url)
        except Exception:
            pass
        finally:
            with _lock:
                _pending.discard(url)
            _refresh_queue.task_done()


def _schedule_refresh(url: str) -> None:
    """Queue one background promo fetch; the caller never waits on the source site."""
    global _workers_started
    with _lock:
        if url in _pending or len(_pending) >= MAX_BACKGROUND_PENDING:
            return
        _pending.add(url)
        if not _workers_started:
            _workers_started = True
            for i in range(2):
                threading.Thread(target=_refresh_worker, name=f"promo-refresh-{i}",
                                 daemon=True).start()
    _refresh_queue.put(url)


def public_promo(source_url: str, *, fetch_html=None, download=None, now=None,
                 should_fetch=None, background: bool = False) -> dict | None:
    """The source page's promo picture as a local WebP, or None when nothing usable exists.

    ``fetch_html`` and ``download`` are injectable for tests; in production they download
    the page and mirror the image. Negative answers are cached as well.

    Release 131: with ``background=True`` (the listing page path) the call only reads the
    cache and queues a refresh for a background worker; it returns the stale answer (or
    None) at once. External sites blocked/throttled from Iran used to hold a DB connection
    and a request thread per page view until every API call timed out (nginx 504).
    """
    url = str(source_url or "").strip()
    if not url:
        return None
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return None
    stamp = now if now is not None else time.time()
    with _lock:
        cached = _cache.get(url)
    if cached and stamp - cached[0] < CACHE_TTL_SECONDS:
        return cached[1]
    if background and fetch_html is None and download is None:
        _schedule_refresh(url)
        return cached[1] if cached else None
    return _fetch_and_store(url, fetch_html=fetch_html, download=download, now=now,
                            should_fetch=should_fetch)


def clear_cache() -> None:
    with _lock:
        _cache.clear()
'''
if "def _fetch_and_store(" not in t:
    t = t[:t.index("def public_promo(")] + new_tail
wr(p, t)

# ---------------- app/services/steam_sync.py ----------------
p = os.path.join(BE, "app/services/steam_sync.py")
t = rd(p)
t = rep(t, "import json\nimport logging\nimport re\nimport time\n",
        "import json\nimport logging\nimport queue\nimport re\nimport threading\nimport time\n",
        "ss-imports")
t = rep(t, '''def profile_for(db, appid: int, *, get=None, force: bool = False) -> dict | None:
''', '''_PROFILE_REFRESH: "queue.Queue[int]" = queue.Queue()
_profile_pending: set[int] = set()
_profile_workers = False
_profile_lock = threading.Lock()


def _profile_refresh_worker() -> None:
    while True:
        appid = _PROFILE_REFRESH.get()
        try:
            from app.db.session import SessionLocal
            db = SessionLocal()
            try:
                profile_for(db, appid)
            finally:
                db.close()
        except Exception:
            log.debug("steam profile background refresh failed for %s", appid, exc_info=True)
        finally:
            with _profile_lock:
                _profile_pending.discard(appid)
            _PROFILE_REFRESH.task_done()


def queue_profile_refresh(appid: int) -> None:
    """Refresh one Steam profile later on a background thread; never blocks the request."""
    global _profile_workers
    try:
        appid = int(appid)
    except (TypeError, ValueError):
        return
    if appid <= 0:
        return
    with _profile_lock:
        if appid in _profile_pending or len(_profile_pending) >= 32:
            return
        _profile_pending.add(appid)
        if not _profile_workers:
            _profile_workers = True
            threading.Thread(target=_profile_refresh_worker, name="steam-profile-refresh",
                             daemon=True).start()
    _PROFILE_REFRESH.put(appid)


def cached_profile(db, appid: int) -> tuple[dict | None, bool]:
    """(payload, fresh) read from the steam_profiles table only; never touches the network."""
    try:
        appid = int(appid)
    except (TypeError, ValueError):
        return None, False
    if appid <= 0:
        return None, False
    from app.models import SteamProfile
    try:
        row = db.get(SteamProfile, appid)
    except Exception:
        return None, False
    if row is None:
        return None, False
    payload = row.payload if row.ok and isinstance(row.payload, dict) else None
    fetched = row.fetched_at
    if fetched is not None and fetched.tzinfo is None:
        fetched = fetched.replace(tzinfo=timezone.utc)
    fresh = fetched is not None and _now() - fetched < timedelta(hours=PROFILE_CACHE_HOURS)
    return payload, fresh


def profile_for(db, appid: int, *, get=None, force: bool = False) -> dict | None:
''', "ss-profile-insert")
t = rep(t, '''def public_steam(db, row: DownloadListing, *, get=None) -> dict | None:
    """The Steam block of one listing page; None when the listing has no Steam App ID."""
    raw = getattr(row, "steam_appid", None)
    try:
        appid = int(raw) if raw else 0
    except (TypeError, ValueError):
        appid = 0
    if appid <= 0:
        return None
    profile = profile_for(db, appid, get=get)
''', '''def public_steam(db, row: DownloadListing, *, get=None, allow_fetch: bool = True) -> dict | None:
    """The Steam block of one listing page; None when the listing has no Steam App ID.

    Release 131: the listing page calls this with ``allow_fetch=False``. It only reads the
    cached steam_profiles row and refreshes it in the background, so a listing view never
    waits on Steam's API (blocked/timing out from Iran) while holding a DB connection.
    """
    raw = getattr(row, "steam_appid", None)
    try:
        appid = int(raw) if raw else 0
    except (TypeError, ValueError):
        appid = 0
    if appid <= 0:
        return None
    if allow_fetch:
        profile = profile_for(db, appid, get=get)
    else:
        profile, fresh = cached_profile(db, appid)
        if not fresh:
            queue_profile_refresh(appid)
''', "ss-public-steam")
wr(p, t)

# ---------------- app/api/downloads.py ----------------
p = os.path.join(BE, "app/api/downloads.py")
t = rd(p)
t = rep(t, "        steam_info = steam_sync_service.public_steam(db, row)\n",
        "        steam_info = steam_sync_service.public_steam(db, row, allow_fetch=False)\n", "dl-steam")
t = rep(t, '        source_promo = source_promo_service.public_promo(row.source_site_url or "")\n',
        '        source_promo = source_promo_service.public_promo(row.source_site_url or "", background=True)\n',
        "dl-promo")
wr(p, t)

# ---------------- scripts/self_update.sh ----------------
src = os.path.join(HERE, "self_update_r131.sh")
dst = os.path.join(ROOT, "scripts/self_update.sh")
if os.path.isfile(src):
    if rd(src) != rd(dst):
        shutil.copyfile(src, dst)
        os.chmod(dst, 0o755)
else:
    raise SystemExit("missing .github/patches/self_update_r131.sh")

changelog = os.path.join(ROOT, "Ritrohub/CHANGES-R131-GAMELINK-FA.md")
if not os.path.exists(changelog):
    wr(changelog, """# R131 — رفع Gateway Timeout و Bad Gateway روی لینک بازی‌ها

## ۱) علت 504 (Gateway Timeout) روی صفحه بازی
`GET /api/listings/<id>` که هر صفحه `/<Slug>/<Kind>/<id>` از طریق SSR صدا می‌زند، دو کار
شبکه‌ای بیرونی را داخل خود درخواست و با نگه‌داشتن یک اتصال از استخر ۱۰تایی دیتابیس انجام
می‌داد:
- `source_promo.public_promo(row.source_site_url)` برای گرفتن og:image از سایت منبع
- `steam_sync.public_steam(db, row)` که برای پروفایل تازه/منقضی، API استیم را صدا می‌زد

از سرور ایران خیلی از این مقصدها کند یا مسدودند (DNS/TCP تا چند ثانیه یا بیشتر). با ~۱۰
باز کردن هم‌زمان (پیش‌بارگذاری کارت‌ها/هاور)، کل استخر دیتابیس و تردپول اشغال می‌شد و همه
APIها (حتی `/api/downloads/.../updates` و `/api/feed`) پشت صف بیش از ۶۰ ثانیه می‌ماندند و
nginx خطای 504 می‌داد. (لاگ خطای nginx: انبوه `upstream timed out ... 127.0.0.1:8010`.)

**فیکس:** در مسیر صفحه، `source_promo` فقط کش را می‌خواند و رفرش را در دو ترد پس‌زمینه
(با مهلت سخت برای DNS) صف می‌کند؛ `steam_sync.public_steam(allow_fetch=False)` هم فقط ردیف
کش‌شده `steam_profiles` را می‌خواند و رفرش را در پس‌زمینه با سشن دیتابیس جدا انجام می‌دهد.
هیچ درخواستی دیگر منتظر سایت بیرونی نمی‌ماند.

## ۲) علت 502 (Bad Gateway) هنگام باز کردن لینک
`self_update.sh` هر ۵ دقیقه با `--if-changed` اجرا می‌شد و با هر پوش به `main` (حتی
کامیت‌های فقط ورک‌فلو مثل ولدی‌پی‌ان) کل فرانت را دوباره می‌ساخت:
- `npm run build` داخل همان پوشه‌ی bind-mountشده‌ی `frontend` اجرا می‌شد که `ritro1-web`
  در حال سرو کردن از `build/` آن بود؛ chunkها وسط سرو بازنویسی/حذف می‌شدند
  (`ERR_MODULE_NOT_FOUND ... nodes/52.js-...` → خطای 500) و موقع `docker restart` پنجره‌ی
  502 ایجاد می‌شد.

**فیکس:** بیلد در پوشه‌ی staging (`/opt/ritro-deploy/frontend-build` با mount شدن
`node_modules`) انجام می‌شود و فقط بیلد کامل و موفق با `mv` جای `build/` را می‌گیرد، بعد
`ritro1-web` ری‌استارت می‌شود. هش درخت فرانت/بک‌اند در state ذخیره می‌شود تا کامیت‌هایی که
هیچ فایل سایت را عوض نکرده‌اند هیچ کپی/مایگریشن/بیلد/ری‌استارتی انجام ندهند.

## تست
- `python3 -m py_compile` هر سه فایل پایتون
- تست کش و مسیر پس‌زمینه `source_promo` (بازگشت فوری None و سپس نمایش نتیجه از کش)
- `bash -n scripts/self_update.sh`
- بعد از دیپلوی: زمان پاسخ `/api/listings/14` پس از ری‌استارت API، وضعیت 200 صفحه
  `/Drunken-Goddess-Reflux/Game/14` از اینترنت، و نبود 502/504 جدید در لاگ nginx
""")
print("R131 patch applied")
