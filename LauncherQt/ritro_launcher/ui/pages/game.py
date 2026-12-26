"""Installed game page: hero, play button, stats, friends who play, achievements."""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QVBoxLayout, QWidget

from ... import achievements, i18n, library as lib_launch, ritro_layer, steam_lib
from ... import store as local_store
from ...models import SocialUser
from ..async_util import run_async
from ..context import AppContext
from ..cover_loader import steam_art_urls, steam_hero_urls
from ..widgets import (
    ConfirmDialog,
    HeroBanner,
    ScrollPage,
    StatTile,
    avatar_pixmap,
    button,
    clear_layout,
    label,
    panel,
)


def installed_key(item: dict) -> str:
    p = str(item.get("path") or "").strip()
    if p:
        return "path:" + p.replace("\\", "/").lower()
    s = str(item.get("slug") or "").strip()
    if s:
        return "slug:" + s
    return "title:" + str(item.get("title") or "")


def _source_label(source: str) -> str:
    low = (source or "").lower()
    if low == "steam":
        return "Ritro"
    if low == "launcher":
        return "Ritro"
    if low in ("system", "folder"):
        return "PC"
    return source or "—"


class GamePage(ScrollPage):
    def __init__(self, ctx: AppContext, parent: Optional[QWidget] = None):
        super().__init__(parent, margins=(28, 18, 28, 32), spacing=18)
        self.ctx = ctx
        self.key = ""
        self.item: Optional[dict] = None
        self.ach_rows: list[dict] = []
        self.ach_loaded = False
        self.friends: list[SocialUser] = []
        self.friends_loaded = False
        self._was_running = False
        self.ach_box: Optional[QVBoxLayout] = None
        self.friends_box: Optional[QVBoxLayout] = None

    def open(self, key: str) -> None:
        self.key = key
        self.item = None
        self.ach_rows = []
        self.ach_loaded = False
        self.friends = []
        self.friends_loaded = False
        self.refresh()

    def refresh(self) -> None:
        if not self.key:
            return
        installed = local_store.load_installed()
        self.item = next((it for it in installed if installed_key(it) == self.key), None)
        self._render()
        if self.item is not None:
            self._load_achievements()
            self._load_friends()

    # ------------------------------------------------------------ helpers

    def _running(self) -> Optional[dict]:
        item = self.item
        if item is None:
            return None
        for r in self.ctx.running:
            if installed_key(r.get("item") or {}) == installed_key(item):
                return r
        return None

    def _playtime_text(self) -> str:
        item = self.item or {}
        secs = local_store.playtime_seconds(local_store.load_playtime(), str(item.get("path") or ""))
        return local_store.format_playtime(secs, i18n.get_language()) or "—"

    # ------------------------------------------------------------ render

    def _render(self) -> None:
        clear_layout(self.body)
        self.ach_box = None
        self.friends_box = None

        top = QHBoxLayout()
        back = button(i18n.t("game.back"), ghost=True)
        back.clicked.connect(lambda: self.ctx.navigate("library"))
        top.addWidget(back)
        top.addStretch(1)
        top_wrap = QWidget()
        top_wrap.setLayout(top)
        self.body.addWidget(top_wrap)

        item = self.item
        if item is None:
            self.body.addWidget(label(i18n.t("game.not_found"), "muted"))
            return

        running = self._running() is not None
        self._was_running = running
        title = str(item.get("title") or item.get("slug") or "Game")
        appid = int(item.get("steam_appid") or 0)

        favs = local_store.load_favs()
        cover_url = ""
        for f in favs:
            if str(f.get("slug") or "") == str(item.get("slug") or "") or str(f.get("title") or "") == title:
                cover_url = str(f.get("cover") or "")
                break
        urls: list[str] = []
        if cover_url:
            urls.append(self.ctx.api.abs(cover_url))
        urls.extend(steam_hero_urls(appid))
        urls.extend(steam_art_urls(appid))

        meta_bits = [b for b in [str(item.get("version") or ""), _source_label(str(item.get("source") or ""))] if b and b != "—"]
        actions = []
        if running:
            actions.append((i18n.t("game.stop"), True, self._toggle_play))
        else:
            actions.append((i18n.t("game.play"), True, self._toggle_play))
        actions.append((i18n.t("library.open_folder"), False, lambda: lib_launch.open_path(str(item.get("path") or ""))))
        actions.append((i18n.t("library.remove"), False, self._confirm_remove))

        banner = HeroBanner(self.ctx.covers, height=300)
        banner.set_content(
            str(item.get("kind_label") or item.get("kind") or ""),
            title,
            " · ".join(meta_bits),
            "",
            actions,
            f"gamehero:{appid}:{item.get('slug') or title}",
            urls,
            (appid, title) if appid else None,
        )
        self.body.addWidget(banner)

        # Stats row
        stats = QGridLayout()
        stats.setHorizontalSpacing(12)
        stats.setVerticalSpacing(12)
        tiles = [
            StatTile(i18n.t("game.playtime"), self._playtime_text()),
            StatTile(i18n.t("game.version"), str(item.get("version") or "—")),
            StatTile(i18n.t("game.source"), _source_label(str(item.get("source") or ""))),
            StatTile(i18n.t("game.appid"), str(appid) if appid > 0 else "—"),
        ]
        for i, tile in enumerate(tiles):
            stats.addWidget(tile, 0, i)
            stats.setColumnStretch(i, 1)
        stats_wrap = QWidget()
        stats_wrap.setLayout(stats)
        self.body.addWidget(stats_wrap)

        # Achievements + friends
        cols = QHBoxLayout()
        cols.setSpacing(14)

        left = QWidget()
        left_box = QVBoxLayout(left)
        left_box.setContentsMargins(0, 0, 0, 0)
        left_box.setSpacing(8)
        left_box.addWidget(label(i18n.t("game.achievements"), "h2", wrap=False))
        self.ach_box = QVBoxLayout()
        self.ach_box.setContentsMargins(0, 0, 0, 0)
        self.ach_box.setSpacing(0)
        left_box.addLayout(self.ach_box)
        cols.addWidget(left, 2)

        right = QWidget()
        right_box = QVBoxLayout(right)
        right_box.setContentsMargins(0, 0, 0, 0)
        right_box.setSpacing(8)
        right_box.addWidget(label(i18n.t("game.friends_play"), "h2", wrap=False))
        self.friends_box = QVBoxLayout()
        self.friends_box.setContentsMargins(0, 0, 0, 0)
        self.friends_box.setSpacing(0)
        right_box.addLayout(self.friends_box)
        cols.addWidget(right, 1)

        cols_wrap = QWidget()
        cols_wrap.setLayout(cols)
        self.body.addWidget(cols_wrap)

        self._render_achievements()
        self._render_friends()

    def _render_achievements(self) -> None:
        if self.ach_box is None:
            return
        clear_layout(self.ach_box)
        box = panel()
        lay = QVBoxLayout(box)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(8)
        if not self.ach_loaded:
            lay.addWidget(label(i18n.t("common.loading"), "muted"))
        elif not self.ach_rows:
            lay.addWidget(label(i18n.t("game.achievements_none"), "muted"))
        else:
            unlocked = sum(1 for r in self.ach_rows if r.get("unlocked"))
            total = len(self.ach_rows)
            head = QHBoxLayout()
            head.addWidget(label(i18n.t("game.achievements_count", u=unlocked, n=total), "title", wrap=False))
            head.addStretch(1)
            if self.ctx.logged_in:
                sync = button(i18n.t("account.sync_achievements"), primary=False)
                sync.clicked.connect(self._sync_achievements)
                head.addWidget(sync)
            lay.addLayout(head)
            for r in self.ach_rows[:10]:
                mark = "[x]" if r.get("unlocked") else "[ ]"
                lay.addWidget(label(f"{mark}  {r.get('api_name')}", "muted", wrap=False))
            if len(self.ach_rows) > 10:
                lay.addWidget(label(f"+{len(self.ach_rows) - 10}", "faint", wrap=False))
        self.ach_box.addWidget(box)

    def _render_friends(self) -> None:
        if self.friends_box is None:
            return
        clear_layout(self.friends_box)
        box = panel()
        lay = QVBoxLayout(box)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(8)
        if not self.ctx.logged_in:
            lay.addWidget(label(i18n.t("detail.friends_need_login"), "muted"))
        elif not self.friends_loaded:
            lay.addWidget(label(i18n.t("common.loading"), "muted"))
        elif not self.friends:
            lay.addWidget(label(i18n.t("game.friends_none"), "muted"))
        else:
            pal = self.ctx_palette()
            for u in self.friends:
                row = QHBoxLayout()
                row.setSpacing(10)
                av = label("", wrap=False)
                av.setPixmap(avatar_pixmap(u.name, 28, pal["accent"], pal["accent_ink"]))
                av.setFixedSize(28, 28)
                row.addWidget(av)
                col = QVBoxLayout()
                col.setSpacing(0)
                col.addWidget(label(u.name, "title", wrap=False))
                col.addWidget(label(i18n.t("friends.playing", game=u.game_title or "—"), "muted", wrap=False))
                row.addLayout(col, 1)
                rw = QWidget()
                rw.setLayout(row)
                lay.addWidget(rw)
        self.friends_box.addWidget(box)

    def ctx_palette(self) -> dict:
        from .. import theme

        return theme.palette(self.ctx.cfg.accent)

    # ------------------------------------------------------------ data

    def _load_achievements(self) -> None:
        item = self.item
        if item is None:
            return
        key = self.key
        path = str(item.get("path") or "")
        appid = int(item.get("steam_appid") or 0)

        def work():
            rows = achievements.scan([path]) if path else []
            if appid > 0:
                rows = [r for r in rows if int(r.get("appid") or 0) == appid]
            return rows

        def done(rows) -> None:
            if self.key != key:
                return
            self.ach_rows = list(rows or [])
            self.ach_loaded = True
            self._render_achievements()

        def fail(_err: str) -> None:
            if self.key != key:
                return
            self.ach_rows = []
            self.ach_loaded = True
            self._render_achievements()

        run_async(work, done, fail)

    def _load_friends(self) -> None:
        item = self.item
        if item is None or not self.ctx.logged_in:
            self.friends_loaded = True
            return
        key = self.key
        appid = int(item.get("steam_appid") or 0)
        title = str(item.get("title") or "").strip().lower()

        def work():
            return self.ctx.api.social_state()

        def done(st) -> None:
            if self.key != key:
                return
            out: list[SocialUser] = []
            for u in st.friends:
                if not u.playing():
                    continue
                if (appid > 0 and u.appid == appid) or (title and u.game_title.strip().lower() == title):
                    out.append(u)
            self.friends = out
            self.friends_loaded = True
            self._render_friends()

        def fail(_err: str) -> None:
            if self.key != key:
                return
            self.friends_loaded = True
            self._render_friends()

        run_async(work, done, fail)

    # ------------------------------------------------------------ actions

    def _toggle_play(self) -> None:
        item = self.item
        if item is None:
            return
        running = self._running()
        if running is not None:
            try:
                running["game"].proc.terminate()
            except OSError:
                pass
            return
        appid = int(item.get("steam_appid") or 0)
        if str(item.get("source") or "") == "steam" and appid > 0:
            if steam_lib.launch_via_steam(appid):
                self.ctx.toast(i18n.t("library.playing"))
            else:
                self.ctx.toast(i18n.t("game.steam_unavailable"))
            return
        exe = lib_launch.find_launch_exe(
            str(item.get("path") or ""), str(item.get("file") or ""), str(item.get("title") or "")
        )
        if not exe:
            self.ctx.toast(i18n.t("game.exe_not_found"))
            return
        if getattr(self.ctx.cfg, "ritro_layer_enabled", True) and str(item.get("source") or "") != "steam":
            try:
                ritro_layer.prepare_for_launch(
                    item, profile=ritro_layer.profile_for(self.ctx.user, self.ctx.cfg.username)
                )
            except Exception:
                pass
        try:
            game = lib_launch.launch(exe, str(item.get("title") or ""), appid)
        except OSError as exc:
            self.ctx.toast(i18n.t("common.error", err=str(exc)))
            return
        self.ctx.running.append({"game": game, "item": item})
        if self.ctx.logged_in:
            try:
                self.ctx.api.set_presence("playing", str(item.get("title") or ""), appid, str(item.get("slug") or ""))
            except Exception:
                pass
        self.ctx.toast(i18n.t("game.starting"))
        self._render()

    def _confirm_remove(self) -> None:
        item = self.item
        if item is None:
            return
        title = str(item.get("title") or item.get("slug") or "")
        if not ConfirmDialog.ask(self, i18n.t("library.remove"), f"{i18n.t('library.remove')}: {title}", i18n.t("library.remove"), danger=True):
            return
        installed = local_store.load_installed()
        installed = [it for it in installed if installed_key(it) != installed_key(item)]
        local_store.save_installed(installed)
        self.ctx.toast(i18n.t("game.removed"))
        self.ctx.navigate("library")

    def _sync_achievements(self) -> None:
        item = self.item
        if item is None or not self.ctx.logged_in:
            return
        path = str(item.get("path") or "")
        appid = int(item.get("steam_appid") or 0)
        api = self.ctx.api

        def work():
            rows = achievements.scan([path]) if path else []
            if appid > 0:
                rows = [r for r in rows if int(r.get("appid") or 0) == appid]
            if rows:
                api.sync_achievements(achievements.to_json(rows))
                return achievements.summary_line(rows, uploaded=True)
            return achievements.summary_line(rows, uploaded=False)

        run_async(work, lambda msg: self.ctx.toast(str(msg)), lambda e: self.ctx.toast(i18n.t("common.error", err=e)))

    def on_running_tick(self) -> None:
        if not self.isVisible() or self.item is None:
            return
        running = self._running() is not None
        if running != self._was_running:
            self._render()
