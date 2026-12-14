"""Automated tests for the splitting core.

Run with::

    python -m unittest discover -s tests -v
"""
from __future__ import annotations

import csv
import io
import tempfile
import unittest
from pathlib import Path

from _helpers import (  # noqa: E402  (path setup happens inside the helper)
    TempDirMixin,
    make_mixed_pdf,
    make_text_pdf,
    marker,
)

from pypdf import PdfReader, PdfWriter

from pdfsplit.core.builder import SegmentBuilder
from pdfsplit.core.comparison import run_comparison
from pdfsplit.core.document import PdfDocument
from pdfsplit.core.errors import (
    InvalidParameterError,
    PdfCorruptError,
    PdfEmptyError,
    PdfEncryptedError,
    PdfLoadError,
)
from pdfsplit.core.export import export_parts_csv, export_summary_csv, part_rows, summary_rows
from pdfsplit.core.models import SplitStatus, format_bytes
from pdfsplit.core.strategies import (
    STRATEGY_ADAPTIVE,
    STRATEGY_AVERAGE,
    STRATEGY_FIXED,
    PdfSplitter,
    SplitOptions,
    validate_limit,
)
from pdfsplit.core.verification import verify_parts


class TestDocumentLoading(TempDirMixin, unittest.TestCase):
    def test_missing_file(self) -> None:
        with self.assertRaises(PdfLoadError):
            PdfDocument.open(self.tmp / "nope.pdf")

    def test_wrong_extension(self) -> None:
        path = self.tmp / "notes.txt"
        path.write_text("hello", encoding="utf-8")
        with self.assertRaises(PdfLoadError):
            PdfDocument.open(path)

    def test_empty_file(self) -> None:
        path = self.tmp / "empty.pdf"
        path.write_bytes(b"")
        with self.assertRaises(PdfEmptyError):
            PdfDocument.open(path)

    def test_corrupt_file(self) -> None:
        path = self.tmp / "broken.pdf"
        path.write_bytes(b"%PDF-1.5\nthis is not really a pdf body" * 20)
        with self.assertRaises(PdfCorruptError):
            PdfDocument.open(path)

    def test_encrypted_file(self) -> None:
        plain = make_text_pdf(self.tmp / "plain.pdf", pages=3)
        writer = PdfWriter()
        writer.append(str(plain))
        writer.encrypt("a-password")
        path = self.tmp / "secret.pdf"
        with path.open("wb") as handle:
            writer.write(handle)
        with self.assertRaises(PdfEncryptedError):
            PdfDocument.open(path)

    def test_open_valid_document(self) -> None:
        path = make_text_pdf(self.tmp / "valid.pdf", pages=5, doc="valid")
        document = PdfDocument.open(path)
        self.assertEqual(document.page_count, 5)
        self.assertEqual(document.size_bytes, path.stat().st_size)
        method, ids = document.page_identities()
        self.assertEqual(method, "marker")
        self.assertEqual(ids, [marker("valid", page) for page in range(1, 6)])


class TestParameterValidation(unittest.TestCase):
    def test_limit_too_small(self) -> None:
        with self.assertRaises(InvalidParameterError):
            validate_limit(10)

    def test_limit_not_integer(self) -> None:
        with self.assertRaises(InvalidParameterError):
            validate_limit(1024.5)  # type: ignore[arg-type]

    def test_fixed_pages_must_be_positive(self) -> None:
        with self.assertRaises(InvalidParameterError):
            SplitOptions(limit_bytes=100_000, output_dir=Path("."), fixed_pages=0).validate()

    def test_unknown_strategy(self) -> None:
        with TempDirMixin.temporary_dir() as tmp:
            path = make_text_pdf(Path(tmp) / "x.pdf", pages=2)
            document = PdfDocument.open(path)
            options = SplitOptions(limit_bytes=50_000, output_dir=Path(tmp) / "out")
            with self.assertRaises(InvalidParameterError):
                PdfSplitter(document, options).run("does-not-exist")


class TestBuilder(TempDirMixin, unittest.TestCase):
    def test_draft_equals_fresh_render(self) -> None:
        path = make_mixed_pdf(self.tmp / "draft.pdf", pages=6, doc="draft")
        document = PdfDocument.open(path)
        builder = SegmentBuilder(document)
        draft = builder.new_draft(1)
        last = None
        for _ in range(3):
            last = draft.push_next()
        self.assertEqual(last, builder.render_range(1, 4))

    def test_rendered_bytes_are_a_valid_pdf(self) -> None:
        path = make_text_pdf(self.tmp / "render.pdf", pages=4, doc="render")
        document = PdfDocument.open(path)
        data = SegmentBuilder(document).render_range(1, 3)
        reader = PdfReader(io.BytesIO(data))
        self.assertEqual(len(reader.pages), 2)


class TestStrategies(TempDirMixin, unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.pdf = make_text_pdf(cls.tmp / "doc.pdf", pages=12, doc="doc")
        cls.document = PdfDocument.open(cls.pdf)

    def _options(self, name: str, limit: int | None, fixed_pages: int = 4) -> SplitOptions:
        return SplitOptions(
            limit_bytes=limit,
            output_dir=self.tmp / name,
            fixed_pages=fixed_pages,
            file_prefix="part",
        )

    def test_fixed_page_covers_every_page_once(self) -> None:
        result = PdfSplitter(self.document, self._options("fixed", None, fixed_pages=5)).run(
            STRATEGY_FIXED
        )
        self.assertEqual([p.page_count for p in result.parts], [5, 5, 2])
        self.assertEqual(result.parts[0].first_page, 1)
        self.assertEqual(result.parts[-1].last_page, 12)
        self.assertTrue(result.integrity.ok)
        self.assertEqual(result.status, SplitStatus.OK)
        self.assertIsNone(result.limit_bytes)
        self.assertTrue(all(part.within_limit is None for part in result.parts))

    def test_comparison_scores_fixed_page_without_changing_its_ranges(self) -> None:
        limit = 1024
        results = run_comparison(self.document, limit, self.tmp / "compare", fixed_pages=5)
        self.assertEqual(len(results), 3)
        self.assertTrue(all(result.limit_bytes == limit for result in results))
        self.assertTrue(all(result.integrity_ok for result in results))
        fixed = results[0]
        self.assertEqual(fixed.strategy, STRATEGY_FIXED)
        self.assertEqual([part.page_count for part in fixed.parts], [5, 5, 2])
        self.assertEqual(fixed.status, SplitStatus.OVERSIZE_PARTS)
        for result in results:
            expected = sum(part.size_bytes <= limit for part in result.parts) / len(result.parts)
            self.assertEqual(result.compliance_rate, expected)

    def test_average_estimate_formula(self) -> None:
        # pages per file = limit * pages / file_size
        limit = self.document.size_bytes // 3
        expected_pages = max(1, (limit * 12) // self.document.size_bytes)
        result = PdfSplitter(self.document, self._options("average", limit, fixed_pages=0)).run(
            STRATEGY_AVERAGE
        )
        self.assertEqual(result.parts[0].page_count, min(expected_pages, 12))
        covered = sum(p.page_count for p in result.parts)
        self.assertEqual(covered, 12)

    def test_adaptive_respects_the_limit(self) -> None:
        limit = 12_000
        result = PdfSplitter(self.document, self._options("adaptive", limit, fixed_pages=0)).run(
            STRATEGY_ADAPTIVE
        )
        self.assertEqual(result.status, SplitStatus.OK)
        for part in result.parts:
            self.assertLessEqual(part.size_bytes, limit)
            self.assertEqual(part.path.stat().st_size, part.size_bytes)
        covered = sum(p.page_count for p in result.parts)
        self.assertEqual(covered, 12)
        self.assertTrue(result.integrity.ok)

    def test_adaptive_keeps_order_and_identity(self) -> None:
        result = PdfSplitter(self.document, self._options("order", 9_000)).run(STRATEGY_ADAPTIVE)
        reader_pages = []
        for part in result.parts:
            reader_pages.extend(PdfReader(str(part.path)).pages)
        ids = [PdfReader(str(p.path)).pages[0].extract_text().split()[0] for p in result.parts]
        self.assertEqual(len(reader_pages), 12)
        self.assertEqual(ids[0], marker("doc", 1))
        self.assertTrue(result.integrity.identity_preserved)

    def test_adaptive_single_page_too_large_is_reported(self) -> None:
        pdf = make_mixed_pdf(self.tmp / "big.pdf", pages=6, big_page=3, doc="big")
        document = PdfDocument.open(pdf)
        limit = 60_000  # far below the size of page 3
        result = PdfSplitter(document, self._options("unsplittable", limit)).run(STRATEGY_ADAPTIVE)
        self.assertEqual(result.status, SplitStatus.UNSPLITTABLE)
        self.assertIn(3, result.unsplittable_pages)
        self.assertEqual(sum(p.page_count for p in result.parts), 6)  # nothing dropped
        self.assertFalse(result.valid)
        self.assertTrue(any("exceed the limit even when stored alone" in m for m in result.messages))

    def test_existing_files_are_never_overwritten(self) -> None:
        options = self._options("twice", 9_000, fixed_pages=2)
        first = PdfSplitter(self.document, options).run(STRATEGY_FIXED)
        second = PdfSplitter(self.document, options).run(STRATEGY_FIXED)
        first_names = {p.path.name for p in first.parts}
        second_names = {p.path.name for p in second.parts}
        self.assertTrue(first_names.isdisjoint(second_names))
        self.assertEqual(len(list(options.output_dir.glob("*.pdf"))), 12)


class TestVerification(TempDirMixin, unittest.TestCase):
    def test_missing_part_is_detected(self) -> None:
        pdf = make_text_pdf(self.tmp / "v.pdf", pages=6, doc="v")
        document = PdfDocument.open(pdf)
        result = PdfSplitter(
            document, SplitOptions(limit_bytes=8_000, output_dir=self.tmp / "vout", fixed_pages=2)
        ).run(STRATEGY_FIXED)
        method, ids = document.page_identities()
        paths = [p.path for p in result.parts][:2]  # deliberately forget the last file
        report = verify_parts(paths, method, ids)
        self.assertFalse(report.ok)
        self.assertEqual(report.actual_pages, 4)
        self.assertFalse(report.page_count_ok)

    def test_swapped_parts_are_detected(self) -> None:
        pdf = make_text_pdf(self.tmp / "s.pdf", pages=6, doc="s")
        document = PdfDocument.open(pdf)
        result = PdfSplitter(
            document, SplitOptions(limit_bytes=8_000, output_dir=self.tmp / "sout", fixed_pages=2)
        ).run(STRATEGY_FIXED)
        method, ids = document.page_identities()
        paths = [p.path for p in result.parts]
        report = verify_parts([paths[1], paths[0], paths[2]], method, ids)
        self.assertFalse(report.order_preserved)


class TestExport(TempDirMixin, unittest.TestCase):
    def test_csv_export(self) -> None:
        pdf = make_text_pdf(self.tmp / "e.pdf", pages=6, doc="e")
        document = PdfDocument.open(pdf)
        result = PdfSplitter(
            document, SplitOptions(limit_bytes=9_000, output_dir=self.tmp / "eout", fixed_pages=3)
        ).run(STRATEGY_FIXED)
        parts_file = export_parts_csv(self.tmp / "parts.csv", [result])
        summary_file = export_summary_csv(self.tmp / "summary.csv", [result])
        with parts_file.open(encoding="utf-8-sig") as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual(len(rows), result.output_count)
        self.assertEqual(rows[0]["strategy"], STRATEGY_FIXED)
        with summary_file.open(encoding="utf-8-sig") as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual(rows[0]["output_files"], str(result.output_count))
        self.assertEqual(len(part_rows([result])), result.output_count)
        self.assertEqual(len(summary_rows([result])), 1)


class TestHelpers(unittest.TestCase):
    def test_format_bytes(self) -> None:
        self.assertEqual(format_bytes(512), "512 B")
        self.assertEqual(format_bytes(2048), "2.00 KB")
        self.assertEqual(format_bytes(5 * 1024 * 1024), "5.00 MB")


if __name__ == "__main__":
    unittest.main()
