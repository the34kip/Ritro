#!/usr/bin/env python3
"""Ritro Launcher (Qt / PySide6) entry point."""
from __future__ import annotations
import faulthandler, sys, traceback
from datetime import datetime
_CRASH_FILE = None
def _install_crash_log() -> None:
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


def _self_test(out_dir: str) -> int:
    """Walk every page offscreen and write PNGs + summary.txt/json (used by the Windows runner on the built exe)."""
    import json, os, time
    from pathlib import Path

    if not os.environ.get("QT_QPA_PLATFORM"):
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PySide6.QtWidgets import QApplication
    from ritro_launcher import APP_NAME, APP_VERSION, i18n, updater
    from ritro_launcher.config import load_config
    from ritro_launcher.ui import theme
    from ritro_launcher.ui.steam_window import MainWindow

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    errors: list[str] = []
    shots: list[dict] = []
    win = None

    def pump(app, ms: int) -> None:
        end = time.monotonic() + ms / 1000.0
        while time.monotonic() < end:
            app.processEvents()
            time.sleep(0.01)

    try:
        cfg = load_config()
        if os.environ.get("SMOKE_LIVE") != "1":
            cfg.base_url = "http://127.0.0.1:9"
        app = QApplication.instance() or QApplication(sys.argv[:1])
        app.setApplicationName(APP_NAME)
        app.setApplicationVersion(APP_VERSION)
        app.setOrganizationName("RitroHub")
        app.setWindowIcon(theme.app_icon())
        updater.check_latest = lambda *a, **k: None  # never hit the releases API
        i18n.set_language(cfg.language)
        win = MainWindow(cfg)
        win.resize(1360, 880)
        win.show()
        pump(app, 300)

        def snap(name: str) -> None:
            pix = win.grab()
            path = out / f"{name}.png"
            if pix is None or pix.isNull() or not pix.save(str(path), "PNG") or path.stat().st_size < 1000:
                errors.append(f"screenshot failed: {name}")
            else:
                shots.append({"file": name + ".png", "w": pix.width(), "h": pix.height(), "bytes": path.stat().st_size})

        def step(name: str, fn) -> None:
            try:
                fn()
            except Exception:
                errors.append(f"{name}: {traceback.format_exc().strip().splitlines()[-1]}")
            pump(app, 400)

        for key, name in (("store", "01-store"), ("library", "02-library-home")):
            step(key, lambda k=key: win.navigate(k)); snap(name)
        step("library-installed", lambda: win._pages["library"].set_tab("installed")); snap("03-library-installed")
        step("library-favs", lambda: win._pages["library"].set_tab("favourites"))
        step("library-dl", lambda: win._pages["library"].set_tab("downloading"))
        step("library-wish", lambda: win._pages["library"].set_tab("wishlist"))
        step("library-home", lambda: win._pages["library"].set_tab("home"))
        for key, name in (("friends", "04-friends"), ("shop", "05-shop"), ("account", "06-account"), ("settings", "07-settings"), ("minecraft", "08-minecraft")):
            step(key, lambda k=key: win.navigate(k)); snap(name)
        step("game-missing", lambda: win.open_game("slug:missing")); snap("09-game")
        step("detail", lambda: win.open_detail(1))
        step("history", lambda: (win._go_back(), win._go_forward(), win._go_back()))
        step("reload-language", win.reload_language)
        step("chrome", lambda: (win.topbar.set_active("library"), win.topbar.set_user("smoke"), win.dock.set_download_status(1, 50), win._tick_running()))
        try:
            win.close()
        except Exception:
            errors.append("close: failed")
        pump(app, 200)
    except Exception:
        errors.append("run: " + traceback.format_exc().strip().splitlines()[-1])

    ok = not errors
    font_report: dict = {}
    try:
        from PySide6.QtGui import QFontDatabase, QFontInfo, QFontMetrics
        db_fams = [f for f in QFontDatabase.families() if "Estedad" in f or "Tahoma" in f or "Segoe UI" == f]
        app_font_obj = app.font()
        brand_font = win.topbar.brand_btn.font() if win is not None else app_font_obj

        def _missing(text: str) -> list[str]:
            fm = QFontMetrics(brand_font)
            return [hex(ord(c)) for c in text if not c.isspace() and not fm.inFontUcs4(ord(c))]

        font_report = {
            "loaded_family": getattr(win, "_family", "") if win is not None else "",
            "db_families": db_fams[:12],
            "app_families": list(app_font_obj.families()),
            "brand_family": QFontInfo(brand_font).family(),
            "missing_fa": _missing("فروشگاه کتابخانه"),
            "missing_ru": _missing("Магазин"),
        }
    except Exception as exc:
        font_report = {"error": str(exc)}
    summary = {"when": datetime.now().isoformat(timespec="seconds"), "app_version": APP_VERSION, "ok": ok, "screenshots": shots, "errors": errors, "fonts": font_report}
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = [f"Ritro Launcher self-test ({summary['when']})", f"app {APP_VERSION}", f"screenshots: {len(shots)}"]
    lines += [f"  {s['file']}  {s['w']}x{s['h']}  {s['bytes']} bytes" for s in shots]
    lines.append("fonts: " + json.dumps(font_report, ensure_ascii=False))
    lines.append("RESULT: OK - every page opened, no uncaught exceptions" if ok else f"RESULT: FAILED - {len(errors)} error(s)")
    lines += [f"  {e}" for e in errors]
    (out / "summary.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 0 if ok else 1


def _heartbeat_test(out_dir: str) -> int:
    """Desktop/offscreen responsiveness check used by Windows CI.

    Seeds an isolated profile (installed games, cached feed, warm cover cache),
    builds the real MainWindow, then pumps the Qt event loop while a 25ms timer
    records UI-thread heartbeat gaps and pages are opened. Fails if the UI thread
    ever stalls longer than HEARTBEAT_MAX_GAP_MS (default 500ms) or if the
    window builds more than the start page (lazy page construction).
    """
    import json, os, threading, time
    from pathlib import Path

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    profile = out / "profile"
    os.environ["RITRO_LAUNCHER_HOME"] = str(profile)
    summary_path = out / "summary.json"
    text_path = out / "summary.txt"
    result = {
        "when": datetime.now().isoformat(timespec="seconds"),
        "app_version": APP_VERSION,
        "platform_plugin": os.environ.get("QT_QPA_PLATFORM") or "desktop",
        "ok": False,
        "errors": [],
    }

    def write_summary() -> None:
        summary_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        lines = [
            f"Ritro Launcher heartbeat test ({result['when']})",
            f"app {APP_VERSION} | platform {result.get('platform_plugin')}",
            f"startup {result.get('construct_ms', '?')} ms | first paint {result.get('first_beat_ms', '?')} ms | ticks {result.get('ticks', 0)}",
            f"max UI gap {result.get('max_gap_ms', '?')} ms | p95 {result.get('p95_gap_ms', '?')} ms | threshold {result.get('threshold_ms', '?')} ms",
            "RESULT: OK - UI thread stayed responsive" if result.get("ok") else f"RESULT: FAILED - {result.get('error') or result['errors']}",
        ]
        for e in result.get("errors") or []:
            lines.append(f"  {e}")
        text_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print("\n".join(lines), flush=True)

    def watchdog() -> None:
        if result.get("finished"):
            return
        result["error"] = "timeout: UI thread blocked/deadlocked (heartbeat test did not finish)"
        try:
            write_summary()
        except Exception:
            pass
        os._exit(2)

    wd = threading.Timer(45.0, watchdog)
    wd.daemon = True
    wd.start()
    try:
        from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QTimer
        from PySide6.QtGui import QColor, QPixmap

        app = QApplication.instance() or QApplication(sys.argv[:1])
        app.setApplicationName(APP_NAME)
        app.setApplicationVersion(APP_VERSION)
        app.setOrganizationName("RitroHub")

        from types import SimpleNamespace
        from ritro_launcher import APP_VERSION as _AV, i18n, paths, store as local_store, updater
        from ritro_launcher.config import Config
        from ritro_launcher.ui import theme
        from ritro_launcher.ui.cover_loader import CoverLoader, capsule_key, card_key, hero_key
        from ritro_launcher.ui.pages.steam_library import STEAM_LIBRARY_CARD_W
        from ritro_launcher.ui.steam_window import MainWindow

        result["app_version"] = _AV
        updater.check_latest = lambda *a, **k: None
        app.setWindowIcon(theme.app_icon())
        i18n.set_language("fa")

        # --- isolated fixture profile
        data_dir = paths.app_data_dir()
        data_dir.mkdir(parents=True, exist_ok=True)
        games_dir = profile / "Games"
        installed = []
        for i in range(24):
            gdir = games_dir / f"Test Game {i:02d}"
            gdir.mkdir(parents=True, exist_ok=True)
            (gdir / "game.exe").write_bytes(b"MZ")
            installed.append({
                "id": 0, "slug": f"test-game-{i:02d}", "title": f"Test Game {i:02d}",
                "kind_label": "بازی", "path": str(gdir), "file": "game.exe", "version": "1.0",
                "crack": "", "kind": "game", "backup": "", "steam_appid": 0, "source": "folder",
            })
        local_store.save_installed(installed)
        local_store.save_favs([
            {"id": 100 + i, "slug": f"test-game-{i:02d}", "title": f"Test Game {i:02d}",
             "kind_label": "بازی", "cover": "", "steam_appid": 0}
            for i in range(24)
        ])
        local_store.save_playtime([
            {"path": installed[i]["path"], "title": installed[i]["title"], "seconds": 3600 * (i % 5),
             "runs": 2, "last_played": 1700000000 - i * 100}
            for i in range(24)
        ])

        def card(cid, slug, title, kind="game", kind_label="بازی"):
            return {
                "id": cid, "slug": slug, "title": title, "kind": kind, "kind_label": kind_label,
                "cover": "", "summary": "", "rating_avg": 4.5, "rating_count": 120, "version": "1.0",
                "size_label": "1.2 GB", "format": "", "tags": [], "download_count": 1500,
                "steam_appid": 0, "is_adult": False,
            }

        feed_cards = [card(1 + i, f"feed-game-{i}", f"Feed Game {i}") for i in range(20)]
        feed = {
            "top_picks": [feed_cards[0]],
            "rows": [
                {"key": "games", "title": "بازی‌ها", "eyebrow": "نمونه", "items": feed_cards[1:11]},
                {"key": "mods", "title": "مادها", "eyebrow": "نمونه", "items": [card(50 + i, f"feed-mod-{i}", f"Feed Mod {i}", "mod", "ماد") for i in range(8)]},
            ],
        }
        local_store.cache_write("feed.json", json.dumps(feed, ensure_ascii=False))

        # --- warm image cache (exercises the old lock/emit deadlock path)
        pm = QPixmap(96, 144)
        pm.fill(QColor("#2a2a2a"))
        ba = QByteArray()
        buf = QBuffer(ba)
        buf.open(QIODevice.WriteOnly)
        pm.save(buf, "PNG")
        buf.close()
        png = bytes(ba)
        loader = CoverLoader()
        seed_keys: set[str] = set()
        for c in feed_cards:
            ns = SimpleNamespace(id=c["id"], slug=c["slug"], title=c["title"])
            seed_keys.add(hero_key(ns))
            seed_keys.add(capsule_key(ns))
            for w in (200, 220, STEAM_LIBRARY_CARD_W):
                seed_keys.add(card_key(ns, w))
        for it in installed:
            ns = SimpleNamespace(id=0, slug=it["slug"], title=it["title"])
            seed_keys.add(card_key(ns, STEAM_LIBRARY_CARD_W))
            seed_keys.add("icon:" + str(it["slug"]))
            seed_keys.add(f"shelf:home:0:{it['slug']}")
        loader.cache_dir.mkdir(parents=True, exist_ok=True)
        for k in seed_keys:
            loader._disk_path(k).write_bytes(png)

        # --- heartbeat timer + window
        beats: list[float] = []
        perf = time.perf_counter
        timer = QTimer()
        timer.setInterval(25)
        timer.timeout.connect(lambda: beats.append(perf()))
        timer.start()

        cfg = Config(base_url="http://127.0.0.1:9", download_dir=str(profile / "Downloads"), language="fa")
        t0 = perf()
        win = MainWindow(cfg)
        t1 = perf()
        result["construct_ms"] = round((t1 - t0) * 1000, 1)
        result["pages_at_start"] = len(win._pages)
        if len(win._pages) > 1:
            result["errors"].append(f"lazy pages: expected 1 page at startup, got {len(win._pages)}")
        win.resize(1360, 880)
        win.show()
        t_show = perf()

        actions = [
            (0.25, "library-home", lambda: win.navigate("library")),
            (0.95, "library-installed", lambda: win._pages["library"].set_tab("installed")),
            (1.35, "library-downloads", lambda: win._pages["library"].set_tab("downloading")),
            (1.55, "friends", lambda: win.navigate("friends")),
            (2.05, "store-return", lambda: win.navigate("store")),
            (2.45, "settings", lambda: win.navigate("settings")),
            (2.85, "shop", lambda: win.navigate("shop")),
            (3.25, "store-again", lambda: win.navigate("store")),
        ]
        pending = list(actions)
        action_times: list[dict] = []
        end = perf() + 4.2
        while perf() < end:
            now = perf() - t_show
            while pending and now >= pending[0][0]:
                _, name, fn = pending.pop(0)
                a0 = perf()
                try:
                    fn()
                except Exception as exc:
                    result["errors"].append(f"{name}: {type(exc).__name__}: {exc}")
                action_times.append({"name": name, "ms": round((perf() - a0) * 1000, 1)})
            app.processEvents()
            time.sleep(0.004)
        try:
            win.close()
        except Exception:
            pass
        for _ in range(20):
            app.processEvents()
            time.sleep(0.005)

        active = [b for b in beats if b >= t_show]
        gaps = [(active[i] - active[i - 1]) * 1000.0 for i in range(1, len(active))]
        before_first = ((active[0] if active else perf()) - t_show) * 1000.0
        threshold = int(os.environ.get("HEARTBEAT_MAX_GAP_MS", "500"))
        all_gaps = [before_first] + gaps
        max_gap = max(all_gaps) if all_gaps else 999999.0
        gaps_sorted = sorted(gaps)
        p95 = gaps_sorted[int(len(gaps_sorted) * 0.95)] if gaps_sorted else 0.0
        result.update({
            "threshold_ms": threshold,
            "ticks": len(active),
            "first_beat_ms": round((active[0] - t_show) * 1000.0, 1) if active else None,
            "startup_to_window_ms": round((t1 - t0) * 1000.0, 1),
            "max_gap_ms": round(max_gap, 1),
            "p95_gap_ms": round(p95, 1),
            "actions": action_times,
            "ok": (not result["errors"]) and len(active) >= 40 and max_gap <= threshold,
        })
        if not result["ok"] and not result["errors"]:
            result["error"] = f"UI stalled: max gap {round(max_gap, 1)}ms > {threshold}ms (ticks {len(active)})"
        result["finished"] = True
    except Exception:
        result["errors"].append("run: " + traceback.format_exc().strip().splitlines()[-1])
        result["error"] = result["errors"][-1]
        result["finished"] = True
    finally:
        try:
            wd.cancel()
        except Exception:
            pass
        write_summary()
    return 0 if result.get("ok") else 1


from PySide6.QtWidgets import QApplication  # noqa: E402
from ritro_launcher import APP_NAME, APP_VERSION  # noqa: E402
from ritro_launcher.config import load_config  # noqa: E402
from ritro_launcher.ui import theme  # noqa: E402
from ritro_launcher.ui.steam_window import MainWindow  # noqa: E402
def main() -> int:
    if "--self-test" in sys.argv:
        i = sys.argv.index("--self-test")
        out_dir = sys.argv[i + 1] if i + 1 < len(sys.argv) else "."
        return _self_test(out_dir)
    if "--heartbeat-test" in sys.argv:
        i = sys.argv.index("--heartbeat-test")
        out_dir = sys.argv[i + 1] if i + 1 < len(sys.argv) else "."
        return _heartbeat_test(out_dir)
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
