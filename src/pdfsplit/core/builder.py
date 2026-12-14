"""Producing PDF bytes: the only place where a candidate file is measured.

The key property of this module is that the size we *measure* and the size we
*write to disk* come from the same byte string.  There is no estimation step,
so the reported numbers cannot drift away from reality.
"""
from __future__ import annotations

import io
from dataclasses import dataclass
from typing import Callable

from pypdf import PdfWriter

from .document import PdfDocument


@dataclass
class WorkMeter:
    """Counts how much serialisation work an algorithm performed."""

    candidates: int = 0
    bytes_serialized: int = 0


class SegmentBuilder:
    """Serialises contiguous page ranges of one document to PDF bytes."""

    def __init__(self, document: PdfDocument, meter: WorkMeter | None = None) -> None:
        self._document = document
        self.meter = meter if meter is not None else WorkMeter()

    @property
    def document(self) -> PdfDocument:
        return self._document

    @property
    def page_count(self) -> int:
        return self._document.page_count

    def render_range(self, start: int, end: int, *,
                     on_page: Callable[[int], None] | None = None) -> bytes:
        """Build one PDF containing pages ``[start, end)`` (0-based)."""
        writer = PdfWriter()
        for index in range(start, end):
            writer.add_page(self._document.reader.pages[index])
            if on_page is not None and index + 1 < end:
                on_page(index + 1)
        return self._serialize(writer)

    def _serialize(self, writer: PdfWriter) -> bytes:
        buffer = io.BytesIO()
        writer.write(buffer)
        data = buffer.getvalue()
        self.meter.candidates += 1
        self.meter.bytes_serialized += len(data)
        return data

    def new_draft(self, start: int) -> "SegmentDraft":
        return SegmentDraft(self, start)


class SegmentDraft:
    """A growing candidate file used by the adaptive algorithm.

    Pages are appended one at a time and the *whole* draft is serialised after
    each append, because a PDF page is not self-contained: adding a page can
    reuse (or duplicate) fonts and images, so the only trustworthy way to know
    the file size is to serialise the candidate.
    """

    def __init__(self, builder: SegmentBuilder, start: int) -> None:
        self._builder = builder
        self._writer = PdfWriter()
        self.start = start
        self.end = start
        self.accepted_end = start
        self.accepted_bytes: bytes | None = None

    @property
    def last_bytes(self) -> bytes | None:
        return self.accepted_bytes

    def push_next(self) -> bytes | None:
        """Append the next page and return the serialised candidate."""
        if self.end >= self._builder.page_count:
            return None
        self._writer.add_page(self._builder._document.reader.pages[self.end])
        self.end += 1
        return self._builder._serialize(self._writer)

    def accept_bytes(self, data: bytes) -> None:
        """Remember the current draft as the last candidate that still fits."""
        self.accepted_end = self.end
        self.accepted_bytes = data
