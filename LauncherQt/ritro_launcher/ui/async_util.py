"""Tiny helper to run blocking work off the UI thread and return on it.
Errors reach the UI as short Persian messages; raw exception text only goes to the log.
Callbacks that fire after their Qt widget was rebuilt/deleted are ignored quietly.
"""
from __future__ import annotations

import logging
import threading
import traceback
from typing import Any, Callable

from PySide6.QtCore import QObject, Signal

from ..api import friendly_error

log = logging.getLogger(__name__)


class _Signals(QObject):
    done = Signal(object)
    error = Signal(str)


def _deleted(exc: BaseException) -> bool:
    return isinstance(exc, RuntimeError) and "already deleted" in str(exc)


def run_async(fn: Callable[[], Any], on_done: Callable[[Any], None] | None = None, on_error: Callable[[str], None] | None = None) -> None:
    signals = _Signals()

    def _ok(value: Any) -> None:
        if on_done:
            try:
                on_done(value)
            except RuntimeError as exc:
                if _deleted(exc):
                    log.debug("late callback for a deleted widget: %s", exc)
                    return
                traceback.print_exc()
            except Exception:
                traceback.print_exc()

    def _err(message: str) -> None:
        if on_error:
            try:
                on_error(message)
            except RuntimeError as exc:
                if _deleted(exc):
                    log.debug("late error callback for a deleted widget: %s", exc)
                    return
                traceback.print_exc()
            except Exception:
                traceback.print_exc()

    signals.done.connect(_ok)
    signals.error.connect(_err)

    def worker() -> None:
        try:
            value = fn()
        except Exception as exc:
            log.warning("background task failed: %s", exc)
            signals.error.emit(friendly_error(exc))
            return
        signals.done.emit(value)

    t = threading.Thread(target=worker, daemon=True)
    t._pylon_signals = signals
    t.start()
    _KEEP.append(signals)


_KEEP: list[_Signals] = []


def trim_keep() -> None:
    if len(_KEEP) > 200:
        del _KEEP[:100]
