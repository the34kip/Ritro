"""Library page: installed games, downloads, favourites, wishlist."""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ... import detect, i18n, library as lib_launch
from ... import store as local_store
from ...downloader import (
    STATE_CANCELLED,
    STATE_DONE,
    STATE_EXTRACTING,
    STATE_FAILED,
    STATE_INSTALLING,
    STATE_PAUSED,
    STATE_QUEUED,
    STATE_RUNNING,
    human_size,
)
from ...models import Card
from ..async_util import run_async
from ..context import AppContext
from ..widgets import (
    CardGrid,
    CoverView,
    ScrollPage,
    button,
    clear_layout,
    label,
    panel,
)
from .game import installed_key

TAB_INSTALLED = "installed"
TAB_DOWNLOADS = "downloading"
TAB_FAVS = "favourites"
TAB_WISH = "wishlist"


class DownloadRow(QFrame):
    def __init__(self, ctx: AppContext, task, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.ctx = ctx
        self.task = task
        self.setObjectName("panel")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(12)

        self.thumb = CoverView(ctx.covers, aspect=2 / 3, placeholder="")
        self.thumb.setFixedSize(44, 66)
        if task.spec.cover:
            self.thumb.set_source(f"dl:{task.spec.listing_id}:{task.spec.slug}", [ctx.api.abs(task.spec.cover)])
        lay.addWidget(self.thumb)

        info = QVBoxLayout()
        info.setSpacing(4)
        self.title_lbl = label(task.title or task.spec.title or "download", "title", wrap=False)
        self.status_lbl = label("", "muted", wrap=False)
        self.size_lbl = label("", "faint", wrap=False)
        info.addWidget(self.title_lbl)
        info.addWidget(self.status_lbl)
        info.addWidget(self.size_lbl)
        lay.addLayout(info, 1)

        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.setFixedWidth(180)
        lay.addWidget(self.bar)

        self.pause_btn = button(i18n.t("library.pause"))
        self.pause_btn.clicked.connect(lambda: ctx.downloads.pause(task))
        lay.addWidget(self.pause_btn)
        self.resume_btn = button(i18n.t("library.resume"))
        self.resume_btn.clicked.connect(lambda: ctx.downloads.resume(task, ctx.cfg.parallel_downloads))
        lay.addWidget(self.resume_btn)
        self.cancel_btn = button(i18n.t("library.cancel"))
        self.cancel_btn.clicked.connect(lambda: ctx.downloads.cancel(task))
        lay.addWidget(self.cancel_btn)
        self.folder_btn = button(i18n.t("library.open_folder"))
        self.folder_btn.clicked.connect(lambda: lib_launch.open_path(task.status.dest_file or task.spec.dest_dir))
        lay.addWidget(self.folder_btn)

    def update_state(self) -> None:
        t = self.task
        st = t.status
        names = {
            STATE_QUEUED: i18n.t("library.status_queued"),
            STATE_RUNNING: i18n.t("library.status_running"),
            STATE_PAUSED: i18n.t("library.status_paused"),
            STATE_EXTRACTING: i18n.t("library.status_extracting"),
            STATE_INSTALLING: i18n.t("library.status_installing"),
            STATE_DONE: i18n.t("library.status_done"),
            STATE_FAILED: i18n.t("library.status_failed"),
            STATE_CANCELLED: i18n.t("library.status_cancelled"),
        }
        job = self.ctx.downloads.jobs.get(t.spec.job_id) if getattr(t.spec, "job_id", "") else None
        if job is not None and job.state == STATE_INSTALLING:
            text = names[STATE_INSTALLING]
            if job.message:
                text = f"{text} · {job.message}"
        elif job is not None and job.state == STATE_FAILED and job.error:
            text = f"{names[STATE_FAILED]}: {job.error}"
        else:
            text = names.get(st.state, st.state)
            if st.state == STATE_FAILED and st.error:
                text = f"{text}: {st.error}"
            elif st.message:
                text = f"{text} · {st.message}"
        self.status_lbl.setText(text)
        pct = int(100 * st.done / st.total) if st.total > 0 else (100 if st.state == STATE_DONE else 0)
        self.bar.setValue(max(0, min(100, pct)))
        speed = f" · {human_size(st.speed)}/s" if st.state == STATE_RUNNING and st.speed > 0 else ""
        if st.total:
            self.size_lbl.setText(f"{human_size(st.done)} / {human_size(st.total)}{speed}")
        else:
            self.size_lbl.setText(human_size(st.done))
        done_state = st.state in (STATE_DONE, STATE_FAILED, STATE_CANCELLED)
        self.pause_btn.setEnabled(st.state == STATE_RUNNING and not done_state)
        self.resume_btn.setEnabled(st.state in (STATE_PAUSED, STATE_QUEUED, STATE_FAILED) and not done_state)
        self.cancel_btn.setEnabled(not done_state)


class LibraryPage(QWidget):
    def __init__(self, ctx: AppContext, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.ctx = ctx
        self.installed: list[dict] = []
        self.tab = TAB_INSTALLED
        self._dl_rows: dict[int, DownloadRow] = {}
        self._tick_count = 0

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        head_wrap = QWidget()
        head = QVBoxLayout(head_wrap)
        head.setContentsMargins(28, 20, 28, 6)
        head.setSpacing(14)
        title_row = QHBoxLayout()
        title_row.setSpacing(8)
        title_row.addWidget(label(i18n.t("library.title"), "h1", wrap=False))
        self.status_lbl = label("", "muted", wrap=False)
        title_row.addWidget(self.status_lbl, 1)
        self.scan_btn = button(i18n.t("library.scan"), icon="search")
        self.scan_btn.clicked.connect(self.scan_system)
        title_row.addWidget(self.scan_btn)
        self.sync_btn = button(i18n.t("library.sync"), icon="check")
        self.sync_btn.clicked.connect(self.sync_library)
        title_row.addWidget(self.sync_btn)
        head.addLayout(title_row)

        tabs = QHBoxLayout()
        tabs.setSpacing(6)
        self.tab_btns: dict[str, QPushButton] = {}
        for key, label_key in (
            (TAB_INSTALLED, "library.tab_installed"),
            (TAB_DOWNLOADS, "library.tab_downloading"),
            (TAB_FAVS, "library.tab_favourites"),
            (TAB_WISH, "library.tab_wishlist"),
        ):
            b = QPushButton(i18n.t(label_key))
            b.setObjectName("chip")
            b.setProperty("active", key == self.tab)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=key: self.set_tab(k))
            tabs.addWidget(b)
            self.tab_btns[key] = b
        tabs.addStretch(1)
        head.addLayout(tabs)
        root.addWidget(head_wrap)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.container = QWidget()
        self.body = QVBoxLayout(self.container)
        self.body.setContentsMargins(28, 10, 28, 28)
        self.body.setSpacing(14)
        self.body.setAlignment(Qt.AlignTop)
        self.scroll.setWidget(self.container)
        root.addWidget(self.scroll, 1)

        self._timer = QTimer(self)
        self._timer.setInterval(400)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    # ------------------------------------------------------------ tabs

    def set_tab(self, key: str) -> None:
        self.tab = key
        for k, b in self.tab_btns.items():
            b.setProperty("active", k == key)
            b.style().unpolish(b)
            b.style().polish(b)
        self._render()

    def refresh(self) -> None:
        self.installed = local_store.load_installed()
        n = len(self.installed)
        self.status_lbl.setText(f"{n}" if n else "")
        self._render()

    def _render(self) -> None:
        clear_layout(self.body)
        self._dl_rows = {}
        if self.tab == TAB_INSTALLED:
            self._render_installed()
        elif self.tab == TAB_DOWNLOADS:
            self._render_downloads()
        elif self.tab == TAB_FAVS:
            self._render_saved(local_store.load_favs(), i18n.t("library.empty_favourites"))
        else:
            self._render_saved(local_store.load_wishlist(), i18n.t("library.empty_wishlist"))

    def _empty(self, text: str, action_text: str = "", action=None) -> None:
        box = panel()
        lay = QVBoxLayout(box)
        lay.setContentsMargins(28, 28, 28, 28)
        lay.setSpacing(12)
        lay.addWidget(label(text, "muted"))
        if action_text and action is not None:
            b = button(action_text, primary=True)
            b.clicked.connect(lambda _=False: action())
            lay.addWidget(b)
        self.body.addWidget(box)

    def _render_installed(self) -> None:
        if not self.installed:
            self._empty(i18n.t("library.empty_installed"), i18n.t("library.scan"), self.scan_system)
            return
        favs = local_store.load_favs()
        cov_by_slug = {str(f.get("slug") or ""): str(f.get("cover") or "") for f in favs}
        cards: list[Card] = []
        for item in self.installed:
            slug = str(item.get("slug") or "")
            title = str(item.get("title") or slug or "Game")
            card = Card(
                id=int(item.get("id") or 0),
                slug=slug,
                title=title,
                kind=str(item.get("kind") or "game"),
                kind_label=str(item.get("kind_label") or ""),
                version=str(item.get("version") or ""),
                cover=cov_by_slug.get(slug, ""),
                steam_appid=int(item.get("steam_appid") or 0),
            )
            card._installed_key = installed_key(item)  # type: ignore[attr-defined]
            cards.append(card)
        grid = CardGrid(self.ctx.covers, self.ctx.api.base)
        grid.card_clicked.connect(self._open_card)
        grid.set_cards(cards, max(2, (max(400, self.width() - 110)) // 174))
        self.body.addWidget(grid)

    def _render_saved(self, items: list[dict], empty_text: str) -> None:
        if not items:
            self._empty(empty_text)
            return
        cards = [
            Card(
                id=int(f.get("id") or 0),
                slug=str(f.get("slug") or ""),
                title=str(f.get("title") or ""),
                kind_label=str(f.get("kind_label") or ""),
                cover=str(f.get("cover") or ""),
                steam_appid=int(f.get("steam_appid") or 0),
            )
            for f in items
        ]
        grid = CardGrid(self.ctx.covers, self.ctx.api.base)
        grid.card_clicked.connect(lambda card: self.ctx.open_detail(card.id))
        grid.set_cards(cards, max(2, (max(400, self.width() - 110)) // 174))
        self.body.addWidget(grid)

    def _open_card(self, card: Card) -> None:
        key = getattr(card, "_installed_key", "")
        if key:
            self.ctx.open_game(key)
        elif card.id:
            self.ctx.open_detail(card.id)

    def _render_downloads(self) -> None:
        tasks = list(self.ctx.downloads.tasks)
        if not tasks:
            self._empty(i18n.t("library.empty_downloads"))
            return
        for t in tasks:
            row = DownloadRow(self.ctx, t)
            row.update_state()
            self.body.addWidget(row)
            self._dl_rows[t.key] = row

    def _tick(self) -> None:
        if not self.isVisible():
            return
        if self.tab == TAB_DOWNLOADS:
            tasks = list(self.ctx.downloads.tasks)
            keys = {t.key for t in tasks}
            if keys != set(self._dl_rows):
                self._render()
                if not tasks:
                    return
            for t in tasks:
                row = self._dl_rows.get(t.key)
                if row is not None:
                    row.update_state()
        self._tick_count += 1
        if self._tick_count % 10 == 0:
            self.ctx.downloads.persist_now()

    # ------------------------------------------------------------ actions

    def scan_system(self) -> None:
        self.status_lbl.setText(i18n.t("library.scanning"))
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
                    "id": 0,
                    "slug": detect.slugify(g["title"], g["path"]),
                    "title": g["title"],
                    "kind_label": "بازی",
                    "path": g["path"],
                    "file": g["exe"],
                    "version": "",
                    "crack": "",
                    "kind": "game",
                    "backup": "",
                    "steam_appid": int(g.get("appid") or 0),
                    "source": g.get("source") or "system",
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
            self.status_lbl.setText(i18n.t("library.scan_done", n=added))
            self._render()

        def fail(err: str) -> None:
            self.status_lbl.setText(i18n.t("common.error", err=err))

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
