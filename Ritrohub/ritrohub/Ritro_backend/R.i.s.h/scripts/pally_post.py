#!/usr/bin/env python3
"""Create (or update) one site post as the Pally account.

Run inside the API container:

    docker exec ritro1-api-1 python scripts/pally_post.py --payload-b64 <base64 JSON>
    docker exec ritro1-api-1 python scripts/pally_post.py --payload-file /tmp/post.json

The payload uses the same fields as the publishing panel (title, kind, summary,
description, body, source_ids, download_parts, tags, contributor_name, ...) plus
``status`` ("approved" | "pending", default approved) and ``update`` (true to edit an
existing post with the same title instead of refusing).
"""
from __future__ import annotations

import argparse
import base64
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.db.session import SessionLocal  # noqa: E402
from app.services import urls as site_urls  # noqa: E402

PUBLIC_ORIGIN = "https://ritrohub.ir"


def _load_payload(args) -> dict:
    if args.payload_b64:
        raw = base64.b64decode(args.payload_b64.encode("ascii")).decode("utf-8")
    elif args.payload_file:
        raw = Path(args.payload_file).read_text(encoding="utf-8")
    else:
        raw = sys.stdin.read()
    return json.loads(raw or "{}")


def _result(row, *, existing: bool = False, updated: bool = False) -> dict:
    path = site_urls.listing_path(row)
    return {
        "ok": True,
        "existing": existing,
        "updated": updated,
        "id": row.id,
        "title": row.title,
        "kind": row.kind,
        "status": row.status,
        "slug": row.slug,
        "path": path,
        "url": PUBLIC_ORIGIN + path,
        "contributor_name": row.contributor_name or "",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Create or update a site post as Pally.")
    parser.add_argument("--payload-b64", default="", help="base64-encoded JSON payload")
    parser.add_argument("--payload-file", default="", help="path to a JSON payload file")
    parser.add_argument("--as", dest="as_user", default="pally", help="actor username (default pally)")
    args = parser.parse_args()

    from sqlalchemy import func
    from app.models import DownloadListing, User
    from app.services import downloads as download_service
    from app.services import image_mirror, telegram_channel
    from app.services.accounts import audit
    from app.services.tags import recount_tags
    from app.api.downloads import _apply_lists, _apply_tags, _create_listing

    db = SessionLocal()
    try:
        actor = db.query(User).filter(func.lower(User.username) == str(args.as_user).strip().lower()).first()
        if actor is None or not actor.is_active:
            raise SystemExit(f"account «{args.as_user}» not found or inactive")
        if actor.role not in ("admin", "owner"):
            raise SystemExit(f"account «{args.as_user}» is not admin (role={actor.role})")

        payload = _load_payload(args)
        status = str(payload.get("status") or "approved").strip().lower()
        if status not in ("approved", "pending"):
            raise SystemExit("status must be approved or pending")

        try:
            clean = download_service.validate_listing_payload(payload, require_parts=False)
        except download_service.DownloadValidationError as exc:
            raise SystemExit(f"{exc.field}: {exc.message}")
        if clean.get("images"):
            try:
                clean["images"] = image_mirror.validate_and_mirror_images(clean.get("images") or [])
            except ValueError as exc:
                raise SystemExit(str(exc))
        source_ids = payload.get("source_ids")
        client_ids = payload.get("client_ids")
        if source_ids is None and payload.get("source_id") is not None:
            source_ids = [payload.get("source_id")]
        try:
            sources, clients = _apply_lists(db, clean, source_ids=source_ids, client_ids=client_ids)
        except download_service.DownloadValidationError as exc:
            raise SystemExit(f"{exc.field}: {exc.message}")

        if status == "approved":
            has_parts = bool(clean.get("download_parts"))
            if not has_parts:
                raise SystemExit("an approved post needs at least one download link (download_parts)")
            if not sources and not (clean.get("source_site_name") or "").strip():
                raise SystemExit("an approved post needs at least one source site (source_ids)")

        existing = (db.query(DownloadListing)
                      .filter(DownloadListing.title == clean["title"])
                      .order_by(DownloadListing.id.asc()).first())
        if existing is not None:
            if not payload.get("update"):
                print(json.dumps(_result(existing, existing=True), ensure_ascii=False))
                return 0
            clean = _apply_tags(db, clean, actor)
            for key in ("kind", "summary", "description", "body", "source_site_name",
                        "source_site_url", "source_site_logo", "images", "gallery_media",
                        "download_parts", "tags", "tags_pending", "contributor_name",
                        "version", "file_size_label", "file_format", "ai_declared"):
                if key in clean:
                    setattr(existing, key, clean[key])
            if status == "approved":
                existing.status = "approved"
                existing.published_at = existing.published_at or datetime.now(timezone.utc)
            recount_tags(db, list(existing.tags or []))
            audit(db, actor.id, "download.updated", None, f"listing {existing.id}")
            db.commit()
            db.refresh(existing)
            print(json.dumps(_result(existing, existing=True, updated=True), ensure_ascii=False))
            return 0

        row = _create_listing(db, None, actor, clean, status=status,
                              sources=sources, clients=clients)
        if status == "approved":
            try:
                if telegram_channel.post_listing(db, row) is not None:
                    db.commit()
                    db.refresh(row)
            except Exception:                                   # noqa: BLE001 - never block a publish
                pass
        print(json.dumps(_result(row), ensure_ascii=False))
        return 0
    finally:
        db.close()



if __name__ == "__main__":
    raise SystemExit(main())
