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
    summary = {"when": datetime.now().isoformat(timespec="seconds"), "app_version": APP_VERSION, "ok": ok, "screenshots": shots, "errors": errors}
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = [f"Ritro Launcher self-test ({summary['when']})", f"app {APP_VERSION}", f"screenshots: {len(shots)}"]
    lines += [f"  {s['file']}  {s['w']}x{s['h']}  {s['bytes']} bytes" for s in shots]
    lines.append("RESULT: OK - every page opened, no uncaught exceptions" if ok else f"RESULT: FAILED - {len(errors)} error(s)")
    lines += [f"  {e}" for e in errors]
    (out / "summary.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 0 if ok else 1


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
