"""Owner-only settings for the weekly backup to a private GitHub repo.

All routes ask ``owner_user`` on the server: an admin or content admin gets 403.  The
GitHub token is write-only: GET answers ``has_token`` only, PATCH with a blank token leaves
the stored one unchanged, and the token never appears in an audit row, a log line or an
error string.
"""
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import owner_user
from app.db.session import get_db
from app.models import User
from app.services import github_backup
from app.services.accounts import audit

router = APIRouter(prefix="/api/admin/owner/backup", tags=["owner backup"])


class BackupSettingsIn(BaseModel):
    enabled: bool | None = None
    repo: str | None = Field(default=None, max_length=120)
    branch: str | None = Field(default=None, max_length=100)
    token: str | None = Field(default=None, max_length=500)
    day: str | None = Field(default=None, max_length=8)
    time: str | None = Field(default=None, max_length=8)
    keep_last: int | None = None


@router.get("/github")
def get_backup_settings(_: User = Depends(owner_user), db: Session = Depends(get_db)):
    # Cheap lazy check: if the systemd timer is not installed and the last backup is older
    # than 7 days, one backup starts in a guarded background thread.
    github_backup.schedule_lazy_if_due(db)
    return github_backup.public_config(db)


@router.patch("/github")
def update_backup_settings(data: BackupSettingsIn, request: Request,
                           actor: User = Depends(owner_user), db: Session = Depends(get_db)):
    try:
        clean = github_backup.validate_inputs(
            enabled=data.enabled, repo=data.repo, branch=data.branch, token=data.token,
            day=data.day, time_value=data.time, keep_last=data.keep_last,
        )
    except github_backup.BackupConfigError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    changed = github_backup.save_config(db, clean, updated_by=actor.id)
    # Only field names go into the audit row: never the token.
    audit(db, actor.id, "owner.backup_update", request,
          "fields: " + ", ".join(changed or ["—"]))
    db.commit()
    return github_backup.public_config(db)


@router.post("/github/run")
def run_backup_now(request: Request, actor: User = Depends(owner_user),
                   db: Session = Depends(get_db)):
    result = github_backup.run_backup(db, dry_run=False, trigger="manual")
    audit(db, actor.id, "owner.backup_run", request,
          f"{result.get('status')} rows={result.get('total_rows', 0)} date={result.get('date', '—')}")
    db.commit()
    return result
