"""Running several strategies on the same file and size limit."""
from __future__ import annotations

import time
from pathlib import Path
from typing import Callable

from .document import PdfDocument
from .errors import PdfSplitError
from .models import SplitResult, SplitStatus
from .strategies import STRATEGIES, PdfSplitter, SplitOptions, get_strategy

ComparisonProgress = Callable[[str, int, int], None]


def empty_failure(document: PdfDocument, strategy_key: str, message: str) -> SplitResult:
    """A result object that carries an error instead of files."""
    spec = get_strategy(strategy_key)
    return SplitResult(
        document=document.info,
        strategy=spec.key,
        strategy_label=spec.label,
        limit_bytes=0,
        parts=[],
        elapsed_seconds=0.0,
        status=SplitStatus.ERROR,
        messages=[message],
    )


def run_comparison(
    document: PdfDocument,
    limit_bytes: int,
    base_dir: str | Path,
    fixed_pages: int = 10,
    strategies: tuple[str, ...] | None = None,
    progress: ComparisonProgress | None = None,
    write_files: bool = True,
) -> list[SplitResult]:
    """Score every strategy on the same PDF against the same size limit.

    Fixed-page uses only fixed_pages for grouping. The size-based strategies
    also use the limit to decide where to split. Each method has its own output folder.
    """
    keys = strategies or tuple(spec.key for spec in STRATEGIES)
    base = Path(base_dir)
    results: list[SplitResult] = []
    for position, key in enumerate(keys, start=1):
        spec = get_strategy(key)
        options = SplitOptions(
            limit_bytes=limit_bytes,
            output_dir=base / spec.key,
            fixed_pages=fixed_pages,
            file_prefix=f"{spec.key}_part",
            write_files=write_files,
        )
        reporter = None
        if progress is not None:
            reporter = lambda done, total, _pos=position, _key=key: progress(_key, done, total)  # noqa: E731
        try:
            splitter = PdfSplitter(document, options, progress=reporter)
            results.append(splitter.run(spec.key))
        except PdfSplitError as exc:
            results.append(empty_failure(document, spec.key, exc.message))
        except Exception as exc:  # noqa: BLE001 - one strategy must not kill the GUI
            results.append(empty_failure(document, spec.key, f"Unexpected error: {exc}"))
    return results


def comparison_finished_at() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")
