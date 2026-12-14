"""Entry point for the packaged Windows executable.

PyInstaller starts this file; it simply forwards to the normal GUI entry point
so that the frozen application and ``python -m pdfsplit`` behave identically.

``--smoke-test <png>`` renders the main window once, saves a screenshot and
exits. It is used to verify a packaged build without a human at the keyboard.
"""
from __future__ import annotations

import multiprocessing
import sys


def smoke_test(target: str) -> int:
    from pdfsplit.gui.app import build_application
    from pdfsplit.gui.main_window import MainWindow

    app = build_application([])
    window = MainWindow()
    window.resize(1240, 836)
    window.show()
    for _ in range(5):
        app.processEvents()
    ok = window.grab().save(target)
    print(f"smoke test: window rendered={'yes' if ok else 'no'} -> {target}")
    return 0 if ok else 1


def main() -> int:
    if "--smoke-test" in sys.argv:
        index = sys.argv.index("--smoke-test")
        target = sys.argv[index + 1] if index + 1 < len(sys.argv) else "smoke.png"
        return smoke_test(target)

    from pdfsplit.gui.app import main as gui_main

    return gui_main()


if __name__ == "__main__":
    multiprocessing.freeze_support()
    sys.exit(main())
