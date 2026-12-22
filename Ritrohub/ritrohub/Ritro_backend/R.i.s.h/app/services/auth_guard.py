"""Sign-in protection: one-time flows, failure backoff and the audit trail (R1-lite18).

Sign-in is GitHub or Steam only, so the attacks that matter are cheap: someone replaying a
callback, someone stuffing the start route, someone failing repeatedly. This module gives
the two provider routers one shared answer:

* **one-time state** — every start writes an ``auth_flows`` row (a digest of the state, the
  provider, the mode, the IP and the device id). A callback must match an unused row that
  is younger than ``FLOW_TTL`` and is consumed with ``UPDATE … WHERE used_at IS NULL``, so
  a replayed or foreign state fails even if the cookie was copied. A callback without a row
  this browser started is refused.
* **failure backoff** — eight failures inside 15 minutes block that IP (and that account,
  when known) for five minutes; every further failure doubles the wait up to 15 minutes.
  Storage is in-process, like the non-Redis rate limiter: one uvicorn worker is the
  documented setup. The owner softened this in R1-lite21 so a shared connection — a
  university, an office, a CGNAT — meets a wall only after real abuse.
* **the audit trail** — every failure is written to ``audit_log`` as
  ``auth.failed.<bad_state|provider_error|blocked|rate_limited>`` with the provider and the
  reason, which is exactly what the panel's audit view lists.

The clock is the server's; nothing here reads a client timestamp.
"""
from __future__ import annotations

import hashlib
import time
from datetime import datetime, timedelta, timezone
from threading import Lock

from fastapi import Request
from sqlalchemy.orm import Session

from app.core.security import digest_token
from app.models import AuthFlow, User
from app.services.accounts import audit, client_ip

FLOW_TTL = 600                 # ten minutes to finish a sign-in
FAIL_WINDOW = 900              # failures are counted over fifteen minutes
FAIL_THRESHOLD = 8             # this many failures start the backoff
BLOCK_BASE = 300               # first block: five minutes
BLOCK_MAX = 900                # never longer than fifteen minutes
_flows: dict[str, dict] = {}
_lock = Lock()


def _now_ts() -> float:
    return time.monotonic()


def _state_hash(state: str) -> str:
    return hashlib.sha256(f"ritro-flow:{state}".encode("utf-8")).hexdigest()


# --- one-time flows ---------------------------------------------------------------

def start_flow(db: Session, request: Request | None, provider: str, state: str,
               *, mode: str = "login", user_id: int | None = None) -> AuthFlow:
    """Record a started flow before the browser leaves for the provider."""
    now = datetime.now(timezone.utc)
    # Housekeeping: a flow is useless after the signed cookie's own ten minutes.
    db.query(AuthFlow).filter(AuthFlow.created_at < now - timedelta(hours=2)).delete(synchronize_session=False)
    from app.services.sessions import request_device_id
    row = AuthFlow(state_hash=_state_hash(state), provider=provider[:16], mode=mode[:16],
                   user_id=user_id, ip=(client_ip(request) if request else "")[:64],
                   device_id=request_device_id(request), created_at=now)
    db.add(row)
    return row


def consume_flow(db: Session, request: Request | None, provider: str, state: str,
                 *, mode: str | None = None) -> AuthFlow | None:
    """Return the flow this state belongs to and mark it used, or None.

    ``mode`` is checked when given (a Steam link flow is not a Steam login flow). The
    UPDATE is conditional, so two callbacks racing on one state cannot both win.
    """
    if not state:
        return None
    now = datetime.now(timezone.utc)
    query = db.query(AuthFlow).filter(AuthFlow.state_hash == _state_hash(state),
                                      AuthFlow.provider == provider[:16])
    if mode:
        query = query.filter(AuthFlow.mode == mode)
    row = query.first()
    if row is None:
        return None
    created = row.created_at if row.created_at.tzinfo else row.created_at.replace(tzinfo=timezone.utc)
    if row.used_at is not None or created + timedelta(seconds=FLOW_TTL) <= now:
        return None
    changed = (db.query(AuthFlow)
                 .filter(AuthFlow.id == row.id, AuthFlow.used_at.is_(None))
                 .update({"used_at": now}, synchronize_session=False))
    if not changed:
        return None
    db.flush()
    return row


# --- failure backoff ---------------------------------------------------------------

def _prune(entry: dict, now: float) -> None:
    entry["times"] = [stamp for stamp in entry["times"] if now - stamp <= FAIL_WINDOW]


def blocked_seconds(*keys: str | None) -> int:
    """How long this IP/account must wait, in seconds (0 when it may try now)."""
    now = _now_ts()
    longest = 0
    with _lock:
        for key in keys:
            if not key:
                continue
            entry = _flows.get("fail:" + key)
            if entry and entry.get("until", 0) > now:
                longest = max(longest, int(entry["until"] - now))
    return longest


def note_failure(*keys: str | None) -> int:
    """Count one failure and return the wait it earns (0 while still under the threshold)."""
    now = _now_ts()
    wait = 0
    with _lock:
        for key in keys:
            if not key:
                continue
            entry = _flows.setdefault("fail:" + key, {"times": [], "until": 0.0, "level": 0})
            _prune(entry, now)
            entry["times"].append(now)
            if len(entry["times"]) >= FAIL_THRESHOLD:
                entry["level"] = min(entry.get("level", 0) + 1, 6)
                wait = min(BLOCK_MAX, BLOCK_BASE * (2 ** (entry["level"] - 1)))
                entry["until"] = now + wait
    return wait


def note_success(*keys: str | None) -> None:
    """A completed sign-in clears the failure record for that IP and account."""
    with _lock:
        for key in keys:
            if key:
                _flows.pop("fail:" + key, None)


def keys_for(request: Request | None, account: str | int | None = None) -> list[str]:
    ip = (client_ip(request) if request else "") or ""
    out = [f"ip:{ip}"] if ip else []
    if account not in (None, "", 0):
        out.append(f"account:{account}")
    return out


def log_failure(db: Session, request: Request | None, provider: str, reason: str,
                *, user_id: int | None = None, detail: str = "") -> None:
    """Write the failure to the audit log with one of the four documented reasons."""
    reason = reason if reason in {"bad_state", "provider_error", "blocked", "rate_limited"} else "provider_error"
    audit(db, user_id, f"auth.failed.{reason}", request, f"{provider}: {detail}"[:300])
    db.commit()


def account_key(user: User | None) -> str | None:
    if user is None:
        return None
    return f"user:{user.id}"
