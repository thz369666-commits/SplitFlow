"""The three splitting strategies.

* ``fixed``    - split after a constant number of pages (the classic baseline).
* ``average``  - estimate pages per file from the *average* page size.
* ``adaptive`` - append pages one by one, serialise the candidate, measure it,
                 and only keep the candidate while it still fits.

All three share the same writer, the same file naming and the same verification
step, so the measured differences come from the algorithms and not from the
surrounding code.
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .builder import SegmentBuilder, WorkMeter
from .document import PdfDocument
from .errors import InvalidParameterError, OutputWriteError
from .models import (
    OutputPart,
    SplitResult,
    SplitStatus,
    format_bytes,
)
from .verification import verify_parts

STRATEGY_FIXED = "fixed"
STRATEGY_AVERAGE = "average"
STRATEGY_ADAPTIVE = "adaptive"

ProgressCallback = Callable[[int, int], None]
PartCallback = Callable[[OutputPart], None]

MIN_LIMIT_BYTES = 1024
MAX_LIMIT_BYTES = 4 * 1024 * 1024 * 1024  # 4 GB, pypdf is in-memory only


@dataclass(frozen=True)
class StrategySpec:
    key: str
    label: str
    tagline: str
    description: str


STRATEGIES: tuple[StrategySpec, ...] = (
    StrategySpec(
        key=STRATEGY_FIXED,
        label="Fixed-page",
        tagline="Constant pages per file",
        description=(
            "Splits at the chosen page count. The last file may contain fewer pages."
        ),
    ),
    StrategySpec(
        key=STRATEGY_AVERAGE,
        label="Average-size estimate",
        tagline="Pages per file from the mean page size",
        description=(
            "Estimates a page count from the size target and the source PDF's mean "
            "page size. The resulting files may exceed the target."
        ),
    ),
    StrategySpec(
        key=STRATEGY_ADAPTIVE,
        label="Adaptive greedy",
        tagline="Measure every candidate file",
        description=(
            "Pages are added one at a time and the candidate PDF is really written "
            "to memory and measured. The last candidate that fits is saved and the "
            "remaining pages start the next file."
        ),
    ),
)

_STRATEGY_BY_KEY = {spec.key: spec for spec in STRATEGIES}


def get_strategy(key: str) -> StrategySpec:
    try:
        return _STRATEGY_BY_KEY[key]
    except KeyError as exc:
        raise InvalidParameterError(f"Unknown splitting strategy: {key}") from exc


def validate_limit(limit_bytes: int | None) -> None:
    if not isinstance(limit_bytes, int):
        raise InvalidParameterError("The size limit must be a whole number of bytes.")
    if limit_bytes < MIN_LIMIT_BYTES:
        raise InvalidParameterError(
            f"The size limit must be at least {format_bytes(MIN_LIMIT_BYTES)}."
        )
    if limit_bytes > MAX_LIMIT_BYTES:
        raise InvalidParameterError("The size limit is unrealistically large (over 4 GB).")


@dataclass
class SplitOptions:
    # For Fixed-page, an optional limit only scores the finished files.
    limit_bytes: int | None
    output_dir: Path
    fixed_pages: int = 10
    file_prefix: str = "part"
    write_files: bool = True

    def validate(self, strategy_key: str | None = None) -> None:
        if strategy_key != STRATEGY_FIXED or self.limit_bytes is not None:
            validate_limit(self.limit_bytes)
        if strategy_key in (None, STRATEGY_FIXED) and (
            not isinstance(self.fixed_pages, int) or self.fixed_pages < 1
        ):
            raise InvalidParameterError("Pages per file must be at least 1.")


_SAFE_NAME = re.compile(r"[^0-9A-Za-z._\-\u4e00-\u9fff ]+")


def safe_stem(name: str, fallback: str = "document") -> str:
    cleaned = _SAFE_NAME.sub("_", name).strip(" ._")
    return cleaned[:60] or fallback


class PdfSplitter:
    """Runs one strategy on one document."""

    def __init__(
        self,
        document: PdfDocument,
        options: SplitOptions,
        progress: ProgressCallback | None = None,
        part_callback: PartCallback | None = None,
    ) -> None:
        self.document = document
        self.options = options
        self._progress = progress or (lambda done, total: None)
        self._part_callback = part_callback or (lambda part: None)
        self._meter = WorkMeter()
        self._builder = SegmentBuilder(document, self._meter)
        self._written = 0
        self._total = document.page_count

    # -- public API --------------------------------------------------------
    def run(self, strategy_key: str) -> SplitResult:
        spec = get_strategy(strategy_key)
        self.options.validate(spec.key)
        output_dir = Path(self.options.output_dir)
        try:
            output_dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise OutputWriteError(f"Cannot create the output folder: {exc}") from exc

        started = time.perf_counter()
        unsplittable: list[int] = []
        if spec.key == STRATEGY_FIXED:
            parts = self._run_fixed_page()
        elif spec.key == STRATEGY_AVERAGE:
            parts = self._run_average_size()
        else:
            parts, unsplittable = self._run_adaptive()
        elapsed = time.perf_counter() - started

        verify_started = time.perf_counter()
        method, expected_ids = self.document.page_identities()
        integrity = verify_parts(
            [p.path for p in parts if p.path is not None], method, expected_ids
        )
        verify_seconds = time.perf_counter() - verify_started

        status, messages = self._classify(parts, unsplittable, integrity.ok)
        return SplitResult(
            document=self.document.info,
            strategy=spec.key,
            strategy_label=spec.label,
            limit_bytes=self.options.limit_bytes,
            parts=parts,
            elapsed_seconds=elapsed,
            status=status,
            messages=messages,
            unsplittable_pages=unsplittable,
            integrity=integrity,
            output_dir=output_dir,
            verify_seconds=verify_seconds,
            bytes_serialized=self._meter.bytes_serialized,
            candidates_measured=self._meter.candidates,
        )

    # -- strategy implementations -----------------------------------------
    def _run_fixed_page(self) -> list[OutputPart]:
        pages_per_file = self.options.fixed_pages
        ranges = [
            (start, min(start + pages_per_file, self._total))
            for start in range(0, self._total, pages_per_file)
        ]
        return self._render_ranges(ranges)

    def _run_average_size(self) -> list[OutputPart]:
        total_bytes = max(self.document.size_bytes, 1)
        # pages per file = limit / average page size, integer arithmetic
        pages_per_file = max(1, (self.options.limit_bytes * self._total) // total_bytes)
        ranges = [
            (start, min(start + pages_per_file, self._total))
            for start in range(0, self._total, pages_per_file)
        ]
        return self._render_ranges(ranges)

    def _run_adaptive(self) -> tuple[list[OutputPart], list[int]]:
        """Greedy: grow each file page by page until the measured size exceeds the limit."""
        limit = self.options.limit_bytes
        parts: list[OutputPart] = []
        unsplittable: list[int] = []
        page = 0
        index = 0
        while page < self._total:
            draft = self._builder.new_draft(page)
            while True:
                candidate = draft.push_next()
                if candidate is None:
                    break
                if len(candidate) <= limit:
                    draft.accept_bytes(candidate)
                else:
                    break

            if draft.accepted_end == page:
                # Even a single page does not fit: keep the page (never drop it)
                # but report the run as not satisfiable.
                forced = self._builder.render_range(page, page + 1)
                parts.append(self._write_part(index, page, page + 1, forced))
                unsplittable.append(page + 1)
                page += 1
            else:
                parts.append(
                    self._write_part(index, page, draft.accepted_end, draft.accepted_bytes or b"")
                )
                page = draft.accepted_end
            index += 1

        self._progress(self._total, self._total)
        return parts, unsplittable

    # -- shared helpers ----------------------------------------------------
    def _render_ranges(self, ranges: list[tuple[int, int]]) -> list[OutputPart]:
        parts: list[OutputPart] = []
        for index, (start, end) in enumerate(ranges):
            data = self._builder.render_range(start, end)
            parts.append(self._write_part(index, start, end, data))
            self._progress(end, self._total)
        return parts

    def _write_part(self, index: int, start: int, end: int, data: bytes) -> OutputPart:
        part = OutputPart(
            index=index,
            first_page=start + 1,
            last_page=end,
            size_bytes=len(data),
            limit_bytes=self.options.limit_bytes,
        )
        if self.options.write_files:
            path = self._next_path(index)
            try:
                path.write_bytes(data)
            except OSError as exc:
                raise OutputWriteError(f"Cannot write {path.name}: {exc}") from exc
            on_disk = path.stat().st_size
            if on_disk != len(data):
                raise OutputWriteError(
                    f"{path.name} was written with {on_disk} bytes but {len(data)} were measured."
                )
            part.path = path
        self._written += end - start
        self._part_callback(part)
        return part

    def _next_path(self, index: int) -> Path:
        prefix = safe_stem(self.options.file_prefix, "part")
        directory = Path(self.options.output_dir)
        candidate = directory / f"{prefix}_{index + 1:02d}.pdf"
        counter = 2
        while candidate.exists():
            candidate = directory / f"{prefix}_{index + 1:02d}_{counter}.pdf"
            counter += 1
        return candidate

    def _classify(
        self,
        parts: list[OutputPart],
        unsplittable: list[int],
        integrity_ok: bool,
    ) -> tuple[SplitStatus, list[str]]:
        messages: list[str] = []
        oversize = [p for p in parts if p.within_limit is False]
        if unsplittable:
            shown = ", ".join(str(page) for page in unsplittable[:8])
            if len(unsplittable) > 8:
                shown += ", …"
            messages.append(
                f"{len(unsplittable)} page(s) exceed the limit even when stored alone "
                f"(page {shown}). The limit cannot be satisfied for this document: every page was "
                "kept, but the size constraint is NOT met. Increase the limit or reduce the content."
            )
            return SplitStatus.UNSPLITTABLE, messages

        if not integrity_ok:
            messages.append("Page verification failed: pages are missing, duplicated or re-ordered.")
            return SplitStatus.INTEGRITY_FAILED, messages

        if self.options.limit_bytes is None:
            return SplitStatus.OK, [
                f"All pages are present in the original order across {len(parts)} file(s)."
            ]

        if oversize:
            biggest = max(oversize, key=lambda p: p.size_bytes)
            messages.append(
                f"{len(oversize)} of {len(parts)} file(s) exceed the limit; the largest is "
                f"{format_bytes(biggest.size_bytes)} ({biggest.page_label})."
            )
            return SplitStatus.OVERSIZE_PARTS, messages

        messages.append(
            f"All {len(parts)} file(s) are within the {format_bytes(self.options.limit_bytes)} limit "
            "and every page is present in the original order."
        )
        return SplitStatus.OK, messages
