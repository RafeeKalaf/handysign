"""Module and PyInstaller entry point."""

import os
import sys

from handysign.cli import main

if __name__ == "__main__":
    # Frozen windowed builds on Windows have no stdout/stderr handles.
    if getattr(sys, "frozen", False):
        if sys.stdout is None:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        if sys.stderr is None:
            sys.stderr = open(os.devnull, "w", encoding="utf-8")
        if len(sys.argv) == 1:
            from handysign.gui import main as gui_main

            sys.exit(gui_main())
    sys.exit(main())
