"""Exercise the real desktop window with isolated language settings and generated PDFs."""
import os
import time
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from _helpers import TempDirMixin, make_text_pdf, make_mixed_pdf
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QFrame, QLabel
from pdfsplit import __version__
from pdfsplit import PdfSplitter, SplitOptions, STRATEGIES
from pdfsplit.gui.app import build_application
from pdfsplit.gui.main_window import MainWindow
from pdfsplit.gui import locale_text as zh


class LanguageTests(TempDirMixin, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.app = build_application([])

    def setUp(self):
        self.prefs = QSettings(str(self.tmp / (self._testMethodName + ".ini")), QSettings.IniFormat)
        fake = patch("pdfsplit.gui.main_window.QSettings", return_value=self.prefs)
        fake.start()
        self.addCleanup(fake.stop)
        self.window = MainWindow()
        self.addCleanup(self.window.close)
        self.addCleanup(self.window.deleteLater)
        self.window.show()
        self.app.processEvents()

    def run_task(self, button):
        button.click()
        self.assertFalse(self.window.language_combo.isEnabled())
        deadline = time.monotonic() + 20
        while self.window._busy and time.monotonic() < deadline:
            self.app.processEvents()
            time.sleep(0.005)
        self.assertFalse(self.window._busy)
        self.assertTrue(self.window.language_combo.isEnabled())
        self.app.processEvents()

    def test_language_setting(self):
        w = self.window
        self.assertEqual(w.run_button.text(), "拆分 PDF")
        self.assertEqual(w.strategy_combo.currentText(), "按大小拆分（逐页实测）")
        self.assertEqual(self.app.applicationVersion(), __version__)
        self.assertIn(__version__, w.windowTitle())
        w.language_combo.setCurrentIndex(1)
        self.assertEqual(w.run_button.text(), "Split PDF")
        self.assertEqual(w.strategy_combo.currentText(), "Split by size (measured)")
        other = MainWindow()
        self.assertEqual(other.language_combo.currentText(), "English")
        other.close()
        other.deleteLater()

    def test_header_and_english_layout(self):
        w = self.window
        w.resize(1080, 720)
        for index in (0, 1, 0):
            w.language_combo.setCurrentIndex(index)
            w.tabs.setCurrentIndex(1)
            self.app.processEvents()
            header = w.centralWidget().findChild(QFrame, "Header")
            self.assertTrue(header.isAncestorOf(w.language_combo))
            self.assertTrue(w.language_combo.isVisible())
            self.assertEqual(len(header.findChildren(QLabel)), 3)  # PDF, title and subtitle
            label = w.comparison_size_input.parentWidget().findChild(QLabel, "FieldLabel")
            self.assertGreaterEqual(label.width(), label.fontMetrics().horizontalAdvance(label.text()))

    def test_english_single_page_and_repeated_ranges(self):
        w = self.window
        w.language_combo.setCurrentIndex(1)
        self.assertTrue(w.load_document(make_text_pdf(self.tmp / "Reading.pdf", pages=1)))
        w.output_edit.setText(str(self.tmp / self._testMethodName))
        self.assertEqual(w.pages_chip.text(), "1 page")
        w.custom_button.click()
        self.assertEqual(w.editor.summary.text(), "1 file  ·  1 page")
        self.assertEqual(w.editor.rows[0].count.text(), "1 page")
        self.run_task(w.run_button)
        self.assertTrue(w.custom_result.valid)
        self.assertEqual(w.custom_result.output_dir.name, "Reading-split")
        self.assertEqual(w.progress_caption.text(), "Split finished  ·  1/1 page")
        self.assertEqual(w.status_label.text(), "Verified 1 selected page in 1 file.")
        w.editor.add_button.click()
        self.assertFalse(w.run_button.isEnabled())
        w.editor.rows[1].first.setText("1")
        w.editor.rows[1].last.setText("1")
        self.assertEqual(w.editor.summary.text(), "2 files  ·  2 pages")
        self.run_task(w.run_button)
        self.assertTrue(w.custom_result.valid)
        self.assertEqual(w.custom_result.integrity.actual_pages, 2)
        self.assertEqual(w.status_label.text(), "Verified 2 selected pages in 2 files.")
        w.language_combo.setCurrentIndex(0)
        self.assertEqual(w.editor.values(), ((1, 1), (1, 1)))
        self.assertEqual(w.progress_caption.text(), "拆分结束  ·  2/2 页")

    def test_switch_after_split_and_compare(self):
        w = self.window
        self.assertTrue(w.load_document(make_text_pdf(self.tmp / "课程资料.pdf", pages=15)))
        w.size_input.unit.setCurrentText("KB")
        w.size_input.spin.setValue(6)
        w.comparison_size_input.set_value_bytes(6 * 1024)
        w.pages_spin.setValue(5)
        self.run_task(w.run_button)
        self.assertTrue(w.result.valid)
        self.assertGreater(w.result.output_count, 1)
        self.assertEqual(w.parts_table.item(0, 5).text(), "达标")
        self.run_task(w.compare_button)
        self.assertEqual(len(w.comparison), 3)
        self.assertTrue(all(r.integrity_ok for r in w.comparison))
        self.assertEqual(w.compare_table.item(0, 0).text(), "固定页数")
        self.assertEqual(w.chart.figure.axes[0].get_ylabel(), "文件数")
        w.chart.save_png(self.tmp / "图表.png")
        self.assertGreater((self.tmp / "图表.png").stat().st_size, 1000)
        history = w.log_view.toPlainText()
        output = w.output_edit.text()
        result = w.result
        for index in (1, 0):
            w.language_combo.setCurrentIndex(index)
            self.app.processEvents()
            self.assertIs(w.result, result)
            self.assertEqual(w.output_edit.text(), output)
            self.assertEqual(w.size_input.value_bytes(), 6144)
            self.assertEqual(w.comparison_size_input.value_bytes(), 6144)
            self.assertEqual(w.pages_spin.value(), 5)
            self.assertEqual(w.tabs.currentIndex(), 1)
            self.assertEqual(w.log_view.toPlainText(), history)
            self.assertEqual(w.parts_table.item(0, 5).text(), "OK" if index else "达标")
            self.assertEqual(w.chart.figure.axes[0].get_ylabel(), "Files" if index else "文件数")

    def test_csv_and_fixed_pages(self):
        w = self.window
        w.load_document(make_text_pdf(self.tmp / "yes.pdf", pages=7))
        w.strategy_combo.setCurrentIndex(w.strategy_combo.findData("fixed"))
        w.pages_spin.setValue(3)
        self.run_task(w.run_button)
        self.assertEqual(w.parts_table.item(0, 5).text(), "已保存")
        self.assertEqual(w.result.output_count, 3)
        for comparison in (True, False):
            path = self.tmp / "导出.csv"
            zh.export_zh(path, [w.result], comparison=comparison)
            data = path.read_text(encoding="utf-8-sig")
            self.assertIn("算法,源文件", data)
            self.assertIn("固定页数,yes.pdf", data)
        w.language_combo.setCurrentIndex(1)
        with patch("pdfsplit.gui.main_window.QFileDialog.getSaveFileName", return_value=(str(path), "")):
            w._on_export_parts()
        self.assertIn("strategy,source_file", path.read_text(encoding="utf-8-sig"))

    def test_errors_and_oversize(self):
        w = self.window
        with patch("pdfsplit.gui.main_window.QMessageBox.critical") as message:
            self.assertFalse(w.load_document(self.tmp / "不存在.pdf"))
            self.assertIn("找不到文件", message.call_args.args[2])
        w.load_document(make_mixed_pdf(self.tmp / "图片.pdf", pages=2))
        w.size_input.set_value_bytes(8 * 1024)
        self.run_task(w.run_button)
        self.assertFalse(w.result.valid)
        self.assertIn("单独保存后仍超限", zh.describe(w.result))
        self.assertEqual(w.parts_table.item(w.result.output_count - 1, 5).text(), "超限")

    def test_page_progress_across_methods(self):
        w = self.window
        w.load_document(make_text_pdf(self.tmp / "进度.pdf", pages=12))
        for spec in STRATEGIES:
            with self.subTest(method=spec.key):
                events = []
                opts = SplitOptions(limit_bytes=8192, fixed_pages=7, output_dir=self.tmp / spec.key)
                PdfSplitter(w.document, opts, progress=lambda i, n: events.append((i, n))).run(spec.key)
                self.assertEqual(events, [(i, 12) for i in range(1, 13)])

    def test_progress_includes_verification(self):
        w = self.window
        w.load_document(make_text_pdf(self.tmp / "进度条.pdf", pages=12))
        self.assertEqual(w.percent_label.text(), "0%")
        history = []
        w.progress.valueChanged.connect(lambda value: history.append((value, w.progress_caption.text())))
        self.run_task(w.run_button)
        self.assertIn((50, "正在拆分  ·  6/12 页"), history)
        self.assertIn((99, "正在校验页面  ·  12/12 页"), history)
        self.assertEqual(w.percent_label.text(), "100%")
        history.clear()
        self.run_task(w.compare_button)
        self.assertIn((50, "正在对比 2/3  ·  6/12 页"), history)
        self.assertEqual(w.progress.value(), 100)
        self.assertEqual([v for v, _ in history], sorted(v for v, _ in history))

