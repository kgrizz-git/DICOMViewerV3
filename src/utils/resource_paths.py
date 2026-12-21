"""Locate the bundled ``resources/`` folder in a source checkout and a frozen build.

PyInstaller puts data files under ``sys._MEIPASS`` (the ``_internal`` folder of
a one-dir build), while module ``__file__`` paths point inside it. Walking up
from ``__file__`` therefore works from source but lands *outside* the bundle,
which is how the frozen toolbar lost every icon. Resolve resource locations
only through this module; ``tests/test_resource_paths.py`` enforces that.
"""

from __future__ import annotations

import sys
from pathlib import Path

# src/utils/resource_paths.py -> project root
_SOURCE_ROOT = Path(__file__).resolve().parent.parent.parent


def app_root() -> Path:
    """Return the folder that contains ``resources/`` (bundle or checkout)."""
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass is not None:
            return Path(str(meipass))
    return _SOURCE_ROOT


def resource_path(*parts: str) -> Path:
    """Return ``<app root>/resources/<parts...>``; the path may not exist."""
    return app_root().joinpath("resources", *parts)
