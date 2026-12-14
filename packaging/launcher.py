"""Entry point for the packaged Windows executable.

PyInstaller starts this file; it simply forwards to the normal GUI entry point
so that the frozen application and ``python -m pdfsplit`` behave identically.

``--smoke-test <png> [sample.pdf] [--english]`` renders the main window once,
saves a screenshot and exits without changing the user's language preference.
"""
from __future__ import annotations

import multiprocessing
import sys


def smoke_test(target: str, sample: str | None = None, english: bool = False) -> int:
    import tempfile
    import time
    from PySide6.QtCore import QSettings
    from pdfsplit.gui.app import build_application
    from pdfsplit.gui.main_window import MainWindow

    app = build_application([])
    prefs = tempfile.TemporaryDirectory()
    QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, prefs.name)
    window = MainWindow()
    if english:
        window.language_combo.setCurrentIndex(1)
        if window.chinese or window.run_button.text() != "Split PDF":
            return 4
    window.resize(1240, 836)
    window.show()
    if sample:
        window.custom_button.click()
        if not window.load_document(sample):
            return 2
        if window.document.page_count >= 6:
            window.editor.rows[0].last.setText("3")
            window.editor.add_button.click()
            window.editor.rows[1].last.setText("6")
        window.preview.view.jump(1)
        deadline = time.monotonic() + 20
        def ready():
            return 0 in window.preview.view.cache and all(row.size_bytes for row in window.editor.rows)

        while not ready() and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(0.01)
        if not ready() or window.preview.view.cache.get(0) is None:
            return 3
    for _ in range(5):
        app.processEvents()
    ok = window.grab().save(target)
    window.close()
    print(f"smoke test: window rendered={'yes' if ok else 'no'} -> {target}")
    return 0 if ok else 1


def main() -> int:
    if "--smoke-test" in sys.argv:
        index = sys.argv.index("--smoke-test")
        target = sys.argv[index + 1] if index + 1 < len(sys.argv) else "smoke.png"
        args = sys.argv[index + 2:]
        sample = next((arg for arg in args if arg != "--english"), None)
        return smoke_test(target, sample, "--english" in args)

    from pdfsplit.gui.app import main as gui_main

    return gui_main()


if __name__ == "__main__":
    multiprocessing.freeze_support()
    sys.exit(main())
