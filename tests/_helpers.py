"""Factory helpers shared by the automated tests.

The tests build their own tiny PDFs so they do not depend on the experiment
corpus.  Every page carries a unique ``PID-`` token, exactly like the corpus.
"""
from __future__ import annotations

import hashlib
import sys
import time
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402
from reportlab.lib.pagesizes import A4  # noqa: E402
from reportlab.lib.utils import ImageReader  # noqa: E402
from reportlab.pdfgen import canvas  # noqa: E402


def marker(doc: str, page: int) -> str:
    return "PID-" + hashlib.sha1(f"{doc}:{page}".encode()).hexdigest()[:8].upper()


def make_text_pdf(path: Path, pages: int = 12, lines: int = 30, doc: str = "test") -> Path:
    c = canvas.Canvas(str(path), pagesize=A4, pageCompression=1)
    for page in range(1, pages + 1):
        c.setFont("Helvetica", 9)
        c.drawString(40, 800, marker(doc, page))
        for row in range(lines):
            c.drawString(40, 770 - row * 14, f"line {row + 1} of page {page} " + "lorem ipsum " * 3)
        c.showPage()
    c.save()
    return path


def make_noise_image(path: Path, size=(900, 1200), seed: int = 1) -> Path:
    rng = np.random.default_rng(seed)
    arr = rng.integers(60, 200, (size[1], size[0], 3), dtype=np.uint8)
    Image.fromarray(arr, mode="RGB").save(path, "JPEG", quality=70)
    return path


def make_mixed_pdf(path: Path, pages: int = 8, image_dir: Path | None = None,
                   big_page: int | None = None, doc: str = "mixed") -> Path:
    image_dir = image_dir or path.parent
    c = canvas.Canvas(str(path), pagesize=A4, pageCompression=1)
    for page in range(1, pages + 1):
        c.setFont("Helvetica", 9)
        c.drawString(40, 800, marker(doc, page))
        c.setFont("Helvetica", 8)
        for row in range(12):
            c.drawString(40, 770 - row * 14, f"page {page} row {row} some body text")
        if page % 2 == 0 or page == big_page:
            size = (1600, 2000) if page == big_page else (700, 900)
            img = make_noise_image(image_dir / f"{doc}_{page}.jpg", size, seed=page)
            c.drawImage(ImageReader(str(img)), 60, 120, width=400, height=480)
        c.showPage()
    c.save()
    return path


class TempDirMixin:
    """Create a throw-away directory for one test class.

    The directory lives next to the tests instead of the system temp folder so
    that the suite also works on machines where the temp folder has unusual
    permissions.
    """

    _base = Path(__file__).resolve().parent / ".test-tmp"

    @classmethod
    def setUpClass(cls) -> None:
        cls._base.mkdir(parents=True, exist_ok=True)
        handle = hashlib.sha1(f"{cls.__module__}.{cls.__name__}.{id(cls)}".encode()).hexdigest()[:10]
        cls.tmp = cls._base / f"{cls.__name__}-{handle}"
        cls.tmp.mkdir(parents=True, exist_ok=True)

    @classmethod
    def tearDownClass(cls) -> None:
        import shutil

        shutil.rmtree(cls.tmp, ignore_errors=True)

    @classmethod
    def temporary_dir(cls):
        """Context manager yielding a fresh writable directory."""
        import contextlib

        @contextlib.contextmanager
        def _cm():
            cls._base.mkdir(parents=True, exist_ok=True)
            handle = hashlib.sha1(f"tmp{time.time_ns()}".encode()).hexdigest()[:10]
            folder = cls._base / f"tmp-{handle}"
            folder.mkdir(parents=True, exist_ok=True)
            try:
                yield folder
            finally:
                import shutil

                shutil.rmtree(folder, ignore_errors=True)

        return _cm()
