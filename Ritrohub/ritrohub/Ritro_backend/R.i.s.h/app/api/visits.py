"""Public visit ping for the site analytics (release 50).

The browser sends one tiny POST per public page navigation. No auth, no cookie, no
visitor id is stored: the handler only validates the path, drops bots and admin/api/auth
paths, applies a light in-memory rate limit and upserts today's (Tehran) row in
``site_visits``. A skipped ping still answers 200 ``{"ok": true, "counted": false}`` so
the browser's beacon never produces an error.
"""
import logging

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.services import visits

log = logging.getLogger("ritro.visits")
router = APIRouter(prefix="/api/visits", tags=["visits"])


class VisitPingIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    path: str = Field(default="", max_length=512)


@router.post("/ping")
def ping_visit(data: VisitPingIn, request: Request, db: Session = Depends(get_db)):
    ip = request.client.host if request.client else "unknown"
    user_agent = request.headers.get("user-agent", "")
    try:
        return visits.record_hit(db, path=data.path, ip=ip, user_agent=user_agent)
    except Exception:
        # Counting a visit must never break a page navigation or leave a 500 in the log
        # storm of a busy day.
        db.rollback()
        log.exception("visit ping failed")
        return {"ok": False, "counted": False}
