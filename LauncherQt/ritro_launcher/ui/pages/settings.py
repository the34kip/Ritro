"""Settings page: site URL, accent, folders, language, LAN, tokens."""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLineEdit,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ... import i18n, paths
from ...config import ACCENT_SWATCHES, normalize_accent
from ..context import AppContext
from ..widgets import button, hline, label


class SettingsPage(QWidget):
    def __init__(self, ctx: AppContext, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.ctx = ctx
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 8, 16, 16)
        root.setSpacing(8)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.container = QWidget()
        self.body = QVBoxLayout(self.container)
        self.body.setContentsMargins(0, 0, 0, 0)
        self.body.setSpacing(8)
        self.body.setAlignment(Qt.AlignTop)
        self.scroll.setWidget(self.container)
        root.addWidget(self.scroll, 1)
        self._built = False

    def refresh(self) -> None:
        if not self._built:
            self._build()
            self._built = True
        self._load_values()

    def _add_field(self, label_key: str, widget: QWidget) -> None:
        self.body.addWidget(label(i18n.t(label_key)))
        self.body.addWidget(widget)

    def _build(self) -> None:
        self.body.addWidget(label(i18n.t("settings.title"), "h1"))
        self.site_input = QLineEdit()
        self._add_field("settings.site", self.site_input)

        accent_row = QHBoxLayout()
        self.accent_input = QLineEdit()
        accent_row.addWidget(self.accent_input, 1)
        for c in ACCENT_SWATCHES:
            b = button(c)
            b.setStyleSheet(f"background: {c}; color: #000;")
            b.clicked.connect(lambda _=False, col=c: self.accent_input.setText(col))
            accent_row.addWidget(b)
        aw = QWidget()
        aw.setLayout(accent_row)
        self._add_field("settings.accent", aw)

        dir_row = QHBoxLayout()
        self.dir_input = QLineEdit()
        dir_row.addWidget(self.dir_input, 1)
        browse = button(i18n.t("settings.browse"))
        browse.clicked.connect(self._pick_dir)
        dir_row.addWidget(browse)
        dw = QWidget()
        dw.setLayout(dir_row)
        self._add_field("settings.download_dir", dw)

        self.auto_extract = QCheckBox(i18n.t("settings.auto_extract"))
        self.body.addWidget(self.auto_extract)

        self.parallel = QSpinBox()
        self.parallel.setRange(1, 8)
        self._add_field("settings.parallel", self.parallel)

        self.lang_box = QComboBox()
        for code, name in (("fa", "فارسی"), ("en", "English"), ("ru", "Русский")):
            self.lang_box.addItem(name, code)
        self._add_field("settings.language", self.lang_box)

        self.github_token = QLineEdit()
        self.github_token.setEchoMode(QLineEdit.Password)
        self._add_field("settings.github_token", self.github_token)

        self.sgdb_key = QLineEdit()
        self.sgdb_key.setEchoMode(QLineEdit.Password)
        self._add_field("settings.sgdb_key", self.sgdb_key)

        self.body.addWidget(hline())
        self.lan_network = QLineEdit()
        self._add_field("settings.lan_network", self.lan_network)
        self.lan_auto_connect = QCheckBox(i18n.t("settings.lan_auto_connect"))
        self.body.addWidget(self.lan_auto_connect)
        self.lan_auto_install = QCheckBox(i18n.t("settings.lan_auto_install"))
        self.body.addWidget(self.lan_auto_install)

        self.body.addWidget(hline())
        save_btn = button(i18n.t("settings.save"), primary=True)
        save_btn.clicked.connect(self._save)
        self.body.addWidget(save_btn)

    def _load_values(self) -> None:
        cfg = self.ctx.cfg
        self.site_input.setText(cfg.base_url)
        self.accent_input.setText(cfg.accent)
        self.dir_input.setText(cfg.download_dir)
        self.auto_extract.setChecked(bool(cfg.auto_extract))
        self.parallel.setValue(int(cfg.parallel_downloads))
        idx = self.lang_box.findData(cfg.language)
        self.lang_box.setCurrentIndex(max(0, idx))
        self.github_token.setText(cfg.github_saves_token or "")
        self.sgdb_key.setText(cfg.steamgriddb_key or "")
        self.lan_network.setText(cfg.lan_network or "")
        self.lan_auto_connect.setChecked(bool(cfg.lan_auto_connect))
        self.lan_auto_install.setChecked(bool(cfg.lan_auto_install))

    def _pick_dir(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, i18n.t("settings.download_dir"), self.dir_input.text() or str(paths.app_data_dir()))
        if folder:
            self.dir_input.setText(folder)

    def _save(self) -> None:
        cfg = self.ctx.cfg
        old_lang = cfg.language
        cfg.base_url = self.site_input.text().strip() or cfg.base_url
        cfg.accent = normalize_accent(self.accent_input.text())
        cfg.download_dir = self.dir_input.text().strip() or cfg.download_dir
        cfg.auto_extract = self.auto_extract.isChecked()
        cfg.parallel_downloads = int(self.parallel.value())
        cfg.language = str(self.lang_box.currentData() or "fa")
        cfg.github_saves_token = self.github_token.text().strip()
        cfg.steamgriddb_key = self.sgdb_key.text().strip()
        cfg.lan_network = self.lan_network.text().strip()
        cfg.lan_auto_connect = self.lan_auto_connect.isChecked()
        cfg.lan_auto_install = self.lan_auto_install.isChecked()
        self.ctx.save()
        self.ctx.covers.set_sgdb_key(cfg.steamgriddb_key)
        self.ctx.toast(i18n.t("settings.saved"))
        if cfg.language != old_lang:
            cb = getattr(self.window(), "reload_language", None)
            if cb:
                cb()
