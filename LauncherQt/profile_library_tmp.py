import json, os, sys, tempfile, time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
profile = Path(tempfile.mkdtemp())
os.environ["RITRO_LAUNCHER_HOME"] = str(profile)

from PySide6.QtWidgets import QApplication
app = QApplication.instance() or QApplication([])

from ritro_launcher import store as local_store
from ritro_launcher.config import Config
from ritro_launcher.ui.steam_window import MainWindow
from ritro_launcher.ui.pages import steam_library

profile.mkdir(parents=True, exist_ok=True)
games_dir = profile / "Games"
installed = []
for i in range(24):
    gdir = games_dir / f"Test Game {i:02d}"
    gdir.mkdir(parents=True, exist_ok=True)
    (gdir / "game.exe").write_bytes(b"MZ")
    installed.append({"id": 0, "slug": f"test-game-{i:02d}", "title": f"Test Game {i:02d}", "kind_label": "بازی", "path": str(gdir), "file": "game.exe", "version": "1.0", "crack": "", "kind": "game", "backup": "", "steam_appid": 0, "source": "folder"})
local_store.save_installed(installed)
local_store.save_favs([{"id": 100 + i, "slug": f"test-game-{i:02d}", "title": f"Test Game {i:02d}", "kind_label": "بازی", "cover": "", "steam_appid": 0} for i in range(24)])
local_store.save_playtime([{"path": installed[i]["path"], "title": installed[i]["title"], "seconds": 3600 * (i % 5), "runs": 2, "last_played": 1700000000 - i * 100} for i in range(24)])
local_store.cache_write("feed.json", json.dumps({"top_picks": [], "rows": []}))

def t(label, fn):
    t0 = time.perf_counter()
    out = fn()
    print(f"PROFILE {label}: {(time.perf_counter() - t0) * 1000:.1f} ms", flush=True)
    return out

cfg = Config(base_url="http://127.0.0.1:9", download_dir=str(profile / "Downloads"), language="fa")
win = t("MainWindow", lambda: MainWindow(cfg))
win.show()
app.processEvents()
ctx = win.context
page = t("LibraryPage ctor", lambda: steam_library.LibraryPage(ctx))
win.stack.addWidget(page)
app.processEvents()
page.installed = t("load_installed", local_store.load_installed)
t("sidebar rows", page._render_sidebar_games)
t("render_home", page._render_home)
t("render full home via set_tab", lambda: page.set_tab("home"))
t("render_installed", lambda: page.set_tab("installed"))
t("navigate library via win", lambda: win.navigate("library"))
for _ in range(50):
    app.processEvents()
    time.sleep(0.005)
print("PROFILE done", flush=True)
