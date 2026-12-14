"""Custom page selection, real preview navigation and safe output handling."""
import os
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from _helpers import TempDirMixin, make_text_pdf, make_mixed_pdf
from PySide6.QtCore import QSettings
from PySide6.QtTest import QTest
from pdfsplit import PdfDocument, PdfSplitter, SplitOptions, InvalidParameterError
from pdfsplit.core.output import new_folder, write_unique
from pdfsplit.core.models import format_bytes
from pdfsplit.gui.app import build_application
from pdfsplit.gui.main_window import MainWindow


class CustomCore(TempDirMixin, unittest.TestCase):
    def setUp(self):
        self.doc = PdfDocument.open(make_text_pdf(self.tmp / "阅读 报告（样本）.pdf", pages=12))

    def test_overlap_omissions_order_and_progress(self):
        progress = []
        options = SplitOptions(None, self.tmp / "out", ranges=((8, 8), (1, 5), (3, 8), (1, 5)))
        r = PdfSplitter(self.doc, options, progress=lambda n, t: progress.append((n, t))).run("custom")
        self.assertEqual(progress, [(i, 17) for i in range(1, 18)])
        self.assertTrue(r.valid)
        self.assertEqual(r.integrity.actual_pages, 17)
        expected = self.doc.page_identities()[1]
        for i, (part, (a, b)) in enumerate(zip(r.parts, options.ranges), 1):
            self.assertEqual(part.path.name, f"阅读 报告（样本）-part{i:02d}.pdf")
            self.assertEqual(PdfDocument.open(part.path).page_identities()[1], expected[a-1:b])

    def test_invalid_before_any_write(self):
        target = self.tmp / "invalid"
        for ranges in ((), ((0, 5),), ((2, 1),), ((1, 5), (10, 13))):
            with self.assertRaises(InvalidParameterError):
                PdfSplitter(self.doc, SplitOptions(None, target, ranges=ranges)).run("custom")
            self.assertFalse(target.exists())

    def test_concurrent_creation_does_not_replace(self):
        path = self.tmp / "already.pdf"
        path.write_bytes(b"keep")
        data = [str(i).encode() for i in range(8)]
        with ThreadPoolExecutor(4) as pool:
            paths = list(pool.map(lambda d: write_unique(path, d), data))
        self.assertEqual(len(set(paths)), len(data))
        self.assertEqual(path.read_bytes(), b"keep")
        self.assertEqual([p.read_bytes() for p in paths], data)
        self.assertEqual(new_folder(self.tmp, "file.v1").name, "file.v1")
        self.assertEqual(new_folder(self.tmp, "file.v1").name, "file.v1 (2)")


class CustomWindow(TempDirMixin, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.app = build_application([])

    def setUp(self):
        settings = QSettings(str(self.tmp / (self._testMethodName + ".ini")), QSettings.IniFormat)
        with patch("pdfsplit.gui.main_window.QSettings", return_value=settings):
            self.w = MainWindow()
        self.w.show()
        self.addCleanup(self.w.deleteLater)
        self.addCleanup(self.w.close)
        self.app.processEvents()
        self.source = make_text_pdf(self.tmp / "示例.pdf", pages=12)
        self.assertTrue(self.w.load_document(self.source))
        self.w.output_edit.setText(str(self.tmp / self._testMethodName))

    def wait_for(self, predicate):
        deadline = time.monotonic() + 15
        while not predicate() and time.monotonic() < deadline:
            self.app.processEvents()
            time.sleep(.01)
        self.app.processEvents()
        self.assertTrue(predicate())

    def run_job(self):
        w = self.w
        self.assertTrue(w.run_button.isEnabled())
        w.run_button.click()
        self.assertTrue(w._busy)
        self.assertFalse(w.custom_button.isEnabled())
        self.wait_for(lambda: not w._busy)
        self.assertEqual(w.progress.value(), 100)

    def test_custom_output_and_collisions(self):
        w = self.w
        before = self.source.read_bytes()
        w.custom_button.click()
        self.assertEqual(w.editor.values(), ((1,12),))
        w.editor.rows[0].last.setText("5")
        w.editor.add_button.click()
        self.assertEqual(w.editor.values(), ((1,5),(6,12)))
        w.editor.rows[1].first.setText("3")
        w.editor.rows[1].last.setText("8")
        self.run_job()
        r = w.custom_result
        self.assertTrue(r.valid)
        self.assertEqual(r.output_dir.name, "示例-拆分")
        self.assertIn("11/11", w.progress_caption.text())
        self.run_job()
        self.assertEqual(w.custom_result.output_dir.name, "示例-拆分 (2)")
        w.separate.setChecked(False)
        target = self.tmp / self._testMethodName / "示例-part01.pdf"
        target.write_bytes(b"old")
        w._collision_hint()
        self.assertIn("重名", w.conflict_note.text())
        self.run_job()
        self.assertEqual(target.read_bytes(), b"old")
        self.assertEqual(w.custom_result.parts[0].path.name, "示例-part01 (2).pdf")
        self.assertEqual(w.custom_result.parts[1].path.name, "示例-part02.pdf")
        self.assertEqual(self.source.read_bytes(), before)
        self.assertTrue(w.custom_open.isVisible())
        w.auto_button.click()
        w.strategy_combo.setCurrentIndex(w.strategy_combo.findData("fixed"))
        w.pages_spin.setValue(6)
        self.run_job()
        self.assertTrue(w.result.valid)
        self.assertEqual(w.result.parts[0].path.name, "示例-part01 (3).pdf")
        self.assertEqual(target.read_bytes(), b"old")

    def test_custom_sizes_match_exports_and_edits(self):
        w = self.w
        w.load_document(make_mixed_pdf(self.tmp / "图文.pdf", pages=6))
        w.custom_button.click()
        editor = w.editor
        editor.rows[0].last.setText("1")
        editor.add_button.click()
        editor.rows[1].last.setText("2")
        editor.add_button.click()
        editor.rows[2].first.setText("1")
        editor.rows[2].last.setText("1")
        self.wait_for(lambda: all(r.size_bytes for r in editor.rows))
        first, second, third = editor.rows
        self.assertGreater(second.size_bytes, first.size_bytes)
        self.assertEqual(first.size_bytes, third.size_bytes)
        first.last.clear()
        self.assertIsNone(first.size_bytes)
        self.assertEqual(first.size_label.text(), "—")
        first.last.setText("4")
        first.last.setText("3")
        self.wait_for(lambda: first.size_bytes is not None)
        sizes = [row.size_bytes for row in editor.rows]
        self.assertGreater(sizes[0], sizes[1])
        self.assertFalse((self.tmp / self._testMethodName).exists())
        for row, size in zip(editor.rows, sizes):
            self.assertEqual(row.size_label.text(), format_bytes(size))
            self.assertEqual(row.size_label.toolTip(), f"{size:,} 字节")
        self.run_job()
        self.assertEqual(sizes, [p.path.stat().st_size for p in w.custom_result.parts])
        w.language_combo.setCurrentIndex(1)
        self.app.processEvents()
        self.assertEqual(sizes, [row.size_bytes for row in w.editor.rows])
        self.assertEqual(w.editor.rows[0].size_label.toolTip(), f"{sizes[0]:,} bytes")

    def test_sizes_use_current_document_and_ignore_late_results(self):
        w = self.w
        w.language_combo.setCurrentIndex(1)
        w.custom_button.click()
        w.editor.rows[0].last.setText("2")
        self.wait_for(lambda: w.editor.rows[0].size_bytes is not None)
        token = w.editor._cancel
        old_size = w.editor.rows[0].size_bytes
        w.load_document(make_mixed_pdf(self.tmp / "images.pdf", pages=2))
        row = w.editor.rows[0]
        self.assertIsNone(row.size_bytes)
        self.assertEqual(row.size_label.text(), "Calculating…")
        self.wait_for(lambda: row.size_bytes is not None)
        self.assertGreater(row.size_bytes, old_size)
        w.editor._measured(token, (1, 2), old_size)
        self.assertGreater(row.size_bytes, old_size)
        w.editor.add_button.click()
        row.remove.click()
        row = w.editor.rows[0]
        row.first.setText("2")
        row.last.setText("2")
        w.auto_button.click()
        w.custom_button.click()
        self.wait_for(lambda: row.size_bytes is not None)
        measured = row.size_bytes
        self.run_job()
        self.assertEqual(measured, w.custom_result.parts[0].path.stat().st_size)

    def test_modes_and_language_preserve_edits(self):
        w = self.w
        w.size_input.spin.setValue(4.75)
        w.pages_spin.setValue(4)
        w.custom_button.click()
        self.assertFalse(w.tabs.isVisible())
        self.assertTrue(w.preview.isVisible())
        w.editor.rows[0].last.setText("4")
        w.editor.add_button.click()
        w.editor.rows[1].first.setText("2")
        w.separate.setChecked(False)
        w.preview.view.jump(6)
        w.auto_button.click()
        self.assertTrue(w.tabs.isVisible())
        self.assertEqual(w.size_input.spin.value(), 4.75)
        self.assertEqual(w.pages_spin.value(), 4)
        w.custom_button.click()
        w.language_combo.setCurrentIndex(1)
        self.app.processEvents()
        self.assertEqual(w.custom_button.text(), "Custom split")
        self.assertTrue(w.custom_button.isChecked())
        self.assertEqual(w.editor.values(), ((1,4),(2,12)))
        self.assertFalse(w.separate.isChecked())
        self.assertEqual(w.preview.page.value(), 6)
        w.editor.rows[0].remove.click()
        self.assertEqual(w.editor.values(), ((2,12),))
        self.assertEqual(w.editor.rows[0].name.full_text(), "示例-part01.pdf")

    def test_empty_or_invalid_range_disables_run(self):
        w = self.w
        w.custom_button.click()
        w.editor.add_button.click()
        self.assertFalse(w.run_button.isEnabled())
        row = w.editor.rows[1]
        for a,b in ((10,5),(1,13),(0,3)):
            row.first.setText(str(a))
            row.last.setText(str(b))
            self.assertFalse(w.run_button.isEnabled())
        row.first.setText("4")
        row.last.setText("4")
        self.assertTrue(w.run_button.isEnabled())
        w.editor.rows[0].remove.click()
        self.run_job()
        self.assertEqual(w.custom_result.integrity.actual_pages, 1)

    def test_preview_scroll_jump_and_replace(self):
        w = self.w
        w.custom_button.click()
        view = w.preview.view
        self.wait_for(lambda: view.cache.get(0) is not None)
        self.assertFalse(view.cache[0].isNull())
        view.verticalScrollBar().setValue(view.tops[4] - 18)
        self.assertEqual(w.preview.page.value(), 5)
        w.preview.next.click()
        self.assertEqual(view.current, 6)
        w.preview.previous.click()
        self.assertEqual(view.current, 5)
        field = w.editor.rows[0].last
        field.setFocus()
        field.selectAll()
        QTest.keyClicks(field, "9")
        self.wait_for(lambda: view.cache.get(8) is not None)
        self.assertEqual(view.current, 9)
        w.preview.page.setValue(11)
        self.assertEqual(view.current, 11)
        w.load_document(make_mixed_pdf(self.tmp / "新文件.pdf", pages=3))
        self.wait_for(lambda: view.cache.get(0) is not None)
        self.assertEqual(w.editor.values(), ((1,3),))
        self.assertEqual(view.current, 1)
        self.assertEqual(len(view.rects), 3)
        self.assertTrue(all(i < 3 for i in view.cache))

