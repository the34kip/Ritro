"""GameBanana import API (release 54).

Two routes under ``/api/admin/import``:

* ``POST /mod`` — create or update one draft listing from a GameBanana record (or a
  launcher/tool record). Gated on ``publish_listings`` or ``moderate_listings`` and accepts
  either the admin session cookie or ``Authorization: Bearer <token>`` where the token
  belongs to an account that has that capability (the Windows client's token).
* ``POST /run`` — record one finished pipeline batch (time + counts) for the dashboard's
  «وضعیت آخرین اجرای گیم‌بانانا» line.

The heavy lifting lives in ``app.services.import_mods``; this module is only auth, error
mapping and the HTTP shape.
"""
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from app.api.deps import bearer_token, current_user, field_error
from app.db.session import get_db
from app.models import User
from app.schemas.import_mods import ImportRunIn, ModImportIn
from app.services import import_mods
from app.services import telegram_channel
from app.services.downloads import DownloadValidationError
from app.services.roles import has_capability

router = APIRouter(prefix="/api/admin/import", tags=["import"])


def _require_import_capability(user: User, db: Session) -> None:
    if not (has_capability(user, "publish_listings", db)
            or has_capability(user, "moderate_listings", db)):
        raise HTTPException(
            status_code=403,
            detail="این عملیات برای حساب تو باز نیست؛ از مالک بخواه دسترسی انتشار یا بررسی مطلب را روشن کند.",
        )


def import_actor(request: Request, response: Response, db: Session = Depends(get_db)) -> User:
    """Session cookie or a Bearer token whose account holds the import capability."""
    if (request.headers.get("authorization") or "").strip():
        from app.services import api_tokens
        raw = bearer_token(request)
        row = api_tokens.lookup(db, raw or "")
        if row is None:
            raise HTTPException(status_code=401, detail="توکن نامعتبر یا منقضی است.")
        user = db.get(User, row.user_id)
        if not user or not user.is_active:
            raise HTTPException(status_code=401, detail="حساب در دسترس نیست.")
        api_tokens.touch(db, row)
        request.state.auth_method = "token"
        request.state.token_scopes = set(row.scopes or [])
        request.state.api_token_id = row.id
    else:
        user = current_user(request, response, db)
    _require_import_capability(user, db)
    return user


@router.post("/mod")
def import_mod(data: ModImportIn, request: Request, response: Response,
               background_tasks: BackgroundTasks,
               actor: User = Depends(import_actor), db: Session = Depends(get_db)):
    """Create or update a draft listing from one GameBanana mod record.

    Deduplicates by ``source_url`` (an existing import updates its listing and answers
    ``action: "updated"``). Status stays ``pending`` (the /admin/drafts list) unless the
    caller passes ``publish: true``.
    """
    try:
        result = import_mods.import_mod_record(db, data, actor, request)
    except DownloadValidationError as exc:
        raise field_error(exc.field, exc.message) from None
    response.status_code = 201 if result["action"] == "created" else 200
    if result.get("telegram_queued"):
        background_tasks.add_task(telegram_channel.flush_outbox_background)
    return result


@router.post("/run")
def import_run(data: ImportRunIn, request: Request,
               actor: User = Depends(import_actor), db: Session = Depends(get_db)):
    """Record one finished pipeline batch for the dashboard line."""
    return import_mods.record_run(db, data, actor)
