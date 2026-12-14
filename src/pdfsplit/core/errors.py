"""Error types used by the PDF splitting core.

Keeping the error kinds explicit lets the GUI show a precise, user friendly
message instead of a raw traceback.
"""
from __future__ import annotations


class PdfSplitError(Exception):
    """Base class for all expected (recoverable) failures."""

    kind = "generic"
    title = "Something went wrong"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class InvalidParameterError(PdfSplitError):
    kind = "invalid_parameter"
    title = "Invalid parameter"


class PdfLoadError(PdfSplitError):
    kind = "load_error"
    title = "Cannot open file"


class PdfCorruptError(PdfLoadError):
    kind = "corrupt"
    title = "Damaged or unreadable PDF"


class PdfEncryptedError(PdfLoadError):
    kind = "encrypted"
    title = "Password protected PDF"


class PdfEmptyError(PdfLoadError):
    kind = "empty"
    title = "PDF has no pages"


class OutputWriteError(PdfSplitError):
    kind = "write_error"
    title = "Cannot write output files"
