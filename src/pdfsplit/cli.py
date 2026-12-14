"""Command line entry point for the same algorithms the GUI uses.

The GUI is the main deliverable, but a small CLI makes the core usable in
scripts and proves that no algorithm depends on Qt.

Examples::

    python -m pdfsplit.cli split report.pdf --limit 2MB --strategy adaptive --out out
    python -m pdfsplit.cli compare report.pdf --limit 2MB --out out
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from .core.comparison import run_comparison
from .core.document import PdfDocument
from .core.errors import PdfSplitError
from .core.models import format_bytes
from .core.strategies import STRATEGIES, STRATEGY_ADAPTIVE, STRATEGY_FIXED, PdfSplitter, SplitOptions

_SIZE_RE = re.compile(r"^\s*([0-9]+(?:\.[0-9]+)?)\s*(B|KB|MB|GB)?\s*$", re.IGNORECASE)
_UNITS = {"B": 1, "KB": 1024, "MB": 1024 ** 2, "GB": 1024 ** 3}


def parse_size(text: str) -> int:
    match = _SIZE_RE.match(text)
    if not match:
        raise argparse.ArgumentTypeError(f"Cannot read a size from {text!r} (try 500KB or 2MB)")
    value = float(match.group(1))
    unit = (match.group(2) or "B").upper()
    return int(round(value * _UNITS[unit]))


def _print_result(result) -> None:
    print(f"\n{result.strategy_label}: {result.output_count} file(s) in {result.elapsed_seconds:.3f} s")
    for part in result.parts:
        flag = {True: "ok", False: "OVER LIMIT", None: "written"}[part.within_limit]
        print(f"  {part.page_label:>12s}  {format_bytes(part.size_bytes):>10s}  {flag}")
    integrity = result.integrity
    if integrity is not None:
        print(f"  pages {integrity.actual_pages}/{integrity.expected_pages}, "
              f"order {'ok' if integrity.order_preserved else 'BROKEN'}, "
              f"identity {'ok' if integrity.identity_preserved else 'BROKEN'} ({integrity.method})")
    for message in result.messages:
        print(f"  note: {message}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pdfsplit", description="Split a PDF under a size limit")
    sub = parser.add_subparsers(dest="command", required=True)

    split = sub.add_parser("split", help="run one algorithm")
    split.add_argument("input", type=Path)
    split.add_argument(
        "--limit", type=parse_size,
        help="size target for the size-based algorithms, or an optional evaluation limit for fixed",
    )
    split.add_argument("--out", type=Path, default=Path("split_output"))
    split.add_argument(
        "--strategy", choices=[spec.key for spec in STRATEGIES], default=STRATEGY_ADAPTIVE,
    )
    split.add_argument("--fixed-pages", type=int, default=10)

    compare = sub.add_parser("compare", help="run all three algorithms")
    compare.add_argument("input", type=Path)
    compare.add_argument("--limit", required=True, type=parse_size, help="shared evaluation size limit")
    compare.add_argument("--out", type=Path, default=Path("split_output"))
    compare.add_argument("--fixed-pages", type=int, default=10)

    args = parser.parse_args(argv)
    if args.command == "split" and args.strategy != STRATEGY_FIXED and args.limit is None:
        split.error("--limit is required for average and adaptive")
    try:
        document = PdfDocument.open(args.input)
    except PdfSplitError as exc:
        print(f"error: {exc.message}", file=sys.stderr)
        return 2

    print(f"{document.path.name}: {format_bytes(document.size_bytes)}, {document.page_count} pages")
    if args.command == "compare" or args.strategy == STRATEGY_FIXED:
        if args.limit is not None:
            print(f"Evaluation size limit: {format_bytes(args.limit)}")
    else:
        print(f"Size target: {format_bytes(args.limit)}")

    try:
        if args.command == "split":
            options = SplitOptions(
                limit_bytes=args.limit,
                output_dir=args.out,
                fixed_pages=args.fixed_pages,
                file_prefix=f"{args.strategy}_part",
            )
            result = PdfSplitter(document, options).run(args.strategy)
            _print_result(result)
            return 0 if result.valid else 1

        results = run_comparison(document, args.limit, args.out, fixed_pages=args.fixed_pages)
        for result in results:
            _print_result(result)
        return 0 if all(r.valid for r in results) else 1
    except PdfSplitError as exc:
        print(f"error: {exc.message}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
