"""Session-checked, signed delivery of hosted downloads (release 77).

Two endpoints:

* ``POST /api/downloads/{slug}/request`` — the only call a download button makes. It
  requires a signed-in account, resolves the part from the database (the client never
  sends a URL), counts the download when the file is ready, and answers either with a
  short-lived token URL (``/api/download/<token>``) or with ``ready: false`` so the page
  can show the calm «soon» placeholder instead of an error.
* ``GET /api/download/{token}`` — checks the signature, the expiry, the signed-in account
  and that the part still points at the same hosted file, then streams the file from
  FRONTEND_DIR/data (local mode) or redirects to a short-lived signed URL on
  DOWNLOAD_BASE_URL (remote mode).

External source-site links keep working as plain links; if an old client asks here for
one, it gets the address back, counted, exactly as before.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.deps import optional_token_user, require_scope
from app.core.rate_limit import limiter
from app.db.session import get_db
from app.models import DownloadListing, ListingEdition, User
from app.services import download_gate as gate
from app.services import game_links

router = APIRouter(prefix="/api", tags=["downloads"])

SIGN_IN_MESSAGE = "برای دانلود یه ورود کوچیک لازمه."
NOT_READY_MESSAGE = "فایل به زودی آماده میشود."
UNAVAILABLE_MESSAGE = "فایل هنوز روی سرور آماده نیست."


class DownloadRequestIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    part: int = Field(default=1, ge=1)
    edition_id: int | None = None


def _require_user(request: Request, response: Response,
                  db: Session = Depends(get_db)) -> User:
    """Signed-in account (cookie or bearer), or the same Persian 401 the forms show."""
    user = optional_token_user(request, response, db)
    if user is None:
        raise HTTPException(status_code=401, detail=SIGN_IN_MESSAGE)
    return user


def _resolve_part(db: Session, row: DownloadListing, edition_id: int | None,
                  part_number: int) -> tuple[int | None, dict] | None:
    """(edition_id, part) for a click, always read from the database, never the client.

    With an edition id, that edition's own parts; without one, the listing's own parts.
    A listing whose parts live only inside its editions falls back to the default edition
    (then the first one with parts), which keeps old ``/go?part=N`` links working.
    """
    index = max(1, int(part_number or 1)) - 1
    if edition_id:
        edition = (db.query(ListingEdition)
                     .filter(ListingEdition.id == int(edition_id),
                             ListingEdition.listing_id == row.id).first())
        if not edition:
            return None
        parts = [p for p in (edition.download_parts or []) if isinstance(p, dict)]
        if not parts:
            # Same fallback the listing page uses: only the default edition (else the first
            # edition) shows the listing's own parts when it has none of its own.
            editions = (db.query(ListingEdition)
                          .filter(ListingEdition.listing_id == row.id)
                          .order_by(ListingEdition.sort_order.asc(), ListingEdition.id.asc()).all())
            default = (next((e for e in editions if e.is_default and e.kind == "edition"), None)
                       or (editions[0] if editions else None))
            if default is not None and default.id == edition.id:
                parts = [p for p in (row.download_parts or []) if isinstance(p, dict)]
        if 0 <= index < len(parts):
            return edition.id, parts[index]
        return None
    parts = [p for p in (row.download_parts or []) if isinstance(p, dict)]
    if parts:
        if 0 <= index < len(parts):
            return None, parts[index]
        return None
    editions = (db.query(ListingEdition)
                  .filter(ListingEdition.listing_id == row.id)
                  .order_by(ListingEdition.sort_order.asc(), ListingEdition.id.asc()).all())
    ordered = ([e for e in editions if e.is_default and e.kind == "edition"]
               + [e for e in editions if not (e.is_default and e.kind == "edition")])
    for edition in ordered:
        rows = [p for p in (edition.download_parts or []) if isinstance(p, dict)]
        if rows:
            if 0 <= index < len(rows):
                return edition.id, rows[index]
            return None
    return None


def _issue_for_part(row: DownloadListing, user: User, edition_id: int | None,
                    part: dict, part_number: int, db: Session) -> dict:
    url = str(part.get("url") or "").strip()
    if not url:
        return {"ready": False, "code": "not_ready", "message": NOT_READY_MESSAGE}
    key = gate.hosted_key(url)
    if key is None:
        # External source-site link: count it and hand the address back (old clients only).
        row.download_count = (row.download_count or 0) + 1
        db.commit()
        return {"ready": True, "external": True, "url": url, "code": "external"}
    if not gate.is_ready(key):
        # Not uploaded yet / download server not configured: calm placeholder, no count.
        return {"ready": False, "code": "not_ready", "message": NOT_READY_MESSAGE}
    row.download_count = (row.download_count or 0) + 1
    db.commit()
    filename = gate.download_filename(key, str(part.get("label") or ""))
    token = gate.issue_token(user_id=user.id, listing_id=row.id, key=key,
                             edition_id=edition_id, part=part_number, filename=filename)
    return {"ready": True, "url": f"/api/download/{token}", "filename": filename,
            "expires_in": gate.token_ttl()}


@router.post("/downloads/{slug}/request")
def request_download(slug: str, data: DownloadRequestIn, request: Request, response: Response,
                     user: User = Depends(_require_user), db: Session = Depends(get_db)):
    """What a download button calls: session check, permission check, count, token."""
    limiter.check(request, bucket="download-request", limit=600, window_seconds=3600)
    require_scope(request, "read")
    row = db.query(DownloadListing).filter(DownloadListing.slug == slug).first()
    if not row or row.status != "approved":
        raise HTTPException(status_code=404, detail="این آیتم پیدا نشد.")
    found = _resolve_part(db, row, data.edition_id, data.part)
    if found is None:
        # No file has been attached yet: the page shows the «soon» placeholder, not an error.
        return JSONResponse({"ready": False, "code": "not_ready",
                             "message": NOT_READY_MESSAGE}, status_code=200)
    edition_id, part = found
    result = _issue_for_part(row, user, edition_id, part, int(data.part), db)
    return JSONResponse(result, status_code=200)


@router.get("/download/{token}")
def download_file(token: str, request: Request, response: Response,
                  user: User = Depends(_require_user), db: Session = Depends(get_db)):
    """Stream the hosted file itself, or redirect to a signed URL on the download server."""
    limiter.check(request, bucket="download-file", limit=1200, window_seconds=3600)
    require_scope(request, "read")
    try:
        payload = gate.verify_token(token)
    except gate.DownloadTokenError as exc:
        status = 410 if exc.code == "expired" else 400
        raise HTTPException(status_code=status, detail=exc.message) from None
    if int(payload.get("u") or 0) != int(user.id):
        raise HTTPException(status_code=403, detail="این لینک دانلود برای حساب تو صادر نشده.")
    row = db.get(DownloadListing, int(payload.get("l") or 0))
    if not row or row.status != "approved":
        raise HTTPException(status_code=404, detail="این آیتم پیدا نشد.")
    key = str(payload.get("k") or "")
    edition_id = int(payload.get("e") or 0) or None
    part_number = int(payload.get("p") or 1)
    found = _resolve_part(db, row, edition_id, part_number)
    if found is None:
        raise HTTPException(status_code=404, detail="این لینک دانلود دیگر معتبر نیست.")
    _edition_id, part = found
    if gate.hosted_key(str(part.get("url") or "")) != key:
        # The publisher changed this part since the token was issued.
        raise HTTPException(status_code=404, detail="این لینک دانلود دیگر معتبر نیست.")
    filename = gate.download_filename(key, str(payload.get("f") or ""))
    headers = {"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"}
    if gate.remote_enabled():
        # Release 78: the download server's path scheme is Download/<Kind>/<slug>/<version
        # or filename>; the single mapping helper lives in app.services.download_gate.
        related_game = (game_links.game_for(db, row)
                        if (row.kind or "") in game_links.MOD_KINDS else None)
        public_path = gate.storage_path_for_listing(
            row, filename=filename,
            game_title=(related_game.title if related_game else ""),
        )
        target = gate.remote_signed_url(key, path=public_path)
        if not target:
            raise HTTPException(status_code=503, detail="سرور دانلود در دسترس نیست.")
        return RedirectResponse(target, status_code=307, headers=headers)
    path = gate.local_file(key)
    if not path or not path.is_file() or path.stat().st_size <= 0:
        raise HTTPException(status_code=404, detail=UNAVAILABLE_MESSAGE,
                            headers={"X-Download-Not-Ready": "1"})
    return FileResponse(path, media_type="application/octet-stream",
                        filename=filename, headers=headers)
