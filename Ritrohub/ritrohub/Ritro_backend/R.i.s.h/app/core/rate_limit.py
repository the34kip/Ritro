"""Rate limiting with an in-process fallback or shared Redis fixed windows.

Redis is optional on purpose: Iranian hosts often cannot pull or keep a Redis
container, and a missing cache must never keep the site from booting.

- RATE_LIMIT_BACKEND=redis + a reachable REDIS_URL → fixed windows shared by every
  API process (the right setting for several workers).
- RATE_LIMIT_BACKEND=redis + empty REDIS_URL, or Redis unreachable → the in-process
  sliding window is used and a warning is logged once. Limits still apply, but each
  API process counts on its own, so run a single uvicorn worker in that mode.
"""
import logging
from collections import defaultdict, deque
from threading import Lock
from time import monotonic, time

from fastapi import HTTPException, Request

from app.core.config import settings

log = logging.getLogger("ritro.rate_limit")

# After a failed connection, do not retry Redis on every request.
_REDIS_RETRY_SECONDS = 60.0


class SlidingWindowLimiter:
    def __init__(self):
        self._events = defaultdict(deque)
        self._lock = Lock()
        self._redis = None
        self._redis_down_until = 0.0
        self._warned: set[str] = set()

    # --- shared backend helpers -------------------------------------------------
    def shared_backend_configured(self) -> bool:
        return (str(settings.rate_limit_backend or "").strip().lower() == "redis"
                and bool(str(settings.redis_url or "").strip()))

    def shared_backend_active(self) -> bool:
        """True only when Redis is configured and known to be reachable right now."""
        return self.shared_backend_configured() and self._redis is not None

    def _warn_once(self, key: str, message: str) -> None:
        if key in self._warned:
            return
        self._warned.add(key)
        log.warning(message)

    def _client(self):
        if self._redis is not None:
            return self._redis
        if not str(settings.redis_url or "").strip():
            return None
        if monotonic() < self._redis_down_until:
            return None
        try:
            import redis
            client = redis.Redis.from_url(str(settings.redis_url).strip(), socket_connect_timeout=1.5,
                socket_timeout=1.5, health_check_interval=30, decode_responses=True)
            client.ping()
            self._redis = client
            self._redis_down_until = 0.0
            log.info("Shared rate-limit backend (Redis) is reachable.")
            return client
        except Exception as exc:
            self._redis = None
            self._redis_down_until = monotonic() + _REDIS_RETRY_SECONDS
            self._warn_once(
                "redis-unreachable",
                "Redis is not reachable (%s); falling back to the in-process rate limiter. "
                "Limits stay in force per API process until Redis returns." % type(exc).__name__,
            )
            return None

    def _mark_redis_down(self, exc: Exception) -> None:
        self._redis = None
        self._redis_down_until = monotonic() + _REDIS_RETRY_SECONDS
        self._warn_once(
            "redis-error",
            "Redis rate-limit call failed (%s); using the in-process limiter for the next %ds."
            % (type(exc).__name__, int(_REDIS_RETRY_SECONDS)),
        )

    # --- the check --------------------------------------------------------------
    def check(self, request: Request, *, bucket: str, limit: int, window_seconds: int = 60,
              message: str | None = None, device: str | None = None,
              key: str | None = None) -> None:
        """Count one hit for this IP, and (when a device id is known) for this device too.

        ``device`` matters because one visitor can rotate an IP and one IP can hide many
        visitors: a request that is under the IP budget but over the device budget (or the
        other way round) is still refused. ``key`` instead counts only one named subject
        (for example ``user:42``) and ignores the IP, for per-account budgets. The 429
        detail is an object with the Persian ``message`` and ``retry_after`` seconds, so the
        page can show the wait.
        """
        host = request.client.host if request.client else "unknown"
        keys = [("key", key)] if key else [("ip", host)]
        if device and not key:
            keys.append(("device", device))
        for kind, value in keys:
            self._check_one(kind, value, bucket, limit, window_seconds, message)

    def _too_many(self, message: str | None, retry: int) -> HTTPException:
        detail = {"message": message or "Too many requests. Please try again later.", "retry_after": max(1, retry)}
        return HTTPException(status_code=429, detail=detail, headers={"Retry-After": str(detail["retry_after"])})

    def _check_one(self, kind: str, value: str, bucket: str, limit: int,
                   window_seconds: int, message: str | None) -> None:
        if self.shared_backend_configured():
            client = self._client()
            if client is not None:
                # Fixed window, atomic across API processes. Bucket is code-defined, not user input.
                key = f"ritro:rl:{bucket}:{kind}:{value}:{int(time()) // window_seconds}"
                try:
                    count = int(client.eval(
                        "local n=redis.call('INCR',KEYS[1]); if n==1 then redis.call('EXPIRE',KEYS[1],ARGV[1]) end; return n",
                        1, key, window_seconds))
                    ttl = max(1, int(client.ttl(key)))
                except Exception as exc:
                    # A cache outage must not take the whole site down; degrade instead.
                    self._mark_redis_down(exc)
                else:
                    if count > limit:
                        raise self._too_many(message, ttl)
                    return

        # Local fallback for development, single-process production hosts and Redis outages.
        now = monotonic()
        with self._lock:
            events = self._events[(bucket, kind, value)]
            cutoff = now - window_seconds
            while events and events[0] <= cutoff:
                events.popleft()
            if len(events) >= limit:
                retry = max(1, int(window_seconds - (now - events[0])))
                raise self._too_many(message, retry)
            events.append(now)
            if len(self._events) > 10000:
                stale_before = now - window_seconds * 2
                for old_key in list(self._events.keys())[:2000]:
                    queue = self._events[old_key]
                    while queue and queue[0] <= stale_before:
                        queue.popleft()
                    if not queue:
                        self._events.pop(old_key, None)

limiter = SlidingWindowLimiter()
