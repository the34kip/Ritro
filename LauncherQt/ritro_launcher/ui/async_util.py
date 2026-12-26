"""Tiny helper to run blocking work off the UI thread and return on it.

One QObject bridge + a small pool of daemon worker threads shared by every caller:
no QObject/thread churn per request, no non-daemon threads holding up app exit,
and callbacks always run on the thread that owns the bridge (the UI thread).
Errors reach the UI as short Persian messages; raw exception text only goes to the log.
Callbacks that fire after their Qt widget was rebuilt/deleted are ignored quietly.
"""
from __future__ import annotations

import logging
import queue
import threading
import traceback
from typing import Any, Callable

from PySide6.QtCore import QObject, Signal

from ..api import friendly_error

log = logging.getLogger(__name__)

_MAX_WORKERS = 10


class _Bridge(QObject):
    finished = Signal(int, bool, object)


_bridge: _Bridge | None = None
_bridge_lock = threading.Lock()
_workers: list[threading.Thread] = []
_jobs: "queue.Queue[tuple[int, Callable[[], Any]]]" = queue.Queue()
_callbacks: dict[int, tuple[Callable[[Any], None] | None, Callable[[str], None] | None]] = {}
_cb_lock = threading.Lock()
_next_id = 0


def _deleted(exc: BaseException) -> bool:
    return isinstance(exc, RuntimeError) and "already deleted" in str(exc)


def _deliver(token: int, ok: bool, payload: Any) -> None:
    with _cb_lock:
        pair = _callbacks.pop(token, None)
    if pair is None:
        return
    on_done, on_error = pair
    cb = on_done if ok else on_error
    if cb is None:
        return
    arg = payload if ok else str(payload)
    try:
        cb(arg)
    except RuntimeError as exc:
        if _deleted(exc):
            log.debug("late callback for a deleted widget: %s", exc)
            return
        traceback.print_exc()
    except Exception:
        traceback.print_exc()


def _worker_loop() -> None:
    while True:
        token, fn = _jobs.get()
        try:
            value = fn()
        except Exception as exc:
            log.warning("background task failed: %s", exc)
            _emit(token, False, friendly_error(exc))
        else:
            _emit(token, True, value)
        finally:
            try:
                _jobs.task_done()
            except Exception:
                pass


def _emit(token: int, ok: bool, payload: Any) -> None:
    bridge = _bridge
    if bridge is None:
        return
    try:
        bridge.finished.emit(token, ok, payload)
    except RuntimeError:
        pass


def _ensure_started() -> _Bridge:
    global _bridge
    with _bridge_lock:
        if _bridge is None:
            _bridge = _Bridge()
            _bridge.finished.connect(_deliver)
        while len(_workers) < _MAX_WORKERS:
            t = threading.Thread(target=_worker_loop, name=f"ritro-worker-{len(_workers) + 1}", daemon=True)
            t.start()
            _workers.append(t)
        return _bridge


def run_async(fn: Callable[[], Any], on_done: Callable[[Any], None] | None = None, on_error: Callable[[str], None] | None = None) -> None:
    """Run fn on the daemon worker pool; call on_done(value) or on_error(text) back on the UI thread."""
    global _next_id
    _ensure_started()
    with _cb_lock:
        _next_id += 1
        token = _next_id
        _callbacks[token] = (on_done, on_error)
    _jobs.put((token, fn))


def trim_keep() -> None:
    """Kept for backwards compatibility; callbacks are dropped as soon as they run."""
    return None
