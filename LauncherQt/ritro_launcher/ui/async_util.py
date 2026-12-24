"""Tiny helper to run blocking work off the UI thread and return on it."""
from __future__ import annotations

import threading
import traceback
from typing import Any, Callable

from PySide6.QtCore import QObject, Signal


class _Signals(QObject):
    done = Signal(object)
    error = Signal(str)


def _call(cb: Callable[[Any], None], arg: Any) -> None:
    try:
        cb(arg)
    except RuntimeError as exc:
        # The page that started the work was closed or rebuilt while the
        # request was still in flight; its Qt objects are already gone.
        if "already deleted" in str(exc):
            return
        traceback.print_exc()
    except Exception:
        traceback.print_exc()


def run_async(fn: Callable[[], Any], on_done: Callable[[Any], None] | None = None, on_error: Callable[[str], None] | None = None) -> None:
    signals = _Signals()

    def _ok(value: Any) -> None:
        if on_done:
            _call(on_done, value)

    def _err(message: str) -> None:
        if on_error:
            _call(on_error, message)

    signals.done.connect(_ok)
    signals.error.connect(_err)

    def worker() -> None:
        try:
            value = fn()
        except Exception as exc:
            msg = getattr(exc, "message", None) or str(exc) or exc.__class__.__name__
            signals.error.emit(str(msg))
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
