"""The account's own game achievements pushed by the launcher (release 105).

``POST /api/account/achievements/sync`` takes a batch of achievement rows from the
RitroHub launcher (API token or session cookie) and upserts them; ``GET
/api/account/achievements`` returns the grouped list with per-game completion, and the
public member profile includes the same summary. Icons are never stored or uploaded —
only the Steam icon hash, so the frontend builds the CDN hotlink itself.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import require_scope, token_user
from app.core.rate_limit import limiter
from app.db.session import get_db
from app.models import User
from app.services import achievements as achievement_service
from app.services.accounts import audit

router = APIRouter(prefix="/api/account/achievements", tags=["achievements"])


class AchievementRowIn(BaseModel):
    appid: int
    api_name: str = Field(min_length=1, max_length=191)
    unlocked: bool = False
    unlocked_at: str | None = Field(default=None, max_length=40)
    game_title: str | None = Field(default=None, max_length=200)
    icon_hash: str | None = Field(default=None, max_length=80)


class AchievementsSyncIn(BaseModel):
    achievements: list[AchievementRowIn] = Field(default_factory=list)


@router.get("")
@router.get("/")
def my_achievements(request: Request, user: User = Depends(token_user),
                    db: Session = Depends(get_db)):
    """This account's achievements grouped per game, with completion percent and counts."""
    require_scope(request, "read")
    return achievement_service.for_user(db, user.id)


@router.post("/sync")
def sync_achievements(data: AchievementsSyncIn, request: Request,
                      user: User = Depends(token_user), db: Session = Depends(get_db)):
    """Batch upsert the launcher's local achievements; an unlock never goes back to locked."""
    require_scope(request, "read")
    if len(data.achievements) > achievement_service.MAX_BATCH:
        raise HTTPException(status_code=413,
                            detail=f"هر بار حداکثر {achievement_service.MAX_BATCH} دستاورد می‌شود فرستاد.")
    limiter.check(request, bucket="achievements-sync", limit=120, window_seconds=3600,
                  key=f"user:{user.id}",
                  message="همگام‌سازی دستاوردها بیش از حد مجاز شد؛ یه ساعت دیگه دوباره امتحان کن.")
    rows = [item.model_dump() for item in data.achievements]
    result = achievement_service.upsert_for_user(db, user.id, rows)
    audit(db, user.id, "account.achievements_sync", request,
          f"received {result.get('received', 0)} added {result.get('added', 0)} updated {result.get('updated', 0)}")
    db.commit()
    return {"ok": True, **result, "summary": achievement_service.for_user(db, user.id)}
