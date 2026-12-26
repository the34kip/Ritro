import json, os, sys, tempfile, time
from pathlib import Path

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
from ritro_launcher.ui import widgets as ui_widgets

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
t("resize+show", lambda: (win.resize(1360, 880), win.show()))
app.processEvents()
ctx = win.context

# patch fade_in timing
t("navigate library first time", lambda: win.navigate("library"))
t("pump after", lambda: [app.processEvents() for _ in range(5)])
t("navigate library again", lambda: win.navigate("library"))
t("navigate store", lambda: win.navigate("store"))
t("navigate library third", lambda: win.navigate("library"))
for _ in range(100):
    app.processEvents()
    time.sleep(0.005)
print("PROFILE done", flush=True)
