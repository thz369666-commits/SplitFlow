"""The main window of the desktop application.

The window is a thin shell: it collects parameters, hands them to
``pdfsplit.core`` on a worker thread and renders the returned ``SplitResult``.
"""
from __future__ import annotations

import os
import time
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (
    QAbstractItemView,
    QAbstractSpinBox,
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
from ..core.models import BYTES_PER_KB, BYTES_PER_MB, SplitResult, format_bytes
from ..core.strategies import (
    STRATEGIES,
    STRATEGY_ADAPTIVE,
    STRATEGY_FIXED,
    PdfSplitter,  # noqa: F401 - re-exported for tests that monkeypatch it
    SplitOptions,
    safe_stem,
    validate_limit,
)
from . import theme
from .charts import ComparisonChart
from .widgets import Banner, Card, Chip, ElidedLabel, Separator, StatCard, titled_row
from .workers import CompareWorker, SplitWorker

APP_NAME = "SplitFlow"
COMPARISON_CRITERIA = (
    "Compliance is the share of each algorithm's files within the evaluation size limit. "
    "Fixed-page groups by Pages per file from Split settings. "
    "Average-size uses the limit to estimate page counts, and Adaptive greedy "
    "measures candidate PDFs against it."
)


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

        self.unit = QComboBox()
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
        self.setWindowTitle(APP_NAME)
        self.resize(1240, 840)
        self.setMinimumSize(1080, 720)

        self.document: PdfDocument | None = None
        self.result: SplitResult | None = None
        self.comparison: list[SplitResult] = []
        self._split_worker: SplitWorker | None = None
        self._compare_worker: CompareWorker | None = None
        self._busy = False
        self._last_dir = str(Path.home())

        self._build_ui()
        self._build_menu()
        self._on_strategy_changed()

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
        title = QLabel(APP_NAME)
        title.setObjectName("AppTitle")
        subtitle = QLabel("Split by page count or file size while keeping every page in order")
        subtitle.setObjectName("AppSubtitle")
        titles.addWidget(title)
        titles.addWidget(subtitle)

        layout.addWidget(badge)
        layout.addLayout(titles)
        layout.addStretch(1)

        hint = QLabel("Offline · no upload")
        hint.setStyleSheet(
            f"color: {theme.SUCCESS}; background: {theme.SUCCESS_SOFT}; border: 1px solid #BBF7D0;"
            "border-radius: 10px; padding: 3px 10px; font-size: 11px; font-weight: 600;"
        )
        layout.addWidget(hint)
        return header

    def _build_left_column(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setObjectName("LeftScroll")
        scroll.setWidgetResizable(True)
        scroll.setFixedWidth(372)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        container = QWidget()
        container.setObjectName("LeftBody")
        layout = QVBoxLayout(container)
        layout.setContentsMargins(0, 0, 4, 0)
        layout.setSpacing(12)

        # ---- source card
        source = Card("Source PDF")
        self.choose_button = QPushButton("Choose PDF file…")
        self.choose_button.clicked.connect(self._on_choose_file)
        self.file_label = ElidedLabel("No file loaded")
        self.file_label.setObjectName("FileName")
        self.file_label.setStyleSheet(f"color: {theme.TEXT_MUTED}; font-weight: 600;")
        chips = QHBoxLayout()
        chips.setSpacing(6)
        self.size_chip = Chip("—")
        self.pages_chip = Chip("—")
        self.size_chip.hide()
        self.pages_chip.hide()
        chips.addWidget(self.size_chip)
        chips.addWidget(self.pages_chip)
        chips.addStretch(1)
        source.add(self.choose_button)
        source.add(self.file_label)
        source.body().addLayout(chips)
        layout.addWidget(source)

        # ---- settings card
        settings = Card("Split settings")
        self.size_input = SizeInput(5.0)
        self.size_input.spin.valueChanged.connect(self._on_limit_changed)
        self.size_input.unit.currentTextChanged.connect(lambda _: self._on_limit_changed())
        settings.add(titled_row("Max file size", self.size_input))
        self.limit_hint = QLabel("")
        self.limit_hint.setObjectName("Hint")
        self.limit_hint.setWordWrap(True)
        settings.add(self.limit_hint)

        self.strategy_combo = QComboBox()
        for spec in STRATEGIES:
            self.strategy_combo.addItem(spec.label, spec.key)
        self.strategy_combo.setCurrentIndex(self.strategy_combo.findData(STRATEGY_ADAPTIVE))
        self.strategy_combo.setMinimumHeight(32)
        self.strategy_combo.currentIndexChanged.connect(self._on_strategy_changed)
        settings.add(titled_row("Algorithm", self.strategy_combo))

        self.strategy_hint = QLabel("")
        self.strategy_hint.setObjectName("Hint")
        self.strategy_hint.setWordWrap(True)
        settings.add(self.strategy_hint)

        self.pages_spin = QSpinBox()
        self.pages_spin.setRange(1, 5000)
        self.pages_spin.setValue(10)
        self.pages_spin.setMinimumHeight(32)
        self.pages_spin.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        settings.add(titled_row("Pages per file", self.pages_spin))
        self.pages_hint = QLabel("Used by the Fixed-page algorithm only.")
        self.pages_hint.setObjectName("Hint")
        settings.add(self.pages_hint)

        settings.add(Separator())

        folder_row = QWidget()
        folder_layout = QHBoxLayout(folder_row)
        folder_layout.setContentsMargins(0, 0, 0, 0)
        folder_layout.setSpacing(6)
        self.output_edit = QLineEdit()
        self.output_edit.setPlaceholderText("Output folder")
        self.output_edit.setMinimumHeight(32)
        self.browse_button = QPushButton("Browse")
        self.browse_button.setFixedWidth(78)
        self.browse_button.clicked.connect(self._on_choose_output)
        folder_layout.addWidget(self.output_edit, 1)
        folder_layout.addWidget(self.browse_button, 0)
        settings.add(titled_row("Output folder", folder_row))
        layout.addWidget(settings)

        # ---- run card
        run_card = Card("Run")
        self.run_button = QPushButton("Split PDF")
        self.run_button.setObjectName("Primary")
        self.run_button.setMinimumHeight(40)
        self.run_button.clicked.connect(self._on_run_clicked)
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setTextVisible(False)
        self.status_label = QLabel("Load a PDF to begin.")
        self.status_label.setObjectName("Hint")
        self.status_label.setWordWrap(True)
        run_card.add(self.run_button)
        run_card.add(self.progress)
        run_card.add(self.status_label)
        layout.addWidget(run_card)
        layout.addStretch(1)

        scroll.setWidget(container)
        return scroll

    def _build_right_column(self) -> QWidget:
        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_results_tab(), "Split result")
        self.tabs.addTab(self._build_comparison_tab(), "Algorithm comparison")
        self.tabs.addTab(self._build_log_tab(), "Activity log")
        return self.tabs

    def _build_results_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 10, 0, 0)
        layout.setSpacing(12)

        head = QHBoxLayout()
        title = QLabel("Files written by the selected algorithm")
        title.setObjectName("Hint")
        self.export_parts_button = QPushButton("Export CSV")
        self.export_parts_button.clicked.connect(self._on_export_parts)
        self.open_folder_button = QPushButton("Open output folder")
        self.open_folder_button.clicked.connect(self._on_open_output)
        head.addWidget(title)
        head.addStretch(1)
        head.addWidget(self.export_parts_button)
        head.addWidget(self.open_folder_button)
        layout.addLayout(head)

        stats = QHBoxLayout()
        stats.setSpacing(10)
        self.stat_files = StatCard("Output files")
        self.stat_compliance = StatCard("Files within limit")
        self.stat_runtime = StatCard("Runtime")
        self.stat_integrity = StatCard("Page integrity")
        for card in (self.stat_files, self.stat_compliance, self.stat_runtime, self.stat_integrity):
            stats.addWidget(card, 1)
        layout.addLayout(stats)

        self.parts_table = QTableWidget(0, 6)
        self.parts_table.setHorizontalHeaderLabels(
            ["File", "Pages", "Size", "Limit", "Usage", "Status"]
        )
        self._configure_table(self.parts_table)
        header = self.parts_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for column in range(1, 6):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)
        layout.addWidget(self.parts_table, 1)

        self.results_banner = Banner()
        self.results_banner.show_message(
            "Load a PDF, set the selected algorithm's parameter and press “Split PDF”.", "neutral"
        )
        layout.addWidget(self.results_banner)
        return page

    def _build_comparison_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 10, 0, 0)
        layout.setSpacing(12)

        head = QHBoxLayout()
        self.compare_button = QPushButton("Run comparison")
        self.compare_button.setObjectName("Primary")
        self.compare_button.clicked.connect(self._on_run_comparison)
        self.export_compare_button = QPushButton("Export CSV")
        self.export_compare_button.clicked.connect(self._on_export_comparison)
        self.save_chart_button = QPushButton("Save charts (PNG)")
        self.save_chart_button.clicked.connect(self._on_save_charts)
        self.comparison_size_input = SizeInput(5.0)
        head.addWidget(titled_row("Evaluation size limit", self.comparison_size_input))
        head.addStretch(1)
        head.addWidget(self.compare_button)
        head.addWidget(self.export_compare_button)
        head.addWidget(self.save_chart_button)
        layout.addLayout(head)

        self.compare_table = QTableWidget(0, 8)
        self.compare_table.setHorizontalHeaderLabels(
            ["Algorithm", "Files", "Over limit", "Compliance", "Mean limit use", "Runtime", "Pages", "Status"]
        )
        self._configure_table(self.compare_table)
        self.compare_table.verticalHeader().setDefaultSectionSize(34)
        header = self.compare_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        for column in range(1, 7):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(7, QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.compare_table)

        self.compare_note = QLabel(COMPARISON_CRITERIA)
        self.compare_note.setObjectName("Hint")
        self.compare_note.setWordWrap(True)
        layout.addWidget(self.compare_note)

        self.chart = ComparisonChart()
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
        file_menu = self.menuBar().addMenu("&File")
        open_action = QAction("&Open PDF…", self)
        open_action.setShortcut(QKeySequence.StandardKey.Open)
        open_action.triggered.connect(self._on_choose_file)
        file_menu.addAction(open_action)

        exit_action = QAction("E&xit", self)
        exit_action.setShortcut(QKeySequence.StandardKey.Quit)
        exit_action.triggered.connect(self.close)
        file_menu.addAction(exit_action)

        help_menu = self.menuBar().addMenu("&Help")
        about_action = QAction("&About", self)
        about_action.triggered.connect(self._on_about)
        help_menu.addAction(about_action)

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
        self.run_button.setEnabled(has_document and not self._busy)
        self.compare_button.setEnabled(has_document and not self._busy)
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
        self.strategy_hint.setText(spec.description)
        self._on_limit_changed()
        self._set_idle_state()

    def _on_limit_changed(self) -> None:
        if self._current_strategy() == STRATEGY_FIXED:
            self.limit_hint.setText("Fixed-page uses Pages per file.")
        elif self.document is not None:
            limit = self.size_input.value_bytes()
            avg = max(self.document.size_bytes / max(self.document.page_count, 1), 1)
            estimate = max(1, int(limit // avg))
            self.limit_hint.setText(
                f"{format_bytes(limit)} ≈ {estimate} average page(s) from this file "
                f"(mean page {format_bytes(avg)})"
            )
        else:
            self.limit_hint.setText("")

    def _on_about(self) -> None:
        QMessageBox.about(
            self,
            f"About {APP_NAME}",
            f"<b>{APP_NAME}</b> {__version__}<br><br>"
            "A local Windows tool that splits a PDF so that every output file stays under a "
            "size limit. The adaptive algorithm measures real PDF output instead of "
            "estimating sizes.<br><br>"
            "Built with Python, PySide6 and pypdf. No network access, no data leaves this "
            "computer.",
        )

    # ------------------------------------------------------------- file I/O
    def _on_choose_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Choose a PDF file", self._last_dir, "PDF files (*.pdf);;All files (*)"
        )
        if path:
            self._last_dir = str(Path(path).parent)
            self.load_document(path)

    def load_document(self, path: str | Path) -> bool:
        try:
            document = PdfDocument.open(path)
        except PdfLoadError as exc:
            QMessageBox.critical(self, exc.title, exc.message)
            self._log(f"Could not open {Path(path).name}: {exc.message}")
            return False

        self.document = document
        self.result = None
        self.comparison = []
        self.parts_table.setRowCount(0)
        self.compare_table.setRowCount(0)
        self.compare_note.setText(COMPARISON_CRITERIA)
        self.chart.update_results([])
        self.results_banner.show_message("Press “Split PDF” to run the selected algorithm.", "neutral")

        self.file_label.setText(document.path.name)
        self.file_label.setStyleSheet(f"color: {theme.TEXT}; font-weight: 600;")
        self.size_chip.setText(format_bytes(document.size_bytes))
        self.pages_chip.setText(f"{document.page_count} pages")
        self.size_chip.show()
        self.pages_chip.show()

        if not self.output_edit.text().strip():
            self.output_edit.setText(str(document.path.parent / "split_output"))

        suggested = self._suggest_limit(document.size_bytes)
        self.size_input.set_value_bytes(suggested)
        self.comparison_size_input.set_value_bytes(suggested)

        self.status_label.setText("Ready to split.")
        self.progress.setValue(0)
        self._log(
            f"Loaded {document.path.name} · {format_bytes(document.size_bytes)} · "
            f"{document.page_count} pages · suggested limit {format_bytes(suggested)}"
        )
        self._on_strategy_changed()
        return True

    @staticmethod
    def _suggest_limit(total_bytes: int) -> int:
        target = max(total_bytes / 4.0, 64 * 1024)
        step = 0.05 * BYTES_PER_MB
        rounded = round(target / step) * step
        return int(max(rounded, 0.05 * BYTES_PER_MB))

    def _on_choose_output(self) -> None:
        start = self.output_edit.text().strip() or self._last_dir
        folder = QFileDialog.getExistingDirectory(self, "Choose an output folder", start)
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
        strategy = self._current_strategy()
        fixed = strategy == STRATEGY_FIXED
        limit = None if fixed else self.size_input.value_bytes()
        try:
            folder = self._output_root()
            if not fixed:
                validate_limit(limit)
        except InvalidParameterError as exc:
            QMessageBox.warning(self, exc.title, exc.message)
            return

        stem = safe_stem(self.document.path.stem, "document")
        run_dir = self._run_directory(folder, f"{stem}_{strategy}")
        options = SplitOptions(
            limit_bytes=limit,
            output_dir=run_dir,
            fixed_pages=self.pages_spin.value() if fixed else 10,
            file_prefix=f"{stem}_part",
        )

        self._busy = True
        self._set_idle_state()
        self.progress.setRange(0, self.document.page_count)
        self.progress.setValue(0)
        self.status_label.setText("Splitting…")
        self.results_banner.show_message("Working…", "neutral")
        setting = (
            f"size limit {format_bytes(limit)}" if limit is not None
            else f"{options.fixed_pages} pages per file"
        )
        self._log(f"Run {strategy} · {setting} · {self.document.page_count} pages → {run_dir}")

        worker = SplitWorker(self.document, options, strategy)
        worker.progressed.connect(self._on_split_progress)
        worker.completed.connect(self._on_split_finished)
        worker.failed.connect(self._on_split_failed)
        worker.finished.connect(worker.deleteLater)
        self._split_worker = worker
        worker.start()

    def _on_split_progress(self, done: int, total: int) -> None:
        self.progress.setRange(0, max(total, 1))
        self.progress.setValue(done)
        self.status_label.setText(f"Splitting page {done} of {total}…")

    def _on_split_finished(self, result: SplitResult) -> None:
        self._busy = False
        self.result = result
        self._populate_result(result)
        self._set_idle_state()

    def _on_split_failed(self, title: str, message: str) -> None:
        self._busy = False
        self._set_idle_state()
        self.status_label.setText("Failed.")
        self.results_banner.show_message(message, "danger")
        self._log(f"ERROR: {message}")
        QMessageBox.critical(self, title, message)

    def _populate_result(self, result: SplitResult) -> None:
        table = self.parts_table
        table.setRowCount(len(result.parts))
        has_limit = result.limit_bytes is not None
        for row, part in enumerate(result.parts):
            values = [
                part.path.name if part.path else f"part {part.index + 1}",
                part.page_label,
                format_bytes(part.size_bytes),
                format_bytes(result.limit_bytes) if has_limit else "—",
                f"{part.utilization:.0%}" if has_limit else "—",
                {True: "OK", False: "OVER LIMIT", None: "Written"}[part.within_limit],
            ]
            for column, text in enumerate(values):
                item = QTableWidgetItem(text)
                if column == 5 and has_limit:
                    item.setForeground(
                        Qt.GlobalColor.darkGreen if part.within_limit else Qt.GlobalColor.darkRed
                    )
                table.setItem(row, column, item)

        self.stat_files.set_value(str(result.output_count), "PDF files written")
        if has_limit:
            compliant = result.output_count - result.oversize_count
            self.stat_compliance.set_value(
                f"{compliant}/{result.output_count}",
                f"{result.compliance_rate:.0%} of the files",
                theme.SUCCESS if result.oversize_count == 0 else theme.DANGER,
            )
        else:
            self.stat_compliance.set_value("—", "Run uses a fixed page count")
        self.stat_runtime.set_value(
            f"{result.elapsed_seconds:.2f} s",
            f"{result.candidates_measured} candidate serialisations",
        )
        integrity = result.integrity
        if integrity is None:
            self.stat_integrity.set_value("n/a", "")
        else:
            color = theme.SUCCESS if integrity.ok else theme.DANGER
            self.stat_integrity.set_value(
                "Verified" if integrity.ok else "Failed",
                f"{integrity.actual_pages}/{integrity.expected_pages} pages · {integrity.method}",
                color,
            )

        if result.valid:
            kind = "ok"
        elif result.oversize_count and result.oversize_count == result.output_count:
            kind = "danger"
        else:
            kind = "warn"
        self.results_banner.show_message(" ".join(result.messages), kind)

        self.status_label.setText(
            f"Done: {result.output_count} file(s) in {result.elapsed_seconds:.2f} s"
        )
        self.progress.setValue(self.progress.maximum())
        self._log(result.summary_line())
        for message in result.messages:
            self._log(message)
        if result.output_dir:
            self._log(f"Output: {result.output_dir}")

    # ------------------------------------------------------------ comparison
    def _on_run_comparison(self) -> None:
        if self.document is None or self._busy:
            return
        try:
            limit = self.comparison_size_input.value_bytes()
            validate_limit(limit)
            folder = self._output_root()
        except InvalidParameterError as exc:
            QMessageBox.warning(self, exc.title, exc.message)
            return

        stem = safe_stem(self.document.path.stem, "document")
        run_dir = self._run_directory(folder, f"{stem}_comparison")
        self._busy = True
        self._set_idle_state()
        self.progress.setRange(0, self.document.page_count * len(STRATEGIES))
        self.progress.setValue(0)
        self.status_label.setText("Running all three algorithms…")
        self._log(f"Comparison · evaluation size limit {format_bytes(limit)} → {run_dir}")

        worker = CompareWorker(self.document, limit, run_dir, self.pages_spin.value())
        worker.progressed.connect(self._on_compare_progress)
        worker.completed.connect(self._on_compare_finished)
        worker.failed.connect(self._on_split_failed)
        worker.finished.connect(worker.deleteLater)
        self._compare_worker = worker
        worker.start()

    def _on_compare_progress(self, key: str, done: int, total: int) -> None:
        total_pages = self.document.page_count if self.document else total
        offset = [s.key for s in STRATEGIES].index(key) * total_pages
        self.progress.setRange(0, total_pages * len(STRATEGIES))
        self.progress.setValue(offset + done)
        self.status_label.setText(f"{key}: page {done} of {total}")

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
                "ok": "Complete",
                "oversize_parts": "Over limit",
                "unsplittable": "Page too large",
                "integrity_failed": "Page check failed",
                "error": "Error",
            }.get(result.status.value, result.status.value)
            if not result.comparable:
                not_comparable.append(result.strategy_label)
                status_text += " †"
            values = [
                result.strategy_label,
                str(result.output_count),
                str(result.oversize_count),
                f"{result.compliance_rate:.0%}",
                f"{result.mean_utilization:.0%}",
                f"{result.elapsed_seconds:.2f} s",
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
        self.compare_note.setText(note)

        self.status_label.setText("Comparison finished.")
        self.progress.setValue(self.progress.maximum())
        for result in results:
            self._log("COMPARE — " + result.summary_line())
        self.tabs.setCurrentIndex(1)

    # ---------------------------------------------------------------- export
    def _on_export_parts(self) -> None:
        if self.result is None:
            return
        default = str(Path.home() / f"{safe_stem(self.result.document.path.stem)}_split_parts.csv")
        path, _ = QFileDialog.getSaveFileName(self, "Save split data as CSV", default, "CSV files (*.csv)")
        if not path:
            return
        try:
            export_parts_csv(path, [self.result])
        except OSError as exc:
            QMessageBox.critical(self, "Cannot write CSV", str(exc))
            return
        self._log(f"CSV written: {path}")
        self.statusBar().showMessage(f"Saved {path}", 6000)

    def _on_export_comparison(self) -> None:
        if not self.comparison:
            return
        default = str(Path.home() / f"{safe_stem(self.document.path.stem) if self.document else 'comparison'}_comparison.csv")
        path, _ = QFileDialog.getSaveFileName(self, "Save comparison as CSV", default, "CSV files (*.csv)")
        if not path:
            return
        try:
            export_summary_csv(path, self.comparison)
        except OSError as exc:
            QMessageBox.critical(self, "Cannot write CSV", str(exc))
            return
        self._log(f"Comparison CSV written: {path}")
        self.statusBar().showMessage(f"Saved {path}", 6000)

    def _on_save_charts(self) -> None:
        if not self.comparison:
            return
        default = str(Path.home() / "comparison_charts.png")
        path, _ = QFileDialog.getSaveFileName(self, "Save charts as PNG", default, "PNG images (*.png)")
        if not path:
            return
        try:
            self.chart.save_png(path)
        except OSError as exc:
            QMessageBox.critical(self, "Cannot write image", str(exc))
            return
        self._log(f"Chart image written: {path}")
        self.statusBar().showMessage(f"Saved {path}", 6000)

    def _on_open_output(self) -> None:
        if self.result is None or self.result.output_dir is None:
            return
        folder = Path(self.result.output_dir)
        if not folder.exists():
            QMessageBox.information(self, "Folder missing", f"{folder} no longer exists.")
            return
        try:
            os.startfile(str(folder))  # noqa: S606 - Windows shell integration
        except OSError as exc:
            QMessageBox.warning(self, "Cannot open folder", str(exc))

    # ---------------------------------------------------------------- events
    def closeEvent(self, event) -> None:  # noqa: N802 - Qt naming
        for worker in (self._split_worker, self._compare_worker):
            if worker is not None and isValid(worker) and worker.isRunning():
                worker.requestInterruption()
                worker.wait(3000)
        super().closeEvent(event)


def create_window() -> MainWindow:
    """Factory used by the screenshot tool and by tests."""
    window = MainWindow()
    window._on_strategy_changed()
    return window
