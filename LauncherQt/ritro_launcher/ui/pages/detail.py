"""Listing detail page: info, gallery, editions, parts, one-click install."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ... import i18n, installer, library
from ... import store as local_store
from ...downloader import DownloadSpec
from ...models import Detail, Edition, Part
from ..async_util import run_async
from ..context import AppContext
from ..cover_loader import steam_art_urls
from ..widgets import button, label, hline


class DetailPage(QWidget):
    def __init__(self, ctx: AppContext, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.ctx = ctx
        self.detail: Optional[Detail] = None
        self._cover_pixmap: Optional[QPixmap] = None
        self._cover_key = ""

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 8, 16, 16)
        root.setSpacing(8)
        top = QHBoxLayout()
        back = button("‹ " + i18n.t("detail.back"))
        back.clicked.connect(lambda: self.ctx.navigate("store"))
        top.addWidget(back)
        top.addStretch(1)
        root.addLayout(top)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.container = QWidget()
        self.body = QVBoxLayout(self.container)
        self.body.setContentsMargins(0, 0, 0, 0)
        self.body.setSpacing(12)
        self.body.setAlignment(Qt.AlignTop)
        self.scroll.setWidget(self.container)
        root.addWidget(self.scroll, 1)
        self.ctx.covers.loaded.connect(self._on_cover)

    def open(self, listing_id: int) -> None:
        self._clear()
        self.body.addWidget(label(i18n.t("common.loading"), "muted"))
        api = self.ctx.api

        def done(d: Detail) -> None:
            self.detail = d
            self._render()

        def fail(err: str) -> None:
            cached = local_store.cache_read(f"detail-{listing_id}.json")
            if cached:
                try:
                    self.detail = Detail.from_json(json.loads(cached))
                    self._render()
                    return
                except ValueError:
                    pass
            self._clear()
            self.body.addWidget(label(i18n.t("common.error", err=err), "muted"))

        run_async(lambda: api.listing(listing_id), done, fail)

    def _clear(self) -> None:
        while self.body.count():
            item = self.body.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()

    def _on_cover(self, key: str, pixmap: QPixmap) -> None:
        if key == self._cover_key:
            self._cover_pixmap = pixmap
            if hasattr(self, "cover_label"):
                self._set_cover()

    def _set_cover(self) -> None:
        if self._cover_pixmap and not self._cover_pixmap.isNull():
            self.cover_label.setPixmap(self._cover_pixmap.scaled(220, 330, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation))
        else:
            self.cover_label.setText("RITRO")

    def _render(self) -> None:
        d = self.detail
        if d is None:
            return
        self._clear()
        head = QHBoxLayout()
        head.setSpacing(16)
        self.cover_label = QLabel()
        self.cover_label.setFixedSize(220, 330)
        self.cover_label.setAlignment(Qt.AlignCenter)
        self.cover_label.setStyleSheet("background: #121212; color: #585858;")
        head.addWidget(self.cover_label)
        self._cover_key = f"detail:{d.id}"
        urls = [self.ctx.api.abs(d.cover)] if d.cover else []
        urls.extend(steam_art_urls(d.steam_appid))
        pm = self.ctx.covers.request(self._cover_key, urls, (d.steam_appid, d.title) if d.steam_appid else (0, d.title))
        self._cover_pixmap = pm
        self._set_cover()

        info = QVBoxLayout()
        info.setSpacing(6)
        info.addWidget(label(d.title, "h1"))
        meta = [x for x in [d.kind_label, d.version, d.size_label, d.format, f"★ {d.rating_avg:.1f}" if d.rating_avg else "", i18n.t("detail.downloads") + f": {d.download_count}"] if x]
        info.addWidget(label(" · ".join(meta), "muted"))
        if d.summary:
            info.addWidget(label(d.summary))
        if d.tags:
            info.addWidget(label(" · ".join("#" + t for t in d.tags), "faint"))
        btns = QHBoxLayout()
        btns.setSpacing(6)
        fav = button(i18n.t("detail.favourite"))
        fav.clicked.connect(self._toggle_favourite)
        btns.addWidget(fav)
        wish = button(i18n.t("detail.wishlist"))
        wish.clicked.connect(self._toggle_wishlist)
        btns.addWidget(wish)
        if d.url_path:
            browser = button(i18n.t("detail.browser"))
            browser.clicked.connect(lambda: library.open_url(self.ctx.api.abs(d.url_path)))
            btns.addWidget(browser)
        install = button(i18n.t("detail.install"), primary=True)
        install.clicked.connect(self._start_install)
        btns.addWidget(install)
        backup = installer.best_backup_choice(d)
        if backup and d.steam_appid > 0:
            sb = button(i18n.t("detail.install_steam"))
            sb.clicked.connect(lambda: self._start_steam_install(backup))
            btns.addWidget(sb)
        btns.addStretch(1)
        info.addLayout(btns)
        if d.archive_password:
            info.addWidget(label(i18n.t("detail.password", pw=d.archive_password), "eyebrow"))
        info.addStretch(1)
        head.addLayout(info, 1)
        wrap = QWidget()
        wrap.setLayout(head)
        self.body.addWidget(wrap)
        self.body.addWidget(hline())

        if d.description or d.body:
            self.body.addWidget(label("توضیحات", "h2"))
            if d.description:
                self.body.addWidget(label(d.description))
            if d.body:
                body = label(d.body)
                body.setWordWrap(True)
                self.body.addWidget(body)

        if d.parts:
            self.body.addWidget(label(i18n.t("detail.main_files"), "h2"))
            self._add_parts(d.parts, None)
        for ed in d.editions:
            if not ed.parts:
                continue
            self.body.addWidget(label(self._edition_title(ed), "h2"))
            if ed.notes:
                self.body.addWidget(label(ed.notes, "muted"))
            self._add_parts(ed.parts, ed)

        if d.requirements_min or d.requirements_recommended:
            self.body.addWidget(label(i18n.t("detail.requirements"), "h2"))
            req = label("\n".join(x for x in [d.requirements_min, d.requirements_recommended] if x))
            self.body.addWidget(req)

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

    def _add_parts(self, parts: list[Part], edition: Optional[Edition]) -> None:
        for idx, p in enumerate(parts, start=1):
            row = QHBoxLayout()
            row.setSpacing(8)
            title = p.label or f"{i18n.t('detail.download')} {idx}"
            host = "Ritro" if p.hosted else installer.source_name(p.url)
            row.addWidget(label(f"{title}  ({host})"))
            row.addStretch(1)
            dl = button(i18n.t("detail.download"))
            dl.clicked.connect(lambda _=False, i=idx, p=p, e=edition: self._queue_download(i, p, e))
            row.addWidget(dl)
            dl_browser = button(i18n.t("detail.browser"))
            dl_browser.clicked.connect(lambda _=False, i=idx, p=p, e=edition: self._open_part_in_browser(i, p, e))
            row.addWidget(dl_browser)
            w = QWidget()
            w.setLayout(row)
            self.body.addWidget(w)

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
        self.ctx.downloads.persist(local_store.save_queue)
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
        prompt = i18n.t("detail.pick_game_folder") if mode == "mod" else i18n.t("detail.pick_folder")
        folder = QFileDialog.getExistingDirectory(self, prompt)
        if not folder:
            return
        self.ctx.toast(i18n.t("detail.starting_install"))
        password = d.archive_password
        api, cfg = self.ctx.api, self.ctx.cfg
        self.ctx.navigate("library")

        def work():
            return installer.run_install(
                d, choice, Path(folder), mode, password,
                base_url=api.base, token=cfg.token, cookie=cfg.cookie, download_dir=cfg.download_dir,
            )

        def done(result: dict) -> None:
            self.ctx.toast(str(result.get("message") or "نصب شد."))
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
        self.ctx.toast(i18n.t("detail.starting_install"))
        api, cfg = self.ctx.api, self.ctx.cfg
        password = d.archive_password
        for ed in d.editions:
            if ed.id == choice.edition_id and ed.archive_password:
                password = ed.archive_password
        self.ctx.navigate("library")

        def work():
            return installer.run_install(
                d, choice, None, "steam", password,
                base_url=api.base, token=cfg.token, cookie=cfg.cookie, download_dir=cfg.download_dir,
            )

        def done(result: dict) -> None:
            self.ctx.toast(str(result.get("message") or "در استیم نصب شد."))
            res = result.get("result") or {}
            installed = local_store.load_installed()
            installed.append(
                {
                    "id": d.id, "slug": d.slug, "title": d.title, "kind_label": d.kind_label,
                    "path": str(res.get("game_dir") or ""), "file": "", "version": d.version,
                    "crack": "", "kind": "game", "backup": "",
                    "steam_appid": d.steam_appid, "source": "steam",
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
        else:
            favs.append(
                {
                    "id": d.id, "slug": slug, "title": d.title, "kind_label": d.kind_label,
                    "cover": self.ctx.api.abs(d.cover), "steam_appid": d.steam_appid,
                }
            )
            self.ctx.toast(i18n.t("detail.favourite"))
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
        else:
            items.append(
                {
                    "id": d.id, "slug": d.slug, "title": d.title,
                    "kind_label": d.kind_label, "cover": self.ctx.api.abs(d.cover),
                }
            )
            self.ctx.toast(i18n.t("detail.wishlist"))
        local_store.save_wishlist(items)
