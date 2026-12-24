"""Idempotent patch: send a new game's main cover art to the Ritro media host.

Runs on the Actions runner after ops/patch_weekly_games.py, before the crawler file is
shipped to the server (same pattern as patch_weekly_games.py). It adds:

  * a loader for ops/media_upload.py (shipped to the container as /tmp/media_upload.py)
    plus a small upload_main_art() that fetches a Steam cover, uploads it with the
    X-Upload-Token header and keeps the returned URL only when it loads again;
  * phase 3 (art): a pending listing with no media-host cover gets its Steam cover uploaded
    once and the media URL becomes the listing's main art;
  * phase 6 (new games): a new game's main cover art is uploaded and stored as the listing
    cover, with the direct Steam URL as fallback everywhere else.

Without a token, or when the host or upload fails, every path keeps the direct Steam CDN
URL exactly as it is today. Nothing else in the crawler changes.

Run: python3 ops/patch_media_art.py   (safe to run twice)
"""
from __future__ import annotations

import io
import os
import sys

TARGET = os.path.join(os.path.dirname(os.path.abspath(__file__)), "weekly_crawler.py")
MARK = "# PATCH-MEDIA-ART"

HELPERS = '''MEDIA_UPLOADER_PATH = "/tmp/media_upload.py"


def media_uploader():
    """ops/media_upload.py, loaded from the container copy or beside this file."""
    try:
        import importlib.util as _ilu
        for cand in (MEDIA_UPLOADER_PATH, os.path.join(os.path.dirname(os.path.abspath(__file__)), "media_upload.py")):
            if os.path.isfile(cand):
                spec = _ilu.spec_from_file_location("ritro_media_upload", cand)
                mod = _ilu.module_from_spec(spec)
                spec.loader.exec_module(mod)
                return mod
    except Exception:
        pass
    return None


def media_token_ready():
    mod = media_uploader()
    try:
        return bool(mod and mod.media_token())
    except Exception:
        return False


def is_media_url(url):
    text = str(url or "")
    if not text:
        return False
    if "media.cypressgames.ir" in text:
        return True
    mod = media_uploader()
    try:
        host = (mod.media_base() if mod else "").split("://")[-1].split("/")[0]
    except Exception:
        host = ""
    return bool(host and host in text)


def upload_main_art(appid, cover_url):
    """Main cover art -> media host; "" means keep the direct Steam URL."""
    if not cover_url:
        return ""
    mod = media_uploader()
    if mod is None:
        return ""
    data, ctype, _ = http_get(cover_url, timeout=15, limit=4000000)
    if not data:
        return ""
    ext = "png" if str(cover_url).lower().split("?")[0].endswith(".png") else "jpg"
    ctype = "image/png" if ext == "png" else "image/jpeg"
    try:
        res = mod.upload_bytes(data, "steam-%d-cover.%s" % (int(appid), ext), directory="images", content_type=ctype)
    except Exception:
        return ""
    return str((res or {}).get("url") or "")

'''

OLD_ART_INIT = '''            art_info = {"source": "steam-cdn", "checked": 0, "updated_count": 0, "updated": [], "unchanged": 0, "failed": []}'''
NEW_ART_INIT = '''            art_info = {"source": "steam-cdn+media-main", "checked": 0, "updated_count": 0, "updated": [], "unchanged": 0, "failed": [], "media_uploads": 0, "media_failed": 0, "media_urls": []}  # PATCH-MEDIA-ART'''

OLD_ART_COVER = '''                    cover = art["cover"]
                    shots = art["shots"][:5]
                    want_images = [cover] + [s for s in shots if s != cover]'''
NEW_ART_COVER = '''                    cover = art["cover"]
                    shots = art["shots"][:5]
                    media_cover = ""
                    for img in (r.images or []):
                        if isinstance(img, str) and is_media_url(img):
                            media_cover = img
                            break
                    if (not media_cover and not DRY and r.status == "pending"
                            and art_info["media_uploads"] < int(ARGS.get("media_limit") or 12)
                            and media_token_ready()):
                        media_cover = upload_main_art(appid, cover)
                        if media_cover:
                            art_info["media_uploads"] += 1
                            art_info["media_urls"].append({"id": r.id, "appid": appid, "url": media_cover})
                        else:
                            art_info["media_failed"] += 1
                    if media_cover:
                        cover = media_cover
                    want_images = [cover] + [s for s in shots if s != cover]  # PATCH-MEDIA-ART'''

OLD_ART_REPORT = '''                art_info["updated"] = art_info["updated"][:30]
                art_info["failed"] = art_info["failed"][:20]'''
NEW_ART_REPORT = '''                art_info["updated"] = art_info["updated"][:30]
                art_info["failed"] = art_info["failed"][:20]
                art_info["media_urls"] = art_info["media_urls"][:20]  # PATCH-MEDIA-ART'''

OLD_GAMES_INIT = '''            ginfo = {"appids": 0, "tried": 0, "no_match": 0, "no_live_download": 0, "created": [], "would_create": [], "failed": 0}'''
NEW_GAMES_INIT = '''            ginfo = {"appids": 0, "tried": 0, "no_match": 0, "no_live_download": 0, "created": [], "would_create": [], "failed": 0, "media_uploads": 0}  # PATCH-MEDIA-ART'''

OLD_GAMES_COVER = '''                        images = ([cover] if cover else []) + [s for s in shots if s != cover][:5]'''
NEW_GAMES_COVER = '''                        main_art = ""
                        if cover and not DRY:
                            main_art = upload_main_art(appid, cover)
                            if main_art:
                                ginfo["media_uploads"] = int(ginfo.get("media_uploads") or 0) + 1
                        main_cover = main_art or cover
                        images = ([main_cover] if main_cover else []) + [s for s in shots if s != main_cover][:5]  # PATCH-MEDIA-ART'''

OLD_GAMES_GM = '''"gallery_media": steam_gallery_media(cover, shots), "requirements_min"'''
NEW_GAMES_GM = '''"gallery_media": steam_gallery_media(main_cover, shots), "requirements_min"'''

PAIRS = [
    (OLD_ART_INIT, NEW_ART_INIT),
    (OLD_ART_COVER, NEW_ART_COVER),
    (OLD_ART_REPORT, NEW_ART_REPORT),
    (OLD_GAMES_INIT, NEW_GAMES_INIT),
    (OLD_GAMES_COVER, NEW_GAMES_COVER),
    (OLD_GAMES_GM, NEW_GAMES_GM),
]


def main():
    if not os.path.isfile(TARGET):
        print("patch_media_art: target missing " + TARGET, file=sys.stderr)
        return 1
    src = io.open(TARGET, encoding="utf-8").read()
    if MARK in src and "def upload_main_art(" in src:
        print("patch_media_art: already applied")
        return 0
    out = src
    if "def upload_main_art(" not in out:
        anchor = "\n\ndef run():\n"
        if anchor not in out:
            print("patch_media_art: run() anchor not found", file=sys.stderr)
            return 4
        out = out.replace(anchor, "\n\n" + HELPERS + "\ndef run():\n", 1)
    missing = []
    for old, new in PAIRS:
        if old in out:
            out = out.replace(old, new, 1)
        elif new not in out:
            missing.append(old.strip().splitlines()[0][:70])
    if missing:
        print("patch_media_art: anchors missing: " + "; ".join(missing), file=sys.stderr)
        return 2
    io.open(TARGET, "w", encoding="utf-8").write(out)
    print("patch_media_art: applied")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
