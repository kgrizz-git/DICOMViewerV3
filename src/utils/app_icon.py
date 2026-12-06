"""Locate and apply the application icon (dev checkout and PyInstaller bundle)."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtGui import QGuiApplication, QIcon

APP_ICON_RELATIVE = Path("resources") / "icons" / "app-icon.png"


def app_icon_path() -> Path:
    """Return the absolute path to the app icon PNG; it may not exist."""
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass is not None:
            return Path(str(meipass)) / APP_ICON_RELATIVE
    return Path(__file__).resolve().parent.parent.parent / APP_ICON_RELATIVE


def apply_app_icon(app: QGuiApplication) -> bool:
    """Set the application-wide window icon; return False if the file is missing."""
    path = app_icon_path()
    if not path.is_file():
        return False
    app.setWindowIcon(QIcon(str(path)))
    return True
