"""Application bootstrap: font, palette, stylesheet and the main window."""
from __future__ import annotations

import os
import sys
from pathlib import Path

from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtWidgets import QApplication

from .. import __version__
from . import theme
from .main_window import APP_NAME, MainWindow


def build_application(argv: list[str] | None = None) -> QApplication:
    """Create the single QApplication with the shared visual identity."""
    app = QApplication.instance()
    if app is None:
        app = QApplication(argv if argv is not None else sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(__version__)
    app.setOrganizationName("SplitFlow")

    # On Windows the offscreen Qt platform may start with an empty font database.
    if sys.platform == "win32" and not QFontDatabase.families():
        fonts = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
        for name in ("msyh.ttc", "msyhbd.ttc", "segoeui.ttf", "consola.ttf", "seguisym.ttf"):
            if (fonts / name).exists():
                QFontDatabase.addApplicationFont(str(fonts / name))
    font = QFont()
    font.setFamilies(["Microsoft YaHei UI", *theme.UI_FAMILIES, "Segoe UI Symbol"])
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
