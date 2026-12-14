"""Plain data objects shared by the algorithms, the GUI and the experiments.

The GUI never touches algorithm internals: it receives a :class:`SplitResult`
and renders it.  The experiment scripts serialise the very same objects.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

BYTES_PER_KB = 1024
BYTES_PER_MB = 1024 * 1024


def format_count(count: int, noun: str) -> str:
    """Format an English count for nouns with a regular -s plural."""
    return f"{count} {noun}" if count == 1 else f"{count} {noun}s"


def format_bytes(num_bytes: float, decimals: int = 2) -> str:
    """Human readable size, binary units (1 KB = 1024 B)."""
    value = float(num_bytes)
    if abs(value) < BYTES_PER_KB:
        return f"{value:.0f} B"
    for unit in ("KB", "MB", "GB"):
        value /= 1024.0
        if abs(value) < 1024.0 or unit == "GB":
            return f"{value:.{decimals}f} {unit}"
    return f"{value:.{decimals}f} GB"


class SplitStatus(str, Enum):
    """Outcome of one splitting run."""

    OK = "ok"                          # every part within the limit, pages intact
    OVERSIZE_PARTS = "oversize_parts"  # finished, but at least one part is too big
    UNSPLITTABLE = "unsplittable"      # a single page alone exceeds the limit
    INTEGRITY_FAILED = "integrity_failed"  # pages lost, duplicated or re-ordered
    ERROR = "error"                    # run aborted

    @property
    def is_failure(self) -> bool:
        return self is not SplitStatus.OK


@dataclass(frozen=True)
class DocumentInfo:
    """What the GUI shows after the user picks a file."""

    path: Path
    size_bytes: int
    page_count: int
    avg_page_bytes: float

    @classmethod
    def from_pdf(cls, path: Path, size_bytes: int, page_count: int) -> "DocumentInfo":
        avg = size_bytes / page_count if page_count else 0.0
        return cls(path=path, size_bytes=size_bytes, page_count=page_count, avg_page_bytes=avg)


@dataclass
class OutputPart:
    """One produced PDF file."""

    index: int
    first_page: int          # 1-based, inclusive
    last_page: int           # 1-based, inclusive
    size_bytes: int
    limit_bytes: int | None
    path: Path | None = None
    write_seconds: float = 0.0

    @property
    def page_count(self) -> int:
        return self.last_page - self.first_page + 1

    @property
    def within_limit(self) -> bool | None:
        if self.limit_bytes is None:
            return None
        return self.size_bytes <= self.limit_bytes

    @property
    def utilization(self) -> float:
        """Fraction of the allowed size that this file actually uses."""
        return self.size_bytes / self.limit_bytes if self.limit_bytes else 0.0

    @property
    def page_label(self) -> str:
        if self.page_count == 1:
            return f"p. {self.first_page}"
        return f"p. {self.first_page}-{self.last_page}"

    @property
    def oversized_single_page(self) -> bool:
        """A one page part that is still too large: the limit is unreachable."""
        return self.page_count == 1 and self.within_limit is False


@dataclass
class IntegrityReport:
    """Result of the page identity check performed after writing the parts."""

    expected_pages: int
    actual_pages: int
    order_preserved: bool
    identity_preserved: bool
    method: str = "content-hash"     # "marker" or "content-hash"
    details: list[str] = field(default_factory=list)

    @property
    def page_count_ok(self) -> bool:
        return self.expected_pages == self.actual_pages

    @property
    def ok(self) -> bool:
        return self.page_count_ok and self.order_preserved and self.identity_preserved


@dataclass
class SplitResult:
    """Everything one algorithm produced, plus the measurements we report."""

    document: DocumentInfo
    strategy: str
    strategy_label: str
    limit_bytes: int | None
    parts: list[OutputPart]
    elapsed_seconds: float
    status: SplitStatus
    messages: list[str] = field(default_factory=list)
    unsplittable_pages: list[int] = field(default_factory=list)
    integrity: IntegrityReport | None = None
    output_dir: Path | None = None
    planning_seconds: float = 0.0
    writing_seconds: float = 0.0
    verify_seconds: float = 0.0
    bytes_serialized: int = 0
    candidates_measured: int = 0

    # ---- derived metrics -------------------------------------------------
    @property
    def output_count(self) -> int:
        return len(self.parts)

    @property
    def oversize_count(self) -> int:
        return sum(1 for p in self.parts if p.within_limit is False)

    @property
    def compliance_rate(self) -> float:
        """Share of output files that respect the size limit."""
        if not self.parts or self.limit_bytes is None:
            return 0.0
        return (self.output_count - self.oversize_count) / self.output_count

    @property
    def total_output_bytes(self) -> int:
        return sum(p.size_bytes for p in self.parts)

    @property
    def mean_utilization(self) -> float:
        """Average fraction of the size limit used by the produced files."""
        if not self.parts:
            return 0.0
        return sum(p.utilization for p in self.parts) / len(self.parts)

    @property
    def max_utilization(self) -> float:
        return max((p.utilization for p in self.parts), default=0.0)

    @property
    def all_within_limit(self) -> bool:
        return self.oversize_count == 0

    @property
    def integrity_ok(self) -> bool:
        return self.integrity is not None and self.integrity.ok

    @property
    def valid(self) -> bool:
        """Usable result: every file fits and every page arrived in order."""
        return self.all_within_limit and self.integrity_ok and self.status is SplitStatus.OK

    @property
    def comparable(self) -> bool:
        """Only trustworthy runs may be compared on file count (course rule)."""
        return self.limit_bytes is not None and self.valid

    def summary_line(self) -> str:
        size_note = f"{self.oversize_count} over limit, " if self.limit_bytes is not None else ""
        return (
            f"{self.strategy_label}: {self.output_count} file(s), "
            f"{size_note}"
            f"{self.elapsed_seconds:.2f} s"
        )
