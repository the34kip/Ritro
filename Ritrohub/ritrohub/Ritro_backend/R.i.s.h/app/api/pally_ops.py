"""Token-only operations endpoint for Pally's dedicated account.

``POST /api/pally/ops`` accepts ``Authorization: Bearer <PALLY_API_TOKEN>`` for an account
with role admin/owner whose API token carries the explicit ``ops`` scope (issued by
``scripts/manage_ops.py init-pally``). Cookie sessions are not accepted here, and ordinary
API tokens (without ``ops``) are refused even for an admin account, so the admin panel's
cookie-only invariant in ``app/api/deps.py`` stays intact.

Body: ``{"task": "feedback.list", "params": {...}}``. The handler registry and all logic
live in ``app/services/pally_ops.py``; this route only authenticates and dispatches.
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import bearer_token
from app.db.session import get_db
from app.models import User
from app.services import api_tokens, pally_ops

router = APIRouter(prefix="/api/pally", tags=["pally ops"])


class OpsIn(BaseModel):
    task: str = Field(min_length=1, max_length=80)
    params: dict[str, Any] | None = None
    arg: Any = None


@router.post("/ops")
def run_ops(data: OpsIn, request: Request, db: Session = Depends(get_db)):
    raw = bearer_token(request)
    if not raw:
        raise HTTPException(status_code=401, detail="توکن Pally لازم است.")
    row = api_tokens.lookup(db, raw)
    if row is None:
        raise HTTPException(status_code=401, detail="توکن معتبر یا منقضی نیست.")
    user = db.get(User, row.user_id)
    try:
        pally_ops.authorize_ops_token(user, row)
    except pally_ops.OpsError as exc:
        raise HTTPException(status_code=exc.status, detail=exc.message) from None
    api_tokens.touch(db, row)
    try:
        command_key = pally_ops.parse_task(data.task)
        params = dict(data.params) if isinstance(data.params, dict) and data.params else {}
        if not params and data.arg is not None:
            params = pally_ops.parse_params(command_key, [], extra_arg=data.arg)
        elif data.arg is not None:
            params = {**pally_ops.parse_params(command_key, [], extra_arg=data.arg), **params}
        result = pally_ops.dispatch(db, user, command_key, params)
    except pally_ops.OpsError as exc:
        raise HTTPException(status_code=exc.status, detail=exc.message) from None
    return {"ok": True, "result": result}
