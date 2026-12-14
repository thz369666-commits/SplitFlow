"""Application bootstrap: font, palette, stylesheet and the main window."""
from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication

from . import theme
from .main_window import APP_NAME, MainWindow

APP_ID = "pdfsplit.adaptive.splitter.1"


def build_application(argv: list[str] | None = None) -> QApplication:
    """Create the single QApplication with the shared visual identity."""
    app = QApplication.instance()
    if app is None:
        QApplication.setAttribute(Qt.ApplicationAttribute.AA_UseHighDpiPixmaps, True)
        app = QApplication(argv if argv is not None else sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion("1.0.0")
    app.setOrganizationName("Introduction to Project Work")

    font = QFont()
    font.setFamilies(theme.UI_FAMILIES)
    font.setPointSize(10)
    app.setFont(font)
    app.setStyleSheet(theme.STYLESHEET)
    return app


def main(argv: list[str] | None = None) -> int:
    arguments = list(argv if argv is not None else sys.argv)
    app = build_application(arguments)
    window = MainWindow()
    window.show()

    # Optional: open a PDF given on the command line.
    for candidate in arguments[1:]:
        path = Path(candidate)
        if path.exists() and path.suffix.lower() == ".pdf":
            window.load_document(path)
            break

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
