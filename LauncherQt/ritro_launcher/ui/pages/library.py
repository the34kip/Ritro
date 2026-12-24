"""Library page: downloads, installed games, favourites, wishlist."""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QHBoxLayout,
    QProgressBar,
    QScrollArea,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ... import detect, i18n, library as lib_launch, steam_lib
from ... import store as local_store
from ...downloader import (
    STATE_CANCELLED,
    STATE_DONE,
    STATE_EXTRACTING,
    STATE_FAILED,
    STATE_PAUSED,
    STATE_QUEUED,
    STATE_RUNNING,
    human_size,
)
from ...models import Card
from ..async_util import run_async
from ..context import AppContext
from ..widgets import CardGrid, button, label


class LibraryPage(QWidget):
    def __init__(self, ctx: AppContext, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.ctx = ctx
        self.installed: list[dict] = []
        self.running: list[dict] = []
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 8, 16, 16)
        root.setSpacing(10)
        self.tabs = QTabWidget()
        root.addWidget(self.tabs, 1)

        self.dl_widget = QWidget()
        self.dl_layout = QVBoxLayout(self.dl_widget)
        self.dl_layout.setAlignment(Qt.AlignTop)
        self.dl_scroll = QScrollArea()
        self.dl_scroll.setWidgetResizable(True)
        self.dl_scroll.setWidget(self.dl_widget)
        self.tabs.addTab(self.dl_scroll, i18n.t("library.tab_downloading"))
        self._dl_rows: dict[int, dict] = {}

        self.inst_widget = QWidget()
        inst_outer = QVBoxLayout(self.inst_widget)
        inst_outer.setAlignment(Qt.AlignTop)
        bar = QHBoxLayout()
        self.scan_btn = button(i18n.t("library.scan"))
        self.scan_btn.clicked.connect(self.scan_system)
        bar.addWidget(self.scan_btn)
        self.sync_btn = button(i18n.t("library.sync"))
        self.sync_btn.clicked.connect(self.sync_library)
        bar.addWidget(self.sync_btn)
        self.inst_status = label("", "muted")
        bar.addWidget(self.inst_status)
        bar.addStretch(1)
        inst_outer.addLayout(bar)
        self.inst_list = QVBoxLayout()
        self.inst_list.setAlignment(Qt.AlignTop)
        self.inst_list.setSpacing(8)
        inst_outer.addLayout(self.inst_list)
        self.inst_scroll = QScrollArea()
        self.inst_scroll.setWidgetResizable(True)
        self.inst_scroll.setWidget(self.inst_widget)
        self.tabs.addTab(self.inst_scroll, i18n.t("library.tab_installed"))

        self.fav_widget = QWidget()
        fav_outer = QVBoxLayout(self.fav_widget)
        fav_outer.setAlignment(Qt.AlignTop)
        self.fav_grid = CardGrid(ctx.covers, ctx.api.base)
        self.fav_grid.card_clicked.connect(ctx.open_detail)
        fav_outer.addWidget(self.fav_grid)
        self.fav_scroll = QScrollArea()
        self.fav_scroll.setWidgetResizable(True)
        self.fav_scroll.setWidget(self.fav_widget)
        self.tabs.addTab(self.fav_scroll, i18n.t("library.tab_favourites"))

        self.wish_widget = QWidget()
        wish_outer = QVBoxLayout(self.wish_widget)
        wish_outer.setAlignment(Qt.AlignTop)
        self.wish_grid = CardGrid(ctx.covers, ctx.api.base)
        self.wish_grid.card_clicked.connect(ctx.open_detail)
        wish_outer.addWidget(self.wish_grid)
        self.wish_scroll = QScrollArea()
        self.wish_scroll.setWidgetResizable(True)
        self.wish_scroll.setWidget(self.wish_widget)
        self.tabs.addTab(self.wish_scroll, i18n.t("library.tab_wishlist"))

        self._timer = QTimer(self)
        self._timer.setInterval(400)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    def refresh(self) -> None:
        self.installed = local_store.load_installed()
        self._render_installed()
        self._load_favs()
        self._render_downloads()

    def _load_favs(self) -> None:
        favs = [Card(id=int(f.get("id") or 0), slug=str(f.get("slug") or ""), title=str(f.get("title") or ""), kind_label=str(f.get("kind_label") or ""), cover=str(f.get("cover") or ""), steam_appid=int(f.get("steam_appid") or 0)) for f in local_store.load_favs()]
        self.fav_grid.set_cards(favs, max(2, (max(400, self.width() - 100)) // 166))
        wish = [Card(id=int(f.get("id") or 0), slug=str(f.get("slug") or ""), title=str(f.get("title") or ""), kind_label=str(f.get("kind_label") or ""), cover=str(f.get("cover") or "")) for f in local_store.load_wishlist()]
        self.wish_grid.set_cards(wish, max(2, (max(400, self.width() - 100)) // 166))

    def _render_downloads(self) -> None:
        tasks = self.ctx.downloads.tasks
        if not tasks:
            if self.dl_layout.count() == 0:
                self.dl_layout.addWidget(label(i18n.t("library.empty_downloads"), "muted"))
            return
        for t in tasks:
            if t.key in self._dl_rows:
                continue
            row = QWidget()
            lay = QHBoxLayout(row)
            lay.setSpacing(8)
            title = label(t.title)
            title.setMinimumWidth(200)
            lay.addWidget(title, 2)
            status = label("", "muted")
            lay.addWidget(status, 2)
            bar = QProgressBar()
            bar.setRange(0, 100)
            bar.setFixedWidth(160)
            lay.addWidget(bar)
            size_lbl = label("", "faint")
            lay.addWidget(size_lbl)
            pause = button(i18n.t("library.pause"))
            pause.clicked.connect(lambda _=False, task=t: self.ctx.downloads.pause(task))
            lay.addWidget(pause)
            resume = button(i18n.t("library.resume"))
            resume.clicked.connect(lambda _=False, task=t: self.ctx.downloads.start(task, self.ctx.cfg.parallel_downloads))
            lay.addWidget(resume)
            cancel = button(i18n.t("library.cancel"))
            cancel.clicked.connect(lambda _=False, task=t: self.ctx.downloads.cancel(task))
            lay.addWidget(cancel)
            folder = button(i18n.t("library.open_folder"))
            folder.clicked.connect(lambda _=False, task=t: lib_launch.open_path(task.status.dest_file or task.spec.dest_dir))
            lay.addWidget(folder)
            self.dl_layout.addWidget(row)
            self._dl_rows[t.key] = {"widget": row, "status": status, "bar": bar, "size": size_lbl}
        keys = {t.key for t in tasks}
        for k in list(self._dl_rows):
            if k not in keys:
                self._dl_rows[k]["widget"].setParent(None)
                self._dl_rows.pop(k, None)

    def _tick(self) -> None:
        if not self.isVisible():
            return
        self._render_downloads()
        for t in self.ctx.downloads.tasks:
            row = self._dl_rows.get(t.key)
            if not row:
                continue
            st = t.status
            names = {
                STATE_QUEUED: i18n.t("library.status_queued"),
                STATE_RUNNING: i18n.t("library.status_running"),
                STATE_PAUSED: i18n.t("library.status_paused"),
                STATE_EXTRACTING: i18n.t("library.status_extracting"),
                STATE_DONE: i18n.t("library.status_done"),
                STATE_FAILED: i18n.t("library.status_failed"),
                STATE_CANCELLED: i18n.t("library.status_cancelled"),
            }
            text = names.get(st.state, st.state)
            if st.state == STATE_FAILED and st.error:
                text = f"{text}: {st.error}"
            elif st.message:
                text = f"{text} · {st.message}"
            row["status"].setText(text)
            pct = int(100 * st.done / st.total) if st.total > 0 else (100 if st.state == STATE_DONE else 0)
            row["bar"].setValue(max(0, min(100, pct)))
            speed = f" · {human_size(st.speed)}/s" if st.state == STATE_RUNNING and st.speed > 0 else ""
            row["size"].setText(f"{human_size(st.done)} / {human_size(st.total)}{speed}" if st.total else human_size(st.done))
        self.ctx.downloads.persist(local_store.save_queue)
        self._check_running()

    def _render_installed(self) -> None:
        while self.inst_list.count():
            item = self.inst_list.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
        if not self.installed:
            self.inst_list.addWidget(label(i18n.t("library.empty_installed"), "muted"))
            return
        playtime = local_store.load_playtime()
        for idx, item in enumerate(self.installed):
            row = QWidget()
            lay = QHBoxLayout(row)
            lay.setSpacing(8)
            title = label(str(item.get("title") or item.get("slug") or "بازی"))
            lay.addWidget(title, 2)
            meta = [str(item.get("version") or ""), str(item.get("crack") or ""), str(item.get("source") or "")]
            lay.addWidget(label(" · ".join(x for x in meta if x), "faint"), 1)
            secs = local_store.playtime_seconds(playtime, str(item.get("path") or ""))
            if secs:
                lay.addWidget(label(i18n.t("library.playtime", t=local_store.format_playtime(secs, i18n.get_language())), "muted"))
            running = next((r for r in self.running if r["item"] is item), None)
            if running:
                lay.addWidget(label(i18n.t("library.playing"), "eyebrow"))
                stop_btn = button(i18n.t("library.stop"))
                stop_btn.clicked.connect(lambda _=False, r=running: self._stop_game(r, item))
                lay.addWidget(stop_btn)
            else:
                play = button(i18n.t("library.play"), primary=True)
                play.clicked.connect(lambda _=False, i=idx: self._play(i))
                lay.addWidget(play)
            folder = button(i18n.t("library.open_folder"))
            folder.clicked.connect(lambda _=False, it=item: lib_launch.open_path(str(it.get("path") or "")))
            lay.addWidget(folder)
            remove = button(i18n.t("library.remove"))
            remove.clicked.connect(lambda _=False, i=idx: self._remove_installed(i))
            lay.addWidget(remove)
            self.inst_list.addWidget(row)

    def _play(self, idx: int) -> None:
        if idx >= len(self.installed):
            return
        item = self.installed[idx]
        appid = int(item.get("steam_appid") or 0)
        if str(item.get("source") or "") == "steam" and appid > 0:
            if steam_lib.launch_via_steam(appid):
                self.ctx.toast(i18n.t("library.playing"))
            else:
                self.ctx.toast(i18n.t("common.error", err="Steam unavailable"))
            return
        exe = lib_launch.find_launch_exe(str(item.get("path") or ""), str(item.get("file") or ""), str(item.get("title") or ""))
        if not exe:
            self.ctx.toast(i18n.t("common.error", err="exe not found"))
            return
        try:
            game = lib_launch.launch(exe, str(item.get("title") or ""), appid)
        except OSError as exc:
            self.ctx.toast(i18n.t("common.error", err=str(exc)))
            return
        self.running.append({"game": game, "item": item})
        if self.ctx.logged_in:
            try:
                self.ctx.api.set_presence("playing", str(item.get("title") or ""), appid, str(item.get("slug") or ""))
            except Exception:
                pass
        self._render_installed()

    def _stop_game(self, running: dict, item: dict) -> None:
        game = running["game"]
        try:
            game.proc.terminate()
        except OSError:
            pass

    def _check_running(self) -> None:
        still = []
        changed = False
        for r in self.running:
            if r["game"].running():
                still.append(r)
                continue
            changed = True
            secs = r["game"].elapsed()
            records = local_store.load_playtime()
            local_store.add_playtime(records, r["game"].exe, r["game"].title, secs)
            local_store.save_playtime(records)
            if self.ctx.logged_in:
                try:
                    self.ctx.api.set_presence("online")
                except Exception:
                    pass
        if changed:
            self.running = still
            self._render_installed()

    def _remove_installed(self, idx: int) -> None:
        if 0 <= idx < len(self.installed):
            self.installed.pop(idx)
            local_store.save_installed(self.installed)
            self._render_installed()

    def scan_system(self) -> None:
        self.inst_status.setText(i18n.t("library.scanning"))
        download_dir = self.ctx.cfg.download_dir
        favs = local_store.load_favs()

        def work():
            found = detect.scan_system_games(download_dir)
            scan = detect.scan_folder(download_dir, favs)
            return found, scan

        def done(res) -> None:
            found, scan = res
            added = 0
            current = local_store.load_installed()
            for g in found:
                entry = {
                    "id": 0, "slug": detect.slugify(g["title"], g["path"]), "title": g["title"],
                    "kind_label": "بازی", "path": g["path"], "file": g["exe"], "version": "",
                    "crack": "", "kind": "game", "backup": "",
                    "steam_appid": int(g.get("appid") or 0), "source": g.get("source") or "system",
                }
                if not any(detect.norm_path(str(e.get("path") or "")) == detect.norm_path(g["path"]) for e in current):
                    current.append(entry)
                    added += 1
            for g in scan.get("items") or []:
                if not detect.already_installed(current, g):
                    g["source"] = g.get("source") or "folder"
                    current.append(g)
                    added += 1
            local_store.save_installed(current)
            self.installed = current
            self._render_installed()
            self.inst_status.setText(i18n.t("library.scan_done", n=added))

        def fail(err: str) -> None:
            self.inst_status.setText(i18n.t("common.error", err=err))

        run_async(work, done, fail)

    def sync_library(self) -> None:
        if not self.ctx.logged_in:
            self.ctx.toast(i18n.t("top.login"))
            return

        def work():
            return self.ctx.sync_launcher_library()

        def done(total) -> None:
            self.ctx.toast(i18n.t("library.sync_done", n=int(total)))

        def fail(err: str) -> None:
            self.ctx.toast(i18n.t("common.error", err=err))

        run_async(work, done, fail)
