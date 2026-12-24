#!/usr/bin/env python3
"""Ritro Launcher (Qt / PySide6) entry point.

Run from source:  python main.py
Build:            see .github/workflows/build-launcher-qt.yml
"""
from __future__ import annotations

import faulthandler
import sys
import traceback
from datetime import datetime

_CRASH_FILE = None


def _install_crash_log() -> None:
    """Write Python tracebacks and native crashes to <app data>/crash.log."""
    global _CRASH_FILE
    try:
        from ritro_launcher import paths

        log_dir = paths.app_data_dir()
        log_dir.mkdir(parents=True, exist_ok=True)
        fh = open(log_dir / "crash.log", "a", buffering=1, encoding="utf-8")
        _CRASH_FILE = fh
        fh.write(f"\n--- start {datetime.now().isoformat(timespec='seconds')} ---\n")
        faulthandler.enable(file=fh, all_threads=True)

        def hook(exc_type, exc, tb):
            try:
                fh.write("".join(traceback.format_exception(exc_type, exc, tb)))
                fh.flush()
            except Exception:
                pass
            sys.__excepthook__(exc_type, exc, tb)

        sys.excepthook = hook
    except Exception:
        pass


_install_crash_log()

from PySide6.QtWidgets import QApplication  # noqa: E402

from ritro_launcher import APP_NAME, APP_VERSION  # noqa: E402
from ritro_launcher.config import load_config  # noqa: E402
from ritro_launcher.ui import theme  # noqa: E402
from ritro_launcher.ui.main_window import MainWindow  # noqa: E402


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setOrganizationName("RitroHub")
    app.setWindowIcon(theme.app_icon())

    cfg = load_config()
    login_url = next((a for a in sys.argv[1:] if a.startswith("ritro://")), "")
    window = MainWindow(cfg, login_url)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
