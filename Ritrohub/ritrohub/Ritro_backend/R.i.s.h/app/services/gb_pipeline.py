"""The GameBanana pipeline the Windows client's tick calls (release 54).

One importable function does the whole chain::

    from app.services.gb_pipeline import run_once
    summary = run_once(config, on_progress)

``config`` is a plain dict (``DEFAULTS`` below holds every key and its default) and
``on_progress(step, message)`` receives short Persian lines the client can show in its
status bar (a one-argument callback is accepted too). Nothing here is a command line and
nothing imports the web app: standard library only (``urllib``, ``json``, ``subprocess``,
``zipfile``), so the same file can be copied into the Windows client next to
``translate.py`` and ``launcher_rebrand.py``.

What one run does, in order:

1. checks the every-3-days clock (``every_days``, state file; ``force=True`` skips it);
2. reads the site's approved games (``GET /api/downloads?kind=game``) unless ``games`` is
   given in the config;
3. for each game finds its GameBanana id, lists the most-downloaded mods, keeps the ones
   with at least ``min_downloads`` and at most ``max_mb``, and spreads the pick fairly
   across games (round-robin, ``per_game_max`` per game, ``limit`` in total);
4. for each mod: fetches the detail, translates the description (keeping technical words
   English and the changelog untouched), downloads the files, uploads them with rsync/scp
   over the SSH key to ``dest`` (or links GameBanana's own URL with ``no_upload``), and
   posts the record to ``POST /api/admin/import/mod``. Drafts stay drafts unless
   ``auto_publish`` is ticked; a second run updates the same listing by ``source_url``;
5. handles the launchers: an open-source one (MIT/GPL/…) is copied, renamed to
   «ریترو <name>», pointed at the Ritro site and posted as a Tool; a closed one is only
   linked in Tools (its licence does not allow modification);
6. posts the run summary to ``POST /api/admin/import/run`` so the admin dashboard shows
   «وضعیت آخرین اجرای گیم‌بانانا» (time + count), and saves the state file.

Every step is logged in Persian through ``on_progress``; ``dry_run=True`` does everything
except download, upload or post.
"""
from __future__ import annotations

import html
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

try:  # inside the backend
    from app.services import translate as translate_service
    from app.services import launcher_rebrand
except ImportError:  # copied next to the Windows client
    import translate as translate_service  # type: ignore
    import launcher_rebrand  # type: ignore

GB_BASE = "https://gamebanana.com/apiv11"
GITHUB_API = "https://api.github.com"
DEFAULT_PAGE_SIZE = 50
HTTP_TIMEOUT = 30
DOWNLOAD_TIMEOUT = 120
MAX_SOURCE_URLS_IN_STATE = 5000

DEFAULTS: dict = {
    "site_url": "https://ritrohub.ir",
    "api_token": "",
    "games": [],                 # [] = every approved game on the site
    "min_downloads": 1000,
    "max_mb": 120,
    "limit": 10,
    "per_game_max": 3,
    "delay": 3.0,
    "dest": "",                  # user@host:/path — rsync/scp upload over the SSH key
    "public_url_base": "",       # e.g. https://dl.ritrohub.ir/mods
    "no_upload": False,          # True = link GameBanana's own URL instead of uploading
    "dry_run": False,
    "auto_publish": False,       # tick: publish directly; default keeps drafts for /admin/drafts
    "every_days": 3,             # the schedule interval (Task Scheduler runs every 3 days too)
    "force": False,
    "state_path": "",
    "download_dir": "",
    "include_launchers": True,
    "launchers": None,           # None -> launcher_rebrand.DEFAULT_LAUNCHERS
    "upload_fn": None,           # optional callable(local_path, dest) -> None (tests/client)
    "sleep_fn": None,            # optional callable(seconds) (tests)
    "now_fn": None,              # optional callable() -> aware datetime (tests)
}

STEP_LABELS_FA = {
    "start": "شروع اجرای گیم‌بانانا",
    "skipped": "اجرای این دور لازم نبود",
    "games": "خواندن بازی‌های سایت",
    "list": "فهرست مادها از گیم‌بانانا",
    "mod": "ماد در حال پردازش",
    "upload": "بارگذاری فایل",
    "post": "ثبت صفحهٔ ماد در سایت",
    "launcher": "لانچرها",
    "done": "پایان اجرا",
}


class PipelineError(RuntimeError):
    """A failure with a Persian message the client can show as it is."""

    def __init__(self, message: str):
        super().__init__(message)


# --- configuration & progress ------------------------------------------------------------

def _default_state_dir() -> Path:
    appdata = os.environ.get("APPDATA", "").strip()
    if appdata:
        return Path(appdata) / "Ritro"
    return Path.home() / ".ritro"


def default_state_path() -> Path:
    return _default_state_dir() / "gb_bridge_state.json"


def default_download_dir() -> Path:
    return _default_state_dir() / "gb-downloads"


def resolve_config(config=None) -> dict:
    """Merge user config over ``DEFAULTS`` and environment fallbacks."""
    cfg = dict(DEFAULTS)
    if config:
        cfg.update({key: value for key, value in dict(config).items() if value is not None})
    if not cfg.get("api_token"):
        cfg["api_token"] = os.environ.get("RITRO_API_TOKEN", "").strip()
    if not cfg.get("site_url") or cfg.get("site_url") == DEFAULTS["site_url"]:
        env_site = os.environ.get("RITRO_SITE_URL", "").strip()
        if env_site:
            cfg["site_url"] = env_site
    cfg["site_url"] = str(cfg.get("site_url") or "").rstrip("/")
    if not cfg.get("state_path"):
        cfg["state_path"] = str(default_state_path())
    if not cfg.get("download_dir"):
        cfg["download_dir"] = str(default_download_dir())
    try:
        cfg["limit"] = max(0, int(cfg.get("limit") or 0))
    except (TypeError, ValueError):
        cfg["limit"] = DEFAULTS["limit"]
    try:
        cfg["per_game_max"] = max(1, int(cfg.get("per_game_max") or 1))
    except (TypeError, ValueError):
        cfg["per_game_max"] = DEFAULTS["per_game_max"]
    try:
        cfg["min_downloads"] = max(0, int(cfg.get("min_downloads") or 0))
    except (TypeError, ValueError):
        cfg["min_downloads"] = DEFAULTS["min_downloads"]
    try:
        cfg["max_mb"] = float(cfg.get("max_mb") or DEFAULTS["max_mb"])
    except (TypeError, ValueError):
        cfg["max_mb"] = DEFAULTS["max_mb"]
    try:
        cfg["delay"] = max(0.0, float(cfg.get("delay") if cfg.get("delay") is not None else 3.0))
    except (TypeError, ValueError):
        cfg["delay"] = 3.0
    try:
        cfg["every_days"] = max(0, int(cfg.get("every_days") or 0))
    except (TypeError, ValueError):
        cfg["every_days"] = 3
    if cfg.get("no_upload"):
        cfg["dest"] = ""
    return cfg


def _emit(on_progress, step: str, message: str) -> None:
    if on_progress is None:
        return
    try:
        on_progress(step, message)
    except TypeError:
        try:
            on_progress(message)
        except Exception:
            pass
    except Exception:
        pass


def _now(cfg) -> datetime:
    fn = cfg.get("now_fn") if isinstance(cfg, dict) else None
    if callable(fn):
        value = fn()
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc)


def _sleep(cfg, seconds: float) -> None:
    fn = cfg.get("sleep_fn")
    if callable(fn):
        fn(seconds)
    elif seconds > 0:
        time.sleep(seconds)


# --- state file --------------------------------------------------------------------------

def load_state(path) -> dict:
    try:
        with Path(path).open("r", encoding="utf-8") as handle:
            data = json.load(handle)
    except Exception:
        data = {}
    if not isinstance(data, dict):
        data = {}
    imported = data.get("imported")
    if not isinstance(imported, list):
        imported = []
    data["imported"] = [str(item) for item in imported if str(item).strip()]
    return data


def save_state(path, state: dict) -> None:
    try:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_name(target.name + ".tmp")
        with tmp.open("w", encoding="utf-8") as handle:
            json.dump(state, handle, ensure_ascii=False, indent=2)
        os.replace(tmp, target)
    except Exception:
        # A broken state file must not lose an already-posted import.
        return


def _due_for_run(cfg, state: dict, now: datetime) -> tuple[bool, str]:
    if cfg.get("force") or not cfg.get("every_days"):
        return True, ""
    last_raw = state.get("last_run_at")
    if not last_raw:
        return True, ""
    try:
        last = datetime.fromisoformat(str(last_raw).replace("Z", "+00:00"))
    except ValueError:
        return True, ""
    if last.tzinfo is None:
        last = last.replace(tzinfo=timezone.utc)
    interval = float(cfg["every_days"]) * 86400.0
    elapsed = (now - last).total_seconds()
    if elapsed >= interval - 3600:  # one hour of clock slack for the scheduler
        return True, ""
    remaining = max(0, int((interval - elapsed) // 3600))
    return False, f"اجرای قبلی تازه بود؛ حدود {remaining} ساعت تا اجرای بعدی مانده."


# --- GameBanana helpers (pure) -----------------------------------------------------------

_HTML_BREAK = re.compile(r"<\s*(?:br\s*/?|/p|/div|/li)\s*>", re.IGNORECASE)
_HTML_TAG = re.compile(r"<[^>]+>")


def html_to_text(raw: str) -> str:
    """Turn the API's light HTML into plain text with real line breaks."""
    value = str(raw or "")
    value = _HTML_BREAK.sub("\n", value)
    value = _HTML_TAG.sub("", value)
    value = html.unescape(value)
    value = value.replace("\r\n", "\n").replace("\r", "\n")
    lines = [" ".join(line.split()) for line in value.split("\n")]
    return "\n".join(lines).strip()


def extract_description(detail: dict) -> str:
    """The description text: ``_aDescription`` blocks when present, else ``_sText``."""
    blocks = detail.get("_aDescription")
    parts: list[str] = []
    if isinstance(blocks, list):
        for block in blocks:
            if isinstance(block, dict):
                text = block.get("_sText") or block.get("_sTextLeft") or ""
            else:
                text = str(block or "")
            if text:
                parts.append(html_to_text(text))
    if not parts:
        parts.append(html_to_text(detail.get("_sText") or ""))
    return "\n\n".join(part for part in parts if part).strip()


def extract_images(detail: dict) -> list[str]:
    out: list[str] = []
    media = detail.get("_aPreviewMedia")
    if isinstance(media, dict):
        for image in (media.get("_aImages") or []):
            if not isinstance(image, dict):
                continue
            url = image.get("_sUrl") or ""
            if not url:
                base = str(image.get("_sBaseUrl") or "").rstrip("/")
                file_name = str(image.get("_sFile") or "").lstrip("/")
                if base and file_name:
                    url = f"{base}/{file_name}"
            if url and url not in out:
                out.append(url)
    return out[:12]


def extract_files(detail: dict) -> list[dict]:
    out: list[dict] = []
    for item in (detail.get("_aFiles") or []):
        if not isinstance(item, dict):
            continue
        url = str(item.get("_sDownloadUrl") or "").strip()
        if not url:
            continue
        try:
            size = int(item.get("_nFilesize") or 0)
        except (TypeError, ValueError):
            size = 0
        out.append({
            "name": str(item.get("_sFile") or f"file-{item.get('_idRow', len(out) + 1)}"),
            "size": size,
            "url": url,
        })
    return out


def extract_author(detail: dict) -> str:
    for key in ("_aSubmitter", "_aOwner", "_aCreator"):
        person = detail.get(key)
        if isinstance(person, dict) and person.get("_sName"):
            return str(person["_sName"])[:120]
    return ""


def _timestamp_to_iso(value) -> str:
    try:
        stamp = int(value)
    except (TypeError, ValueError):
        return ""
    if stamp <= 0:
        return ""
    return datetime.fromtimestamp(stamp, tz=timezone.utc).date().isoformat()


def mod_source_url(record: dict) -> str:
    return str(record.get("_sProfileUrl") or "").strip() or (
        f"https://gamebanana.com/mods/{record.get('_idRow', '')}")


def mod_downloads(record: dict) -> int:
    try:
        return int(record.get("_nDownloadCount") or record.get("_nDownloads") or 0)
    except (TypeError, ValueError):
        return 0


def filter_mod_records(records, *, min_downloads: int, seen_urls: set[str]) -> list[dict]:
    """Keep mod records that pass the download filter and were not imported before."""
    out: list[dict] = []
    for record in records or []:
        if not isinstance(record, dict):
            continue
        model_name = str(record.get("_sModelName") or "Mod")
        if model_name and model_name.lower() not in {"mod", "tool"}:
            continue
        if record.get("_bIsObsolete"):
            continue
        if record.get("_bHasContentRatings"):
            continue
        if mod_downloads(record) < int(min_downloads):
            continue
        url = mod_source_url(record)
        if url in seen_urls:
            continue
        out.append(record)
    return out


def interleave_by_game(per_game: list[list[dict]], *, limit: int,
                       per_game_max: int) -> list[tuple[int, dict]]:
    """Fair spread: one mod from each game in turn, round after round, capped per game."""
    picked: list[tuple[int, dict]] = []
    taken = [0 for _ in per_game]
    indexes = [0 for _ in per_game]
    if limit <= 0:
        return picked
    progress = True
    while len(picked) < limit and progress:
        progress = False
        for game_index, queue in enumerate(per_game):
            if len(picked) >= limit:
                break
            if taken[game_index] >= per_game_max:
                continue
            if indexes[game_index] >= len(queue):
                continue
            picked.append((game_index, queue[indexes[game_index]]))
            indexes[game_index] += 1
            taken[game_index] += 1
            progress = True
    return picked


def total_file_size(files) -> int:
    total = 0
    for item in files or []:
        try:
            total += int(item.get("size") or 0)
        except (TypeError, ValueError):
            continue
    return total


def safe_filename(name: str, fallback: str = "file.bin") -> str:
    base = str(name or "").replace("\\", "/").split("/")[-1].strip()
    base = re.sub(r"[^\w.\-+()\[\] ]+", "_", base, flags=re.UNICODE).strip(" .")
    return base[:150] or fallback


# --- network: GameBanana, site, upload --------------------------------------------------

def http_get_json(url: str, *, timeout: int = HTTP_TIMEOUT):
    request = Request(url, headers={
        "User-Agent": "RitroHub-GameBananaBridge/1.0 (+https://ritrohub.ir)",
        "Accept": "application/json",
    })
    with urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8", "replace"))


def http_post_json(url: str, payload: dict, *, token: str = "", timeout: int = 40):
    """POST JSON; returns ``(status_code, parsed_body_or_text)`` without raising on 4xx."""
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {
        "Content-Type": "application/json; charset=utf-8",
        "Accept": "application/json",
        "User-Agent": "RitroHub-GameBananaBridge/1.0 (+https://ritrohub.ir)",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = Request(url, data=body, method="POST", headers=headers)
    try:
        with urlopen(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8", "replace")
            try:
                return int(response.status), json.loads(raw)
            except Exception:
                return int(response.status), raw
    except HTTPError as error:
        raw = ""
        try:
            raw = error.read().decode("utf-8", "replace")
        except Exception:
            pass
        try:
            return int(error.code), json.loads(raw)
        except Exception:
            return int(error.code or 400), raw


def fetch_site_games(site_url: str) -> list[dict]:
    """Approved games of the site, from the public downloads API."""
    url = f"{site_url.rstrip('/')}/api/downloads?kind=game&limit=60&offset=0"
    data = http_get_json(url)
    items = data.get("items") if isinstance(data, dict) else []
    games: list[dict] = []
    for item in items or []:
        if isinstance(item, dict) and item.get("title"):
            games.append({"title": str(item["title"]), "slug": str(item.get("slug") or ""),
                          "id": item.get("id")})
    return games


def resolve_gb_game(name_or_id) -> dict | None:
    """A GameBanana game from its id or its (English) name."""
    text = str(name_or_id or "").strip()
    if not text:
        return None
    if text.isdigit():
        return {"id": int(text), "name": ""}
    url = f"{GB_BASE}/Util/Game/NameMatch?" + urlencode({"_sName": text})
    try:
        data = http_get_json(url)
    except Exception:
        data = None
    candidates: list[dict] = []
    if isinstance(data, dict):
        if data.get("_idRow") or data.get("_idGameRow"):
            candidates = [data]
        elif isinstance(data.get("_aRecords"), list):
            candidates = data["_aRecords"]
    elif isinstance(data, list):
        candidates = data
    for item in candidates:
        if not isinstance(item, dict):
            continue
        gid = item.get("_idRow") or item.get("_idGameRow") or item.get("_id")
        if gid:
            return {"id": int(gid), "name": str(item.get("_sName") or "")}
    # Fallback: the games index filtered by name.
    try:
        data = http_get_json(f"{GB_BASE}/Game/Index?" + urlencode({"_sName": text, "_nPage": 1}))
        records = data.get("_aRecords") if isinstance(data, dict) else data
        for item in records or []:
            if isinstance(item, dict) and item.get("_idRow"):
                return {"id": int(item["_idRow"]), "name": str(item.get("_sName") or "")}
    except Exception:
        pass
    return None


def fetch_game_mods(game_id: int, *, page: int = 1, per_page: int = DEFAULT_PAGE_SIZE) -> list[dict]:
    """Most-downloaded mods of one GameBanana game."""
    query = urlencode({
        "_nPerpage": per_page,
        "_aFilters[Generic_Game]": game_id,
        "_sSort": "Generic_MostDownloaded",
        "_nPage": page,
    })
    data = http_get_json(f"{GB_BASE}/Mod/Index?{query}")
    records = data.get("_aRecords") if isinstance(data, dict) else data
    return [record for record in (records or []) if isinstance(record, dict)]


def fetch_mod_detail(mod_id) -> dict:
    data = http_get_json(f"{GB_BASE}/Mod/{int(mod_id)}/ProfilePage")
    if isinstance(data, dict):
        return data
    return {}


def fetch_latest_release_asset(repo: str) -> dict | None:
    """Latest GitHub release zip of an open-source launcher (name, url, tag)."""
    repo = str(repo or "").strip().strip("/")
    if not repo:
        return None
    try:
        data = http_get_json(f"{GITHUB_API}/repos/{repo}/releases/latest")
    except Exception:
        return None
    if not isinstance(data, dict):
        return None
    assets = [item for item in (data.get("assets") or [])
              if isinstance(item, dict) and str(item.get("name") or "").lower().endswith(".zip")]
    if not assets:
        return None
    asset = max(assets, key=lambda item: int(item.get("size") or 0))
    return {
        "name": str(asset.get("name") or "release.zip"),
        "url": str(asset.get("browser_download_url") or ""),
        "tag": str(data.get("tag_name") or ""),
        "size": int(asset.get("size") or 0),
    }


def download_file(url: str, destination: Path, *, max_bytes: int = 0) -> Path:
    """Download one file in chunks; refuses files above ``max_bytes`` when given."""
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    request = Request(url, headers={"User-Agent": "RitroHub-GameBananaBridge/1.0"})
    with urlopen(request, timeout=DOWNLOAD_TIMEOUT) as response, destination.open("wb") as sink:
        written = 0
        while True:
            block = response.read(64 * 1024)
            if not block:
                break
            written += len(block)
            if max_bytes and written > max_bytes:
                sink.close()
                try:
                    destination.unlink()
                except OSError:
                    pass
                raise PipelineError("حجم فایل از سقف مجاز بیشتر است.")
            sink.write(block)
    return destination


def upload_file(local_path, dest: str, *, upload_fn=None) -> None:
    """Push one file to ``user@host:/path`` with rsync, falling back to scp."""
    if callable(upload_fn):
        upload_fn(str(local_path), dest)
        return
    target = str(dest or "").strip()
    if not target:
        raise PipelineError("مقصد بارگذاری (dest) تنظیم نشده.")
    remote = target.rstrip("/") + "/"
    rsync = shutil.which("rsync")
    if rsync:
        command = [rsync, "-az", "--partial", "-e", "ssh -o BatchMode=yes",
                   str(local_path), remote]
    else:
        scp = shutil.which("scp")
        if not scp:
            raise PipelineError("نه rsync پیدا شد نه scp؛ یکی را روی ویندوز نصب کن یا no_upload را روشن کن.")
        command = [scp, "-o", "BatchMode=yes", str(local_path), remote]
    result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            timeout=900, check=False)
    if result.returncode != 0:
        detail = (result.stderr or b"").decode("utf-8", "replace").strip()[:200]
        raise PipelineError(f"بارگذاری فایل با SSH نشد: {detail or 'خطای نامشخص'}")


def file_public_url(public_url_base: str, filename: str) -> str:
    base = str(public_url_base or "").rstrip("/")
    if not base:
        raise PipelineError("آدرس عمومی فایل‌ها (public_url_base) تنظیم نشده.")
    return f"{base}/{quote(filename)}"


def post_import(cfg: dict, payload: dict) -> dict:
    url = f"{cfg['site_url']}/api/admin/import/mod"
    status, body = http_post_json(url, payload, token=cfg.get("api_token") or "")
    if status >= 400:
        detail = ""
        if isinstance(body, dict):
            detail = str(body.get("detail") or body.get("message") or "")
        raise PipelineError(f"سایت درخواست را رد کرد ({status}): {detail or body}")
    return body if isinstance(body, dict) else {"ok": True}


def post_run_summary(cfg: dict, summary: dict) -> dict | None:
    url = f"{cfg['site_url']}/api/admin/import/run"
    status, body = http_post_json(url, summary, token=cfg.get("api_token") or "")
    if status >= 400:
        return None
    return body if isinstance(body, dict) else {"ok": True}


# --- launchers ---------------------------------------------------------------------------

def handle_launchers(cfg: dict, state: dict, seen_urls: set[str], summary: dict,
                     on_progress, now: datetime) -> None:
    """Process the launcher list: rebrand open-source ones, link closed ones in Tools."""
    entries = cfg.get("launchers")
    if entries is None:
        entries = list(launcher_rebrand.DEFAULT_LAUNCHERS)
    launcher_dest = cfg.get("launcher_dest") or cfg.get("dest") or ""
    launcher_base = cfg.get("launcher_public_url_base") or cfg.get("public_url_base") or ""
    download_root = Path(cfg["download_dir"]) / "launchers"
    for entry in entries:
        if not isinstance(entry, dict) or not str(entry.get("name") or "").strip():
            continue
        plan = launcher_rebrand.plan_launcher(entry, cfg["site_url"])
        source_url = plan["homepage"] or (
            f"https://github.com/{plan['repo']}" if plan["repo"] else "")
        if not source_url:
            continue
        if source_url in seen_urls or source_url in state["imported"]:
            continue
        _emit(on_progress, "launcher",
              f"لانچر «{plan['name']}»: مجوز «{plan['license'] or 'نامشخص'}» → "
              + ("تغییرنام و اتصال به ریترو" if plan["kind"] == "rebrand" else "فقط لینک در ابزارها"))
        try:
            if plan["kind"] == "link":
                body_fa = (
                    f"{plan['name']} یک لانچر مدیریت ماد است که مجوزش اجازهٔ تغییر نمی‌دهد "
                    f"(مجوز: {plan['license'] or 'نامشخص'}). به‌جای دست‌بردن در فایلش، صفحهٔ "
                    f"رسمی‌اش این‌جا در «ابزارها» لینک شده است."
                )
                payload = {
                    "title": plan["name"], "kind": "tool",
                    "description_en": "", "description_fa": body_fa,
                    "source": "official", "source_url": source_url,
                    "source_id": "", "author": plan["name"], "images": [],
                    "files": [{"name": "صفحهٔ رسمی", "size": 0, "url": source_url}],
                    "likes": 0, "downloads": 0, "version": "",
                    "tags": ["ابزار", "لانچر"], "publish": bool(cfg.get("auto_publish")),
                }
                outcome = "linked"
            else:
                asset = None
                if not cfg.get("dry_run"):
                    asset = fetch_latest_release_asset(plan["repo"])
                if asset is None and not cfg.get("dry_run"):
                    raise PipelineError("نسخهٔ آمادهٔ لانچر در گیت‌هاب پیدا نشد.")
                release_name = asset["name"] if asset else f"{plan['repo'].split('/')[-1]}.zip"
                release_url = asset["url"] if asset else (
                    f"https://github.com/{plan['repo']}/releases/latest")
                file_url = release_url
                if not cfg.get("dry_run") and not cfg.get("no_upload"):
                    if not launcher_dest:
                        raise PipelineError("برای لانچر باید مقصد بارگذاری تنظیم باشد (یا dry_run/no_upload).")
                    download_root.mkdir(parents=True, exist_ok=True)
                    src_zip = download_file(release_url, download_root / safe_filename(release_name))
                    out_zip = download_root / safe_filename(
                        f"Ritro-{plan['new_name']}-{asset['tag'] if asset and asset.get('tag') else 'latest'}.zip")
                    launcher_rebrand.rebrand_archive(
                        src_zip, out_zip, old_name=plan["name"], site_url=cfg["site_url"],
                        new_name=plan["new_name"])
                    upload_file(out_zip, launcher_dest, upload_fn=cfg.get("upload_fn"))
                    file_url = file_public_url(launcher_base, out_zip.name)
                body_fa = (
                    f"نسخهٔ تغییرنام‌یافتهٔ {plan['name']} برای ریترو؛ نام تازه «{plan['new_name']}» است "
                    f"و تنظیماتش به {cfg['site_url']} وصل شده. مجوز: {plan['license']}. "
                    f"منبع اصلی: {source_url}"
                )
                rebranded = not cfg.get("dry_run") and not cfg.get("no_upload")
                payload = {
                    "title": plan["new_name"] if rebranded else plan["name"], "kind": "tool",
                    "description_en": "", "description_fa": body_fa,
                    "source": "github", "source_url": source_url,
                    "source_id": plan["repo"], "author": plan["name"], "images": [],
                    "files": [{"name": out_zip.name if rebranded else release_name,
                               "size": int(asset.get("size") or 0) if asset else 0,
                               "url": file_url}],
                    "likes": 0, "downloads": 0,
                    "version": str(asset.get("tag") or "")[:40] if asset else "",
                    "tags": ["ابزار", "لانچر", plan["new_name"]],
                    "publish": bool(cfg.get("auto_publish")),
                }
                outcome = "rebranded" if rebranded else "linked"
            if cfg.get("dry_run"):
                _emit(on_progress, "launcher",
                      f"آزمایش خشک: لانچر «{plan['name']}» فقط نمایش داده شد ({outcome}).")
                summary.setdefault("launchers", []).append(
                    {"name": plan["name"], "action": outcome, "dry_run": True})
                continue
            result = post_import(cfg, payload)
            seen_urls.add(source_url)
            state["imported"].append(source_url)
            summary.setdefault("launchers", []).append(
                {"name": plan["name"], "action": outcome, "listing": result})
            summary["total"] += 1
            if result.get("action") == "updated":
                summary["updated"] += 1
            else:
                summary["created"] += 1
            if result.get("status") == "approved":
                summary["published"] += 1
            _emit(on_progress, "launcher",
                  f"لانچر «{plan['name']}» ثبت شد ({outcome}) — {result.get('url', '')}")
        except Exception as error:
            summary["failed"] += 1
            summary.setdefault("messages", []).append(f"لانچر {plan['name']}: {error}")
            _emit(on_progress, "launcher", f"لانچر «{plan['name']}» نشد: {error}")


# --- the one function the client calls ---------------------------------------------------

def run_once(config=None, on_progress=None) -> dict:
    """Run one whole GameBanana pass; returns the summary dict.

    See the module docstring for the steps. ``on_progress(step, message)`` gets Persian
    lines as they happen. Errors on one mod or launcher are counted in ``failed`` and do
    not stop the rest; a missing site/token raises ``PipelineError`` with a Persian line.
    """
    cfg = resolve_config(config)
    now = _now(cfg)
    started_iso = now.isoformat()
    summary = {
        "ok": True, "skipped": False, "total": 0, "created": 0, "updated": 0,
        "failed": 0, "published": 0, "items": [], "launchers": [], "messages": [],
        "started_at": started_iso, "finished_at": None,
    }
    _emit(on_progress, "start", "اجرای گیم‌بانانا شروع شد…")
    state = load_state(cfg["state_path"])
    due, reason = _due_for_run(cfg, state, now)
    if not due:
        summary.update({"skipped": True, "message": reason, "finished_at": now.isoformat()})
        _emit(on_progress, "skipped", reason)
        return summary
    if not cfg["dry_run"] and (not cfg["site_url"] or not cfg["api_token"]):
        raise PipelineError("آدرس سایت یا توکن API تنظیم نشده؛ در تنظیمات برنامه واردش کن.")

    # 1) games
    if cfg.get("games"):
        game_entries = [{"title": str(item), "slug": "", "id": None} for item in cfg["games"]]
    else:
        try:
            game_entries = fetch_site_games(cfg["site_url"])
        except Exception as error:
            raise PipelineError(f"فهرست بازی‌های سایت خوانده نشد: {error}") from None
    _emit(on_progress, "games",
          f"{len(game_entries)} بازی از سایت خوانده شد: "
          + ("، ".join(entry["title"] for entry in game_entries[:5]) or "هیچ"))
    if not game_entries:
        summary["message"] = "هیچ بازی‌ای در سایت پیدا نشد."
        summary["finished_at"] = _now(cfg).isoformat()
        _emit(on_progress, "done", summary["message"])
        return summary

    # 2) mods per game, fair spread
    seen_urls: set[str] = set(state["imported"])
    game_ids_cfg = cfg.get("game_ids") if isinstance(cfg.get("game_ids"), dict) else {}
    per_game: list[list[dict]] = []
    game_labels: list[str] = []
    for entry in game_entries:
        query = game_ids_cfg.get(entry["title"]) or game_ids_cfg.get(entry.get("slug") or "") or entry["title"]
        gb_game = resolve_gb_game(query)
        if not gb_game or not gb_game.get("id"):
            continue
        try:
            records = fetch_game_mods(gb_game["id"])
        except Exception as error:
            summary["messages"].append(f"فهرست مادهای «{entry['title']}» نیامد: {error}")
            continue
        eligible = filter_mod_records(records, min_downloads=cfg["min_downloads"],
                                      seen_urls=seen_urls)
        per_game.append(eligible[: cfg["per_game_max"] * 3])
        game_labels.append(entry["title"])
        _emit(on_progress, "list",
              f"«{entry['title']}» (شناسهٔ گیم‌بانانا {gb_game['id']}): "
              f"{len(eligible)} ماد واجد شرایط")
    picked = interleave_by_game(per_game, limit=cfg["limit"], per_game_max=cfg["per_game_max"])
    _emit(on_progress, "list", f"{len(picked)} ماد برای این دور انتخاب شد.")

    max_bytes = int(cfg["max_mb"] * 1024 * 1024) if cfg["max_mb"] else 0
    download_root = Path(cfg["download_dir"]) / "mods"
    for index, (game_index, record) in enumerate(picked):
        game_title = game_labels[game_index]
        source_url = mod_source_url(record)
        title = str(record.get("_sName") or f"Mod {record.get('_idRow', '')}").strip()
        _emit(on_progress, "mod", f"({index + 1}/{len(picked)}) «{title}» — شروع")
        try:
            mod_id = record.get("_idRow")
            detail = fetch_mod_detail(mod_id)
            files = extract_files(detail)
            if not files:
                raise PipelineError("فایلی برای دانلود ندارد.")
            size_bytes = total_file_size(files)
            if max_bytes and size_bytes > max_bytes:
                raise PipelineError(
                    f"حجمش ({size_bytes // (1024 * 1024)} مگابایت) از سقف {cfg['max_mb']:g} مگابایت بیشتر است.")
            description_en = extract_description(detail)
            description_fa = ""
            translation_warning = ""
            if description_en:
                try:
                    description_fa = translate_service.translate_description(description_en)
                except Exception as error:
                    translation_warning = str(error) or "ترجمه انجام نشد؛ سرور خودش دوباره تلاش می‌کند."
            images = extract_images(detail)
            author = extract_author(detail) or str((record.get("_aSubmitter") or {}).get("_sName") or "")
            version = str(detail.get("_sVersion") or detail.get("_sFileVersion") or "")[:40]
            updated_at = _timestamp_to_iso(detail.get("_tsDateModified") or record.get("_tsDateModified")
                                           or detail.get("_tsDateAdded") or record.get("_tsDateAdded"))

            payload_files: list[dict] = []
            if cfg["dry_run"]:
                for item in files:
                    payload_files.append({"name": item["name"], "size": item["size"],
                                          "url": item["url"]})
            elif cfg["no_upload"]:
                for item in files:
                    payload_files.append({"name": item["name"], "size": item["size"],
                                          "url": item["url"]})
            else:
                if not cfg.get("dest") or not cfg.get("public_url_base"):
                    raise PipelineError("برای بارگذاری، مقصد SSH و آدرس عمومی فایل‌ها لازم است.")
                download_root.mkdir(parents=True, exist_ok=True)
                for item in files:
                    local_name = safe_filename(item["name"], f"mod-{mod_id}.bin")
                    local_path = download_root / f"{mod_id}-{local_name}"
                    _emit(on_progress, "upload", f"دانلود و بارگذاری «{local_name}»…")
                    download_file(item["url"], local_path, max_bytes=max_bytes or 0)
                    upload_file(local_path, cfg["dest"], upload_fn=cfg.get("upload_fn"))
                    payload_files.append({
                        "name": item["name"], "size": item["size"],
                        "url": file_public_url(cfg["public_url_base"], local_path.name),
                    })
            payload = {
                "title": title[:120],
                "description_en": description_en,
                "description_fa": description_fa,
                "game_title": game_title,
                "game_slug": "",
                "source": "gamebanana",
                "source_url": source_url,
                "source_id": str(mod_id or ""),
                "author": author[:120],
                "images": images,
                "files": payload_files,
                "likes": int(record.get("_nLikeCount") or detail.get("_nLikeCount") or 0),
                "downloads": mod_downloads(record) or int(detail.get("_nDownloadCount") or 0),
                "updated_at": updated_at,
                "version": version,
                "tags": [],
                "kind": "mod",
                "publish": bool(cfg.get("auto_publish")),
            }
            if cfg["dry_run"]:
                summary["total"] += 1
                summary["items"].append({"title": title, "source_url": source_url,
                                         "action": "dry_run", "explicit_warning": translation_warning})
                _emit(on_progress, "mod",
                      f"آزمایش خشک: «{title}» آماده بود؛ چیزی دانلود یا ثبت نشد.")
            else:
                result = post_import(cfg, payload)
                seen_urls.add(source_url)
                state["imported"].append(source_url)
                if len(state["imported"]) > MAX_SOURCE_URLS_IN_STATE:
                    state["imported"] = state["imported"][-MAX_SOURCE_URLS_IN_STATE:]
                save_state(cfg["state_path"], state)
                summary["total"] += 1
                if result.get("action") == "updated":
                    summary["updated"] += 1
                else:
                    summary["created"] += 1
                if result.get("status") == "approved":
                    summary["published"] += 1
                summary["items"].append({
                    "title": title, "source_url": source_url,
                    "action": result.get("action"), "status": result.get("status"),
                    "id": result.get("id"), "url": result.get("url"),
                    "warning": result.get("warning") or translation_warning,
                })
                _emit(on_progress, "post",
                      f"«{title}» ثبت شد ({result.get('action')}، وضعیت {result.get('status')}) — "
                      f"{result.get('url', '')}")
        except Exception as error:
            summary["failed"] += 1
            summary["messages"].append(f"{title}: {error}")
            _emit(on_progress, "mod", f"«{title}» نشد: {error}")
        if index < len(picked) - 1 and not cfg["dry_run"]:
            _sleep(cfg, cfg["delay"])

    # 3) launchers
    if cfg.get("include_launchers"):
        handle_launchers(cfg, state, seen_urls, summary, on_progress, now)

    # 4) state + dashboard run record
    finished = _now(cfg)
    summary["finished_at"] = finished.isoformat()
    if not cfg["dry_run"]:
        state["last_run_at"] = started_iso
        save_state(cfg["state_path"], state)
        try:
            post_run_summary(cfg, {
                "source": "gamebanana", "total": summary["total"],
                "created": summary["created"], "updated": summary["updated"],
                "failed": summary["failed"], "published": summary["published"],
                "started_at": started_iso,
                "note": "؛ ".join(summary["messages"][:3])[:500],
            })
        except Exception as error:
            summary["messages"].append(f"خلاصهٔ اجرا ثبت نشد: {error}")
    _emit(on_progress, "done",
          f"اجرای گیم‌بانانا تمام شد: {summary['total']} مورد "
          f"({summary['created']} تازه، {summary['updated']} به‌روزرسانی"
          + (f"، {summary['failed']} خطا" if summary["failed"] else "")
          + (f"، {summary['published']} منتشر" if summary["published"] else "") + ")")
    return summary


def describe_plan_fa(cfg=None) -> str:
    """The Persian step-by-step the owner reads before ticking the box (for the docs/UI)."""
    c = resolve_config(cfg)
    lines = [
        "۱. اگر از اجرای قبلی کمتر از {} روز گذشته باشد، این دور رد می‌شود.".format(c["every_days"]),
        "۲. بازی‌های منتشرشدهٔ سایت خوانده می‌شوند"
        + (f" (یا بازی‌های انتخابی: {'، '.join(map(str, c['games']))})." if c.get("games") else "."),
        "۳. برای هر بازی، مادهای گیم‌بانانا به‌ترتیب پربازدیدترین برداشته می‌شوند؛ فقط آن‌هایی که "
        f"حداقل {c['min_downloads']} دانلود دارند و حجمشان تا {c['max_mb']:g} مگابایت است.",
        "۴. انتخاب بین بازی‌ها نوبتی است (حداکثر {} از هر بازی، در کل {} ماد).".format(
            c["per_game_max"], c["limit"]),
        "۵. برای هر ماد: توضیح انگلیسی گرفته و به فارسی ترجمه می‌شود (واژه‌های فنی مثل Mod و HUD "
        "انگلیسی می‌مانند و بخش Changelog ترجمه نمی‌شود).",
        "۶. فایل‌ها دانلود و با rsync/scp روی SSH به مقصد بارگذاری می‌شوند"
        + (" (یا فقط لینک خود گیم‌بانانا ثبت می‌شود)." if c["no_upload"] else "."),
        "۷. صفحهٔ ماد با منبع گیم‌بانانا، بازیِ مرتبط، برچسب‌ها از نام ماد، کاور از اولین تصویر، "
        "پارت‌های «فایل اصلی» و توضیح فارسی در سایت ساخته می‌شود؛ اگر همان ماد قبلاً آمده باشد، "
        "فایل‌ها/نسخه/توضیح همان صفحه به‌روز می‌شوند.",
        "۸. وضعیت پیش‌فرض «پیش‌نویس» است و در /admin/drafts می‌ماند؛ فقط اگر تیک انتشار خودکار خورده "
        "باشد مستقیم منتشر می‌شود.",
        "۹. لانچرهای متن‌باز (MIT/GPL/…) کپی می‌شوند، به «ریترو + نام» تغییر نام می‌دهند، به آدرس "
        "سایت وصل می‌شوند و در «ابزارها» ثبت می‌شوند؛ لانچر بسته فقط در «ابزارها» لینک می‌شود.",
        "۱۰. در پایان، زمان و تعداد این اجرا برای خط «وضعیت آخرین اجرای گیم‌بانانا» در داشبورد ثبت می‌شود.",
    ]
    return "\n".join(lines)
