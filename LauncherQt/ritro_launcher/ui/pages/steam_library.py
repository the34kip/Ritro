"""Steam-layout library: 320px sidebar + Library Home (Recent Games shelf) + library cover grid.

Metrics copied from SteamTracking steamui/css/ui.css and docs/steam-ui-ref:
  .kazAfamIakw- sidebar (320px, 32x16 padding), .S5lyNLyIyDg- item (14x18, 18px/500),
  .zYX3D27Vovg- grid gap, .nHdn-Ea4zSg-/.jQDeazzGQps- Home shelf (320x200 capsules, 8px gap),
  .QNxOM2pwDjk- hover scale 1.02 300ms, downloads manager layout (stats + device bar + Up Next).
"""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLineEdit,
    QMenu,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ... import achievements, config as _config, detect, i18n, library as lib_launch, paths, ritro_layer
from ... import license as ritro_license
from ... import store as local_store
from ...api import friendly_error
from ...downloader import STATE_CANCELLED, STATE_DONE, STATE_EXTRACTING, STATE_FAILED, STATE_INSTALLING, STATE_PAUSED, STATE_QUEUED, STATE_RUNNING, human_size
from ...models import Card
from ..async_util import run_async
from ..context import AppContext
from ..cover_loader import CoverLoader, card_key, steam_art_urls, steam_hero_urls
from ..steam_chrome import (
    STEAM_LIBRARY_GAP,
    STEAM_LIBRARY_MIN,
    STEAM_LIBRARY_SIDEBAR_PAD_X,
    STEAM_LIBRARY_SIDEBAR_PAD_Y,
    STEAM_LIBRARY_SIDEBAR_W,
)
from ..steam_ui import SteamGameRow, SteamShelf, icon_urls
from ..widgets import CoverView, button, chevron_down_icon, clear_layout, cover_source_rect, icon_button, is_rtl, label, panel, ui_font
from .. import theme
from PySide6.QtCore import QEasingCurve, QRect, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFontMetrics, QLinearGradient, QPainter, QPixmap
from PySide6.QtWidgets import QGridLayout
from .game import installed_key

TAB_HOME = "home"
TAB_INSTALLED = "installed"
TAB_DOWNLOADS = "downloading"
TAB_FAVS = "favourites"
TAB_WISH = "wishlist"
TITLES = {
    TAB_HOME: "nav.home",
    TAB_INSTALLED: "library.tab_installed",
    TAB_DOWNLOADS: "library.tab_downloading",
    TAB_FAVS: "library.tab_favourites",
    TAB_WISH: "library.tab_wishlist",
}
STEAM_LIBRARY_CARD_W = 164
STEAM_LIBRARY_CARD_GAP = 16

_EXTRA = {
    "fa": {
        "library.games_and_software": "بازی‌ها و نرم‌افزار",
        "library.sort_by": "مرتب‌سازی",
        "library.sort_recent": "اخیر",
        "library.sort_name": "حروف الفبا",
        "library.home": "خانه",
        "library.game_count": "— بازی‌ها ({n})",
        "library.all_games": "همه بازی‌ها",
        "library.recent": "بازی‌های اخیر",
        "library.recent_sub": "از همون جایی که موندی ادامه بده",
        "downloads.network": "شبکه",
        "downloads.peak": "اوج",
        "downloads.disk": "مصرف دیسک",
        "downloads.managing": "مدیریت دانلود برای",
        "downloads.this_device": "این دستگاه",
        "downloads.up_next": "در صف بعدی",
        "downloads.auto_updates": "به‌روزرسانی خودکار فعال",
        "downloads.queue_empty": "هیچ دانلودی در صف نیست",
    },
    "en": {
        "library.games_and_software": "Games and Software",
        "library.sort_by": "Sort by",
        "library.sort_recent": "Recent",
        "library.sort_name": "Alphabetical",
        "library.home": "Home",
        "library.game_count": "— GAMES ({n})",
        "library.all_games": "All Games",
        "library.recent": "Recent Games",
        "library.recent_sub": "Pick up where you left off",
        "downloads.network": "NETWORK",
        "downloads.peak": "PEAK",
        "downloads.disk": "DISK USAGE",
        "downloads.managing": "MANAGING DOWNLOADS FOR",
        "downloads.this_device": "This Device",
        "downloads.up_next": "Up Next",
        "downloads.auto_updates": "Auto-updates enabled",
        "downloads.queue_empty": "There are no downloads in the queue",
    },
    "ru": {
        "library.games_and_software": "Игры и программы",
        "library.sort_by": "Сортировка",
        "library.sort_recent": "Недавние",
        "library.sort_name": "По алфавиту",
        "library.home": "Главная",
        "library.game_count": "— ИГРЫ ({n})",
        "library.all_games": "Все игры",
        "library.recent": "Недавние игры",
        "library.recent_sub": "Продолжите с места, где остановились",
        "downloads.network": "СЕТЬ",
        "downloads.peak": "ПИК",
        "downloads.disk": "ДИСК",
        "downloads.managing": "УПРАВЛЕНИЕ ЗАГРУЗКАМИ ДЛЯ",
        "downloads.this_device": "Это устройство",
        "downloads.up_next": "Далее",
        "downloads.auto_updates": "Автообновления включены",
        "downloads.queue_empty": "В очереди нет загрузок",
    },
}


def tr(key: str, **kw) -> str:
    lang = i18n.get_language()
    table = _EXTRA.get(lang) or _EXTRA["fa"]
    text = table.get(key) or i18n.STRINGS.get(lang, {}).get(key) or i18n.STRINGS["fa"].get(key) or key
    return text.format(**kw) if kw else text


def _merge_scan_entries(current: list[dict], found: list[dict], scan: dict) -> tuple[list[dict], int]:
    """Merge system/folder scan results into installed.json entries (pure; no disk I/O)."""
    added = 0
    known = {detect.norm_path(str(e.get("path") or "")) for e in current}
    for g in found or []:
        path = detect.norm_path(str(g.get("path") or ""))
        if not path or path in known:
            continue
        current.append({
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
            "source": g.get("source") or "steam",
        })
        known.add(path)
        added += 1
    for g in (scan or {}).get("items") or []:
        if detect.already_installed(current, g):
            continue
        g["source"] = g.get("source") or "folder"
        current.append(g)
        added += 1
    return current, added


def scan_into_installed(download_dir: str) -> int:
    """Background worker: scan Steam + download folder and merge new games into installed.json."""
    favs = local_store.load_favs()
    found = detect.scan_system_games(download_dir)
    scan = detect.scan_folder(download_dir, favs)
    current = local_store.load_installed()
    before = {detect.norm_path(str(e.get("path") or "")) for e in current}
    current, added = _merge_scan_entries(current, found, scan)
    if added:
        local_store.save_installed(current)
        try:
            cfg = _config.load_config()
            if getattr(cfg, "ritro_layer_enabled", True):
                profile = ritro_layer.profile_for(None, cfg.username)
                for entry in current:
                    if detect.norm_path(str(entry.get("path") or "")) in before:
                        continue
                    if str(entry.get("source") or "") == "steam":
                        continue
                    try:
                        ritro_layer.prepare_for_launch(entry, profile=profile)
                    except Exception:
                        pass
        except Exception:
            pass
    return added


class LibraryCard(QWidget):
    """2:3 library cover (Steam library grid: full-bleed art, title on hover, scale 1.02 300ms)."""

    clicked = Signal(object)

    def __init__(self, card: Card, cover_loader: CoverLoader, base_url: str, card_w: int = STEAM_LIBRARY_CARD_W, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.card = card
        self.cover_loader = cover_loader
        self.base_url = base_url
        self.card_w = int(card_w)
        self.cover_h = int(round(self.card_w * 1.5))
        self._hover = 0.0
        self._pixmap: Optional[QPixmap] = None
        self._cover_key = card_key(card, self.card_w)
        self.setFixedSize(self.card_w, self.cover_h)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover, True)
        self.setToolTip(card.title or "")
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(300)
        self._anim.setEasingCurve(QEasingCurve(QEasingCurve.OutCubic))
        self._anim.valueChanged.connect(self._on_anim)
        self._request_cover()

    def _on_anim(self, value) -> None:
        self._hover = float(value or 0.0)
        self.update()

    def enterEvent(self, event) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._hover)
        self._anim.setEndValue(1.0)
        self._anim.start()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._hover)
        self._anim.setEndValue(0.0)
        self._anim.start()
        super().leaveEvent(event)

    def _request_cover(self) -> None:
        card = self.card
        urls: list[str] = []
        if card.cover:
            urls.append(card.cover if card.cover.startswith("http") else self.base_url.rstrip("/") + "/" + card.cover.lstrip("/"))
        urls.extend(steam_art_urls(card.steam_appid))
        sgdb = (card.steam_appid, card.title) if card.steam_appid else None
        pm = self.cover_loader.load(self._cover_key, urls, self._on_cover, sgdb)
        if pm is not None:
            self._pixmap = pm

    def _on_cover(self, key: str, pixmap: QPixmap) -> None:
        if key == self._cover_key:
            self._pixmap = pixmap
            self.update()

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit(self.card)
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        r = self.rect()
        p.setClipRect(r)
        rtl = is_rtl(self)
        cx, cy = r.width() / 2, r.height() / 2
        p.translate(cx, cy)
        scale = 1.0 + 0.02 * self._hover
        p.scale(scale, scale)
        p.translate(-cx, -cy)
        p.fillRect(r, QColor(theme.SURFACE2))
        if self._pixmap is not None and not self._pixmap.isNull():
            src = cover_source_rect(self._pixmap, self.card_w / max(1, self.cover_h))
            p.drawPixmap(r, self._pixmap, src)
        else:
            p.setPen(QColor(theme.FAINT))
            p.setFont(ui_font(10, True))
            p.drawText(r, Qt.AlignCenter, "RITRO")
        if self._hover > 0.01:
            p.fillRect(r, QColor(255, 255, 255, int(10 * self._hover)))
            gb = QLinearGradient(0, self.cover_h * 0.55, 0, self.cover_h)
            gb.setColorAt(0.0, QColor(0, 0, 0, 0))
            gb.setColorAt(1.0, QColor(0, 0, 0, 230))
            p.fillRect(QRect(0, int(self.cover_h * 0.55), self.card_w, self.cover_h - int(self.cover_h * 0.55)), gb)
            align = (Qt.AlignRight if rtl else Qt.AlignLeft) | Qt.AlignBottom
            p.setPen(QColor(theme.TITLE))
            p.setFont(ui_font(9.5, True))
            fm_title = QFontMetrics(p.font())
            title = fm_title.elidedText(self.card.title or "—", Qt.ElideRight, self.card_w - 16)
            p.drawText(QRect(8, 0, self.card_w - 16, self.cover_h - 8), align, title)
            meta_bits = []
            if self.card.rating_avg > 0:
                meta_bits.append(f"{self.card.rating_avg:.1f}/5")
            if self.card.size_label:
                meta_bits.append(self.card.size_label)
            if meta_bits:
                p.setPen(QColor(theme.TEXT))
                p.setFont(ui_font(8, False))
                fm_meta = QFontMetrics(p.font())
                meta = fm_meta.elidedText(" · ".join(meta_bits), Qt.ElideRight, self.card_w - 16)
                p.drawText(QRect(8, 0, self.card_w - 16, self.cover_h - 26), align, meta)
        p.end()


class LibraryGrid(QWidget):
    """Grid of LibraryCard (cover-only) with Steam library gap."""

    card_clicked = Signal(object)

    def __init__(self, cover_loader: CoverLoader, base_url: str, card_w: int = STEAM_LIBRARY_CARD_W, gap: int = STEAM_LIBRARY_CARD_GAP, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.cover_loader = cover_loader
        self.base_url = base_url
        self.card_w = int(card_w)
        self.gap = int(gap)
        self._cards: list[Card] = []
        self._widgets: list[LibraryCard] = []
        self._cols = 0
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setHorizontalSpacing(self.gap)
        self._grid.setVerticalSpacing(self.gap)
        self._grid.setAlignment(Qt.AlignTop | Qt.AlignLeft)

    def clear(self) -> None:
        clear_layout(self._grid)
        self._widgets = []

    def set_cards(self, cards: list[Card], cols: Optional[int] = None) -> None:
        self._cards = list(cards)
        if cols is None:
            cols = self._fit_cols()
        self._rebuild(max(2, int(cols)))

    def _fit_cols(self) -> int:
        return max(2, (max(320, self.width()) + self.gap) // (self.card_w + self.gap))

    def _rebuild(self, cols: int) -> None:
        self.clear()
        self._cols = max(2, cols)
        align = Qt.AlignTop | Qt.AlignLeft
        for i, card in enumerate(self._cards):
            w = LibraryCard(card, self.cover_loader, self.base_url, self.card_w)
            w.clicked.connect(self.card_clicked.emit)
            self._grid.addWidget(w, i // self._cols, i % self._cols, align)
            self._widgets.append(w)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if not self._cards:
            return
        cols = self._fit_cols()
        if cols != self._cols:
            self._rebuild(cols)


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
        self.bar.setFixedWidth(220)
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
        self.size_lbl.setText(f"{human_size(st.done)} / {human_size(st.total)}{speed}" if st.total else human_size(st.done))
        done_state = st.state in (STATE_DONE, STATE_FAILED, STATE_CANCELLED)
        self.pause_btn.setEnabled(st.state == STATE_RUNNING and not done_state)
        self.resume_btn.setEnabled(st.state in (STATE_PAUSED, STATE_QUEUED, STATE_FAILED) and not done_state)
        self.cancel_btn.setEnabled(not done_state)


class LibraryPage(QWidget):
    def __init__(self, ctx: AppContext, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.ctx = ctx
        self.installed: list[dict] = []
        self.tab = TAB_HOME
        self._dl_rows: dict[int, DownloadRow] = {}
        self._tick_count = 0
        self._filter_text = ""
        self._sort_mode = "recent"
        self._auto_scanned = False
        self.nav_btns: dict[str, QPushButton] = {}

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ---- Steam sidebar (320px)
        side = QFrame()
        side.setObjectName("librarySidebar")
        side.setAttribute(Qt.WA_StyledBackground, True)
        side.setFixedWidth(STEAM_LIBRARY_SIDEBAR_W)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(STEAM_LIBRARY_SIDEBAR_PAD_X, STEAM_LIBRARY_SIDEBAR_PAD_Y, STEAM_LIBRARY_SIDEBAR_PAD_X, 16)
        sl.setSpacing(8)

        top_row = QHBoxLayout()
        top_row.setSpacing(6)
        self.home_btn = QPushButton(tr("library.home"))
        self.home_btn.setObjectName("libraryHomeBtn")
        self.home_btn.setProperty("active", "true")
        self.home_btn.setCursor(Qt.PointingHandCursor)
        hp = paths.asset("icons", "home.png")
        if hp.is_file():
            self.home_btn.setIcon(QIcon(str(hp)))
        self.home_btn.clicked.connect(lambda _=False: self.set_tab(TAB_HOME))
        top_row.addWidget(self.home_btn, 1)
        self.grid_btn = icon_button("library", tip=i18n.t("library.tab_installed"), size=38)
        self.grid_btn.clicked.connect(lambda _=False: self.set_tab(TAB_INSTALLED))
        top_row.addWidget(self.grid_btn)
        sl.addLayout(top_row)

        self.filter_btn = QPushButton(tr("library.games_and_software"))
        self.filter_btn.setIcon(chevron_down_icon())
        self.filter_btn.setIconSize(QSize(12, 12))
        self.filter_btn.setObjectName("libraryFilterBtn")
        self.filter_btn.setCursor(Qt.PointingHandCursor)
        self.filter_btn.clicked.connect(self._open_filter_menu)
        sl.addWidget(self.filter_btn)

        self.search_edit = QLineEdit()
        self.search_edit.setObjectName("librarySearch")
        self.search_edit.setPlaceholderText(i18n.t("top.search"))
        self.search_edit.setClearButtonEnabled(True)
        sp = paths.asset("icons", "search.png")
        if sp.is_file():
            self.search_edit.addAction(QIcon(str(sp)), QLineEdit.LeadingPosition)
        self.search_edit.textChanged.connect(self._on_filter)
        sl.addWidget(self.search_edit)

        self.col_label = label("", "muted", wrap=False)
        sl.addWidget(self.col_label)

        self.games_scroll = QScrollArea()
        self.games_scroll.setWidgetResizable(True)
        self.games_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.games_scroll.setFrameShape(QFrame.NoFrame)
        self.games_container = QWidget()
        self.games_box = QVBoxLayout(self.games_container)
        self.games_box.setContentsMargins(0, 0, 0, 0)
        self.games_box.setSpacing(0)
        self.games_box.setAlignment(Qt.AlignTop)
        self.games_scroll.setWidget(self.games_container)
        sl.addWidget(self.games_scroll, 1)

        self.scan_btn = button(i18n.t("library.scan_short"), icon="search", tip=i18n.t("library.scan"))
        self.scan_btn.clicked.connect(lambda: self.scan_system())
        sl.addWidget(self.scan_btn)
        self.sync_btn = button(i18n.t("library.sync_short"), icon="check", tip=i18n.t("library.sync"))
        self.sync_btn.clicked.connect(self.sync_library)
        sl.addWidget(self.sync_btn)
        root.addWidget(side)

        # ---- Main content
        content = QWidget()
        cv = QVBoxLayout(content)
        cv.setContentsMargins(0, 0, 0, 0)
        cv.setSpacing(0)
        self.head = QWidget()
        hl = QHBoxLayout(self.head)
        hl.setContentsMargins(24, 18, 24, 6)
        self.col_title = label(self._title(self.tab), "h1", wrap=False)
        hl.addWidget(self.col_title)
        hl.addStretch(1)
        cv.addWidget(self.head)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.container = QWidget()
        self.body = QVBoxLayout(self.container)
        self.body.setContentsMargins(24, 12, 24, 24)
        self.body.setSpacing(STEAM_LIBRARY_GAP)
        self.body.setAlignment(Qt.AlignTop)
        self.scroll.setWidget(self.container)
        cv.addWidget(self.scroll, 1)
        root.addWidget(content, 1)
        self._sync_nav()
        self._timer = QTimer(self)
        self._timer.setInterval(400)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    @staticmethod
    def _title(key: str) -> str:
        return tr("library.home") if key == TAB_HOME else i18n.t(TITLES.get(key, "library.title"))

    def _counts(self) -> dict[str, int]:
        return {
            TAB_INSTALLED: len(self.installed),
            TAB_DOWNLOADS: len(self.ctx.downloads.tasks),
            TAB_FAVS: len(local_store.load_favs()),
            TAB_WISH: len(local_store.load_wishlist()),
        }

    def _sync_nav(self) -> None:
        counts = self._counts()
        self.home_btn.setProperty("active", "true" if self.tab == TAB_HOME else "false")
        self.home_btn.style().unpolish(self.home_btn)
        self.home_btn.style().polish(self.home_btn)
        if self.tab == TAB_HOME:
            self.filter_btn.setText(tr("library.games_and_software"))
        else:
            self.filter_btn.setText(f"{self._title(self.tab)} ({counts.get(self.tab, 0)})")
        self.col_label.setText(tr("library.game_count", n=len(self.installed)))

    def _open_filter_menu(self) -> None:
        counts = self._counts()
        menu = QMenu(self)
        entries = [
            (TAB_HOME, tr("library.home"), ""),
            (TAB_INSTALLED, i18n.t("library.tab_installed"), counts[TAB_INSTALLED]),
            (TAB_DOWNLOADS, i18n.t("library.tab_downloading"), counts[TAB_DOWNLOADS]),
            (TAB_FAVS, i18n.t("library.tab_favourites"), counts[TAB_FAVS]),
            (TAB_WISH, i18n.t("library.tab_wishlist"), counts[TAB_WISH]),
        ]
        for key, text, n in entries:
            act = menu.addAction(f"{text}  ({n})" if n != "" else text)
            act.triggered.connect(lambda _=False, k=key: self.set_tab(k))
        menu.exec(self.filter_btn.mapToGlobal(self.filter_btn.rect().bottomLeft()))

    def auto_scan(self) -> None:
        """Detect Steam + installed games once per session, without asking."""
        if self._auto_scanned:
            return
        self._auto_scanned = True
        self.scan_system(silent=True)

    def _on_filter(self, text: str) -> None:
        self._filter_text = (text or "").strip().lower()
        self._render_sidebar_games()
        self._render()

    def set_tab(self, key: str) -> None:
        self.tab = key if key in TITLES else TAB_HOME
        self._sync_nav()
        self._render()

    def refresh(self) -> None:
        self.installed = local_store.load_installed()
        self._sync_nav()
        self._render_sidebar_games()
        self._render()

    # ------------------------------------------------------------ sidebar list

    def _sidebar_rows(self) -> list[dict]:
        items = list(self.installed)
        if self._filter_text:
            items = [it for it in items if self._filter_text in str(it.get("title") or it.get("slug") or "").lower()]
        return items

    def _fav_map(self) -> dict[str, str]:
        covers: dict[str, str] = {}
        for f in local_store.load_favs():
            if f.get("slug") and f.get("cover"):
                covers[str(f["slug"])] = str(f["cover"])
            if f.get("title") and f.get("cover"):
                covers.setdefault("t:" + str(f["title"]), str(f["cover"]))
        return covers

    def _cover_for(self, item: dict, favs: Optional[dict[str, str]] = None) -> str:
        favs = favs if favs is not None else self._fav_map()
        slug = str(item.get("slug") or "")
        if slug and slug in favs:
            return favs[slug]
        return favs.get("t:" + str(item.get("title") or ""), "")

    def _icon_urls_for(self, item: dict, favs: dict[str, str]) -> list[str]:
        appid = int(item.get("steam_appid") or 0)
        urls = icon_urls(appid)
        if not urls:
            cover = self._cover_for(item, favs)
            if cover:
                urls = [self.ctx.api.abs(cover)]
        return urls

    def _render_sidebar_games(self) -> None:
        clear_layout(self.games_box)
        favs = self._fav_map()
        for it in self._sidebar_rows():
            title = str(it.get("title") or it.get("slug") or "Game")
            key = "icon:" + (str(it.get("steam_appid") or "") or str(it.get("slug") or it.get("path") or title))
            row = SteamGameRow(it, self.ctx.covers, self._icon_urls_for(it, favs), key, title)
            row.clicked.connect(lambda item: self.ctx.open_game(installed_key(item)))
            self.games_box.addWidget(row)

    # ------------------------------------------------------------ content

    def _render(self) -> None:
        clear_layout(self.body)
        self._dl_rows = {}
        self._sync_nav()
        self.head.setVisible(self.tab != TAB_HOME)
        self.col_title.setText(self._title(self.tab))
        if self.tab == TAB_HOME:
            self._render_home()
        elif self.tab == TAB_INSTALLED:
            self._render_installed()
        elif self.tab == TAB_DOWNLOADS:
            self._render_downloads()
        elif self.tab == TAB_FAVS:
            self._render_saved(local_store.load_favs(), i18n.t("library.empty_favourites"))
        else:
            self._render_saved(local_store.load_wishlist(), i18n.t("library.empty_wishlist"))

    def _empty(self, text: str, action_text: str = "", action=None, secondary_text: str = "", secondary_action=None) -> None:
        box = panel()
        lay = QVBoxLayout(box)
        lay.setContentsMargins(20, 22, 20, 22)
        lay.setSpacing(12)
        lay.addWidget(label(text, "muted"))
        row = QHBoxLayout()
        row.setSpacing(8)
        if action_text and action is not None:
            b = button(action_text, primary=True)
            b.clicked.connect(lambda _=False: action())
            row.addWidget(b)
        if secondary_text and secondary_action is not None:
            b2 = button(secondary_text)
            b2.clicked.connect(lambda _=False: secondary_action())
            row.addWidget(b2)
        row.addStretch(1)
        lay.addLayout(row)
        self.body.addWidget(box)

    def _cols(self) -> int:
        gap = STEAM_LIBRARY_CARD_GAP
        content_w = max(400, self.width() - STEAM_LIBRARY_SIDEBAR_W - 48)
        return max(2, (content_w + gap) // (STEAM_LIBRARY_CARD_W + gap))

    def _playtime(self, item: dict, records: Optional[list[dict]] = None) -> str:
        recs = records if records is not None else local_store.load_playtime()
        secs = local_store.playtime_seconds(recs, str(item.get("path") or ""))
        return local_store.format_playtime(secs, i18n.get_language()) or ""

    @staticmethod
    def _last_played(item: dict, records: list[dict]) -> int:
        path = str(item.get("path") or "")
        key = local_store.record_key(path)
        for r in records:
            if local_store.record_key(str(r.get("path", ""))) == key:
                return int(r.get("last_played") or 0)
        return 0

    def _card_for(self, item: dict, favs: Optional[dict[str, str]] = None) -> Card:
        favs = favs if favs is not None else self._fav_map()
        title = str(item.get("title") or item.get("slug") or "Game")
        slug = str(item.get("slug") or "")
        card = Card(
            id=int(item.get("id") or 0),
            slug=slug,
            title=title,
            kind=str(item.get("kind") or "game"),
            kind_label=str(item.get("kind_label") or ""),
            version=str(item.get("version") or ""),
            cover=self._cover_for(item, favs),
            steam_appid=int(item.get("steam_appid") or 0),
        )
        card._installed_key = installed_key(item)  # type: ignore[attr-defined]
        return card

    def _grid(self, cards: list[Card]) -> LibraryGrid:
        grid = LibraryGrid(self.ctx.covers, self.ctx.api.base, card_w=STEAM_LIBRARY_CARD_W, gap=STEAM_LIBRARY_CARD_GAP)
        grid.card_clicked.connect(self._open_card)
        grid.set_cards(cards, self._cols())
        return grid

    def _sort_combo(self) -> QComboBox:
        combo = QComboBox()
        combo.addItem(tr("library.sort_recent"), "recent")
        combo.addItem(tr("library.sort_name"), "name")
        combo.setCurrentIndex(0 if self._sort_mode == "recent" else 1)
        combo.setFixedWidth(160)
        combo.currentIndexChanged.connect(self._on_sort_changed)
        return combo

    def _on_sort_changed(self, idx: int) -> None:
        self._sort_mode = "recent" if idx <= 0 else "name"
        self._render()

    def _render_home(self) -> None:
        """Steam Library Home: Recent Games shelf (320x200 capsules) + All Games cover grid."""
        if not self.installed:
            self._empty(i18n.t("library.empty_installed"), i18n.t("library.scan_short"), lambda: self.scan_system(), i18n.t("nav.store"), lambda: self.ctx.navigate("store"))
            return
        records = local_store.load_playtime()
        favs = self._fav_map()
        ordered = sorted(self.installed, key=lambda it: self._last_played(it, records), reverse=True)
        shelf: list[dict] = []
        for it in ordered[:8]:
            title = str(it.get("title") or it.get("slug") or "Game")
            appid = int(it.get("steam_appid") or 0)
            cover = self._cover_for(it, favs)
            urls: list[str] = []
            if appid:
                urls.extend(steam_hero_urls(appid))
            if cover:
                urls.append(self.ctx.api.abs(cover))
            urls.extend(steam_art_urls(appid))
            pt = self._playtime(it, records)
            sub_bits = [b for b in [str(it.get("version") or ""), pt] if b]
            shelf.append({"item": it, "urls": urls, "key": f"home:{appid}:{it.get('slug') or title}", "title": title, "subtitle": " · ".join(sub_bits)})
        sh = SteamShelf(tr("library.recent"), tr("library.recent_sub"), shelf, self.ctx.covers)
        sh.card_clicked.connect(lambda item: self.ctx.open_game(installed_key(item)))
        self.body.addWidget(sh)
        self.body.addSpacing(8)

        cards: list[Card] = []
        items = list(self.installed)
        if self._filter_text:
            items = [it for it in items if self._filter_text in str(it.get("title") or it.get("slug") or "").lower()]
        if self._sort_mode == "name":
            items.sort(key=lambda it: str(it.get("title") or it.get("slug") or "").lower())
        else:
            items.sort(key=lambda it: self._last_played(it, records), reverse=True)
        for it in items:
            cards.append(self._card_for(it, favs))
        head = QHBoxLayout()
        head.setSpacing(10)
        head.addWidget(label(f"{tr('library.all_games')} ({len(cards)})", "h2", wrap=False))
        head.addStretch(1)
        head.addWidget(label(tr("library.sort_by"), "muted", wrap=False))
        head.addWidget(self._sort_combo())
        hw = QWidget()
        hw.setLayout(head)
        self.body.addWidget(hw)
        if cards:
            self.body.addWidget(self._grid(cards))
        else:
            self._empty(i18n.t("store.empty"))

    def _render_installed(self) -> None:
        if not self.installed:
            self._empty(i18n.t("library.empty_installed"), i18n.t("library.scan_short"), lambda: self.scan_system(), i18n.t("nav.store"), lambda: self.ctx.navigate("store"))
            return
        favs = self._fav_map()
        cards: list[Card] = []
        for it in self.installed:
            title = str(it.get("title") or it.get("slug") or "Game")
            if self._filter_text and self._filter_text not in title.lower():
                continue
            cards.append(self._card_for(it, favs))
        if self._sort_mode == "name":
            cards.sort(key=lambda c: (c.title or "").lower())
        if not cards:
            self._empty(i18n.t("store.empty"))
            return
        self.body.addWidget(self._grid(cards))

    def _render_saved(self, items: list[dict], empty_text: str) -> None:
        if self._filter_text:
            items = [f for f in items if self._filter_text in str(f.get("title") or "").lower()]
        if not items:
            self._empty(empty_text, i18n.t("nav.store"), lambda: self.ctx.navigate("store"))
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
        grid = self._grid(cards)
        grid.card_clicked.disconnect()
        grid.card_clicked.connect(lambda card: self.ctx.open_detail(card.id))
        self.body.addWidget(grid)

    def _open_card(self, card: Card) -> None:
        key = getattr(card, "_installed_key", "")
        if key:
            self.ctx.open_game(key)
        elif card.id:
            self.ctx.open_detail(card.id)

    # ------------------------------------------------------------ downloads manager (Steam layout)

    def _render_downloads(self) -> None:
        tasks = list(self.ctx.downloads.tasks)
        running = [t for t in tasks if getattr(t.status, "state", "") in (STATE_RUNNING, STATE_EXTRACTING)]
        speed = sum(float(getattr(t.status, "speed", 0) or 0) for t in running)
        peak = max((float(getattr(t.status, "speed", 0) or 0) for t in running), default=0.0)
        disk = sum(float(getattr(t.status, "done", 0) or 0) for t in tasks if getattr(t.status, "state", "") == STATE_RUNNING)
        bps = lambda v: "0 bps" if v <= 0 else f"{human_size(int(v))}/s"

        stats = QWidget()
        sh = QHBoxLayout(stats)
        sh.setContentsMargins(0, 4, 0, 8)
        sh.setSpacing(28)
        for title, value in ((tr("downloads.network"), bps(speed)), (tr("downloads.peak"), bps(peak)), (tr("downloads.disk"), bps(disk))):
            box = QFrame()
            box.setObjectName("downloadStatBox")
            bx = QVBoxLayout(box)
            bx.setContentsMargins(0, 0, 0, 0)
            bx.setSpacing(2)
            bx.addWidget(label(title, "statLabel", wrap=False))
            bx.addWidget(label(value, "title", wrap=False))
            sh.addWidget(box)
        sh.addStretch(1)
        self.body.addWidget(stats)

        bar = QFrame()
        bar.setObjectName("downloadDeviceBar")
        bar.setAttribute(Qt.WA_StyledBackground, True)
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(14, 10, 14, 10)
        bl.setSpacing(12)
        bl.addWidget(label(tr("downloads.managing"), "muted", wrap=False))
        dev = QPushButton(tr("downloads.this_device"))
        dev.setIcon(chevron_down_icon())
        dev.setIconSize(QSize(12, 12))
        dev.setObjectName("primary")
        dev.setCursor(Qt.PointingHandCursor)
        bl.addWidget(dev)
        bl.addStretch(1)
        self.body.addWidget(bar)

        head = QHBoxLayout()
        head.addWidget(label(f"{tr('downloads.up_next')}  ({len(tasks)})", "h2", wrap=False))
        head.addStretch(1)
        head.addWidget(label(tr("downloads.auto_updates"), "faint", wrap=False))
        hw = QWidget()
        hw.setLayout(head)
        self.body.addWidget(hw)

        if not tasks:
            self.body.addWidget(label(tr("downloads.queue_empty"), "muted"))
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
        if self._tick_count % 10 == 0 and self.ctx.downloads.tasks:
            ctx = self.ctx
            ctx.downloads.persist_now()

    def on_running_tick(self) -> None:
        pass

    def scan_system(self, silent: bool = False) -> None:
        self.status_lbl = getattr(self, "status_lbl", self.col_label)
        self.col_label.setText(i18n.t("library.scanning"))
        download_dir = self.ctx.cfg.download_dir

        def done(added: int) -> None:
            self.installed = local_store.load_installed()
            self._sync_nav()
            self._render_sidebar_games()
            self._render()
            if added or not silent:
                self.col_label.setText(i18n.t("library.scan_done", n=int(added)))
                if added:
                    self.ctx.toast(i18n.t("library.scan_done", n=int(added)))

        def fail(err: str) -> None:
            self._sync_nav()
            if not silent:
                self.ctx.toast(friendly_error(err))

        run_async(lambda: scan_into_installed(download_dir), done, fail)

    def sync_library(self) -> None:
        if not self.ctx.logged_in:
            self.ctx.toast(i18n.t("top.login"))
            return
        run_async(
            lambda: self.ctx.sync_launcher_library(),
            lambda total: self.ctx.toast(i18n.t("library.sync_done", n=int(total))),
            lambda err: self.ctx.toast(friendly_error(err)),
        )
