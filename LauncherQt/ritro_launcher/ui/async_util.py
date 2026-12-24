"""Tiny helper to run blocking work off the UI thread and return on it."""
from __future__ import annotations

import threading
import traceback
from typing import Any, Callable

from PySide6.QtCore import QObject, Signal

try:  # PySide6 ships shiboken6, which can tell whether a C++ object is still alive
    from shiboken6 import isValid as _qt_is_valid
except Exception:  # pragma: no cover
    _qt_is_valid = None


class _Signals(QObject):
    done = Signal(object)
    error = Signal(str)


def _alive(cb: Callable[..., Any] | None) -> bool:
    """False when the callback belongs to a Qt object that was already deleted."""
    if cb is None:
        return False
    if _qt_is_valid is None:
        return True
    refs: list[Any] = [getattr(cb, "__self__", None)]
    for cell in getattr(cb, "__closure__", None) or ():
        try:
            refs.append(cell.cell_contents)
        except ValueError:
            pass
    return not any(isinstance(r, QObject) and not _qt_is_valid(r) for r in refs)


def _is_deleted_error(exc: RuntimeError) -> bool:
    text = str(exc)
    return "already deleted" in text or "has been deleted" in text


def run_async(fn: Callable[[], Any], on_done: Callable[[Any], None] | None = None, on_error: Callable[[str], None] | None = None) -> None:
    signals = _Signals()

    def _ok(value: Any) -> None:
        if on_done is None or not _alive(on_done):
            return
        try:
            on_done(value)
        except RuntimeError as exc:
            if not _is_deleted_error(exc):
                traceback.print_exc()
        except Exception:
            traceback.print_exc()

    def _err(message: str) -> None:
        if on_error is None or not _alive(on_error):
            return
        try:
            on_error(message)
        except RuntimeError as exc:
            if not _is_deleted_error(exc):
                traceback.print_exc()
        except Exception:
            traceback.print_exc()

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
