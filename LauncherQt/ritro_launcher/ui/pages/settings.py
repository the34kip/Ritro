"""Settings page: grouped sections with label/field rows (Steam-like settings)."""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QFileDialog,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ... import i18n, paths
from ...config import ACCENT_SWATCHES, normalize_accent
from ..context import AppContext
from ..widgets import SelectButton, button, label, section_frame


class SettingsPage(QWidget):
    def __init__(self, ctx: AppContext, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.ctx = ctx
        self._built = False

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        head_wrap = QWidget()
        head = QHBoxLayout(head_wrap)
        head.setContentsMargins(28, 20, 28, 6)
        head.setSpacing(10)
        head.addWidget(label(i18n.t("settings.title"), "h1", wrap=False))
        head.addStretch(1)
        self.save_btn = button(i18n.t("settings.save"), primary=True)
        self.save_btn.clicked.connect(self._save)
        head.addWidget(self.save_btn)
        root.addWidget(head_wrap)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.container = QWidget()
        self.body = QVBoxLayout(self.container)
        self.body.setContentsMargins(28, 10, 28, 28)
        self.body.setSpacing(16)
        self.body.setAlignment(Qt.AlignTop)
        self.scroll.setWidget(self.container)
        root.addWidget(self.scroll, 1)

    def refresh(self) -> None:
        if not self._built:
            self._build()
            self._built = True
        self._load_values()

    # ------------------------------------------------------------ build helpers

    def _section(self, title: str) -> QVBoxLayout:
        frame = section_frame()
        lay = QVBoxLayout(frame)
        lay.setContentsMargins(20, 16, 20, 18)
        lay.setSpacing(14)
        lay.addWidget(label(title, "h2", wrap=False))
        self.body.addWidget(frame)
        return lay

    def _row(self, section: QVBoxLayout, title: str, hint: str, widget: QWidget) -> None:
        row_w = QWidget()
        row = QHBoxLayout(row_w)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(18)
        if title or hint:
            holder = QWidget()
            holder.setFixedWidth(270)
            col = QVBoxLayout(holder)
            col.setContentsMargins(0, 0, 0, 0)
            col.setSpacing(2)
            if title:
                col.addWidget(label(title, "title", wrap=False))
            if hint:
                h = label(hint, "muted")
                h.setWordWrap(True)
                col.addWidget(h)
            col.addStretch(1)
            row.addWidget(holder, 0, Qt.AlignTop)
        widget.setMinimumWidth(200)
        widget.setMaximumWidth(480)
        row.addWidget(widget, 1, Qt.AlignTop)
        section.addWidget(row_w)

    # ------------------------------------------------------------ build

    def _build(self) -> None:
        # General
        gen = self._section(i18n.t("settings.general"))
        self.site_input = QLineEdit()
        self._row(gen, i18n.t("settings.site"), "", self.site_input)

        dir_w = QWidget()
        dir_row = QHBoxLayout(dir_w)
        dir_row.setContentsMargins(0, 0, 0, 0)
        dir_row.setSpacing(8)
        self.dir_input = QLineEdit()
        dir_row.addWidget(self.dir_input, 1)
        browse = button(i18n.t("settings.browse"))
        browse.clicked.connect(self._pick_dir)
        dir_row.addWidget(browse)
        self._row(gen, i18n.t("settings.download_dir"), i18n.t("settings.dir_hint"), dir_w)

        lib_w = QWidget()
        lib_row = QHBoxLayout(lib_w)
        lib_row.setContentsMargins(0, 0, 0, 0)
        lib_row.setSpacing(8)
        self.lib_input = QLineEdit()
        lib_row.addWidget(self.lib_input, 1)
        lib_browse = button(i18n.t("settings.browse"))
        lib_browse.clicked.connect(self._pick_lib_dir)
        lib_row.addWidget(lib_browse)
        self._row(gen, i18n.t("settings.library_dir"), i18n.t("settings.library_dir_hint"), lib_w)

        self.auto_extract = QCheckBox()
        self._row(gen, i18n.t("settings.auto_extract"), "", self.auto_extract)

        self.parallel = QSpinBox()
        self.parallel.setRange(1, 8)
        self.parallel.setFixedWidth(120)
        self._row(gen, i18n.t("settings.parallel"), i18n.t("settings.parallel_hint"), self.parallel)

        self.connections = QSpinBox()
        self.connections.setRange(1, 8)
        self.connections.setFixedWidth(120)
        self._row(gen, i18n.t("settings.connections"), i18n.t("settings.connections_hint"), self.connections)

        # Appearance
        appr = self._section(i18n.t("settings.appearance"))
        accent_w = QWidget()
        accent_row = QHBoxLayout(accent_w)
        accent_row.setContentsMargins(0, 0, 0, 0)
        accent_row.setSpacing(8)
        self.accent_input = QLineEdit()
        self.accent_input.setFixedWidth(110)
        accent_row.addWidget(self.accent_input)
        self._swatch_btns: dict[str, QPushButton] = {}
        for col in ACCENT_SWATCHES:
            b = QPushButton()
            b.setFixedSize(28, 28)
            b.setCursor(Qt.PointingHandCursor)
            b.setToolTip(col)
            b.clicked.connect(lambda _=False, c=col: self._pick_accent(c))
            accent_row.addWidget(b)
            self._swatch_btns[col] = b
        accent_row.addStretch(1)
        self._row(appr, i18n.t("settings.accent"), i18n.t("settings.accent_hint"), accent_w)

        # Language
        lang_sec = self._section(i18n.t("settings.language"))
        self.lang_box = SelectButton([("fa", "فارسی"), ("en", "English"), ("ru", "Русский")], "fa")
        self.lang_box.setFixedWidth(220)
        self._row(lang_sec, "", "", self.lang_box)

        # Integrations
        integ = self._section(i18n.t("settings.integrations"))
        self.github_token = QLineEdit()
        self.github_token.setEchoMode(QLineEdit.Password)
        self._row(integ, i18n.t("settings.github_token"), "", self.github_token)
        self.sgdb_key = QLineEdit()
        self.sgdb_key.setEchoMode(QLineEdit.Password)
        self._row(integ, i18n.t("settings.sgdb_key"), "", self.sgdb_key)

        # Virtual LAN
        net = self._section(i18n.t("settings.network"))
        self.lan_network = QLineEdit()
        self._row(net, i18n.t("settings.lan_network"), i18n.t("settings.lan_hint"), self.lan_network)
        self.lan_auto_connect = QCheckBox()
        self._row(net, i18n.t("settings.lan_auto_connect"), "", self.lan_auto_connect)
        self.lan_auto_install = QCheckBox()
        self._row(net, i18n.t("settings.lan_auto_install"), "", self.lan_auto_install)

    def _pick_accent(self, col: str) -> None:
        self.accent_input.setText(col)
        self._highlight_swatches()

    def _highlight_swatches(self) -> None:
        current = normalize_accent(self.accent_input.text())
        for col, b in self._swatch_btns.items():
            active = col.upper() == current.upper()
            border = "#f4f4f4" if active else "transparent"
            b.setStyleSheet(
                f"QPushButton {{ background: {col}; border: 2px solid {border}; padding: 0; }}"
                f"QPushButton:hover {{ background: {col}; border: 2px solid #8f8f8f; }}"
            )

    # ------------------------------------------------------------ values

    def _load_values(self) -> None:
        cfg = self.ctx.cfg
        self.site_input.setText(cfg.base_url)
        self.accent_input.setText(cfg.accent)
        self.dir_input.setText(cfg.download_dir)
        self.lib_input.setText(cfg.library_dir or str(paths.games_dir()))
        self.auto_extract.setChecked(bool(cfg.auto_extract))
        self.parallel.setValue(int(cfg.parallel_downloads))
        self.connections.setValue(int(getattr(cfg, "download_connections", 4) or 4))
        self.lang_box.set_value(cfg.language)
        self.github_token.setText(cfg.github_saves_token or "")
        self.sgdb_key.setText(cfg.steamgriddb_key or "")
        self.lan_network.setText(cfg.lan_network or "")
        self.lan_auto_connect.setChecked(bool(cfg.lan_auto_connect))
        self.lan_auto_install.setChecked(bool(cfg.lan_auto_install))
        self._highlight_swatches()

    def _pick_lib_dir(self) -> None:
        folder = QFileDialog.getExistingDirectory(
            self, i18n.t("settings.library_dir"), self.lib_input.text() or str(paths.games_dir())
        )
        if folder:
            self.lib_input.setText(folder)

    def _pick_dir(self) -> None:
        folder = QFileDialog.getExistingDirectory(
            self, i18n.t("settings.download_dir"), self.dir_input.text() or str(paths.app_data_dir())
        )
        if folder:
            self.dir_input.setText(folder)

    def _save(self) -> None:
        cfg = self.ctx.cfg
        old_lang = cfg.language
        old_accent = cfg.accent
        cfg.base_url = self.site_input.text().strip() or cfg.base_url
        cfg.accent = normalize_accent(self.accent_input.text())
        cfg.download_dir = self.dir_input.text().strip() or cfg.download_dir
        cfg.library_dir = self.lib_input.text().strip() or cfg.library_dir
        cfg.auto_extract = self.auto_extract.isChecked()
        cfg.parallel_downloads = int(self.parallel.value())
        cfg.download_connections = int(self.connections.value())
        cfg.language = self.lang_box.value() or "fa"
        cfg.github_saves_token = self.github_token.text().strip()
        cfg.steamgriddb_key = self.sgdb_key.text().strip()
        cfg.lan_network = self.lan_network.text().strip()
        cfg.lan_auto_connect = self.lan_auto_connect.isChecked()
        cfg.lan_auto_install = self.lan_auto_install.isChecked()
        self.ctx.save()
        self.ctx.covers.set_sgdb_key(cfg.steamgriddb_key)
        self.ctx.toast(i18n.t("settings.saved"))
        if cfg.language != old_lang or cfg.accent != old_accent:
            cb = getattr(self.window(), "reload_language", None)
            if cb:
                cb()
