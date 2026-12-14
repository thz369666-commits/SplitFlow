"""SplitFlow core package.

The public surface is deliberately small: open a document, run a strategy,
inspect a :class:`~pdfsplit.core.models.SplitResult`.
"""
from .core.comparison import run_comparison
from .core.document import PdfDocument
from .core.errors import (
    InvalidParameterError,
    OutputWriteError,
    PdfCorruptError,
    PdfEncryptedError,
    PdfLoadError,
    PdfSplitError,
)
from .core.models import (
    BYTES_PER_MB,
    DocumentInfo,
    OutputPart,
    SplitResult,
    SplitStatus,
    format_bytes,
)
from .core.strategies import (
    STRATEGIES,
    STRATEGY_ADAPTIVE,
    STRATEGY_AVERAGE,
    STRATEGY_FIXED,
    PdfSplitter,
    SplitOptions,
    get_strategy,
)

__all__ = [
    "BYTES_PER_MB",
    "DocumentInfo",
    "InvalidParameterError",
    "OutputPart",
    "OutputWriteError",
    "PdfCorruptError",
    "PdfDocument",
    "PdfEncryptedError",
    "PdfLoadError",
    "PdfSplitError",
    "PdfSplitter",
    "STRATEGIES",
    "STRATEGY_ADAPTIVE",
    "STRATEGY_AVERAGE",
    "STRATEGY_FIXED",
    "SplitOptions",
    "SplitResult",
    "SplitStatus",
    "format_bytes",
    "get_strategy",
    "run_comparison",
]

__version__ = "2.0.0"
