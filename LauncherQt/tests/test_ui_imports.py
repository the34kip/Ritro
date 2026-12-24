"""Import smoke test for the Qt UI (skips when PySide6 is not installed)."""
from __future__ import annotations

import importlib
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

UI_MODULES = [
    "ritro_launcher.ui.theme",
    "ritro_launcher.ui.widgets",
    "ritro_launcher.ui.cover_loader",
    "ritro_launcher.ui.context",
    "ritro_launcher.ui.pages.store",
    "ritro_launcher.ui.pages.library",
    "ritro_launcher.ui.pages.game",
    "ritro_launcher.ui.pages.detail",
    "ritro_launcher.ui.pages.friends",
    "ritro_launcher.ui.pages.settings",
    "ritro_launcher.ui.pages.account",
    "ritro_launcher.ui.pages.shop",
    "ritro_launcher.ui.pages.minecraft",
    "ritro_launcher.ui.main_window",
]


def test_ui_modules_import():
    pytest.importorskip("PySide6")
    for name in UI_MODULES:
        importlib.import_module(name)


def test_app_version_is_semver():
    from ritro_launcher import APP_VERSION

    parts = APP_VERSION.split(".")
    assert len(parts) == 3 and all(p.isdigit() for p in parts)
