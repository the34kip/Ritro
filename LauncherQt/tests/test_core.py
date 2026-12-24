"""Pure unit tests for the Qt launcher core (no Qt needed)."""
from __future__ import annotations

import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ritro_launcher import achievements, config, detect, downloader, gamecfg, i18n, installer, models, netplay, steam_lib, store, updater  # noqa: E402


@pytest.fixture(autouse=True)
def isolated_appdata(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    yield


def test_config_roundtrip_and_accent_migration(tmp_path):
    cfg = config.Config.from_dict({"accent": "#ffffff", "accent_version": 1, "base_url": "ritrohub.ir"})
    assert cfg.accent == config.DEFAULT_ACCENT
    assert cfg.base == "https://ritrohub.ir"
    cfg.download_dir = str(tmp_path)
    cfg.language = "ru"
    config.save_config(cfg)
    loaded = config.load_config()
    assert loaded.language == "ru"
    assert loaded.download_dir == str(tmp_path)
    assert config.Config.from_dict({"language": "xx"}).language == "fa"


def test_models_parse_and_abs_url():
    card = models.Card.from_json({"id": 7, "slug": "s", "title": "T", "cover": "/c.webp", "latest_version": "1.2", "tags": ["a"], "rating_avg": 4.5})
    assert card.version == "1.2" and card.rating_avg == 4.5 and card.tags == ["a"]
    assert models.abs_url("https://ritrohub.ir", "/c.webp") == "https://ritrohub.ir/c.webp"
    assert models.abs_url("https://x", "//cdn/x.jpg") == "https://cdn/x.jpg"
    feed = models.FeedData.from_json({"top_picks": [{"id": 1, "title": "A"}], "rows": [{"key": "k", "title": "R", "items": [{"id": 2}]}]})
    assert len(feed.top_picks) == 1 and len(feed.rows) == 1
    detail = models.Detail.from_json({"listing": {"id": 9, "slug": "g", "title": "G", "images": ["/a.jpg"], "download_parts": [{"label": "p1", "url": "https://x", "hosted": False}], "editions": [{"id": 3, "title": "E", "download_parts": [{"hosted": True}]}], "steam_appid": 570}})
    assert detail.cover == "/a.jpg" and detail.steam_appid == 570 and detail.editions[0].parts[0].hosted


def test_i18n_parity():
    keys = set(i18n.STRINGS["fa"])
    for lang in i18n.LANGS:
        assert set(i18n.STRINGS[lang]) == keys, f"{lang} keys differ"
    i18n.set_language("en")
    assert i18n.t("library.tab_installed") == "Installed"
    i18n.set_language("fa")
    assert "{n}" in i18n.t("store.results")


def test_size_label_and_choices():
    assert installer.parse_size_label("2.5 GB") == int(2.5 * 1024 ** 3)
    assert installer.parse_size_label("450 MB") == 450 * 1024 ** 2
    assert installer.parse_size_label("") is None
    d = models.Detail.from_json(
        {
            "listing": {
                "id": 1,
                "slug": "g",
                "title": "G",
                "file_size_label": "10 GB",
                "download_parts": [{"label": "main", "url": "https://a/1.zip", "hosted": False}],
                "editions": [
                    {"id": 2, "title": "کم‌حجم", "size_label": "2 GB", "download_parts": [{"url": "https://a/2.zip"}]},
                    {"id": 3, "title": "Steam Backup", "size_label": "8 GB", "download_parts": [{"url": "https://a/3.zip"}]},
                ],
            }
        }
    )
    best = installer.least_size(d)
    assert best is not None and best.edition_id == 2
    bk = installer.backup_choices(d)
    assert len(bk) == 1 and bk[0].edition_id == 3
    assert installer.is_steam_backup("بک‌آپ استیم")
    assert installer.is_main_archive("game.part1.rar") and not installer.is_main_archive("game.part2.rar")


def test_mod_install_backup_and_restore(tmp_path):
    game = tmp_path / "game"
    game.mkdir()
    (game / "data.txt").write_text("original", encoding="utf-8")
    extracted = tmp_path / "extracted"
    (extracted / "sub").mkdir(parents=True)
    (extracted / "data.txt").write_text("modded", encoding="utf-8")
    (extracted / "sub" / "new.txt").write_text("new", encoding="utf-8")
    backup = tmp_path / "backup"
    manifest = installer.install_mod_with_backup(extracted, game, backup, "mod")
    assert (game / "data.txt").read_text(encoding="utf-8") == "modded"
    assert manifest["overwritten"] == ["data.txt"]
    installer.restore_backup(backup)
    assert (game / "data.txt").read_text(encoding="utf-8") == "original"
    assert not (game / "sub" / "new.txt").exists()


def test_steam_library_parsing(tmp_path):
    steam = tmp_path / "Steam"
    (steam / "steamapps").mkdir(parents=True)
    lib2 = tmp_path / "SteamLibrary"
    lib2.mkdir()
    vdf = (
        '"libraryfolders"\n{\n\t"0"\n\t{\n\t\t"path"\t\t"' + str(steam).replace("\\", "\\\\") + '"\n\t}\n'
        '\t"1"\n\t{\n\t\t"path"\t\t"' + str(lib2).replace("\\", "\\\\") + '"\n\t}\n}\n'
    )
    libs = steam_lib.parse_library_folders(vdf, steam)
    assert len(libs) == 1 and libs[0] == lib2
    acf = steam_lib.appmanifest_text(570, 'Dota "2"', "dota 2 beta", 1234, 1700000000)
    assert '"StateFlags"\t\t"4"' in acf and '"name"\t\t"Dota \\"2\\""' in acf and '"SizeOnDisk"\t\t"1234"' in acf
    assert steam_lib.safe_installdir("Half-Life: 2", "hl2") == "Half-Life 2"
    assert steam_lib.safe_installdir("???", "???") == "Game"
    appid, name, installdir = detect.parse_appmanifest(acf)
    assert (appid, name, installdir) == (570, 'Dota "2"', "dota 2 beta")


def test_release_parsing_and_scan(tmp_path):
    assert detect.parse_release("Game v1.2.3-RUNE") == ("Game", "v1.2.3", "RUNE")
    assert detect.parse_release("Game [CODEX] Update 5")[:1] == ("Game",)
    game = tmp_path / "Games" / "Hades"
    (game / "bin").mkdir(parents=True)
    (game / "Hades.exe").write_bytes(b"x" * 100)
    (game / "bin" / "helper.exe").write_bytes(b"x")
    res = detect.scan_folder(str(tmp_path / "Games"), [])
    assert len(res["items"]) == 1 and res["items"][0]["title"] == "Hades"


def test_netplay_pure_and_apply(tmp_path):
    assert netplay.valid_network_id("8056c2e21c000001")
    assert not netplay.valid_network_id("xyz")
    assert netplay.subnet_broadcast("10.147.20.5/24") == "10.147.20.255"
    merged, added = netplay.merge_broadcast_lines_many("255.255.255.255\n", ["10.0.0.5", "10.0.0.5"])
    assert added == 1 and merged == "255.255.255.255\n10.0.0.5\n"
    st = netplay.parse_status(
        {"online": True, "version": "1.14.0", "address": "abc"},
        {"status": "OK", "assignedAddresses": ["fd00::1/88", "10.147.20.5/24"]},
        [{"role": "LEAF", "latency": 12, "paths": [{}]}, {"role": "PLANET"}],
        "8056c2e21c000001",
    )
    assert st.connected() and st.ip == "10.147.20.5" and st.broadcast == "10.147.20.255" and st.peers == 1
    game = tmp_path / "g"
    (game / "steam_settings").mkdir(parents=True)
    (game / "steam_settings" / "offline.txt").write_text("1")
    msg = netplay.apply_game_lan(game, appid=570, broadcast="10.147.20.255", peers=["10.147.20.7"], account="me")
    assert (game / "steam_appid.txt").read_text() == "570"
    assert (game / "steam_settings" / "offline.txt.lanbak").is_file()
    cb = (game / "steam_settings" / "custom_broadcasts.txt").read_text()
    assert "10.147.20.255" in cb and "10.147.20.7" in cb
    assert "شبکه" in msg or "LAN" in msg


def test_achievements_parse_and_sync_payload(tmp_path):
    out: dict = {}
    achievements.parse_achievements_json(570, json.dumps({"ACH_1": {"earned": True, "earned_time": 100}, "ACH_2": {"earned": False}, "gameId": "x"}), out)
    achievements.parse_ini_achievements(570, "[Achievements]\nACH_3=1\nappid=570\n", out)
    rows = list(out.values())
    assert len(rows) == 3
    payload = achievements.to_json(rows)
    assert len(payload["achievements"]) == 3
    assert any(a["api_name"] == "ACH_3" and a["unlocked"] for a in payload["achievements"])
    assert "فرستاده شد" in achievements.summary_line(rows, uploaded=True)


def test_gamecfg_identity_crack_and_saves_zip(tmp_path):
    game = tmp_path / "game"
    game.mkdir()
    (game / "steam_api.dll").write_bytes(b"x")
    (game / "crack").mkdir()
    (game / "crack" / "steam_api64.dll").write_bytes(b"y")
    assert "Goldberg" in gamecfg.detect_crack(game)["names"]
    msg = gamecfg.apply_goldberg_identity(game, "Ali", "12345", "7656119", None)
    assert (game / "steam_settings" / "account_name.txt").read_text(encoding="utf-8") == "Ali"
    assert "Ali" in msg
    game2 = tmp_path / "game2"
    (game2 / "crack").mkdir(parents=True)
    (game2 / "crack" / "steam_api.dll").write_bytes(b"x")
    assert gamecfg.auto_apply_crack(game2) == 1
    saves = tmp_path / "saves"
    saves.mkdir()
    (saves / "slot1.dat").write_bytes(b"save")
    data = gamecfg.zip_dir(saves)
    assert len(data) > 10


def test_store_playtime_and_library_payload():
    records: list[dict] = []
    store.add_playtime(records, "C:\\Game\\g.exe", "G", 125)
    store.add_playtime(records, "c:/game/g.exe", "G", 60)
    assert store.playtime_seconds(records, "c:/game/g.exe") == 185
    assert store.format_playtime(185, "en") == "3m"
    payload = store.installed_library_items([{"id": 5, "steam_appid": 570, "slug": "g", "title": "G", "version": "1", "source": "steam"}])
    assert payload[0]["steam_appid"] == 570 and payload[0]["kind"] == "game"


def test_updater_version_compare():
    assert updater.parse_version("launcher-qt-v0.2.0") == (0, 2, 0)
    assert updater.is_newer("0.2.0", "0.1.0")
    assert not updater.is_newer("0.1.0", "0.1.0")
    assert updater.is_newer("1.0.10", "1.0.9")


DATA = bytes(range(256)) * 400


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        if self.path == "/api/downloads/test/request":
            body = json.dumps({"ready": True, "url": "/api/download/tok", "filename": "file.bin"}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_response(404)
            self.end_headers()

    def do_GET(self):
        if self.path != "/api/download/tok":
            self.send_response(404)
            self.end_headers()
            return
        rng = self.headers.get("Range")
        if rng and rng.startswith("bytes="):
            start = int(rng.split("=", 1)[1].split("-")[0] or 0)
            if start >= len(DATA):
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{len(DATA)}")
                self.end_headers()
                return
            chunk = DATA[start:]
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{len(DATA) - 1}/{len(DATA)}")
            self.send_header("Content-Length", str(len(chunk)))
            self.end_headers()
            self.wfile.write(chunk)
            return
        self.send_response(200)
        self.send_header("Content-Length", str(len(DATA)))
        self.end_headers()
        self.wfile.write(DATA)


@pytest.fixture()
def http_base():
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()


def _wait(task, seconds=10):
    deadline = time.time() + seconds
    while time.time() < deadline:
        if task.status.state in (downloader.STATE_DONE, downloader.STATE_FAILED, downloader.STATE_CANCELLED, downloader.STATE_PAUSED):
            return
        time.sleep(0.05)


def test_downloader_full_and_resume(http_base, tmp_path):
    mgr = downloader.DownloadManager()
    dest = tmp_path / "dl"
    spec = downloader.DownloadSpec(base=http_base, slug="test", part=1, dest_dir=str(dest), title="T", extract=False)
    task = mgr.new_task(spec)
    mgr.start(task, 3)
    _wait(task)
    assert task.status.state == downloader.STATE_DONE, task.status.error
    assert (dest / "file.bin").read_bytes() == DATA

    dest2 = tmp_path / "dl2"
    dest2.mkdir()
    (dest2 / "file.bin.ritro-part").write_bytes(DATA[:40000])
    spec2 = downloader.DownloadSpec(base=http_base, slug="test", part=1, dest_dir=str(dest2), title="T2", extract=False)
    task2 = mgr.new_task(spec2)
    mgr.start(task2, 3)
    _wait(task2)
    assert task2.status.state == downloader.STATE_DONE, task2.status.error
    assert (dest2 / "file.bin").read_bytes() == DATA
