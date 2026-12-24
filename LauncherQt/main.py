#!/usr/bin/env python3
"""Ritro Launcher (Qt / PySide6) entry point.

Run from source:  python main.py
Build:            see .github/workflows/build-launcher-qt.yml
"""
from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from ritro_launcher import APP_NAME, APP_VERSION
from ritro_launcher.config import load_config
from ritro_launcher.ui import theme
from ritro_launcher.ui.main_window import MainWindow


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
