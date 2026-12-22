"""Maintenance-mode status and the admin toggle (release 118)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import admin_user
from app.db.session import get_db
from app.models import User
from app.services import maintenance as service
from app.services.accounts import audit

router = APIRouter(tags=["maintenance"])


@router.get("/api/maintenance/status")
def maintenance_status(request: Request, db: Session = Depends(get_db)):
    """Public: whether the site is closed and whether this visitor may bypass the gate."""
    return service.status_payload(db, request)


class MaintenanceIn(BaseModel):
    enabled: bool


@router.get("/api/admin/maintenance")
def read_maintenance(request: Request, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    return {
        "enabled": service.is_enabled(db),
        "db_state": service.db_state(db),
        "env": service.env_state() or "auto",
        "bypass_key": service.bypass_key(),
        "bypass_query": service.BYPASS_QUERY,
        "bypass_cookie": service.BYPASS_COOKIE,
    }


@router.post("/api/admin/maintenance")
def set_maintenance(data: MaintenanceIn, request: Request,
                    user: User = Depends(admin_user), db: Session = Depends(get_db)):
    result = service.set_enabled(db, data.enabled, actor=user)
    audit(db, user.id, "maintenance.set", request, f"maintenance {result['state']}")
    db.commit()
    result.update({
        "db_state": service.db_state(db),
        "bypass_key": service.bypass_key(),
        "bypass_query": service.BYPASS_QUERY,
        "bypass_cookie": service.BYPASS_COOKIE,
    })
    return result
