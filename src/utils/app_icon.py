"""Locate and apply the application icon (dev checkout and PyInstaller bundle)."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QGuiApplication, QIcon

from utils.resource_paths import app_root

APP_ICON_RELATIVE = Path("resources") / "icons" / "app-icon.png"


def app_icon_path() -> Path:
    """Return the absolute path to the app icon PNG; it may not exist."""
    return app_root() / APP_ICON_RELATIVE


def apply_app_icon(app: QGuiApplication) -> bool:
    """Set the application-wide window icon; return False if the file is missing."""
    path = app_icon_path()
    if not path.is_file():
        return False
    app.setWindowIcon(QIcon(str(path)))
    return True
