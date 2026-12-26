"""Steam AppHub game page: hero with the game's own logo, Play + gear, cloud status, achievements + friends."""
from __future__ import annotations
from typing import Optional
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QFormLayout, QFrame, QHBoxLayout, QPushButton, QVBoxLayout, QWidget
from ... import achievements, gamecfg, i18n, library as lib_launch, ritro_layer, steam_lib
from ... import license as ritro_license
from ... import store as local_store
from ...api import friendly_error
from ...models import SocialUser
from ..async_util import run_async
from ..context import AppContext
from ..cover_loader import steam_art_urls, steam_hero_urls
from ..steam_chrome import STEAM_CHAT_W
from ..steam_ui import SteamHeroBanner, tr
from ..widgets import ConfirmDialog, ScrollPage, avatar_pixmap, button, chip_label, clear_layout, icon_button, label, panel

def installed_key(item: dict) -> str:
    p = str(item.get("path") or "").strip()
    if p: return "path:" + p.replace("\\", "/").lower()
    s = str(item.get("slug") or "").strip()
    if s: return "slug:" + s
    return "title:" + str(item.get("title") or "")

def _source_label(source: str) -> str:
    low = (source or "").lower()
    if low == "steam": return "Ritro"
    if low == "launcher": return "Ritro"
    if low in ("system", "folder"): return "PC"
    return source or "—"

class GamePage(ScrollPage):
    def __init__(self, ctx: AppContext, parent: Optional[QWidget] = None):
        super().__init__(parent, margins=(0, 0, 0, 28), spacing=14)
        self.ctx = ctx; self.key = ""; self.item: Optional[dict] = None; self.ach_rows: list[dict] = []; self.ach_loaded = False; self.friends: list[SocialUser] = []; self.friends_loaded = False; self._was_running = False; self.ach_box: Optional[QVBoxLayout] = None; self.friends_box: Optional[QVBoxLayout] = None

    def open(self, key: str) -> None:
        self.key = key; self.item = None; self.ach_rows = []; self.ach_loaded = False; self.friends = []; self.friends_loaded = False; self.refresh()

    def refresh(self) -> None:
        if not self.key: return
        installed = local_store.load_installed()
        self.item = next((it for it in installed if installed_key(it) == self.key), None)
        self._render()
        if self.item is not None:
            self._load_achievements(); self._load_friends()

    def _running(self):
        item = self.item
        if item is None: return None
        for r in self.ctx.running:
            if installed_key(r.get("item") or {}) == installed_key(item): return r
        return None

    def _playtime_text(self) -> str:
        item = self.item or {}
        secs = local_store.playtime_seconds(local_store.load_playtime(), str(item.get("path") or ""))
        return local_store.format_playtime(secs, i18n.get_language()) or "—"

    def _cloud_text(self, item: dict, appid: int) -> str:
        try:
            g = gamecfg.load(gamecfg.key_for(str(item.get("slug") or ""), appid))
            synced = bool(g.last_sync)
        except Exception:
            synced = False
        return tr("game.cloud") + ": " + (tr("game.cloud_synced") if synced else tr("game.cloud_off"))

    def _render(self) -> None:
        clear_layout(self.body); self.ach_box = None; self.friends_box = None
        item = self.item
        if item is None:
            box = QWidget(); lay = QVBoxLayout(box); lay.setContentsMargins(24, 16, 24, 0); lay.addWidget(label(i18n.t("game.not_found"), "muted")); self.body.addWidget(box); return
        running = self._running() is not None; self._was_running = running
        title = str(item.get("title") or item.get("slug") or "Game"); appid = int(item.get("steam_appid") or 0)
        cover_url = ""
        for f in local_store.load_favs():
            if str(f.get("slug") or "") == str(item.get("slug") or "") or str(f.get("title") or "") == title:
                cover_url = str(f.get("cover") or ""); break
        urls: list[str] = []
        if appid: urls.extend(steam_hero_urls(appid))
        if cover_url: urls.append(self.ctx.api.abs(cover_url))
        urls.extend(steam_art_urls(appid))
        meta_bits = [b for b in [str(item.get("version") or ""), _source_label(str(item.get("source") or ""))] if b and b != "—"]
        banner = SteamHeroBanner(self.ctx.covers, height=360)
        banner.set_content(str(item.get("kind_label") or item.get("kind") or ""), title, " · ".join(meta_bits), "", [], f"gamehero:{appid}:{item.get('slug') or title}", urls, (appid, title) if appid else None)
        if appid: banner.set_logo(appid, str(item.get("slug") or title))
        self.body.addWidget(banner)
        play_bar = QFrame(); play_bar.setObjectName("apphubPlayBar"); play_bar.setAttribute(Qt.WA_StyledBackground, True)
        pb = QHBoxLayout(play_bar); pb.setContentsMargins(24, 12, 24, 12); pb.setSpacing(12)
        self.play_btn = QPushButton(i18n.t("game.stop") if running else i18n.t("game.play")); self.play_btn.setObjectName("playButton"); self.play_btn.setCursor(Qt.PointingHandCursor); self.play_btn.setMinimumWidth(200); self.play_btn.setFixedHeight(52); self.play_btn.clicked.connect(self._toggle_play); pb.addWidget(self.play_btn)
        self.gear_btn = icon_button("settings", tip=tr("game.properties"), size=52); self.gear_btn.setObjectName("playGear"); self.gear_btn.clicked.connect(self._open_properties); pb.addWidget(self.gear_btn)
        info = QVBoxLayout(); info.setSpacing(1); info.addWidget(label(i18n.t("game.playtime") + ": " + self._playtime_text(), "muted", wrap=False)); info.addWidget(label(" · ".join(meta_bits) or _source_label(str(item.get("source") or "")), "faint", wrap=False)); info.addWidget(label(self._cloud_text(item, appid), "faint", wrap=False)); pb.addLayout(info); pb.addStretch(1)
        licensed = ritro_license.has_license(item)
        if licensed:
            pb.addWidget(chip_label(i18n.t("library.licensed"), badge=True))
        else:
            lic_btn = button(i18n.t("license.activate")); lic_btn.clicked.connect(self._activate_license); pb.addWidget(lic_btn)
        fb = button(i18n.t("library.open_folder")); fb.clicked.connect(lambda: lib_launch.open_path(str(item.get("path") or ""))); pb.addWidget(fb)
        rb = button(i18n.t("library.remove")); rb.clicked.connect(self._confirm_remove); pb.addWidget(rb)
        self.body.addWidget(play_bar)
        cols_wrap = QWidget(); cl = QHBoxLayout(cols_wrap); cl.setContentsMargins(24, 8, 24, 0); cl.setSpacing(20)
        left = QWidget(); lb = QVBoxLayout(left); lb.setContentsMargins(0, 0, 0, 0); lb.setSpacing(10)
        lb.addWidget(label(i18n.t("game.achievements"), "h2", wrap=False))
        self.ach_box = QVBoxLayout(); self.ach_box.setContentsMargins(0, 0, 0, 0); self.ach_box.setSpacing(0); lb.addLayout(self.ach_box)
        details = panel(); dl = QVBoxLayout(details); dl.setContentsMargins(16, 12, 16, 12); dl.setSpacing(6); dl.addWidget(label(i18n.t("detail.stats"), "h2", wrap=False))
        for k, v in ((i18n.t("game.playtime"), self._playtime_text()), (i18n.t("game.version"), str(item.get("version") or "—")), (i18n.t("game.source"), _source_label(str(item.get("source") or ""))), (i18n.t("game.appid"), str(appid) if appid > 0 else "—"), (i18n.t("license.title"), i18n.t("library.licensed") if licensed else i18n.t("library.unlicensed"))):
            row = QHBoxLayout(); row.addWidget(label(k, "muted", wrap=False)); row.addStretch(1); row.addWidget(label(v, "title", wrap=False)); rw = QWidget(); rw.setLayout(row); dl.addWidget(rw)
        lb.addWidget(details); lb.addStretch(1); cl.addWidget(left, 2)
        right = QWidget(); right.setMaximumWidth(STEAM_CHAT_W + 36); rb_ = QVBoxLayout(right); rb_.setContentsMargins(0, 0, 0, 0); rb_.setSpacing(10)
        rb_.addWidget(label(i18n.t("game.friends_play"), "h2", wrap=False)); self.friends_box = QVBoxLayout(); self.friends_box.setContentsMargins(0, 0, 0, 0); self.friends_box.setSpacing(0); rb_.addLayout(self.friends_box); rb_.addStretch(1); cl.addWidget(right, 1)
        self.body.addWidget(cols_wrap)
        self._render_achievements(); self._render_friends()

    def _open_properties(self) -> None:
        item = self.item
        if item is None:
            return
        dlg = QDialog(self); dlg.setObjectName("dlg"); dlg.setWindowTitle(tr("game.props_title")); dlg.setMinimumWidth(520)
        outer = QVBoxLayout(dlg); outer.setContentsMargins(20, 18, 20, 18); outer.setSpacing(12)
        form = QFormLayout(); form.setSpacing(8)
        appid = int(item.get("steam_appid") or 0)
        rows = ((tr("game.props_path"), str(item.get("path") or "—")), (tr("game.props_exe"), str(item.get("file") or "—")), (tr("game.props_appid"), str(appid) if appid > 0 else "—"), (tr("game.props_source"), _source_label(str(item.get("source") or ""))), (tr("game.props_version"), str(item.get("version") or "—")))
        for k, v in rows:
            kl = label(k, "muted", wrap=False)
            vl = label(v, "title", wrap=True)
            vl.setTextInteractionFlags(Qt.TextSelectableByMouse)
            form.addRow(kl, vl)
        outer.addLayout(form)
        row = QHBoxLayout(); row.addStretch(1); close_btn = button(tr("game.props_close"), primary=True); close_btn.clicked.connect(dlg.accept); row.addWidget(close_btn); outer.addLayout(row)
        dlg.exec()

    def _render_achievements(self) -> None:
        if self.ach_box is None: return
        clear_layout(self.ach_box); box = panel(); lay = QVBoxLayout(box); lay.setContentsMargins(16, 14, 16, 14); lay.setSpacing(8)
        if not self.ach_loaded: lay.addWidget(label(i18n.t("common.loading"), "muted"))
        elif not self.ach_rows: lay.addWidget(label(i18n.t("game.achievements_none"), "muted"))
        else:
            unlocked = sum(1 for r in self.ach_rows if r.get("unlocked")); head = QHBoxLayout(); head.addWidget(label(i18n.t("game.achievements_count", u=unlocked, n=len(self.ach_rows)), "title", wrap=False)); head.addStretch(1)
            if self.ctx.logged_in:
                sync = button(i18n.t("account.sync_achievements"), primary=False); sync.clicked.connect(self._sync_achievements); head.addWidget(sync)
            lay.addLayout(head)
            for r in self.ach_rows[:10]: lay.addWidget(label(("[x]  " if r.get("unlocked") else "[ ]  ") + str(r.get("api_name")), "muted", wrap=False))
            if len(self.ach_rows) > 10: lay.addWidget(label(f"+{len(self.ach_rows) - 10}", "faint", wrap=False))
        self.ach_box.addWidget(box)

    def _render_friends(self) -> None:
        if self.friends_box is None: return
        clear_layout(self.friends_box); box = panel(); lay = QVBoxLayout(box); lay.setContentsMargins(16, 14, 16, 14); lay.setSpacing(8)
        if not self.ctx.logged_in: lay.addWidget(label(i18n.t("detail.friends_need_login"), "muted"))
        elif not self.friends_loaded: lay.addWidget(label(i18n.t("common.loading"), "muted"))
        elif not self.friends: lay.addWidget(label(i18n.t("game.friends_none"), "muted"))
        else:
            pal = self.ctx_palette()
            for u in self.friends:
                row = QHBoxLayout(); row.setSpacing(10); av = label("", wrap=False); av.setPixmap(avatar_pixmap(u.name, 28, pal["accent"], pal["accent_ink"])); av.setFixedSize(28, 28); row.addWidget(av)
                col = QVBoxLayout(); col.setSpacing(0); col.addWidget(label(u.name, "title", wrap=False)); col.addWidget(label(i18n.t("friends.playing", game=u.game_title or "—"), "muted", wrap=False)); row.addLayout(col, 1)
                rw = QWidget(); rw.setLayout(row); lay.addWidget(rw)
        self.friends_box.addWidget(box)

    def ctx_palette(self) -> dict:
        from .. import theme
        return theme.palette(self.ctx.cfg.accent)

    def _load_achievements(self) -> None:
        item = self.item
        if item is None: return
        key = self.key; path = str(item.get("path") or ""); appid = int(item.get("steam_appid") or 0)
        def work():
            rows = achievements.scan([path]) if path else []
            return [r for r in rows if int(r.get("appid") or 0) == appid] if appid > 0 else rows
        def done(rows) -> None:
            if self.key != key: return
            self.ach_rows = list(rows or []); self.ach_loaded = True; self._render_achievements()
        def fail(_err: str) -> None:
            if self.key != key: return
            self.ach_rows = []; self.ach_loaded = True; self._render_achievements()
        run_async(work, done, fail)

    def _load_friends(self) -> None:
        item = self.item
        if item is None or not self.ctx.logged_in:
            self.friends_loaded = True; return
        key = self.key; appid = int(item.get("steam_appid") or 0); title = str(item.get("title") or "").strip().lower()
        def work(): return self.ctx.api.social_state()
        def done(st) -> None:
            if self.key != key: return
            out = [u for u in st.friends if u.playing() and ((appid > 0 and u.appid == appid) or (title and u.game_title.strip().lower() == title))]
            self.friends = out; self.friends_loaded = True; self._render_friends()
        def fail(_err: str) -> None:
            if self.key != key: return
            self.friends_loaded = True; self._render_friends()
        run_async(work, done, fail)

    def _activate_license(self) -> None:
        item = self.item
        if item is None: return
        if not self.ctx.logged_in:
            self.ctx.toast(i18n.t("license.login_first")); self.ctx.navigate("account"); return
        api = self.ctx.api; account = self.ctx.cfg.username or ""
        def work():
            return ritro_license.activate(api, item, account)
        def done(_lic) -> None:
            self.ctx.toast(i18n.t("license.activated")); self._render()
        def fail(err) -> None:
            self.ctx.toast(i18n.t("license.failed", err=friendly_error(err) if isinstance(err, BaseException) else str(err)))
        run_async(work, done, fail)

    def _toggle_play(self) -> None:
        item = self.item
        if item is None: return
        running = self._running()
        if running is not None:
            try: running["game"].proc.terminate()
            except OSError: pass
            return
        appid = int(item.get("steam_appid") or 0)
        if str(item.get("source") or "") == "steam" and appid > 0:
            if steam_lib.launch_via_steam(appid): self.ctx.toast(i18n.t("library.playing"))
            else: self.ctx.toast(i18n.t("game.steam_unavailable"))
            return
        exe = lib_launch.find_launch_exe(str(item.get("path") or ""), str(item.get("file") or ""), str(item.get("title") or ""))
        if not exe:
            self.ctx.toast(i18n.t("game.exe_not_found")); return
        if getattr(self.ctx.cfg, "ritro_layer_enabled", True) and str(item.get("source") or "") != "steam":
            try:
                ritro_layer.prepare_for_launch(item, profile=ritro_layer.profile_for(self.ctx.user, self.ctx.cfg.username))
            except Exception:
                pass
        try: game = lib_launch.launch(exe, str(item.get("title") or ""), appid)
        except OSError as exc:
            self.ctx.toast(i18n.t("common.error", err=str(exc))); return
        self.ctx.running.append({"game": game, "item": item})
        if self.ctx.logged_in:
            try: self.ctx.api.set_presence("playing", str(item.get("title") or ""), appid, str(item.get("slug") or ""))
            except Exception: pass
        self.ctx.toast(i18n.t("game.starting")); self._render()

    def _confirm_remove(self) -> None:
        item = self.item
        if item is None: return
        title = str(item.get("title") or item.get("slug") or "")
        if not ConfirmDialog.ask(self, i18n.t("library.remove"), f"{i18n.t('library.remove')}: {title}", i18n.t("library.remove"), danger=True): return
        installed = [it for it in local_store.load_installed() if installed_key(it) != installed_key(item)]
        local_store.save_installed(installed); self.ctx.toast(i18n.t("game.removed")); self.ctx.navigate("library")

    def _sync_achievements(self) -> None:
        item = self.item
        if item is None or not self.ctx.logged_in: return
        path = str(item.get("path") or ""); appid = int(item.get("steam_appid") or 0); api = self.ctx.api
        def work():
            rows = achievements.scan([path]) if path else []
            if appid > 0: rows = [r for r in rows if int(r.get("appid") or 0) == appid]
            if rows:
                api.sync_achievements(achievements.to_json(rows)); return achievements.summary_line(rows, uploaded=True)
            return achievements.summary_line(rows, uploaded=False)
        run_async(work, lambda msg: self.ctx.toast(str(msg)), lambda e: self.ctx.toast(friendly_error(e) if isinstance(e, BaseException) else str(e)))

    def on_running_tick(self) -> None:
        if not self.isVisible() or self.item is None: return
        if (self._running() is not None) != self._was_running: self._render()
