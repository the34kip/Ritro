#!/usr/bin/env python3
"""Offscreen UI smoke test for the Qt launcher.

Opens the real MainWindow with QT_QPA_PLATFORM=offscreen (or minimal), walks
every page (store, library, game, friends, shop, account, settings, minecraft),
saves a PNG screenshot per page, records every uncaught exception to
crash.log and exits non-zero when anything fails.

Run from LauncherQt/:
    python smoke_test.py --out ../docs/launcher-shots

Env:
    SMOKE_BASE_URL   API base URL (default http://127.0.0.1:9 = offline, fast)
    SMOKE_WAIT_MS    settle time per page in ms (default 1200, 3500 when live)
    SMOKE_LIVE=1     use https://ritrohub.ir instead of the offline base URL
"""
from __future__ import annotations

import argparse
import io
import json
import os
import sys
import tempfile
import threading
import time
import traceback
from datetime import datetime
from pathlib import Path

LAUNCHER_DIR = Path(__file__).resolve().parent
REPO_ROOT = LAUNCHER_DIR.parent
if str(LAUNCHER_DIR) not in sys.path:
    sys.path.insert(0, str(LAUNCHER_DIR))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

_errors: list[dict[str, str]] = []
_lock = threading.Lock()
_log_fh = None
_orig_stderr = sys.stderr
_stderr_buf = io.StringIO()


class _Tee(io.TextIOBase):
    def write(self, s):
        _stderr_buf.write(s)
        return _orig_stderr.write(s)

    def flush(self):
        _orig_stderr.flush()


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _log(line: str) -> None:
    with _lock:
        if _log_fh is None:
            return
        try:
            _log_fh.write(line + "\n")
            _log_fh.flush()
        except Exception:
            pass


def _record(scope: str, text: str) -> None:
    text = (text or "").strip() or f"{scope}: empty traceback"
    with _lock:
        if any(e["scope"] == scope and e["text"] == text for e in _errors):
            return
        _errors.append({"scope": scope, "text": text})
        if _log_fh is not None:
            try:
                _log_fh.write(f"\n[{_now()}] ERROR in {scope}\n{text}\n")
                _log_fh.flush()
            except Exception:
                pass


# ------------------------------------------------------------ crash capture


def _sys_hook(exc_type, exc, tb) -> None:
    _record("sys.excepthook", "".join(traceback.format_exception(exc_type, exc, tb)))


def _thread_hook(args) -> None:
    _record(
        "thread",
        "".join(traceback.format_exception(args.exc_type, args.exc_value, args.exc_traceback)),
    )


_orig_print_exc = traceback.print_exc


def _print_exc_hook(*args, **kwargs):
    try:
        _record("async-callback", "".join(traceback.format_exception(*sys.exc_info())))
    except Exception:
        pass
    return _orig_print_exc(*args, **kwargs)


def _install_hooks() -> None:
    sys.excepthook = _sys_hook
    threading.excepthook = _thread_hook
    traceback.print_exc = _print_exc_hook


# ------------------------------------------------------------ helpers


def _truthy(v: str | None) -> bool:
    return str(v or "").strip().lower() in ("1", "true", "yes", "on")


def _pump(app, ms: int) -> None:
    from PySide6.QtCore import QEvent

    end = time.monotonic() + max(0, ms) / 1000.0
    while True:
        app.processEvents()
        app.sendPostedEvents(None, QEvent.DeferredDelete)
        if time.monotonic() >= end:
            break
        time.sleep(0.01)


def _seed_offline_data(base_dir: Path) -> Path:
    """Fixture data so the pages have something to draw without the live API."""
    from ritro_launcher import paths
    from ritro_launcher import store as local_store

    app_dir = paths.app_data_dir()
    app_dir.mkdir(parents=True, exist_ok=True)

    fake_game = base_dir / "Smoke Test Game"
    fake_game.mkdir(parents=True, exist_ok=True)
    (fake_game / "game.exe").write_bytes(b"MZ-smoke-test")

    local_store.save_installed(
        [
            {
                "id": 0,
                "slug": "smoke-test-game",
                "title": "Smoke Test Game",
                "kind_label": "بازی",
                "path": str(fake_game),
                "file": "game.exe",
                "version": "1.0",
                "crack": "",
                "kind": "game",
                "backup": "",
                "steam_appid": 0,
                "source": "folder",
            }
        ]
    )
    local_store.save_favs(
        [
            {
                "id": 101,
                "slug": "smoke-test-game",
                "title": "Smoke Test Game",
                "kind_label": "بازی",
                "cover": "",
                "steam_appid": 0,
            }
        ]
    )
    local_store.save_playtime(
        [{"path": str(fake_game), "title": "Smoke Test Game", "seconds": 5400, "runs": 3, "last_played": 1700000000}]
    )

    def card(cid: int, slug: str, title: str, kind: str = "game", kind_label: str = "بازی", rating: float = 4.5, size: str = ""):
        return {
            "id": cid,
            "slug": slug,
            "title": title,
            "kind": kind,
            "kind_label": kind_label,
            "cover": "",
            "summary": "",
            "rating_avg": rating,
            "rating_count": 120,
            "version": "1.0",
            "size_label": size,
            "format": "",
            "tags": [],
            "download_count": 1500,
            "steam_appid": 0,
            "is_adult": False,
        }

    feed = {
        "top_picks": [card(101, "smoke-test-game", "Smoke Test Game", size="1.2 GB")],
        "rows": [
            {
                "key": "games",
                "title": "بازی‌ها",
                "eyebrow": "فهرست نمونه",
                "items": [
                    card(102, "sample-game-1", "Sample Game One", size="2.4 GB"),
                    card(103, "sample-game-2", "Sample Game Two", size="640 MB"),
                    card(104, "sample-game-3", "Sample Game Three", size="3.1 GB"),
                ],
            },
            {
                "key": "mods",
                "title": "مادها",
                "eyebrow": "فهرست نمونه",
                "items": [
                    card(201, "sample-mod-1", "Sample Mod One", kind="mod", kind_label="ماد", size="18 MB"),
                    card(202, "sample-mod-2", "Sample Mod Two", kind="mod", kind_label="ماد", size="42 MB"),
                ],
            },
        ],
    }
    local_store.cache_write("feed.json", json.dumps(feed, ensure_ascii=False))
    return fake_game


def main() -> None:
    parser = argparse.ArgumentParser(description="Ritro Launcher Qt offscreen smoke test")
    parser.add_argument("--out", default=str(REPO_ROOT / "docs" / "launcher-shots"))
    parser.add_argument("--base-url", default="")
    parser.add_argument("--wait-ms", type=int, default=0)
    parser.add_argument("--live", action="store_true", help="use the real ritrohub.ir API")
    args = parser.parse_args()

    live = args.live or _truthy(os.environ.get("SMOKE_LIVE"))
    base_url = args.base_url or os.environ.get("SMOKE_BASE_URL") or (
        "https://ritrohub.ir" if live else "http://127.0.0.1:9"
    )
    wait_ms = args.wait_ms or int(os.environ.get("SMOKE_WAIT_MS") or (3500 if live else 1200))

    out_dir = Path(args.out)
    if not out_dir.is_absolute():
        out_dir = (Path.cwd() / out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    global _log_fh
    _log_fh = open(out_dir / "crash.log", "w", encoding="utf-8", buffering=1)

    import faulthandler

    faulthandler.enable(file=_log_fh, all_threads=True)

    _log(f"=== Ritro Launcher Qt smoke test {_now()} ===")
    _log(f"platform={sys.platform} python={sys.version.split()[0]} qt_platform={os.environ.get('QT_QPA_PLATFORM')}")
    _log(f"base_url={base_url} wait_ms={wait_ms} live={live}")

    sys.stderr = _Tee()
    _install_hooks()

    # Isolated app data so the test never touches a real profile.
    work_dir = Path(tempfile.mkdtemp(prefix="ritro-smoke-"))
    os.environ["APPDATA"] = str(work_dir)
    os.environ["XDG_CONFIG_HOME"] = str(work_dir)

    import PySide6
    from PySide6.QtCore import QtMsgType, qInstallMessageHandler
    from PySide6.QtWidgets import QApplication

    _log(f"PySide6={PySide6.__version__}")

    def _qt_handler(mode, context, message):
        if mode == QtMsgType.QtFatalMsg:
            _record("qt-fatal", str(message))
        _log(f"[qt] {message}")

    qInstallMessageHandler(_qt_handler)

    from ritro_launcher import APP_NAME, APP_VERSION, i18n, updater
    from ritro_launcher.config import Config
    from ritro_launcher.ui import theme
    from ritro_launcher.ui.steam_window import MainWindow

    shots: list[dict] = []
    steps: list[dict] = []

    try:
        fake_game = _seed_offline_data(work_dir)
        game_key = "path:" + str(fake_game).replace("\\", "/").lower()

        # Never hit the GitHub releases API during the smoke test.
        updater.check_latest = lambda *a, **k: None  # type: ignore[assignment]

        app = QApplication.instance() or QApplication(sys.argv[:1])
        app.setApplicationName(APP_NAME)
        app.setApplicationVersion(APP_VERSION)
        app.setOrganizationName("RitroHub")
        app.setWindowIcon(theme.app_icon())

        cfg = Config(base_url=base_url, download_dir=str(work_dir / "downloads"), language="fa")
        i18n.set_language(cfg.language)

        win = MainWindow(cfg)
        win.resize(1360, 880)
        win.show()
        _pump(app, 500)

        def step(name: str, fn, shot_name: str = "") -> None:
            started = time.monotonic()
            try:
                fn()
            except Exception:
                _record(f"step:{name}", traceback.format_exc())
            _pump(app, wait_ms)
            took = int((time.monotonic() - started) * 1000)
            entry: dict = {"name": name, "ms": took}
            if shot_name:
                try:
                    pix = win.grab()
                    path = out_dir / f"{shot_name}.png"
                    saved = (pix is not None and not pix.isNull()) and pix.save(str(path), "PNG")
                    if not saved or not path.is_file() or path.stat().st_size < 1000:
                        _record(f"shot:{shot_name}", f"screenshot not saved (saved={saved}, path={path})")
                    else:
                        entry["shot"] = {
                            "file": path.name,
                            "bytes": path.stat().st_size,
                            "w": pix.width(),
                            "h": pix.height(),
                        }
                        shots.append(entry["shot"])
                        _log(f"shot {path.name}: {pix.width()}x{pix.height()} {path.stat().st_size} bytes")
                except Exception:
                    _record(f"shot:{shot_name}", traceback.format_exc())
            steps.append(entry)
            _log(f"step {name}: {took}ms")

        # 1..8 the pages the owner named, in order.
        step("store", lambda: win.navigate("store"), "01-store")
        step("library", lambda: win.navigate("library"), "02-library")
        step("game", lambda: win.open_game(game_key), "03-game")
        step("friends", lambda: win.navigate("friends"), "04-friends")
        step("shop", lambda: win.navigate("shop"), "05-shop")
        step("account", lambda: win.navigate("account"), "06-account")
        step("settings", lambda: win.navigate("settings"), "07-settings")
        step("minecraft", lambda: win.navigate("minecraft"), "08-minecraft")

        # Library tabs (installed/downloads/favourites/wishlist).
        def library_tabs() -> None:
            win.navigate("library")
            page = win._pages.get("library")
            for tab in ("downloading", "favourites", "wishlist", "installed"):
                if page is not None and hasattr(page, "set_tab"):
                    page.set_tab(tab)
                    _pump(app, 150)

        step("library-tabs", library_tabs)

        # Extra navigation smoke: detail, search, history, language reload, chrome.
        step("detail-open", lambda: win.open_detail(1))
        step("search", lambda: (win.navigate("store"), win._search("sample")))
        step("history", lambda: (win._go_back(), win._go_forward(), win._go_back()))
        step("reload-language", lambda: win.reload_language())
        step(
            "chrome",
            lambda: (
                win.topbar.set_active("library"),
                win.topbar.set_user("smoke"),
                win.dock.set_download_status(1, 50),
                win._tick_running(),
            ),
        )

        try:
            win.close()
        except Exception:
            _record("close", traceback.format_exc())
        _pump(app, 300)

    except Exception:
        _record("run", traceback.format_exc())

    # Anything printed as a traceback on stderr that the hooks did not already catch.
    stderr_text = _stderr_buf.getvalue()
    if "Traceback (most recent call last)" in stderr_text:
        if not any(e["scope"] in ("async-callback", "sys.excepthook", "thread") for e in _errors):
            _record("stderr", stderr_text[-4000:])

    ok = not _errors
    summary = {
        "when": datetime.now().isoformat(timespec="seconds"),
        "platform": sys.platform,
        "qt_platform": os.environ.get("QT_QPA_PLATFORM"),
        "base_url": base_url,
        "app_version": APP_VERSION,
        "ok": ok,
        "screenshots": shots,
        "steps": steps,
        "errors": _errors,
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [
        f"Ritro Launcher Qt smoke test ({datetime.now().isoformat(timespec='seconds')})",
        f"app {APP_VERSION} | platform {sys.platform} | qt {os.environ.get('QT_QPA_PLATFORM')} | api {base_url}",
        f"screenshots: {len(shots)} -> {out_dir}",
        "",
    ]
    for s in shots:
        lines.append(f"  {s['file']}  {s['w']}x{s['h']}  {s['bytes']} bytes")
    lines.append("")
    if ok:
        lines.append("RESULT: OK - every page opened, no uncaught exceptions")
    else:
        lines.append(f"RESULT: FAILED - {len(_errors)} error(s)")
        for e in _errors:
            first = e["text"].strip().splitlines()[-1] if e["text"].strip() else ""
            lines.append(f"  [{e['scope']}] {first}")
            for bl in e["text"].strip().splitlines():
                lines.append(f"    {bl}")
    (out_dir / "summary.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")

    print("\n".join(lines))
    sys.stdout.flush()
    sys.stderr.flush()
    _log("RESULT: " + ("OK" if ok else f"FAILED ({len(_errors)} errors)"))
    try:
        _log_fh.flush()
        os.fsync(_log_fh.fileno())
    except Exception:
        pass
    # os._exit avoids noisy Qt/PySide teardown crashes after the run is done.
    os._exit(0 if ok else 1)


if __name__ == "__main__":
    main()
