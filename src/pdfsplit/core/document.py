"""Reading a PDF once and describing its pages.

Two ideas live here:

* :class:`PdfDocument` validates the input file and keeps a single
  :class:`pypdf.PdfReader` alive, because parsing a PDF is the expensive part.
* Every page gets a short *identity string* so that the split result can be
  checked afterwards.  The identity is taken from an embedded ``PID-xxxxxxxx``
  marker when the document has one on every page (the test corpus does), and
  falls back to a SHA-256 of the page content stream otherwise.  Comparing
  identities is stronger than comparing page counts, because it also detects
  re-ordered or duplicated pages.
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from .errors import (
    PdfCorruptError,
    PdfEmptyError,
    PdfEncryptedError,
    PdfLoadError,
)
from .models import DocumentInfo

# Marker written into every page of the generated test corpus, e.g. "PID-0000a3f1".
MARKER_PATTERN = re.compile(r"PID-[0-9a-fA-F]{8}")


class PdfDocument:
    """A validated PDF file plus the cached per page identities."""

    def __init__(self, path: Path, reader: PdfReader, *, size_bytes: int | None = None) -> None:
        self.path = Path(path)
        self.reader = reader
        self.size_bytes = self.path.stat().st_size if size_bytes is None else size_bytes
        self.page_count = len(reader.pages)
        self._fingerprints: list[str] | None = None
        self._markers: list[str | None] | None = None

    # -- construction ------------------------------------------------------
    @classmethod
    def open(cls, path: str | Path) -> "PdfDocument":
        file_path = Path(path)
        if not file_path.exists():
            raise PdfLoadError(f"File not found: {file_path}")
        if file_path.is_dir():
            raise PdfLoadError(f"Expected a PDF file but got a folder: {file_path.name}")
        if file_path.suffix.lower() != ".pdf":
            raise PdfLoadError(f"Not a PDF file: {file_path.name}")
        if file_path.stat().st_size == 0:
            raise PdfEmptyError(f"The file is empty: {file_path.name}")

        try:
            reader = PdfReader(str(file_path), strict=False)
        except Exception as exc:  # pypdf raises many low level errors
            raise PdfCorruptError(f"Cannot parse {file_path.name}: {exc}") from exc

        if getattr(reader, "is_encrypted", False):
            # PDFs often carry an empty user password; try that before giving up.
            try:
                decrypted = reader.decrypt("")
            except Exception:
                decrypted = 0
            if not decrypted:
                raise PdfEncryptedError(
                    f"{file_path.name} is password protected. "
                    "Please remove the password and try again."
                )

        try:
            page_count = len(reader.pages)
        except Exception as exc:
            raise PdfCorruptError(f"Cannot read the pages of {file_path.name}: {exc}") from exc
        if page_count == 0:
            raise PdfEmptyError(f"{file_path.name} contains no pages.")

        return cls(file_path, reader)

    # -- descriptions ------------------------------------------------------
    @property
    def info(self) -> DocumentInfo:
        return DocumentInfo.from_pdf(self.path, self.size_bytes, self.page_count)

    def page_fingerprint(self, index: int) -> str:
        """SHA-256 over the page content stream and its visible geometry."""
        page = self.reader.pages[index]
        try:
            contents = page.get_contents()
            raw = contents.get_data() if contents is not None else b""
        except Exception:
            raw = b""
        try:
            box = page.mediabox
            geometry = f"{box.left:.2f},{box.bottom:.2f},{box.right:.2f},{box.top:.2f}"
        except Exception:
            geometry = "unknown"
        digest = hashlib.sha256(raw)
        digest.update(geometry.encode("ascii", "ignore"))
        return digest.hexdigest()[:16]

    def page_marker(self, index: int) -> str | None:
        """The ``PID-xxxxxxxx`` marker drawn on the page, if any."""
        if self._markers is None:
            self._markers = []
        if len(self._markers) == self.page_count:
            return self._markers[index]
        try:
            text = self.reader.pages[index].extract_text() or ""
        except Exception:
            text = ""
        match = MARKER_PATTERN.search(text)
        return match.group(0).upper() if match else None

    def page_identities(self) -> tuple[str, list[str]]:
        """Return ``(method, ids)`` for the whole document.

        ``method`` is ``"marker"`` when every page carries a marker, which is
        the most trustworthy option, otherwise ``"content-hash"``.
        """
        markers = [self.page_marker(i) for i in range(self.page_count)]
        if all(markers):
            return "marker", [m for m in markers if m]
        return "content-hash", self.page_fingerprints()

    def page_fingerprints(self) -> list[str]:
        if self._fingerprints is None:
            self._fingerprints = [self.page_fingerprint(i) for i in range(self.page_count)]
        return self._fingerprints
