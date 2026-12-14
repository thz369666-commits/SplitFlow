"""Page identity verification for a finished split.

The check re-opens every produced file and rebuilds the list of page
identities.  The list must equal the identity list of the source document:
same length, same order, same values.  This catches dropped, duplicated and
swapped pages, which a simple page-count comparison would miss.
"""
from __future__ import annotations

from pathlib import Path

from .document import PdfDocument
from .models import IntegrityReport


def verify_parts(
    part_paths: list[Path],
    expected_method: str,
    expected_ids: list[str],
) -> IntegrityReport:
    """Compare the pages of ``part_paths`` with the expected identity list."""
    actual: list[str] = []
    details: list[str] = []
    method = expected_method

    for path in part_paths:
        try:
            part = PdfDocument.open(path)
        except Exception as exc:  # noqa: BLE001 - any failure means "not verified"
            details.append(f"{path.name}: cannot be re-opened ({exc})")
            continue
        if expected_method == "marker":
            ids = [part.page_marker(i) for i in range(part.page_count)]
            if any(v is None for v in ids):
                # The marker text disappeared: fall back to hashes for this file.
                method = "content-hash"
                ids = part.page_fingerprints()
        else:
            ids = part.page_fingerprints()
        actual.extend([v for v in ids if v is not None])

    expected_pages = len(expected_ids)
    actual_pages = len(actual)
    page_count_ok = expected_pages == actual_pages

    mismatches = [i for i, (a, b) in enumerate(zip(expected_ids, actual)) if a != b]
    order_ok = not mismatches
    identity_ok = page_count_ok and order_ok

    if not page_count_ok:
        details.append(
            f"Expected {expected_pages} pages but found {actual_pages} in the output files"
        )
    if mismatches:
        first = mismatches[0]
        details.append(
            f"{len(mismatches)} page(s) differ, first at output position {first + 1} "
            f"(expected {expected_ids[first]}, found {actual[first] if first < len(actual) else 'missing'})"
        )

    return IntegrityReport(
        expected_pages=expected_pages,
        actual_pages=actual_pages,
        order_preserved=order_ok,
        identity_preserved=identity_ok,
        method=method,
        details=details,
    )
