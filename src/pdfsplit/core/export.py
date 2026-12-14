"""CSV export for single runs and for algorithm comparisons."""
from __future__ import annotations

import csv
from pathlib import Path

from .models import SplitResult

PART_COLUMNS = [
    "strategy",
    "source_file",
    "limit_bytes",
    "part_index",
    "file_name",
    "first_page",
    "last_page",
    "page_count",
    "size_bytes",
    "within_limit",
    "utilization",
    "elapsed_seconds",
    "status",
]

SUMMARY_COLUMNS = [
    "strategy",
    "source_file",
    "page_count",
    "limit_bytes",
    "output_files",
    "oversize_files",
    "compliance_rate",
    "mean_utilization",
    "elapsed_seconds",
    "pages_found",
    "order_preserved",
    "identity_preserved",
    "identity_method",
    "status",
    "valid",
    "comparable",
]


def part_rows(results: list[SplitResult]) -> list[dict]:
    rows: list[dict] = []
    for result in results:
        for part in result.parts:
            rows.append(
                {
                    "strategy": result.strategy,
                    "source_file": result.document.path.name,
                    "limit_bytes": result.limit_bytes,
                    "part_index": part.index + 1,
                    "file_name": part.path.name if part.path else "",
                    "first_page": part.first_page,
                    "last_page": part.last_page,
                    "page_count": part.page_count,
                    "size_bytes": part.size_bytes,
                    "within_limit": {True: "yes", False: "no", None: ""}[part.within_limit],
                    "utilization": f"{part.utilization:.4f}" if part.limit_bytes is not None else "",
                    "elapsed_seconds": f"{result.elapsed_seconds:.3f}",
                    "status": result.status.value,
                }
            )
    return rows


def summary_rows(results: list[SplitResult]) -> list[dict]:
    rows: list[dict] = []
    for result in results:
        integrity = result.integrity
        rows.append(
            {
                "strategy": result.strategy,
                "source_file": result.document.path.name,
                "page_count": result.document.page_count,
                "limit_bytes": result.limit_bytes,
                "output_files": result.output_count,
                "oversize_files": result.oversize_count,
                "compliance_rate": f"{result.compliance_rate:.4f}",
                "mean_utilization": f"{result.mean_utilization:.4f}",
                "elapsed_seconds": f"{result.elapsed_seconds:.3f}",
                "pages_found": integrity.actual_pages if integrity else 0,
                "order_preserved": "yes" if integrity and integrity.order_preserved else "no",
                "identity_preserved": "yes" if integrity and integrity.identity_preserved else "no",
                "identity_method": integrity.method if integrity else "none",
                "status": result.status.value,
                "valid": "yes" if result.valid else "no",
                "comparable": "yes" if result.comparable else "no",
            }
        )
    return rows


def write_csv(path: str | Path, rows: list[dict], columns: list[str]) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    return target


def export_parts_csv(path: str | Path, results: list[SplitResult]) -> Path:
    return write_csv(path, part_rows(results), PART_COLUMNS)


def export_summary_csv(path: str | Path, results: list[SplitResult]) -> Path:
    return write_csv(path, summary_rows(results), SUMMARY_COLUMNS)
