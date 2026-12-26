"""Import and navigation smoke tests for the Qt UI (skips when PySide6 is not installed)."""
from __future__ import annotations

import importlib
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

UI_MODULES = [
    "ritro_launcher.ui.theme",
    "ritro_launcher.ui.widgets",
    "ritro_launcher.ui.steam_ui",
    "ritro_launcher.ui.steam_chrome",
    "ritro_launcher.ui.cover_loader",
    "ritro_launcher.ui.context",
    "ritro_launcher.ui.pages.store",
    "ritro_launcher.ui.pages.steam_library",
    "ritro_launcher.ui.pages.library",
    "ritro_launcher.ui.pages.steam_game",
    "ritro_launcher.ui.pages.game",
    "ritro_launcher.ui.pages.detail",
    "ritro_launcher.ui.pages.friends",
    "ritro_launcher.ui.pages.settings",
    "ritro_launcher.ui.pages.account",
    "ritro_launcher.ui.pages.shop",
    "ritro_launcher.ui.pages.minecraft",
    "ritro_launcher.ui.main_window",
    "ritro_launcher.ui.steam_window",
]

NAV_KEYS = ("store", "library", "game", "friends", "shop", "account", "settings", "minecraft")


def test_ui_modules_import():
    pytest.importorskip("PySide6")
    for name in UI_MODULES:
        importlib.import_module(name)


def test_steam_chrome_api_contract():
    pytest.importorskip("PySide6")
    from ritro_launcher.ui import steam_chrome, steam_ui

    for attr in (
        "navigate", "set_active", "retranslate", "set_user", "set_accent",
        "set_nav_state", "set_placeholder", "add_update_button", "search_submitted",
        "account_clicked", "back_clicked", "forward_clicked",
    ):
        assert hasattr(steam_chrome.TopBar, attr), f"TopBar.{attr} missing"
    for attr in ("navigate", "set_active", "set_download_status", "retranslate"):
        assert hasattr(steam_chrome.Dock, attr), f"Dock.{attr} missing"
    # Steam source metrics copied from SteamTracking steamui/css/ui.css
    assert steam_chrome.STEAM_LIBRARY_SIDEBAR_W == 320
    assert steam_chrome.STEAM_TOP_MENU_H == 32
    assert steam_chrome.STEAM_NAV_TAB_H == 64
    assert steam_chrome.STEAM_BOTTOM_BAR_H == 40
    assert steam_ui.STEAM_CARD_W == 220 and steam_ui.STEAM_GAP == 12
    assert steam_ui.STEAM_SHELF_W == 320 and steam_ui.STEAM_SHELF_H == 200
    assert steam_ui.STEAM_HOVER_MS == 150
    for cls in ("SteamTabButton", "SteamSideItem", "SteamGameRow", "SteamCapsuleCard", "SteamShelf", "SteamCard", "SteamCardGrid", "SteamHeroBanner"):
        assert hasattr(steam_ui, cls), f"steam_ui.{cls} missing"
    assert steam_ui.tr("nav.home")


def test_steam_window_navigation_smoke(tmp_path, monkeypatch):
    pytest.importorskip("PySide6")
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    assert app is not None

    for name in UI_MODULES:
        importlib.import_module(name)
    for name, mod in list(sys.modules.items()):
        if name.startswith("ritro_launcher.ui") and hasattr(mod, "run_async"):
            monkeypatch.setattr(mod, "run_async", lambda fn, on_done=None, on_error=None: None)

    from ritro_launcher import APP_VERSION
    from ritro_launcher.config import Config
    from ritro_launcher.ui import steam_chrome
    from ritro_launcher.ui.steam_window import MainWindow

    cfg = Config(download_dir=str(tmp_path))
    win = MainWindow(cfg)
    try:
        assert isinstance(win.topbar, steam_chrome.TopBar)
        assert isinstance(win.dock, steam_chrome.Dock)
        for key in NAV_KEYS:
            win.navigate(key)
            page = win._pages[key]
            assert win.stack.currentWidget() is page
            refresh = getattr(page, "refresh", None)
            if callable(refresh):
                refresh()
        lib = win._pages["library"]
        for tab in ("home", "installed", "downloading", "favourites", "wishlist"):
            lib.set_tab(tab)
        win.open_detail(1)
        win.open_game("slug:missing")
        win._go_back()
        win._go_forward()
        win._search("test")
        win._tick_running()
        win.reload_language()
        win.topbar.set_active("library")
        win.topbar.set_user("tester")
        win.topbar.add_update_button("update", lambda: None)
        win.dock.set_download_status(1, 50)
        assert tuple(int(p) for p in APP_VERSION.split(".")) >= (0, 3, 2)
    finally:
        win.close()


def test_app_version_is_semver():
    from ritro_launcher import APP_VERSION

    parts = APP_VERSION.split(".")
    assert len(parts) == 3 and all(p.isdigit() for p in parts)


def test_cover_loader_warm_cache_delivers_without_deadlock(tmp_path, monkeypatch):
    pytest.importorskip("PySide6")
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtGui import QColor, QImage
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    assert app is not None
    img = QImage(8, 12, QImage.Format_RGB32)
    img.fill(QColor("#222222"))
    seed = tmp_path / "seed.png"
    assert img.save(str(seed))
    from ritro_launcher.ui.cover_loader import CoverLoader

    loader = CoverLoader(cache_dir=tmp_path)
    key = "hero:1:warm-cache-test"
    loader._disk_path(key).write_bytes(seed.read_bytes())
    got = []
    loader.load(key, [], lambda k, pm: got.append((k, pm)))
    deadline = time.monotonic() + 2.0
    while not got and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)
    assert got and not got[0][1].isNull()


def test_main_window_builds_start_page_lazily(tmp_path, monkeypatch):
    pytest.importorskip("PySide6")
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("RITRO_LAUNCHER_HOME", str(tmp_path / "profile"))
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from ritro_launcher.config import Config
    from ritro_launcher.ui.steam_window import MainWindow

    win = MainWindow(Config(base_url="http://127.0.0.1:9", download_dir=str(tmp_path)))
    try:
        assert list(win._pages) == ["store"], f"expected only start page, got {list(win._pages)}"
        win.navigate("library")
        assert "library" in win._pages and "friends" not in win._pages
        win.navigate("friends")
        assert "friends" in win._pages
    finally:
        win.close()
