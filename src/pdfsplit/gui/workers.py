"""Background workers: the GUI thread never runs a split itself."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QThread, Signal

from ..core.comparison import run_comparison
from ..core.document import PdfDocument
from ..core.errors import PdfSplitError
from ..core.models import SplitResult
from ..core.strategies import PdfSplitter, SplitOptions


class SplitWorker(QThread):
    progressed = Signal(int, int)          # pages done, pages total
    completed = Signal(object)             # SplitResult
    failed = Signal(str, str)              # title, message

    def __init__(self, document: PdfDocument, options: SplitOptions, strategy: str) -> None:
        super().__init__()
        self._document = document
        self._options = options
        self._strategy = strategy

    def run(self) -> None:  # noqa: D102 - QThread entry point
        try:
            splitter = PdfSplitter(
                self._document,
                self._options,
                progress=lambda done, total: self.progressed.emit(done, total),
            )
            self.completed.emit(splitter.run(self._strategy))
        except PdfSplitError as exc:
            self.failed.emit(exc.title, exc.message)
        except Exception as exc:  # noqa: BLE001 - never let a worker crash the app
            self.failed.emit("Unexpected error", f"{type(exc).__name__}: {exc}")


class CompareWorker(QThread):
    progressed = Signal(str, int, int)     # strategy key, pages done, pages total
    completed = Signal(object)             # list[SplitResult]
    failed = Signal(str, str)

    def __init__(
        self,
        document: PdfDocument,
        limit_bytes: int,
        base_dir: Path,
        fixed_pages: int,
    ) -> None:
        super().__init__()
        self._document = document
        self._limit = limit_bytes
        self._base_dir = base_dir
        self._fixed_pages = fixed_pages

    def run(self) -> None:  # noqa: D102 - QThread entry point
        try:
            results = run_comparison(
                self._document,
                self._limit,
                self._base_dir,
                fixed_pages=self._fixed_pages,
                progress=lambda key, done, total: self.progressed.emit(key, done, total),
            )
            self.completed.emit(results)
        except PdfSplitError as exc:
            self.failed.emit(exc.title, exc.message)
        except Exception as exc:  # noqa: BLE001
            self.failed.emit("Unexpected error", f"{type(exc).__name__}: {exc}")
