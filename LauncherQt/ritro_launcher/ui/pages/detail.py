"""Listing detail page: hero, action bar, stats, friends, achievements, editions."""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QVBoxLayout,
    QWidget,
)

from ... import achievements, i18n, installer, library, paths, ritro_layer
from ... import store as local_store
from ...downloader import DownloadSpec, InstallJob, make_part_specs, sanitize
from ...models import Detail, Edition, Part, SocialUser
from ..async_util import run_async
from ..context import AppContext
from ..cover_loader import steam_art_urls, steam_hero_urls
from ..widgets import (
    CoverView,
    HeroBanner,
    ScrollPage,
    avatar_pixmap,
    button,
    chip_label,
    clear_layout,
    hline,
    label,
    panel,
)


class DetailPage(ScrollPage):
    def __init__(self, ctx: AppContext, parent: Optional[QWidget] = None):
        super().__init__(parent, margins=(28, 16, 28, 32), spacing=16)
        self.ctx = ctx
        self.listing_id = 0
        self.detail: Optional[Detail] = None
        self.friends: list[SocialUser] = []
        self.friends_loaded = False
        self.ach_rows: list[dict] = []
        self.ach_loaded = False
        self.friends_box: Optional[QVBoxLayout] = None
        self.ach_box: Optional[QVBoxLayout] = None
        self._fav_btn = None
        self._wish_btn = None

    # ------------------------------------------------------------ loading

    def open(self, listing_id: int) -> None:
        self.listing_id = int(listing_id)
        self.detail = None
        self.friends = []
        self.friends_loaded = False
        self.ach_rows = []
        self.ach_loaded = False
        self.clear_body()
        self.body.addWidget(label(i18n.t("common.loading"), "muted"))
        api = self.ctx.api

        def done(d: Detail) -> None:
            self.detail = d
            self._render()
            self._load_social()
            self._load_achievements()

        def fail(err: str) -> None:
            cached = local_store.cache_read(f"detail-{listing_id}.json")
            if cached:
                try:
                    self.detail = Detail.from_json(json.loads(cached))
                    self._render()
                    return
                except ValueError:
                    pass
            self.clear_body()
            self.body.addWidget(label(i18n.t("common.error", err=err), "muted"))

        run_async(lambda: api.listing(self.listing_id), done, fail)

    def refresh(self) -> None:
        if self.detail is None and self.listing_id:
            self.open(self.listing_id)
        elif self.detail is not None:
            self._render()

    # ------------------------------------------------------------ render

    def _render(self) -> None:
        d = self.detail
        if d is None:
            return
        self.clear_body()
        self.friends_box = None
        self.ach_box = None

        top = QHBoxLayout()
        back = button(i18n.t("detail.back"), ghost=True)
        back.clicked.connect(lambda: self.ctx.navigate("store"))
        top.addWidget(back)
        top.addStretch(1)
        top_wrap = QWidget()
        top_wrap.setLayout(top)
        self.body.addWidget(top_wrap)

        favs = local_store.load_favs()
        wish = local_store.load_wishlist()
        is_fav = any(str(f.get("slug") or "") == d.slug for f in favs)
        is_wish = any(str(w.get("slug") or "") == d.slug for w in wish)

        meta_bits = []
        if d.version:
            meta_bits.append(i18n.t("detail.version") + ": " + d.version)
        if d.size_label:
            meta_bits.append(d.size_label)
        if d.rating_avg > 0:
            meta_bits.append(f"{d.rating_avg:.1f}/5")
        if d.download_count:
            meta_bits.append(f"{i18n.t('detail.downloads')}: {d.download_count}")

        urls: list[str] = []
        if d.cover:
            urls.append(self.ctx.api.abs(d.cover))
        urls.extend(steam_hero_urls(d.steam_appid))
        urls.extend(self.ctx.api.abs(x) for x in d.images[:2] if x)
        urls.extend(steam_art_urls(d.steam_appid))

        actions: list[tuple[str, bool, object]] = []
        actions.append((i18n.t("detail.install"), True, self._start_install))
        backup = installer.best_backup_choice(d)
        if backup and d.steam_appid > 0:
            actions.append((i18n.t("detail.install_steam"), False, lambda b=backup: self._start_steam_install(b)))
        if d.url_path:
            actions.append((i18n.t("detail.browser"), False, lambda: library.open_url(self.ctx.api.abs(d.url_path))))

        banner = HeroBanner(self.ctx.covers, height=320)
        banner.set_content(
            d.kind_label or d.kind or "",
            d.title or "",
            " · ".join(meta_bits),
            d.summary or "",
            actions,
            f"detail:{d.id}:{d.slug or d.title}",
            urls,
            (d.steam_appid, d.title) if d.steam_appid else None,
        )
        self.body.addWidget(banner)

        # Secondary action bar
        bar = QHBoxLayout()
        bar.setSpacing(8)
        self._fav_btn = button(i18n.t("detail.unfavourite") if is_fav else i18n.t("detail.favourite"))
        self._fav_btn.clicked.connect(self._toggle_favourite)
        bar.addWidget(self._fav_btn)
        self._wish_btn = button(i18n.t("detail.unwishlist") if is_wish else i18n.t("detail.wishlist"))
        self._wish_btn.clicked.connect(self._toggle_wishlist)
        bar.addWidget(self._wish_btn)
        if d.archive_password:
            bar.addWidget(chip_label(i18n.t("detail.password", pw=d.archive_password), badge=True))
        bar.addStretch(1)
        bar_wrap = QWidget()
        bar_wrap.setLayout(bar)
        self.body.addWidget(bar_wrap)

        # Two columns: main + side
        cols = QHBoxLayout()
        cols.setSpacing(16)

        main_col = QWidget()
        main_box = QVBoxLayout(main_col)
        main_box.setContentsMargins(0, 0, 0, 0)
        main_box.setSpacing(16)
        self._fill_main(main_box, d)
        cols.addWidget(main_col, 2)

        side_col = QWidget()
        side_col.setFixedWidth(330)
        side_box = QVBoxLayout(side_col)
        side_box.setContentsMargins(0, 0, 0, 0)
        side_box.setSpacing(14)
        self._fill_side(side_box, d)
        cols.addWidget(side_col, 0)

        cols_wrap = QWidget()
        cols_wrap.setLayout(cols)
        self.body.addWidget(cols_wrap)

    def _fill_main(self, box: QVBoxLayout, d: Detail) -> None:
        if d.description or d.body:
            p = panel()
            lay = QVBoxLayout(p)
            lay.setContentsMargins(18, 16, 18, 16)
            lay.setSpacing(10)
            lay.addWidget(label(i18n.t("detail.description"), "h2", wrap=False))
            if d.description:
                lay.addWidget(label(d.description))
            if d.body:
                lay.addWidget(label(d.body))
            box.addWidget(p)

        images = [self.ctx.api.abs(x) for x in d.images if x]
        if images:
            p = panel()
            lay = QVBoxLayout(p)
            lay.setContentsMargins(18, 16, 18, 16)
            lay.setSpacing(10)
            lay.addWidget(label(i18n.t("detail.gallery"), "h2", wrap=False))
            row = QHBoxLayout()
            row.setSpacing(10)
            for i, url in enumerate(images[:4]):
                view = CoverView(self.ctx.covers, aspect=16 / 9, placeholder="")
                view.setFixedSize(210, 118)
                view.set_source(f"shot:{d.id}:{i}", [url])
                row.addWidget(view)
            row.addStretch(1)
            lay.addLayout(row)
            box.addWidget(p)

        if d.parts:
            box.addWidget(self._parts_panel(i18n.t("detail.main_files"), "", d.parts, None))
        for ed in d.editions:
            if not ed.parts:
                continue
            box.addWidget(self._parts_panel(self._edition_title(ed), ed.notes, ed.parts, ed))

        if d.requirements_min or d.requirements_recommended:
            p = panel()
            lay = QVBoxLayout(p)
            lay.setContentsMargins(18, 16, 18, 16)
            lay.setSpacing(8)
            lay.addWidget(label(i18n.t("detail.requirements"), "h2", wrap=False))
            text = "\n".join(x for x in [d.requirements_min, d.requirements_recommended] if x)
            lay.addWidget(label(text))
            box.addWidget(p)

    def _fill_side(self, box: QVBoxLayout, d: Detail) -> None:
        # Stats panel
        p = panel()
        lay = QVBoxLayout(p)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(8)
        lay.addWidget(label(i18n.t("detail.stats"), "h2", wrap=False))
        rows = [
            (i18n.t("detail.rating"), f"{d.rating_avg:.1f}/5 ({d.rating_count})" if d.rating_avg > 0 else "—"),
            (i18n.t("detail.downloads"), str(d.download_count)),
            (i18n.t("detail.version"), d.version or "—"),
            (i18n.t("detail.size"), d.size_label or "—"),
            (i18n.t("detail.format"), d.format or "—"),
        ]
        if d.publisher:
            rows.append((i18n.t("game.source"), d.publisher))
        if d.steam_appid > 0:
            rows.append((i18n.t("game.appid"), str(d.steam_appid)))
        for k, v in rows:
            r = QHBoxLayout()
            r.addWidget(label(k, "muted", wrap=False))
            r.addStretch(1)
            r.addWidget(label(str(v), "title", wrap=False))
            rw = QWidget()
            rw.setLayout(r)
            lay.addWidget(rw)
        box.addWidget(p)

        # Friends who play
        box.addWidget(label(i18n.t("detail.friends_play"), "h2", wrap=False))
        self.friends_box = QVBoxLayout()
        self.friends_box.setSpacing(0)
        box.addLayout(self.friends_box)
        self._render_friends()

        # Achievements
        if d.steam_appid > 0:
            box.addWidget(label(i18n.t("detail.achievements"), "h2", wrap=False))
            self.ach_box = QVBoxLayout()
            self.ach_box.setSpacing(0)
            box.addLayout(self.ach_box)
            self._render_achievements()

        if d.tags:
            p = panel()
            lay = QVBoxLayout(p)
            lay.setContentsMargins(16, 14, 16, 14)
            lay.setSpacing(8)
            lay.addWidget(label(" · ".join("#" + t for t in d.tags), "faint"))
            box.addWidget(p)

    def _parts_panel(self, title: str, notes: str, parts: list[Part], edition: Optional[Edition]) -> QWidget:
        p = panel()
        lay = QVBoxLayout(p)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(10)
        lay.addWidget(label(title, "h2", wrap=False))
        if notes:
            lay.addWidget(label(notes, "muted"))
        for idx, part in enumerate(parts, start=1):
            row = QHBoxLayout()
            row.setSpacing(8)
            name = part.label or f"{i18n.t('detail.download')} {idx}"
            host = "Ritro" if part.hosted else installer.source_name(part.url)
            col = QVBoxLayout()
            col.setSpacing(2)
            col.addWidget(label(name, "title", wrap=False))
            col.addWidget(label(host, "faint", wrap=False))
            row.addLayout(col, 1)
            dl = button(i18n.t("detail.download"), primary=True)
            dl.clicked.connect(lambda _=False, i=idx, pt=part, ed=edition: self._queue_download(i, pt, ed))
            row.addWidget(dl)
            br = button(i18n.t("detail.browser"))
            br.clicked.connect(lambda _=False, i=idx, pt=part, ed=edition: self._open_part_in_browser(i, pt, ed))
            row.addWidget(br)
            rw = QWidget()
            rw.setLayout(row)
            lay.addWidget(rw)
        return p

    @staticmethod
    def _edition_title(ed: Edition) -> str:
        bits = [ed.title or ("DLC" if ed.kind == "dlc" else "نسخه")]
        if ed.platform_label:
            bits.append(ed.platform_label)
        if ed.version:
            bits.append(ed.version)
        if ed.size_label:
            bits.append(ed.size_label)
        return " · ".join(bits)

    # ------------------------------------------------------------ async side data

    def _load_social(self) -> None:
        d = self.detail
        if d is None:
            return
        if not self.ctx.logged_in:
            self.friends_loaded = True
            self._render_friends()
            return
        key = (d.id, d.steam_appid, (d.title or "").strip().lower())

        def work():
            return self.ctx.api.social_state()

        def done(st) -> None:
            if self.detail is None or (self.detail.id, self.detail.steam_appid, (self.detail.title or "").strip().lower()) != key:
                return
            out: list[SocialUser] = []
            for u in st.friends:
                if not u.playing():
                    continue
                if (key[1] > 0 and u.appid == key[1]) or (key[2] and u.game_title.strip().lower() == key[2]):
                    out.append(u)
            self.friends = out
            self.friends_loaded = True
            self._render_friends()

        def fail(_err: str) -> None:
            self.friends_loaded = True
            self._render_friends()

        run_async(work, done, fail)

    def _load_achievements(self) -> None:
        d = self.detail
        if d is None or d.steam_appid <= 0:
            return
        appid = d.steam_appid
        installed = [str(x.get("path") or "") for x in local_store.load_installed()]

        def work():
            rows = achievements.scan([p for p in installed if p])
            return [r for r in rows if int(r.get("appid") or 0) == appid]

        def done(rows) -> None:
            if self.detail is None or self.detail.steam_appid != appid:
                return
            self.ach_rows = list(rows or [])
            self.ach_loaded = True
            self._render_achievements()

        def fail(_err: str) -> None:
            self.ach_loaded = True
            self._render_achievements()

        run_async(work, done, fail)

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
            lay.addWidget(label(i18n.t("detail.friends_none"), "muted"))
        else:
            from .. import theme

            pal = theme.palette(self.ctx.cfg.accent)
            for u in self.friends:
                row = QHBoxLayout()
                row.setSpacing(10)
                av = label("", wrap=False)
                av.setPixmap(avatar_pixmap(u.name, 26, pal["accent"], pal["accent_ink"]))
                av.setFixedSize(26, 26)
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
            lay.addWidget(label(i18n.t("game.achievements_count", u=unlocked, n=len(self.ach_rows)), "title", wrap=False))
            for r in self.ach_rows[:8]:
                mark = "[x]" if r.get("unlocked") else "[ ]"
                lay.addWidget(label(f"{mark}  {r.get('api_name')}", "muted", wrap=False))
        self.ach_box.addWidget(box)

    # ------------------------------------------------------------ actions

    def _need_login(self) -> bool:
        if not self.ctx.logged_in:
            self.ctx.toast(i18n.t("detail.need_login"))
            return True
        return False

    def _queue_download(self, part_no: int, part: Part, edition: Optional[Edition]) -> None:
        d = self.detail
        if d is None:
            return
        if part.hosted and self._need_login():
            return
        base = self.ctx.api.base
        direct = None
        if not part.hosted and part.url.strip():
            direct = self.ctx.api.abs(part.url)
        if part.hosted and not direct and not d.slug:
            self.ctx.toast(i18n.t("detail.no_links"))
            return
        if not part.hosted and not direct:
            self.ctx.toast(i18n.t("detail.no_links"))
            return
        dest = Path(self.ctx.cfg.download_dir) / (d.title[:60] if d.title else d.slug or "download")
        spec = DownloadSpec(
            base=base,
            slug=d.slug,
            part=part_no,
            edition_id=edition.id if edition else None,
            cookie=self.ctx.cfg.cookie,
            token=self.ctx.cfg.token,
            direct_url=direct,
            file_name="",
            dest_dir=str(dest),
            title=d.title,
            kind_label=d.kind_label,
            listing_id=d.id,
            cover=self.ctx.api.abs(d.cover),
            extract=bool(self.ctx.cfg.auto_extract),
        )
        task = self.ctx.downloads.new_task(spec)
        self.ctx.downloads.start(task, self.ctx.cfg.parallel_downloads)
        self.ctx.downloads.persist_now()
        self.ctx.toast(f"{i18n.t('detail.download')} → {dest.name}")

    def _open_part_in_browser(self, part_no: int, part: Part, edition: Optional[Edition]) -> None:
        d = self.detail
        if d is None:
            return
        if not part.hosted and part.url.strip():
            library.open_url(self.ctx.api.abs(part.url))
            return
        if not d.url_path:
            return
        library.open_url(self.ctx.api.abs(d.url_path) + "?download=1")

    def _queue_install_job(self, d: Detail, choice: installer.Choice, mode: str, target, password: str, auto_launch: bool) -> None:
        cfg = self.ctx.cfg
        api = self.ctx.api
        ed = choice.edition_id if choice.edition_id is not None else "base"
        staging = Path(cfg.download_dir) / "_staging" / f"{d.slug or d.id}-{ed}"
        job_id = f"{d.id}-{ed}-{int(time.time() * 1000)}"
        target_str = str(target) if target else ""
        connections = int(getattr(cfg, "download_connections", 4) or 4)
        job = InstallJob(
            job_id=job_id,
            mode=mode,
            title=d.title or d.slug or "game",
            slug=d.slug,
            listing_id=d.id,
            kind=d.kind or "game",
            kind_label=d.kind_label,
            cover=api.abs(d.cover),
            version=d.version,
            steam_appid=d.steam_appid,
            target_dir=target_str,
            staging_dir=str(staging),
            archive_password=password,
            auto_launch=auto_launch,
            state="queued",
        )
        specs = make_part_specs(
            choice.parts,
            base=api.base,
            slug=d.slug,
            edition_id=choice.edition_id,
            token=cfg.token,
            cookie=cfg.cookie,
            staging_dir=str(staging),
            title=d.title or d.slug or "game",
            kind_label=d.kind_label,
            listing_id=d.id,
            cover=d.cover,
            connections=connections,
            install_mode=mode,
            target_dir=target_str,
            password=password,
            auto_launch=auto_launch,
            version=d.version,
            steam_appid=d.steam_appid,
            kind=d.kind or "game",
        )
        self.ctx.downloads.add_install_job(job, specs)
        self.ctx.downloads.start_job(job_id, cfg.parallel_downloads)
        self.ctx.downloads.persist_now()
        name = Path(target_str).name if target_str else (d.title or d.slug or "download")
        self.ctx.toast(f"{i18n.t('detail.queued')} → {name}")
        self.ctx.open_downloads()

    def _start_install(self) -> None:
        d = self.detail
        if d is None:
            return
        choice = installer.least_size(d)
        if not choice or not choice.parts:
            self.ctx.toast(i18n.t("detail.no_links"))
            return
        if any(p.hosted for _, p in choice.parts) and self._need_login():
            return
        mode = "mod" if d.kind in ("mod", "localization") else "game"
        password = d.archive_password
        if choice.edition_id is not None:
            for ed in d.editions:
                if ed.id == choice.edition_id and ed.archive_password:
                    password = ed.archive_password
        if mode == "game":
            library_root = Path(self.ctx.cfg.library_dir or paths.games_dir())
            target = library_root / sanitize(d.title or d.slug or f"game-{d.id}")
            self._queue_install_job(d, choice, "game", target, password, True)
            return
        prompt = i18n.t("detail.pick_game_folder") if mode == "mod" else i18n.t("detail.pick_folder")
        folder = QFileDialog.getExistingDirectory(self, prompt)
        if not folder:
            return
        self.ctx.toast(i18n.t("detail.starting_install"))
        api, cfg = self.ctx.api, self.ctx.cfg
        user = self.ctx.user
        self.ctx.navigate("library")

        def work():
            result = installer.run_install(
                d, choice, Path(folder), mode, password,
                base_url=api.base, token=cfg.token, cookie=cfg.cookie, download_dir=cfg.download_dir,
            )
            if getattr(cfg, "ritro_layer_enabled", True) and mode == "mod" and d.kind == "localization":
                try:
                    rec = ritro_layer.record_farsi_saz_install(
                        Path(folder), title=d.title, slug=d.slug,
                        appid=int(d.steam_appid or 0), files=0,
                    )
                    if rec:
                        result["layer_farsi_saz"] = rec
                        result["message"] = (str(result.get("message") or "") + " فارسیساز ثبت شد و زبان «پارسی» فعال شد.").strip()
                except Exception as exc:
                    result["layer_warning"] = str(exc)
            return result

        def done(result: dict) -> None:
            self.ctx.toast(str(result.get("message") or i18n.t("common.saved")))
            installed = local_store.load_installed()
            installed.append(
                {
                    "id": d.id, "slug": d.slug, "title": d.title, "kind_label": d.kind_label,
                    "path": folder, "file": "", "version": d.version, "crack": "",
                    "kind": d.kind or "game", "backup": str(result.get("backup") or ""),
                    "steam_appid": 0, "source": "launcher",
                }
            )
            local_store.save_installed(installed)
            try:
                self.ctx.sync_launcher_library()
            except Exception:
                pass

        def fail(err: str) -> None:
            self.ctx.toast(i18n.t("common.error", err=err))

        run_async(work, done, fail)

    def _start_steam_install(self, choice: installer.Choice) -> None:
        d = self.detail
        if d is None:
            return
        if any(p.hosted for _, p in choice.parts) and self._need_login():
            return
        password = d.archive_password
        for ed in d.editions:
            if ed.id == choice.edition_id and ed.archive_password:
                password = ed.archive_password
        self._queue_install_job(d, choice, "steam", None, password, False)

    def _toggle_favourite(self) -> None:
        d = self.detail
        if d is None:
            return
        if self._need_login():
            return
        slug = d.slug
        favs = local_store.load_favs()
        exists = any(f.get("slug") == slug for f in favs)
        if exists:
            favs = [f for f in favs if f.get("slug") != slug]
            self.ctx.toast(i18n.t("detail.unfavourite"))
            if self._fav_btn is not None:
                self._fav_btn.setText(i18n.t("detail.favourite"))
        else:
            favs.append(
                {
                    "id": d.id, "slug": slug, "title": d.title, "kind_label": d.kind_label,
                    "cover": self.ctx.api.abs(d.cover), "steam_appid": d.steam_appid,
                }
            )
            self.ctx.toast(i18n.t("detail.favourite"))
            if self._fav_btn is not None:
                self._fav_btn.setText(i18n.t("detail.unfavourite"))
        local_store.save_favs(favs)

        def work():
            return self.ctx.api.toggle_favourite(slug)

        run_async(work, on_error=lambda e: self.ctx.toast(i18n.t("common.error", err=e)))

    def _toggle_wishlist(self) -> None:
        d = self.detail
        if d is None:
            return
        items = local_store.load_wishlist()
        if any(w.get("slug") == d.slug for w in items):
            items = [w for w in items if w.get("slug") != d.slug]
            self.ctx.toast(i18n.t("detail.unwishlist"))
            if self._wish_btn is not None:
                self._wish_btn.setText(i18n.t("detail.wishlist"))
        else:
            items.append(
                {
                    "id": d.id, "slug": d.slug, "title": d.title,
                    "kind_label": d.kind_label, "cover": self.ctx.api.abs(d.cover),
                }
            )
            self.ctx.toast(i18n.t("detail.wishlist"))
            if self._wish_btn is not None:
                self._wish_btn.setText(i18n.t("detail.unwishlist"))
        local_store.save_wishlist(items)
