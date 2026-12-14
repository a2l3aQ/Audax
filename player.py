#!/usr/bin/env python3
"""Couch Music — Einstiegspunkt. Startet die App im Vollbild."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PyQt6.QtWidgets import QApplication
from couchmusic.app import App


def main():
    app = QApplication(sys.argv)
    win = App()
    if os.environ.get("CM_WINDOWED"):
        win.resize(1280, 800); win.show()
    else:
        win.showFullScreen()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
