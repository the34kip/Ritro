"""Admin visit analytics (release 50): the panel's «آمار بازدید» reads.

Both routes need the ``view_analytics`` capability (the admin role has it by default
and the owner always has it; a content admin does not unless the owner turns it on).
The numbers come from the aggregated ``site_visits`` table, never from a stored visitor
identity.
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import current_user
from app.db.session import get_db
from app.models import User
from app.services import visits
from app.services.roles import CAPABILITY_DENIED_FA, has_capability

router = APIRouter(prefix="/api/admin/analytics", tags=["admin"])


def _analytics_actor(actor: User = Depends(current_user), db: Session = Depends(get_db)) -> User:
    if not has_capability(actor, "view_analytics", db):
        raise HTTPException(status_code=403, detail=CAPABILITY_DENIED_FA)
    return actor


@router.get("/visits")
def visits_report(days: int = Query(default=visits.DEFAULT_DAYS, ge=visits.MIN_DAYS, le=visits.MAX_DAYS),
                  _: User = Depends(_analytics_actor), db: Session = Depends(get_db)):
    """Totals (today, yesterday, 7 days, 30 days), a per-day series, top 15 paths and top listings."""
    return visits.visits_summary(db, days=days)


@router.get("/live")
def visits_live(_: User = Depends(_analytics_actor)):
    """Accepted pings in the last five minutes (in memory, this API process)."""
    return {"count": visits.live_count(), "window_seconds": visits.LIVE_WINDOW_SECONDS}
