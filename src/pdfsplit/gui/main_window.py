"""The main window of the desktop application.

The window is a thin shell: it collects parameters, hands them to
``pdfsplit.core`` on a worker thread and renders the returned ``SplitResult``.
"""
from __future__ import annotations

import os
import time
from pathlib import Path

from PySide6.QtCore import QLibraryInfo, QSettings, Qt, QTranslator
from PySide6.QtGui import QColor, QKeySequence, QPainter, QPen
from PySide6.QtWidgets import (
    QApplication,
    QAbstractItemView,
    QAbstractSpinBox,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)
from shiboken6 import isValid

from .. import __version__
from ..core.document import PdfDocument
from ..core.errors import InvalidParameterError, PdfLoadError, PdfSplitError
from ..core.export import export_parts_csv, export_summary_csv
from ..core.models import BYTES_PER_KB, BYTES_PER_MB, SplitResult, format_bytes, format_count
from ..core.strategies import (
    STRATEGIES,
    STRATEGY_ADAPTIVE,
    STRATEGY_FIXED,
    PdfSplitter,  # noqa: F401 - re-exported for tests that monkeypatch it
    SplitOptions,
    safe_stem,
    validate_limit,
)
from ..core.output import new_folder, part_name
from ..core.strategies import STRATEGY_CUSTOM
from .preview import Preview
from .ranges import RangeEditor
from . import locale_text as zh, theme
from .charts import ComparisonChart
from .widgets import Banner, Card, Chip, ElidedLabel, Separator, StatCard, titled_row
from .workers import CompareWorker, SplitWorker

APP_NAME = "SplitFlow"
COMPARISON_CRITERIA = (
    "Compliance is the share of each algorithm's files within the evaluation size limit. "
    "Fixed-page groups by Pages per file from Split settings. "
    "Average-size estimates page counts, while Split by size (measured) checks "
    "the actual size of each candidate PDF."
)


class ChoiceBox(QComboBox):
    """Keep a visible dropdown indicator when Qt draws a styled combo box."""

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        x, y = self.width() - 15, self.height() // 2
        painter.setPen(QPen(QColor(theme.TEXT_MUTED if self.isEnabled() else "#94A3B8"), 1.5))
        painter.drawLine(x - 4, y - 2, x, y + 2)
        painter.drawLine(x, y + 2, x + 4, y - 2)
        painter.end()


class SizeInput(QWidget):
    """Number + unit (KB / MB) that converts to bytes."""

    def __init__(self, megabytes: float = 5.0, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        self.spin = QDoubleSpinBox()
        self.spin.setDecimals(2)
        self.spin.setMinimum(0.01)
        self.spin.setMaximum(8192.0)
        self.spin.setSingleStep(0.5)
        self.spin.setValue(megabytes)
        self.spin.setSuffix("")
        self.spin.setMinimumHeight(32)
        self.spin.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)

        self.unit = ChoiceBox()
        self.unit.addItems(["MB", "KB"])
        self.unit.setFixedWidth(70)
        self.unit.setMinimumHeight(32)

        layout.addWidget(self.spin, 1)
        layout.addWidget(self.unit, 0)

    def value_bytes(self) -> int:
        multiplier = BYTES_PER_MB if self.unit.currentText() == "MB" else BYTES_PER_KB
        return int(round(self.spin.value() * multiplier))

    def set_value_bytes(self, num_bytes: int) -> None:
        if num_bytes >= BYTES_PER_MB:
            self.unit.setCurrentText("MB")
            self.spin.setValue(round(num_bytes / BYTES_PER_MB, 2))
        else:
            self.unit.setCurrentText("KB")
            self.spin.setValue(max(0.01, round(num_bytes / BYTES_PER_KB, 2)))


class MainWindow(QMainWindow):
    """Single-window application."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(f"{APP_NAME}  {__version__}")
        self.settings = QSettings(QSettings.Format.IniFormat, QSettings.Scope.UserScope,
                                  APP_NAME, "preferences")
        self.chinese = self.settings.value("language", "zh_CN") != "en"
        self._translator = QTranslator(self)
        self._translator.load("qtbase_zh_CN", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath))
        self._apply_language()
        self.resize(1240, 840)
        self.setMinimumSize(1080, 720)

        self.document: PdfDocument | None = None
        self.result: SplitResult | None = None
        self.comparison: list[SplitResult] = []
        self._split_worker: SplitWorker | None = None
        self._compare_worker: CompareWorker | None = None
        self._busy = False
        self.custom_result = None
        self._custom = False
        self._last_job = "split"
        self._last_dir = str(Path.home())

        self._build_menu()
        self._build_ui()
        self._on_strategy_changed()

    def t(self, text: str) -> str:
        return zh.ZH.get(text, text) if self.chinese else text

    def _apply_language(self) -> None:
        app = QApplication.instance()
        if self.chinese:
            app.installTranslator(self._translator)
        else:
            app.removeTranslator(self._translator)

    def _change_language(self, index: int) -> None:
        chinese = index == 0
        if chinese == self.chinese or self._busy:
            return
        strategy = self._current_strategy()
        tab = self.tabs.currentIndex()
        directory = self.output_edit.text()
        separate = self.separate.isChecked()
        ranges = self.editor.values()
        preview_page = self.preview.view.current
        self.preview.load(None)
        history = self.log_view.toPlainText()
        count = self.pages_spin.value()
        settings = [(size.unit.currentIndex(), size.spin.value())
                    for size in (self.size_input, self.comparison_size_input)]
        self.chinese = chinese
        self.settings.setValue("language", "zh_CN" if chinese else "en")
        self.settings.sync()
        self._apply_language()
        self._translate_menu()
        self._build_ui()
        self.output_edit.setText(directory)
        self.separate.setChecked(separate)
        self.pages_spin.setValue(count)
        for size, (unit, value) in zip((self.size_input, self.comparison_size_input), settings):
            size.unit.setCurrentIndex(unit)
            size.spin.setValue(value)
        self.strategy_combo.setCurrentIndex(self.strategy_combo.findData(strategy))
        if self.document is not None:
            self._show_document(self.document)
            self.editor.reset(self.document, ranges)
        if self.comparison:
            self._populate_comparison(self.comparison)
        if self.result is not None:
            self._populate_result(self.result)
        if self._last_job == "compare" and self.comparison:
            self._finish_progress(comparison=True)
            self.status_label.setText(self.t("Comparison finished."))
        self.log_view.setPlainText(history)
        self.tabs.setCurrentIndex(tab)
        self._show_mode()
        if self._custom:
            self.preview.view.jump(preview_page)
        self._on_strategy_changed()

    def _error(self, message: str) -> str:
        return zh.error_text(message) if self.chinese else message

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("Root")
        root_layout = QVBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)
        root_layout.addWidget(self._build_header())

        body = QHBoxLayout()
        body.setContentsMargins(18, 16, 18, 14)
        body.setSpacing(16)
        body.addWidget(self._build_left_column(), 0)
        body.addWidget(self._build_right_column(), 1)
        root_layout.addLayout(body, 1)

        self.setCentralWidget(root)
        self.statusBar().showMessage(
            f"就绪 · 版本 {__version__} · 所有文件均在本机处理" if self.chinese else
            f"Ready · core {__version__} · all processing happens locally"
        )

    def _build_header(self) -> QWidget:
        header = QFrame()
        header.setObjectName("Header")
        header.setFixedHeight(66)
        layout = QHBoxLayout(header)
        layout.setContentsMargins(20, 10, 20, 10)
        layout.setSpacing(12)

        badge = QLabel("PDF")
        badge.setObjectName("AppBadge")
        badge.setFixedSize(38, 38)
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)

        titles = QVBoxLayout()
        titles.setSpacing(1)
        title = QLabel(f"{APP_NAME}  {__version__}")
        title.setObjectName("AppTitle")
        subtitle = QLabel(self.t("Split by page count or file size while keeping every page in order"))
        subtitle.setObjectName("AppSubtitle")
        titles.addWidget(title)
        titles.addWidget(subtitle)

        layout.addWidget(badge)
        layout.addLayout(titles)
        layout.addStretch(1)

        self.language_combo = ChoiceBox()
        self.language_combo.addItems(["简体中文", "English"])
        self.language_combo.setAccessibleName("语言" if self.chinese else "Language")
        self.language_combo.setToolTip("切换语言" if self.chinese else "Switch language")
        self.language_combo.setMinimumSize(118, 32)
        self.language_combo.setCurrentIndex(0 if self.chinese else 1)
        self.language_combo.currentIndexChanged.connect(self._change_language)
        layout.addWidget(self.language_combo)
        return header

    def _build_left_column(self) -> QWidget:
        container = QWidget()
        container.setObjectName("LeftBody")
        container.setFixedWidth(372)
        layout = QVBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        # ---- source card
        source = Card()
        source.body().setContentsMargins(13, 11, 13, 11)
        source.body().setSpacing(7)
        self.choose_button = QPushButton(self.t("Choose PDF file…"))
        self.choose_button.clicked.connect(self._on_choose_file)
        self.file_label = ElidedLabel(self.t("No file loaded"))
        self.file_label.setTextFormat(Qt.TextFormat.PlainText)
        self.file_label.setObjectName("FileName")
        self.file_label.setStyleSheet(f"color: {theme.TEXT_MUTED}; font-weight: 600;")
        chips = QHBoxLayout()
        chips.setSpacing(6)
        self.size_chip = Chip("—")
        self.pages_chip = Chip("—")
        self.size_chip.hide()
        self.pages_chip.hide()
        chips.addWidget(self.file_label, 1)
        chips.addWidget(self.size_chip)
        chips.addWidget(self.pages_chip)
        source.add(self.choose_button)
        source.body().addLayout(chips)
        layout.addWidget(source)
        modes = QHBoxLayout()
        modes.setSpacing(5)
        self.mode_group = QButtonGroup(container)
        self.auto_button = QPushButton(self.t("Auto split"))
        self.custom_button = QPushButton(self.t("Custom split"))
        for i, button in enumerate((self.auto_button, self.custom_button)):
            button.setCheckable(True)
            self.mode_group.addButton(button, i)
            button.setChecked(i == int(self._custom))
            button.setStyleSheet("QPushButton {padding:8px 4px; font-weight:600;}"
                                 "QPushButton:checked {color:#1D4ED8; background:#E5EFFF; border:1px solid #6695EF;}")
            modes.addWidget(button, 1)
        self.mode_group.idClicked.connect(self._switch_mode)
        layout.addLayout(modes)

        # ---- settings card
        settings = Card(self.t("Split settings"))
        self.size_input = SizeInput(5.0)
        self.size_input.spin.valueChanged.connect(self._on_limit_changed)
        self.size_input.unit.currentTextChanged.connect(lambda _: self._on_limit_changed())
        settings.add(titled_row(self.t("Max file size"), self.size_input))
        self.limit_hint = QLabel("")
        self.limit_hint.setObjectName("Hint")
        self.limit_hint.setWordWrap(True)
        settings.add(self.limit_hint)

        self.strategy_combo = ChoiceBox()
        for spec in STRATEGIES:
            self.strategy_combo.addItem(zh.ALGORITHMS[spec.key] if self.chinese else spec.label, spec.key)
        self.strategy_combo.setCurrentIndex(self.strategy_combo.findData(STRATEGY_ADAPTIVE))
        self.strategy_combo.setMinimumHeight(32)
        self.strategy_combo.currentIndexChanged.connect(self._on_strategy_changed)
        settings.add(titled_row(self.t("Algorithm"), self.strategy_combo))

        self.strategy_hint = QLabel("")
        self.strategy_hint.setObjectName("Hint")
        self.strategy_hint.setWordWrap(True)
        settings.add(self.strategy_hint)

        self.pages_spin = QSpinBox()
        self.pages_spin.setRange(1, 5000)
        self.pages_spin.setValue(10)
        self.pages_spin.setMinimumHeight(32)
        self.pages_spin.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        settings.add(titled_row(self.t("Pages per file"), self.pages_spin))
        self.pages_hint = QLabel(self.t("Used by the Fixed-page algorithm only."))
        self.pages_hint.setObjectName("Hint")
        settings.add(self.pages_hint)

        self.auto_settings = QScrollArea()
        self.auto_settings.setFrameShape(QFrame.Shape.NoFrame)
        self.auto_settings.setWidgetResizable(True)
        self.auto_settings.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.auto_settings.setStyleSheet("QScrollArea {background:transparent;}")
        self.auto_settings.setWidget(settings)
        self.auto_settings.setVisible(not self._custom)
        layout.addWidget(self.auto_settings, 1)
        self.editor = RangeEditor(self.chinese)
        self.editor.setVisible(self._custom)
        self.editor.requested.connect(lambda n: self.preview.view.jump(n))
        self.editor.changed.connect(self._ranges_changed)
        layout.addWidget(self.editor, 1)

        run_card = Card()
        run_card.body().setContentsMargins(14, 12, 14, 12)
        run_card.body().setSpacing(7)

        folder_row = QWidget()
        folder_layout = QHBoxLayout(folder_row)
        folder_layout.setContentsMargins(0, 0, 0, 0)
        folder_layout.setSpacing(6)
        self.output_edit = QLineEdit()
        self.output_edit.setPlaceholderText(self.t("Output folder"))
        self.output_edit.setMinimumHeight(32)
        self.browse_button = QPushButton(self.t("Browse"))
        self.browse_button.setFixedWidth(78)
        self.browse_button.clicked.connect(self._on_choose_output)
        folder_layout.addWidget(self.output_edit, 1)
        folder_layout.addWidget(self.browse_button, 0)
        run_card.add(titled_row(self.t("Output folder"), folder_row))
        self.separate = QCheckBox(self.t("Create a separate folder"))
        self.separate.setChecked(True)
        self.separate.toggled.connect(self._collision_hint)
        self.output_edit.textChanged.connect(self._collision_hint)
        run_card.add(self.separate)
        self.conflict_note = QLabel()
        self.conflict_note.setWordWrap(True)
        self.conflict_note.hide()
        run_card.add(self.conflict_note)
        self.run_button = QPushButton(self.t("Split PDF"))
        self.run_button.setObjectName("Primary")
        self.run_button.setMinimumHeight(40)
        self.run_button.clicked.connect(self._on_run_clicked)
        self.status_label = QLabel(self.t("Load a PDF to begin."))
        self.status_label.setObjectName("Hint")
        self.status_label.setWordWrap(True)
        run_card.add(self.run_button)
        bottom = QHBoxLayout()
        bottom.addWidget(self.status_label, 1)
        self.custom_open = QPushButton(self.t("Open output folder"))
        self.custom_open.setObjectName("Link")
        self.custom_open.clicked.connect(self._on_open_output)
        self.custom_open.hide()
        bottom.addWidget(self.custom_open)
        run_card.body().addLayout(bottom)
        layout.addWidget(run_card)
        return container

    def _switch_mode(self, index):
        if self._busy or self._custom == bool(index):
            return
        self._custom = bool(index)
        self._show_mode()

    def _show_mode(self):
        self.auto_settings.setVisible(not self._custom)
        self.editor.setVisible(self._custom)
        self.tabs.setVisible(not self._custom)
        self.preview.setVisible(self._custom)
        if self._custom and self.preview.document is not self.document:
            self.preview.load(self.document)
        self._set_idle_state()
        self._collision_hint()
        if self._custom and self._matches_custom_result():
            self._show_custom_result()
        elif not self._custom and self._last_job == "compare" and self.comparison:
            self._finish_progress(comparison=True)
            self.status_label.setText(self.t("Comparison finished."))
        elif not self._custom and self.result:
            self._finish_progress()
            self.status_label.setText(zh.describe(self.result) if self.chinese else " ".join(self.result.messages))
        else:
            self._ready()

    def _ready(self):
        self.status_label.setToolTip("")
        self.status_label.setText(self.t("Ready to split." if self.document else "Load a PDF to begin."))
        total = self.document.page_count if self.document else 0
        if self._custom:
            total = sum(b - a + 1 for a, b in self.editor.values() if 1 <= a <= b)
        label = "拆分进度" if self.chinese else "Split progress"
        if total:
            label += "  ·  " + self._page_progress(0, total)
        self._set_progress(label, 0)

    def _page_progress(self, done: int, total: int) -> str:
        return f"{done}/{total} 页" if self.chinese else f"{done}/{format_count(total, 'page')}"

    def _matches_custom_result(self):
        return self.custom_result is not None and self.editor.values() == tuple(
            (part.first_page, part.last_page) for part in self.custom_result.parts
        )

    def _ranges_changed(self):
        if self._custom and not self._busy:
            self._ready()
            self._set_idle_state()
            self._collision_hint()

    def _collision_hint(self):
        if not self.document or self.separate.isChecked():
            self.conflict_note.hide()
            return
        target = Path(self.output_edit.text().strip())
        n = len(self.editor.rows) if self._custom else 0
        count = sum((target / part_name(self.document.path.stem, i)).exists() for i in range(1, n+1))
        note = self.t("Existing names will be numbered automatically.")
        if count:
            note = (f"检测到 {count} 个重名文件，将自动编号。" if self.chinese
                    else f"{format_count(count, 'name conflict')}. Copies will be numbered.")
        self.conflict_note.setText(note)
        self.conflict_note.setStyleSheet("font-size:12px;color:" + ("#A14D08;" if count else "#64748B;"))
        self.conflict_note.show()

    def _build_right_column(self) -> QWidget:
        column = QWidget()
        layout = QVBoxLayout(column)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        strip = QFrame()
        strip.setObjectName("Card")
        line = QHBoxLayout(strip)
        line.setContentsMargins(14, 10, 14, 10)
        line.setSpacing(12)
        self.progress_caption = QLabel()
        self.progress_caption.setStyleSheet("font-weight: 600;")
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(12)
        self.percent_label = QLabel()
        self.percent_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.percent_label.setMinimumWidth(50)
        self.percent_label.setStyleSheet(f"color: {theme.ACCENT}; font-size: 15px; font-weight: 700;")
        line.addWidget(self.progress_caption)
        line.addWidget(self.progress, 1)
        line.addWidget(self.percent_label)
        layout.addWidget(strip)
        self._set_progress("拆分进度" if self.chinese else "Split progress", 0)
        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_results_tab(), self.t("Split result"))
        self.tabs.addTab(self._build_comparison_tab(), self.t("Algorithm comparison"))
        self.tabs.addTab(self._build_log_tab(), self.t("Activity log"))
        self.preview = Preview(self.chinese)
        self.preview.setVisible(self._custom)
        self.tabs.setVisible(not self._custom)
        layout.addWidget(self.tabs, 1)
        layout.addWidget(self.preview, 1)
        return column

    def _set_progress(self, caption: str, percent: int) -> None:
        self.progress_caption.setText(caption)
        self.progress.setAccessibleName(caption)
        self.progress.setValue(percent)
        self.percent_label.setText(f"{percent}%")

    def _finish_progress(self, comparison: bool = False) -> None:
        if comparison:
            text = "对比结束" if self.chinese else "Comparison finished"
        else:
            text = "拆分结束" if self.chinese else "Split finished"
        pages = self.document.page_count
        count = self._page_progress(pages, pages)
        self._set_progress(f"{text}  ·  {count}", 100)

    def _build_results_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 10, 0, 0)
        layout.setSpacing(12)

        head = QHBoxLayout()
        title = QLabel(self.t("Files written by the selected algorithm"))
        title.setObjectName("Hint")
        self.export_parts_button = QPushButton(self.t("Export CSV"))
        self.export_parts_button.clicked.connect(self._on_export_parts)
        self.open_folder_button = QPushButton(self.t("Open output folder"))
        self.open_folder_button.clicked.connect(self._on_open_output)
        head.addWidget(title)
        head.addStretch(1)
        head.addWidget(self.export_parts_button)
        head.addWidget(self.open_folder_button)
        layout.addLayout(head)

        stats = QHBoxLayout()
        stats.setSpacing(10)
        self.stat_files = StatCard(self.t("Output files"))
        self.stat_compliance = StatCard(self.t("Files within limit"))
        self.stat_runtime = StatCard(self.t("Runtime"))
        self.stat_integrity = StatCard(self.t("Page integrity"))
        for card in (self.stat_files, self.stat_compliance, self.stat_runtime, self.stat_integrity):
            stats.addWidget(card, 1)
        layout.addLayout(stats)

        self.parts_table = QTableWidget(0, 6)
        self.parts_table.setHorizontalHeaderLabels(
            [self.t("File"), self.t("Pages"), self.t("Size"), self.t("Limit"), self.t("Usage"), self.t("Status")]
        )
        self._configure_table(self.parts_table)
        header = self.parts_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for column in range(1, 6):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)
        layout.addWidget(self.parts_table, 1)

        self.results_banner = Banner()
        self.results_banner.show_message(
            self.t("Load a PDF, set the selected algorithm's parameter and press “Split PDF”."), "neutral"
        )
        layout.addWidget(self.results_banner)
        return page

    def _build_comparison_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 10, 0, 0)
        layout.setSpacing(12)

        head = QHBoxLayout()
        self.compare_button = QPushButton(self.t("Run comparison"))
        self.compare_button.setObjectName("Primary")
        self.compare_button.clicked.connect(self._on_run_comparison)
        self.export_compare_button = QPushButton(self.t("Export CSV"))
        self.export_compare_button.clicked.connect(self._on_export_comparison)
        self.save_chart_button = QPushButton(self.t("Save charts (PNG)"))
        self.save_chart_button.clicked.connect(self._on_save_charts)
        self.comparison_size_input = SizeInput(5.0)
        head.addWidget(titled_row(self.t("Size limit"), self.comparison_size_input))
        head.addStretch(1)
        head.addWidget(self.compare_button)
        head.addWidget(self.export_compare_button)
        head.addWidget(self.save_chart_button)
        layout.addLayout(head)

        self.compare_table = QTableWidget(0, 8)
        self.compare_table.setHorizontalHeaderLabels(
            [self.t("Algorithm"), self.t("Files"), self.t("Over limit"), self.t("Compliance"), self.t("Mean limit use"), self.t("Runtime"), "页数" if self.chinese else "Pages", self.t("Status")]
        )
        self._configure_table(self.compare_table)
        self.compare_table.verticalHeader().setDefaultSectionSize(34)
        header = self.compare_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        for column in range(1, 7):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(7, QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.compare_table)

        self.compare_note = QLabel(zh.CRITERIA if self.chinese else COMPARISON_CRITERIA)
        self.compare_note.setObjectName("Hint")
        self.compare_note.setWordWrap(True)
        layout.addWidget(self.compare_note)

        self.chart = ComparisonChart(chinese=self.chinese)
        layout.addWidget(self.chart, 1)
        return page

    def _build_log_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 10, 0, 0)
        self.log_view = QPlainTextEdit()
        self.log_view.setObjectName("Log")
        self.log_view.setReadOnly(True)
        layout.addWidget(self.log_view)
        return page

    def _build_menu(self) -> None:
        self.file_menu = self.menuBar().addMenu("")
        self.open_action = self.file_menu.addAction("")
        self.open_action.setShortcut(QKeySequence.StandardKey.Open)
        self.open_action.triggered.connect(self._on_choose_file)
        self.exit_action = self.file_menu.addAction("")
        self.exit_action.setShortcut(QKeySequence.StandardKey.Quit)
        self.exit_action.triggered.connect(self.close)
        self.help_menu = self.menuBar().addMenu("")
        self.about_action = self.help_menu.addAction("")
        self.about_action.triggered.connect(self._on_about)
        self._translate_menu()

    def _translate_menu(self) -> None:
        self.file_menu.setTitle(self.t("&File"))
        self.open_action.setText(self.t("&Open PDF…"))
        self.exit_action.setText(self.t("E&xit"))
        self.help_menu.setTitle(self.t("&Help"))
        self.about_action.setText(self.t("&About"))

    @staticmethod
    def _configure_table(table: QTableWidget) -> None:
        table.setAlternatingRowColors(True)
        table.setShowGrid(False)
        table.verticalHeader().setVisible(False)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        table.horizontalHeader().setHighlightSections(False)
        table.setWordWrap(False)
        for column in range(table.columnCount()):
            item = table.horizontalHeaderItem(column)
            if item is not None:
                item.setTextAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

    # -------------------------------------------------------------- helpers
    def _log(self, message: str) -> None:
        stamp = time.strftime("%H:%M:%S")
        self.log_view.appendPlainText(f"[{stamp}] {message}")

    def _set_idle_state(self) -> None:
        has_document = self.document is not None
        self.run_button.setEnabled(has_document and not self._busy and (not self._custom or self.editor.valid()))
        self.custom_open.setVisible(self._custom and self._matches_custom_result() and not self._busy)
        for widget in (self.auto_button, self.custom_button, self.editor, self.separate):
            widget.setEnabled(not self._busy)
        self.compare_button.setEnabled(has_document and not self._busy)
        self.language_combo.setEnabled(not self._busy)
        self.open_action.setEnabled(not self._busy)
        self.output_edit.setEnabled(not self._busy)
        self.choose_button.setEnabled(not self._busy)
        self.browse_button.setEnabled(not self._busy)
        self.strategy_combo.setEnabled(not self._busy)
        fixed = self._current_strategy() == STRATEGY_FIXED
        self.size_input.setEnabled(not self._busy and not fixed)
        self.pages_spin.setEnabled(not self._busy and fixed)
        self.comparison_size_input.setEnabled(not self._busy)
        self.export_parts_button.setEnabled(self.result is not None)
        self.open_folder_button.setEnabled(self.result is not None and self.result.output_dir is not None)
        self.export_compare_button.setEnabled(bool(self.comparison))
        self.save_chart_button.setEnabled(bool(self.comparison))

    def _current_strategy(self) -> str:
        return self.strategy_combo.currentData() or STRATEGY_ADAPTIVE

    def _on_strategy_changed(self) -> None:
        key = self._current_strategy()
        spec = next(s for s in STRATEGIES if s.key == key)
        self.strategy_hint.setText(zh.HINTS[key] if self.chinese else spec.description)
        self._on_limit_changed()
        self._set_idle_state()

    def _on_limit_changed(self) -> None:
        if self._current_strategy() == STRATEGY_FIXED:
            self.limit_hint.setText(self.t("Fixed-page uses Pages per file."))
        elif self.document is not None:
            limit = self.size_input.value_bytes()
            avg = max(self.document.size_bytes / max(self.document.page_count, 1), 1)
            estimate = max(1, int(limit // avg))
            self.limit_hint.setText(
                f"按平均每页 {format_bytes(avg)} 估算，每份约 {estimate} 页。" if self.chinese else
                f"About {format_count(estimate, 'page')} per file at {format_bytes(avg)} per page."
            )
        else:
            self.limit_hint.setText("")

    def _on_about(self) -> None:
        text = (
            "按页数或文件大小拆分 PDF。按大小拆分时可以逐页测量实际大小，单页超限时会单独标记。"
            "<br><br>所有处理均在本机完成，文件不会上传。"
            if self.chinese else
            "Split PDFs by page count or size. Measured splitting checks each candidate and flags "
            "oversized pages. All processing stays on this computer."
        )
        QMessageBox.about(self, "关于 SplitFlow" if self.chinese else "About SplitFlow",
                          f"<b>{APP_NAME}</b> {__version__}<br><br>{text}<br><br>Python · PySide6 · pypdf")

    # ------------------------------------------------------------- file I/O
    def _on_choose_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, self.t("Choose a PDF file"), self._last_dir, self.t("PDF files (*.pdf);;All files (*)")
        )
        if path:
            self._last_dir = str(Path(path).parent)
            self.load_document(path)

    def load_document(self, path: str | Path) -> bool:
        if self._busy:
            return False
        try:
            document = PdfDocument.open(path)
        except PdfLoadError as exc:
            QMessageBox.critical(self, self.t(exc.title), self._error(exc.message))
            self._log(f"无法打开 {Path(path).name} · {self._error(exc.message)}" if self.chinese
                      else f"Could not open {Path(path).name}: {exc.message}")
            return False

        self.document = document
        self.custom_result = None
        self.preview.load(document if self._custom else None)
        self.editor.reset(document)
        self.result = None
        self.comparison = []
        self.parts_table.setRowCount(0)
        self.compare_table.setRowCount(0)
        self.compare_note.setText(zh.CRITERIA if self.chinese else COMPARISON_CRITERIA)
        self.chart.update_results([])
        for card in (self.stat_files, self.stat_compliance, self.stat_runtime, self.stat_integrity):
            card.set_value("--")
        self._show_document(document)

        if not self.output_edit.text().strip() or self.output_edit.text() == getattr(self, "_default_output", None):
            self.output_edit.setText(str(document.path.parent / "split_output"))
        self._default_output = str(document.path.parent / "split_output")

        suggested = self._suggest_limit(document.size_bytes)
        self.size_input.set_value_bytes(suggested)
        self.comparison_size_input.set_value_bytes(suggested)

        self._last_job = "split"
        self._log(
            f"已打开 {document.path.name} · {format_bytes(document.size_bytes)} · "
            f"{document.page_count} 页 · 建议上限 {format_bytes(suggested)}" if self.chinese else
            f"Loaded {document.path.name} · {format_bytes(document.size_bytes)} · "
            f"{format_count(document.page_count, 'page')} · suggested limit {format_bytes(suggested)}"
        )
        self._on_strategy_changed()
        self._show_mode()
        return True

    def _show_document(self, document: PdfDocument) -> None:
        self.results_banner.show_message(self.t("Press “Split PDF” to run the selected algorithm."), "neutral")

        self.file_label.setText(document.path.name)
        self.file_label.setStyleSheet(f"color: {theme.TEXT}; font-weight: 600;")
        self.size_chip.setText(format_bytes(document.size_bytes))
        self.pages_chip.setText(f"{document.page_count} 页" if self.chinese else format_count(document.page_count, "page"))
        self.size_chip.show()
        self.pages_chip.show()

        self.status_label.setText(self.t("Ready to split."))

    @staticmethod
    def _suggest_limit(total_bytes: int) -> int:
        target = max(total_bytes / 4.0, 64 * 1024)
        step = 0.05 * BYTES_PER_MB
        rounded = round(target / step) * step
        return int(max(rounded, 0.05 * BYTES_PER_MB))

    def _on_choose_output(self) -> None:
        start = self.output_edit.text().strip() or self._last_dir
        folder = QFileDialog.getExistingDirectory(self, self.t("Choose an output folder"), start)
        if folder:
            self.output_edit.setText(folder)

    # --------------------------------------------------------------- running
    def _output_root(self) -> Path:
        folder_text = self.output_edit.text().strip()
        if not folder_text:
            raise InvalidParameterError("Please choose an output folder.")
        return Path(folder_text)

    def _run_directory(self, root: Path, prefix: str) -> Path:
        stamp = time.strftime("%Y%m%d-%H%M%S")
        return root / f"{prefix}_{stamp}"

    def _on_run_clicked(self) -> None:
        if self.document is None or self._busy:
            return
        strategy = STRATEGY_CUSTOM if self._custom else self._current_strategy()
        fixed = strategy == STRATEGY_FIXED
        ranges = self.editor.values() if self._custom else ()
        if self._custom and not self.editor.valid():
            return
        limit = None if fixed or self._custom else self.size_input.value_bytes()
        try:
            folder = self._output_root()
            if limit is not None:
                validate_limit(limit)
            stem = self.document.path.stem
            if self.separate.isChecked():
                run_dir = new_folder(folder, stem + ("-拆分" if self.chinese else "-split"))
            else:
                run_dir = folder
        except InvalidParameterError as exc:
            QMessageBox.warning(self, self.t(exc.title), self._error(exc.message))
            return
        except OSError as exc:
            QMessageBox.warning(self, self.t("Cannot write output files"), str(exc))
            return
        options = SplitOptions(
            limit_bytes=limit, output_dir=run_dir,
            fixed_pages=self.pages_spin.value() if fixed else 10,
            use_source_name=True, ranges=ranges,
        )
        self._busy = True
        self._set_idle_state()
        total = self.document.page_count
        if self._custom:
            self.editor.stop_measuring()
            self.custom_result = None
            total = sum(b - a + 1 for a, b in ranges)
            setting = ", ".join(f"{a}–{b}" for a, b in ranges)
        else:
            self._last_job = "split"
            self.results_banner.show_message(self.t("Working…"), "neutral")
            setting = format_bytes(limit) if limit is not None else (
                f"每份 {options.fixed_pages} 页" if self.chinese else f"{format_count(options.fixed_pages, 'page')} per file"
            )
        self._on_split_progress(0, total)
        self.status_label.setText(self.t("Splitting…"))
        if self.chinese:
            self._log(f"{zh.ALGORITHMS[strategy]} · {setting} · 共 {total} 页 → {run_dir}")
        else:
            self._log(f"Run {strategy} · {setting} · {format_count(total, 'page')} → {run_dir}")

        worker = SplitWorker(self.document, options, strategy)
        worker.progressed.connect(self._on_split_progress)
        worker.completed.connect(self._on_split_finished)
        worker.failed.connect(self._on_split_failed)
        worker.finished.connect(worker.deleteLater)
        self._split_worker = worker
        worker.start()

    def _on_split_progress(self, done: int, total: int) -> None:
        # The last page signal means the files were written. Verification still runs.
        if done >= total:
            stage = "正在校验页面" if self.chinese else "Verifying pages"
        else:
            stage = "正在拆分" if self.chinese else "Splitting"
        count = self._page_progress(done, total)
        self._set_progress(f"{stage}  ·  {count}", min(99, done * 100 // max(1, total)))
        self.status_label.setText(stage + "…")

    def _on_split_finished(self, result: SplitResult) -> None:
        self._busy = False
        if result.strategy == STRATEGY_CUSTOM:
            self.custom_result = result
            self._show_custom_result()
            self._log(zh.summary(result) if self.chinese else result.summary_line())
            for part in result.parts:
                self._log(f"{part.path.name}  ·  {part.first_page}–{part.last_page}")
        else:
            self.result = result
            self._populate_result(result)
            self.tabs.setCurrentIndex(0)
        self._set_idle_state()

    def _show_custom_result(self):
        result = self.custom_result
        self.editor.refresh_sizes(result.parts)
        total = sum(p.page_count for p in result.parts)
        done = "拆分结束" if self.chinese else "Split finished"
        self._set_progress(f"{done}  ·  {self._page_progress(total, total)}", 100)
        text = zh.describe(result) if self.chinese else " ".join(result.messages)
        renamed = sum(p.path.name != part_name(result.document.path.stem, i)
                      for i, p in enumerate(result.parts, 1))
        if renamed:
            text += f" {renamed} 份已自动改名。" if self.chinese else f" {renamed} renamed."
        self.status_label.setText(text)
        self.status_label.setToolTip(str(result.output_dir))
        self.custom_open.setToolTip(str(result.output_dir))
        self.conflict_note.hide()

    def _on_split_failed(self, title: str, message: str) -> None:
        self._busy = False
        self._set_idle_state()
        if self._custom:
            self.editor.refresh_sizes()
        self.status_label.setText(self.t("Failed."))
        self._set_progress("处理失败" if self.chinese else "Task failed", self.progress.value())
        message = self._error(message)
        title = self.t(title)
        if not self._custom:
            self.results_banner.show_message(message, "danger")
        self._log((f"错误 · {message}" if self.chinese else f"ERROR: {message}"))
        QMessageBox.critical(self, title, message)

    def _populate_result(self, result: SplitResult) -> None:
        table = self.parts_table
        table.setRowCount(len(result.parts))
        has_limit = result.limit_bytes is not None
        for row, part in enumerate(result.parts):
            values = [
                part.path.name if part.path else (f"第 {part.index + 1} 份" if self.chinese else f"part {part.index + 1}"),
                (f"第 {part.page_label[3:]} 页" if self.chinese else part.page_label),
                format_bytes(part.size_bytes),
                format_bytes(result.limit_bytes) if has_limit else "—",
                f"{part.utilization:.0%}" if has_limit else "—",
                {True: self.t("OK"), False: self.t("OVER LIMIT"), None: self.t("Written")}[part.within_limit],
            ]
            for column, text in enumerate(values):
                item = QTableWidgetItem(text)
                if column == 5 and has_limit:
                    item.setForeground(
                        Qt.GlobalColor.darkGreen if part.within_limit else Qt.GlobalColor.darkRed
                    )
                table.setItem(row, column, item)

        self.stat_files.set_value(str(result.output_count), self.t("PDF files written"))
        if has_limit:
            compliant = result.output_count - result.oversize_count
            self.stat_compliance.set_value(
                f"{compliant}/{result.output_count}",
                (f"达标率 {result.compliance_rate:.0%}" if self.chinese else f"{result.compliance_rate:.0%} of the files"),
                theme.SUCCESS if result.oversize_count == 0 else theme.DANGER,
            )
        else:
            self.stat_compliance.set_value("—", self.t("Run uses a fixed page count"))
        self.stat_runtime.set_value(
            (f"{result.elapsed_seconds:.2f} 秒" if self.chinese else f"{result.elapsed_seconds:.2f} s"),
            (f"测量 {result.candidates_measured} 次" if self.chinese else format_count(result.candidates_measured, "size check")),
        )
        integrity = result.integrity
        if integrity is None:
            self.stat_integrity.set_value(self.t("n/a"), "")
        else:
            color = theme.SUCCESS if integrity.ok else theme.DANGER
            self.stat_integrity.set_value(
                self.t("Verified") if integrity.ok else self.t("Failed"),
                f"{integrity.actual_pages}/{integrity.expected_pages} 页 · {zh.METHODS[integrity.method]}"
                if self.chinese else f"{self._page_progress(integrity.actual_pages, integrity.expected_pages)} · {integrity.method}",
                color,
            )

        if result.valid:
            kind = "ok"
        elif result.oversize_count and result.oversize_count == result.output_count:
            kind = "danger"
        else:
            kind = "warn"
        messages = [zh.describe(result)] if self.chinese else result.messages
        self.results_banner.show_message(" ".join(messages), kind)

        self.status_label.setText(
            (f"已生成 {result.output_count} 份，耗时 {result.elapsed_seconds:.2f} 秒" if self.chinese else f"Created {format_count(result.output_count, 'file')} in {result.elapsed_seconds:.2f} s")
        )
        self._finish_progress()
        self._log(zh.summary(result) if self.chinese else result.summary_line())
        for message in messages:
            self._log(message)
        if result.output_dir:
            self._log((f"输出目录 · {result.output_dir}" if self.chinese else f"Output: {result.output_dir}"))

    # ------------------------------------------------------------ comparison
    def _on_run_comparison(self) -> None:
        if self.document is None or self._busy:
            return
        try:
            limit = self.comparison_size_input.value_bytes()
            validate_limit(limit)
            folder = self._output_root()
        except InvalidParameterError as exc:
            QMessageBox.warning(self, self.t(exc.title), self._error(exc.message))
            return

        stem = safe_stem(self.document.path.stem, "document")
        run_dir = self._run_directory(folder, f"{stem}_comparison")
        self._busy = True
        self._set_idle_state()
        self._last_job = "compare"
        self._on_compare_progress(STRATEGIES[0].key, 0, self.document.page_count)
        self.status_label.setText(self.t("Running all three algorithms…"))
        self._log((f"算法对比 · 评估上限 {format_bytes(limit)} → {run_dir}" if self.chinese else f"Comparison · evaluation size limit {format_bytes(limit)} → {run_dir}"))

        worker = CompareWorker(self.document, limit, run_dir, self.pages_spin.value())
        worker.progressed.connect(self._on_compare_progress)
        worker.completed.connect(self._on_compare_finished)
        worker.failed.connect(self._on_split_failed)
        worker.finished.connect(worker.deleteLater)
        self._compare_worker = worker
        worker.start()

    def _on_compare_progress(self, key: str, done: int, total: int) -> None:
        index = [s.key for s in STRATEGIES].index(key)
        steps = len(STRATEGIES)
        percent = (index * total + done) * 100 // max(1, total * steps)
        name = zh.ALGORITHMS[key] if self.chinese else STRATEGIES[index].label
        stage = "正在校验页面" if self.chinese else "Verifying pages"
        if done < total:
            stage = "正在对比" if self.chinese else "Comparing"
        count = self._page_progress(done, total)
        self._set_progress(f"{stage} {index + 1}/{steps}  ·  {count}", min(99, percent))
        self.status_label.setText(f"{stage} · {name}")

    def _on_compare_finished(self, results: list[SplitResult]) -> None:
        self._busy = False
        self.comparison = results
        self._populate_comparison(results)
        self._set_idle_state()

    def _populate_comparison(self, results: list[SplitResult]) -> None:
        table = self.compare_table
        table.setRowCount(len(results))
        not_comparable: list[str] = []
        for row, result in enumerate(results):
            pages = result.integrity.actual_pages if result.integrity else 0
            status_text = {
                "ok": self.t("Complete"),
                "oversize_parts": self.t("Over limit"),
                "unsplittable": self.t("Page too large"),
                "integrity_failed": self.t("Page check failed"),
                "error": self.t("Error"),
            }.get(result.status.value, result.status.value)
            if not result.comparable:
                not_comparable.append(result.strategy_label)
                status_text += " †"
            values = [
                zh.ALGORITHMS[result.strategy] if self.chinese else result.strategy_label,
                str(result.output_count),
                str(result.oversize_count),
                f"{result.compliance_rate:.0%}",
                f"{result.mean_utilization:.0%}",
                (f"{result.elapsed_seconds:.2f} 秒" if self.chinese else f"{result.elapsed_seconds:.2f} s"),
                f"{pages}/{result.document.page_count}",
                status_text,
            ]
            for column, text in enumerate(values):
                item = QTableWidgetItem(text)
                if column == 2 and result.oversize_count:
                    item.setForeground(Qt.GlobalColor.darkRed)
                if column == 7 and not result.comparable:
                    item.setForeground(Qt.GlobalColor.darkYellow)
                table.setItem(row, column, item)

        self.chart.update_results(results)
        limit = next((result.limit_bytes for result in results if result.limit_bytes), None)
        scored_at = f"Evaluation size limit used: {format_bytes(limit)}. " if limit else ""
        note = scored_at + COMPARISON_CRITERIA + " " + (
            "File counts are comparable only for runs that keep every page in order and "
            "stay within the limit."
        )
        if not_comparable:
            note += " Runs marked † are excluded from file-count comparisons."
        if self.chinese:
            note = (f"本次评估上限为 {format_bytes(limit)}。" if limit else "") + zh.CRITERIA
            if not_comparable:
                note += " 标有 † 的结果未通过大小或页面校验，不参与文件数比较。"
        self.compare_note.setText(note)

        self.status_label.setText(self.t("Comparison finished."))
        self._finish_progress(comparison=True)
        for result in results:
            self._log("算法对比 · " + zh.summary(result) if self.chinese else "COMPARE — " + result.summary_line())
        self.tabs.setCurrentIndex(1)

    # ---------------------------------------------------------------- export
    def _on_export_parts(self) -> None:
        if self.result is None:
            return
        default = str(Path.home() / f"{safe_stem(self.result.document.path.stem)}_split_parts.csv")
        path, _ = QFileDialog.getSaveFileName(self, self.t("Save split data as CSV"), default, self.t("CSV files (*.csv)"))
        if not path:
            return
        try:
            if self.chinese:
                zh.export_zh(path, [self.result])
            else:
                export_parts_csv(path, [self.result])
        except OSError as exc:
            QMessageBox.critical(self, self.t("Cannot write CSV"), str(exc))
            return
        self._log((f"已导出拆分明细 · {path}" if self.chinese else f"CSV written: {path}"))
        self.statusBar().showMessage((f"已保存到 {path}" if self.chinese else f"Saved {path}"), 6000)

    def _on_export_comparison(self) -> None:
        if not self.comparison:
            return
        default = str(Path.home() / f"{safe_stem(self.document.path.stem) if self.document else 'comparison'}_comparison.csv")
        path, _ = QFileDialog.getSaveFileName(self, self.t("Save comparison as CSV"), default, self.t("CSV files (*.csv)"))
        if not path:
            return
        try:
            if self.chinese:
                zh.export_zh(path, self.comparison, comparison=True)
            else:
                export_summary_csv(path, self.comparison)
        except OSError as exc:
            QMessageBox.critical(self, self.t("Cannot write CSV"), str(exc))
            return
        self._log((f"已导出算法对比 · {path}" if self.chinese else f"Comparison CSV written: {path}"))
        self.statusBar().showMessage((f"已保存到 {path}" if self.chinese else f"Saved {path}"), 6000)

    def _on_save_charts(self) -> None:
        if not self.comparison:
            return
        default = str(Path.home() / "comparison_charts.png")
        path, _ = QFileDialog.getSaveFileName(self, self.t("Save charts as PNG"), default, self.t("PNG images (*.png)"))
        if not path:
            return
        try:
            self.chart.save_png(path)
        except OSError as exc:
            QMessageBox.critical(self, self.t("Cannot write image"), str(exc))
            return
        self._log((f"已保存图表 · {path}" if self.chinese else f"Chart image written: {path}"))
        self.statusBar().showMessage((f"已保存到 {path}" if self.chinese else f"Saved {path}"), 6000)

    def _on_open_output(self) -> None:
        result = self.custom_result if self._custom else self.result
        if result is None or result.output_dir is None:
            return
        folder = Path(result.output_dir)
        if not folder.exists():
            QMessageBox.information(self, self.t("Folder missing"), (f"找不到文件夹 {folder}。" if self.chinese else f"{folder} no longer exists."))
            return
        try:
            os.startfile(str(folder))  # noqa: S606 - Windows shell integration
        except OSError as exc:
            QMessageBox.warning(self, self.t("Cannot open folder"), str(exc))

    # ---------------------------------------------------------------- events
    def closeEvent(self, event) -> None:  # noqa: N802 - Qt naming
        for worker in (self._split_worker, self._compare_worker):
            if worker is not None and isValid(worker) and worker.isRunning():
                event.ignore()
                self.statusBar().showMessage("请等待当前任务结束。" if self.chinese else "Wait for the current task to finish.", 4000)
                return
        self.preview.load(None)
        super().closeEvent(event)


def create_window() -> MainWindow:
    """Factory used by the screenshot tool and by tests."""
    window = MainWindow()
    window._on_strategy_changed()
    return window
