"""Steam-layout library: 320px sidebar + capsule grid (steamui .kazAfamIakw-/.zYX3D27Vovg-).

Auto-detects Steam and system games on start (auto_scan), guided empty states,
stacked sidebar actions that never clip, and Ritro license badges.
"""
from __future__ import annotations
from typing import Optional
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLineEdit, QProgressBar, QPushButton, QScrollArea, QVBoxLayout, QWidget
from ... import detect, i18n, library as lib_launch
from ... import license as ritro_license
from ... import store as local_store
from ...api import friendly_error
from ...downloader import STATE_CANCELLED, STATE_DONE, STATE_EXTRACTING, STATE_FAILED, STATE_PAUSED, STATE_QUEUED, STATE_RUNNING, human_size
from ...models import Card
from ..async_util import run_async
from ..context import AppContext
from ..steam_chrome import STEAM_LIBRARY_GAP, STEAM_LIBRARY_MIN, STEAM_LIBRARY_SIDEBAR_W
from ..cover_loader import steam_art_urls, steam_hero_urls
from ..widgets import CardGrid, CoverView, HeroBanner, button, clear_layout, label, panel
from .game import installed_key
TAB_INSTALLED = "installed"
TAB_DOWNLOADS = "downloading"
TAB_FAVS = "favourites"
TAB_WISH = "wishlist"
TITLES = {TAB_INSTALLED: "library.tab_installed", TAB_DOWNLOADS: "library.tab_downloading", TAB_FAVS: "library.tab_favourites", TAB_WISH: "library.tab_wishlist"}

class DownloadRow(QFrame):
    def __init__(self, ctx: AppContext, task, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.ctx = ctx; self.task = task
        self.setObjectName("panel")
        lay = QHBoxLayout(self); lay.setContentsMargins(12, 10, 12, 10); lay.setSpacing(12)
        self.thumb = CoverView(ctx.covers, aspect=2 / 3, placeholder="")
        self.thumb.setFixedSize(44, 66)
        if task.spec.cover:
            self.thumb.set_source(f"dl:{task.spec.listing_id}:{task.spec.slug}", [ctx.api.abs(task.spec.cover)])
        lay.addWidget(self.thumb)
        info = QVBoxLayout(); info.setSpacing(4)
        self.title_lbl = label(task.title or task.spec.title or "download", "title", wrap=False)
        self.status_lbl = label("", "muted", wrap=False)
        self.size_lbl = label("", "faint", wrap=False)
        info.addWidget(self.title_lbl); info.addWidget(self.status_lbl); info.addWidget(self.size_lbl)
        lay.addLayout(info, 1)
        self.bar = QProgressBar(); self.bar.setRange(0, 100); self.bar.setFixedWidth(180); lay.addWidget(self.bar)
        self.pause_btn = button(i18n.t("library.pause")); self.pause_btn.clicked.connect(lambda: ctx.downloads.pause(task)); lay.addWidget(self.pause_btn)
        self.resume_btn = button(i18n.t("library.resume")); self.resume_btn.clicked.connect(lambda: ctx.downloads.start(task, ctx.cfg.parallel_downloads)); lay.addWidget(self.resume_btn)
        self.cancel_btn = button(i18n.t("library.cancel")); self.cancel_btn.clicked.connect(lambda: ctx.downloads.cancel(task)); lay.addWidget(self.cancel_btn)
        self.folder_btn = button(i18n.t("library.open_folder")); self.folder_btn.clicked.connect(lambda: lib_launch.open_path(task.status.dest_file or task.spec.dest_dir)); lay.addWidget(self.folder_btn)
    def update_state(self) -> None:
        t = self.task; st = t.status
        names = {STATE_QUEUED: i18n.t("library.status_queued"), STATE_RUNNING: i18n.t("library.status_running"), STATE_PAUSED: i18n.t("library.status_paused"), STATE_EXTRACTING: i18n.t("library.status_extracting"), STATE_DONE: i18n.t("library.status_done"), STATE_FAILED: i18n.t("library.status_failed"), STATE_CANCELLED: i18n.t("library.status_cancelled")}
        text = names.get(st.state, st.state)
        if st.state == STATE_FAILED and st.error:
            text = f"{text}: {st.error}"
        elif st.message:
            text = f"{text} · {st.message}"
        self.status_lbl.setText(text)
        pct = int(100 * st.done / st.total) if st.total > 0 else (100 if st.state == STATE_DONE else 0)
        self.bar.setValue(max(0, min(100, pct)))
        speed = f" · {human_size(st.speed)}/s" if st.state == STATE_RUNNING and st.speed > 0 else ""
        self.size_lbl.setText((f"{human_size(st.done)} / {human_size(st.total)}{speed}" if st.total else human_size(st.done)))
        done_state = st.state in (STATE_DONE, STATE_FAILED, STATE_CANCELLED)
        self.pause_btn.setEnabled(st.state == STATE_RUNNING and not done_state)
        self.resume_btn.setEnabled(st.state in (STATE_PAUSED, STATE_QUEUED, STATE_FAILED) and not done_state)
        self.cancel_btn.setEnabled(not done_state)

class LibraryPage(QWidget):
    def __init__(self, ctx: AppContext, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.ctx = ctx; self.installed: list[dict] = []; self.tab = TAB_INSTALLED; self._dl_rows: dict[int, DownloadRow] = {}; self._tick_count = 0; self._filter_text = ""
        self._auto_scanned = False
        root = QHBoxLayout(self); root.setContentsMargins(0, 0, 0, 0); root.setSpacing(0)
        side = QFrame(); side.setObjectName("librarySidebar"); side.setAttribute(Qt.WA_StyledBackground, True); side.setFixedWidth(STEAM_LIBRARY_SIDEBAR_W)
        sl = QVBoxLayout(side); sl.setContentsMargins(16, 18, 16, 12); sl.setSpacing(8)
        tr = QHBoxLayout(); tr.addWidget(label(i18n.t("library.title"), "h2", wrap=False)); tr.addStretch(1)
        self.status_lbl = label("", "muted", wrap=False); tr.addWidget(self.status_lbl); sl.addLayout(tr)
        # Steam order: collections first, then the search/filter field, then the games list.
        self.tab_btns: dict[str, QPushButton] = {}
        for key in (TAB_INSTALLED, TAB_DOWNLOADS, TAB_FAVS, TAB_WISH):
            b = QPushButton(i18n.t(TITLES[key])); b.setObjectName("libraryCollection"); b.setProperty("active", "false"); b.setCursor(Qt.PointingHandCursor); b.clicked.connect(lambda _=False, k=key: self.set_tab(k)); sl.addWidget(b); self.tab_btns[key] = b
        sl.addSpacing(6)
        self.search_edit = QLineEdit(); self.search_edit.setObjectName("librarySearch"); self.search_edit.setPlaceholderText(i18n.t("top.search")); self.search_edit.setClearButtonEnabled(True); self.search_edit.textChanged.connect(self._on_filter); sl.addWidget(self.search_edit)
        self.games_scroll = QScrollArea(); self.games_scroll.setWidgetResizable(True); self.games_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); self.games_scroll.setFrameShape(QFrame.NoFrame)
        self.games_container = QWidget(); self.games_box = QVBoxLayout(self.games_container); self.games_box.setContentsMargins(0, 0, 0, 0); self.games_box.setSpacing(2); self.games_box.setAlignment(Qt.AlignTop); self.games_scroll.setWidget(self.games_container); sl.addWidget(self.games_scroll, 1)
        # Stacked full-width actions: short labels so nothing clips.
        self.scan_btn = button(i18n.t("library.scan_short"), icon="search", tip=i18n.t("library.scan")); self.scan_btn.clicked.connect(lambda: self.scan_system()); sl.addWidget(self.scan_btn)
        self.sync_btn = button(i18n.t("library.sync_short"), icon="check", tip=i18n.t("library.sync")); self.sync_btn.clicked.connect(self.sync_library); sl.addWidget(self.sync_btn)
        root.addWidget(side)
        content = QWidget(); cv = QVBoxLayout(content); cv.setContentsMargins(0, 0, 0, 0); cv.setSpacing(0)
        head = QWidget(); hl = QHBoxLayout(head); hl.setContentsMargins(24, 18, 24, 6)
        self.col_title = label(i18n.t(TITLES[self.tab]), "h1", wrap=False); hl.addWidget(self.col_title); hl.addStretch(1); cv.addWidget(head)
        self.scroll = QScrollArea(); self.scroll.setWidgetResizable(True); self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); self.scroll.setFrameShape(QFrame.NoFrame)
        self.container = QWidget(); self.body = QVBoxLayout(self.container); self.body.setContentsMargins(24, 10, 24, 24); self.body.setSpacing(STEAM_LIBRARY_GAP); self.body.setAlignment(Qt.AlignTop); self.scroll.setWidget(self.container); cv.addWidget(self.scroll, 1)
        root.addWidget(content, 1)
        self._timer = QTimer(self); self._timer.setInterval(400); self._timer.timeout.connect(self._tick); self._timer.start()

    def auto_scan(self) -> None:
        """Detect Steam + installed games once per session, without asking."""
        if self._auto_scanned:
            return
        self._auto_scanned = True
        self.scan_system(silent=True)

    def _on_filter(self, text: str) -> None:
        self._filter_text = (text or "").strip().lower(); self._render_sidebar_games(); self._render()
    def set_tab(self, key: str) -> None:
        self.tab = key; self._render()
    def refresh(self) -> None:
        self.installed = local_store.load_installed(); self.status_lbl.setText(str(len(self.installed)) if self.installed else ""); self._render_sidebar_games(); self._render()
    def _update_collection_state(self) -> None:
        counts = {TAB_INSTALLED: len(self.installed), TAB_DOWNLOADS: len(self.ctx.downloads.tasks), TAB_FAVS: len(local_store.load_favs()), TAB_WISH: len(local_store.load_wishlist())}
        for k, b in self.tab_btns.items():
            title = i18n.t(TITLES[k]); n = counts.get(k, 0); b.setText(f"{title} {n}" if n else title); b.setProperty("active", "true" if k == self.tab else "false"); b.style().unpolish(b); b.style().polish(b)
    def _render_sidebar_games(self) -> None:
        clear_layout(self.games_box)
        for it in self.installed:
            title = str(it.get("title") or it.get("slug") or "Game")
            if self._filter_text and self._filter_text not in title.lower(): continue
            text = title + ((" · " + i18n.t("library.licensed")) if ritro_license.has_license(it) else "")
            b = QPushButton(text); b.setObjectName("libraryGame"); b.setCursor(Qt.PointingHandCursor); b.setToolTip(title); b.clicked.connect(lambda _=False, item=it: self.ctx.open_game(installed_key(item))); self.games_box.addWidget(b)
    def _render(self) -> None:
        clear_layout(self.body); self._dl_rows = {}; self._update_collection_state(); self.col_title.setText(i18n.t(TITLES.get(self.tab, "library.title")))
        if self.tab == TAB_INSTALLED: self._render_installed()
        elif self.tab == TAB_DOWNLOADS: self._render_downloads()
        elif self.tab == TAB_FAVS: self._render_saved(local_store.load_favs(), i18n.t("library.empty_favourites"))
        else: self._render_saved(local_store.load_wishlist(), i18n.t("library.empty_wishlist"))
    def _empty(self, text: str, action_text: str = "", action=None, secondary_text: str = "", secondary_action=None) -> None:
        box = panel(); lay = QVBoxLayout(box); lay.setContentsMargins(20, 22, 20, 22); lay.setSpacing(12)
        lay.addWidget(label(text, "muted"))
        row = QHBoxLayout(); row.setSpacing(8)
        if action_text and action is not None:
            b = button(action_text, primary=True); b.clicked.connect(lambda _=False: action()); row.addWidget(b)
        if secondary_text and secondary_action is not None:
            b2 = button(secondary_text); b2.clicked.connect(lambda _=False: secondary_action()); row.addWidget(b2)
        row.addStretch(1); lay.addLayout(row)
        self.body.addWidget(box)
    def _cols(self) -> int:
        return max(2, (max(400, self.width() - STEAM_LIBRARY_SIDEBAR_W - 60)) // (STEAM_LIBRARY_MIN + STEAM_LIBRARY_GAP))
    def _render_installed(self) -> None:
        if not self.installed:
            self._empty(i18n.t("library.empty_installed"), i18n.t("library.scan_short"), lambda: self.scan_system(), i18n.t("nav.store"), lambda: self.ctx.navigate("store")); return
        cov = {str(f.get("slug") or ""): str(f.get("cover") or "") for f in local_store.load_favs()}
        cards: list[Card] = []
        for it in self.installed:
            title = str(it.get("title") or it.get("slug") or "Game")
            if self._filter_text and self._filter_text not in title.lower(): continue
            slug = str(it.get("slug") or "")
            card = Card(id=int(it.get("id") or 0), slug=slug, title=title, kind=str(it.get("kind") or "game"), kind_label=str(it.get("kind_label") or ""), version=str(it.get("version") or ""), cover=cov.get(slug, ""), steam_appid=int(it.get("steam_appid") or 0))
            card._installed_key = installed_key(it)  # type: ignore[attr-defined]
            cards.append(card)
        if not cards:
            self._empty(i18n.t("store.empty")); return
        # Steam library home: one large "continue" hero for the most recently played game.
        hero_item = None
        records = local_store.load_playtime()
        best_last = -1
        for it in self.installed:
            title = str(it.get("title") or it.get("slug") or "Game")
            if self._filter_text and self._filter_text not in title.lower(): continue
            path = str(it.get("path") or "")
            last = 0
            key = local_store.record_key(path)
            for r in records:
                if local_store.record_key(str(r.get("path", ""))) == key:
                    last = int(r.get("last_played") or 0); break
            if last > best_last:
                best_last = last; hero_item = it
        if hero_item is None:
            hero_item = self.installed[0]
        h_title = str(hero_item.get("title") or hero_item.get("slug") or "Game")
        h_appid = int(hero_item.get("steam_appid") or 0)
        h_urls: list[str] = []
        if h_appid: h_urls.extend(steam_hero_urls(h_appid))
        h_cover = cov.get(str(hero_item.get("slug") or ""), "")
        if h_cover: h_urls.append(self.ctx.api.abs(h_cover))
        h_urls.extend(steam_art_urls(h_appid))
        h_meta = " · ".join([b for b in [str(hero_item.get("version") or ""), str(hero_item.get("kind_label") or "")] if b])
        pt = local_store.format_playtime(local_store.playtime_seconds(records, str(hero_item.get("path") or "")), i18n.get_language())
        if pt:
            h_meta = (h_meta + " · " if h_meta else "") + i18n.t("game.playtime") + ": " + pt
        banner = HeroBanner(self.ctx.covers, height=250)
        banner.set_content(i18n.t("nav.library"), h_title, h_meta, "", [(i18n.t("library.open_game"), True, lambda it=hero_item: self.ctx.open_game(installed_key(it)))], f"libhero:{h_appid}:{hero_item.get('slug') or h_title}", h_urls, (h_appid, h_title) if h_appid else None)
        self.body.addWidget(banner)
        grid = CardGrid(self.ctx.covers, self.ctx.api.base); grid.card_clicked.connect(self._open_card); grid.set_cards(cards, self._cols()); self.body.addWidget(grid)
    def _render_saved(self, items: list[dict], empty_text: str) -> None:
        if self._filter_text:
            items = [f for f in items if self._filter_text in str(f.get("title") or "").lower()]
        if not items:
            self._empty(empty_text, i18n.t("nav.store"), lambda: self.ctx.navigate("store")); return
        cards = [Card(id=int(f.get("id") or 0), slug=str(f.get("slug") or ""), title=str(f.get("title") or ""), kind_label=str(f.get("kind_label") or ""), cover=str(f.get("cover") or ""), steam_appid=int(f.get("steam_appid") or 0)) for f in items]
        grid = CardGrid(self.ctx.covers, self.ctx.api.base); grid.card_clicked.connect(lambda card: self.ctx.open_detail(card.id)); grid.set_cards(cards, self._cols()); self.body.addWidget(grid)
    def _open_card(self, card: Card) -> None:
        key = getattr(card, "_installed_key", "")
        if key: self.ctx.open_game(key)
        elif card.id: self.ctx.open_detail(card.id)
    def _render_downloads(self) -> None:
        tasks = list(self.ctx.downloads.tasks)
        if not tasks:
            self._empty(i18n.t("library.empty_downloads"), i18n.t("nav.store"), lambda: self.ctx.navigate("store")); return
        for t in tasks:
            row = DownloadRow(self.ctx, t); row.update_state(); self.body.addWidget(row); self._dl_rows[t.key] = row
    def _tick(self) -> None:
        if not self.isVisible(): return
        if self.tab == TAB_DOWNLOADS:
            tasks = list(self.ctx.downloads.tasks); keys = {t.key for t in tasks}
            if keys != set(self._dl_rows):
                self._render()
                if not tasks: return
            for t in tasks:
                row = self._dl_rows.get(t.key)
                if row is not None: row.update_state()
        self._tick_count += 1
        if self._tick_count % 10 == 0: self.ctx.downloads.persist(local_store.save_queue)
    def scan_system(self, silent: bool = False) -> None:
        self.status_lbl.setText(i18n.t("library.scanning")); download_dir = self.ctx.cfg.download_dir; favs = local_store.load_favs()
        def work():
            return detect.scan_system_games(download_dir), detect.scan_folder(download_dir, favs)
        def done(res) -> None:
            found, scan = res; added = 0; current = local_store.load_installed()
            for g in found:
                entry = {"id": 0, "slug": detect.slugify(g["title"], g["path"]), "title": g["title"], "kind_label": "بازی", "path": g["path"], "file": g["exe"], "version": "", "crack": "", "kind": "game", "backup": "", "steam_appid": int(g.get("appid") or 0), "source": g.get("source") or "steam"}
                if not any(detect.norm_path(str(e.get("path") or "")) == detect.norm_path(g["path"]) for e in current):
                    current.append(entry); added += 1
            for g in scan.get("items") or []:
                if not detect.already_installed(current, g):
                    g["source"] = g.get("source") or "folder"; current.append(g); added += 1
            local_store.save_installed(current); self.installed = current
            self.status_lbl.setText(str(len(current)) if current else "")
            if added or not silent:
                self.status_lbl.setText(i18n.t("library.scan_done", n=added))
                if added: self.ctx.toast(i18n.t("library.scan_done", n=added))
            self._render_sidebar_games(); self._render()
        def fail(err) -> None:
            self.status_lbl.setText("")
            if not silent: self.ctx.toast(friendly_error(err))
        run_async(work, done, fail)
    def sync_library(self) -> None:
        if not self.ctx.logged_in:
            self.ctx.toast(i18n.t("top.login")); return
        run_async(lambda: self.ctx.sync_launcher_library(), lambda total: self.ctx.toast(i18n.t("library.sync_done", n=int(total))), lambda err: self.ctx.toast(friendly_error(err)))
