"""RitroHub image migration: run github_images.sync_listings and verify.

Args (via OPS_ARG_B64 or argv[1]):
  dry            -> sync_listings(dry_run=True) only, report what would change
  apply          -> run sync_listings(dry_run=False, upload=True, steam_covers=True), verify
  apply+cleanup  -> apply, verify, then delete unreferenced upload files (older than 1h)

Prints one "RESULT {json}" line and one "B64Z:<gzip(base64(json))>" line.
Never prints token values.
"""
from __future__ import annotations

import base64
import gzip
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, "/app")

LOCAL_RE = re.compile(r"/data/uploads/[A-Za-z0-9._/\-]+")


def _arg() -> str:
    raw = os.environ.get("OPS_ARG_B64", "")
    if raw:
        try:
            return base64.b64decode(raw).decode("utf-8", "replace").strip()
        except Exception:
            return raw.strip()
    return (sys.argv[1] if len(sys.argv) > 1 else "").strip()


def _probe(url: str, method: str = "HEAD") -> list:
    import urllib.request

    for m in ((method, "GET") if method == "HEAD" else (method,)):
        try:
            req = urllib.request.Request(
                url, method=m, headers={"User-Agent": "RitroHub/1.0 (images verify)"}
            )
            with urllib.request.urlopen(req, timeout=20) as resp:
                status = int(getattr(resp, "status", 200) or 200)
                ctype = (resp.headers.get("Content-Type") or "").split(";")[0].strip().lower()
                if m == "GET":
                    resp.read(64)
            if m == "HEAD" and status in (403, 405, 501):
                continue
            return [status, ctype]
        except Exception as exc:
            code = getattr(exc, "code", None)
            if m == "HEAD" and code in (403, 405, 501):
                continue
            return [int(code) if code else 0, "err:" + type(exc).__name__]
    return [0, "err"]


def _blob(row) -> str:
    return json.dumps(
        [row.images or [], row.gallery_media or [], row.pro_appearance or {}],
        ensure_ascii=False,
        default=str,
    )


def main() -> None:
    mode = _arg() or "apply"
    out: dict = {"mode": mode}
    gi_path = Path("/app/app/services/github_images.py")
    out["module_present"] = gi_path.is_file()
    if gi_path.is_file():
        out["module_bytes"] = gi_path.stat().st_size
    out["env_github_images_token"] = bool(os.getenv("GITHUB_IMAGES_TOKEN"))
    try:
        from app.core.config import settings

        out["settings_github_images_token"] = bool(
            getattr(settings, "github_images_token", "") or ""
        )
        out["settings_github_api_token"] = bool(
            getattr(settings, "github_api_token", "") or ""
        )
    except Exception as exc:  # pragma: no cover
        out["settings_err"] = repr(exc)[:200]

    gi = None
    try:
        from app.services import github_images as gi  # type: ignore

        out["repo"] = gi.repo()
        out["branch"] = gi.branch()
        out["base"] = gi.base_url()
        out["token_available"] = bool(gi.token())
        out["probes"] = {
            "jsdelivr": _probe(gi.base_url() + "/covers/25-c1568e57.jpg"),
            "raw": _probe(gi.raw_base_url() + "/covers/25-c1568e57.jpg"),
        }
    except Exception as exc:
        out["import_err"] = repr(exc)[:300]

    from app import models as M
    from app.db.session import SessionLocal

    db = SessionLocal()
    try:
        rows = db.query(M.DownloadListing).order_by(M.DownloadListing.id).all()
        out["listings_total"] = len(rows)
        out["pre"] = {
            "listings_with_local": sum(
                1 for r in rows if LOCAL_RE.search(_blob(r))
            ),
            "listings_with_steam_cover": sum(
                1
                for r in rows
                if (r.images or [])
                and gi is not None
                and gi.is_steam_url(str((r.images or [""])[0]))
            ),
            "local_refs": sum(len(LOCAL_RE.findall(_blob(r))) for r in rows),
        }
        if gi is not None and mode in ("dry", "apply", "apply+cleanup"):
            out["sync"] = gi.sync_listings(
                db,
                dry_run=(mode == "dry"),
                upload=True,
                steam_covers=True,
            )
        # re-read rows from DB after commit
        db.expire_all()
        rows = db.query(M.DownloadListing).order_by(M.DownloadListing.id).all()

        local_ids = []
        steam_ids = []
        first_urls: dict[str, list[int]] = {}
        for r in rows:
            blob = _blob(r)
            if LOCAL_RE.search(blob):
                local_ids.append(int(r.id))
            imgs = list(r.images or [])
            first = str(imgs[0]).strip() if imgs else ""
            if first:
                first_urls.setdefault(first, []).append(int(r.id))
            if first and gi is not None and gi.is_steam_url(first):
                steam_ids.append(int(r.id))
        out["post"] = {
            "listings_with_local": len(local_ids),
            "local_ids": local_ids[:30],
            "listings_with_steam_cover": len(steam_ids),
            "steam_ids": steam_ids[:30],
            "local_refs": sum(len(LOCAL_RE.findall(_blob(r))) for r in rows),
        }
        host_counts: dict[str, int] = {}
        for u in first_urls:
            host_counts[urlsplit(u).netloc.lower()] = (
                host_counts.get(urlsplit(u).netloc.lower(), 0) + 1
            )
        out["cover_hosts"] = host_counts
        out["unique_cover_urls"] = len(first_urls)

        if mode in ("apply", "apply+cleanup"):
            sample = sorted(first_urls.keys())[:120]

            def check(u):
                return u, _probe(u, "GET")

            results = {}
            with ThreadPoolExecutor(max_workers=8) as ex:
                for u, res in ex.map(check, sample):
                    results[u] = res
            ok = sum(1 for st, ct in results.values() if st == 200 and ct.startswith("image/"))
            bad = {u: res for u, res in results.items() if not (res[0] == 200 and res[1].startswith("image/"))}
            out["verify"] = {
                "checked_unique_covers": len(sample),
                "ok_200_image": ok,
                "bad_count": len(bad),
                "bad_sample": dict(list(bad.items())[:10]),
                "ok_hosts": sorted(
                    {
                        urlsplit(u).netloc.lower()
                        for u, (st, ct) in results.items()
                        if st == 200 and ct.startswith("image/")
                    }
                ),
            }
        if mode == "apply+cleanup" and gi is not None:
            try:
                from app.services.orphan_files import cleanup_orphan_files

                stats = cleanup_orphan_files(db, dry_run=False, min_age_hours=1.0)
                out["cleanup"] = stats
            except Exception as exc:
                out["cleanup_err"] = repr(exc)[:300]
    finally:
        db.close()

    raw = json.dumps(out, ensure_ascii=False, default=str).encode()
    print("RESULT " + json.dumps(out, ensure_ascii=False, default=str)[:4000])
    print("B64Z:" + base64.b64encode(gzip.compress(raw, 9)).decode())


main()
