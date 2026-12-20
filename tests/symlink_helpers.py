"""Symlink creation for tests, skipping where the account may not create links."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

_WINDOWS_PRIVILEGE_NOT_HELD = 1314


def symlink_or_skip(link: Path, target: str | Path) -> None:
    """Create *link* to *target*; skip on Windows without Developer Mode or admin."""
    try:
        link.symlink_to(target)
    except OSError as error:
        if (
            os.name == "nt"
            and getattr(error, "winerror", None) == _WINDOWS_PRIVILEGE_NOT_HELD
        ):
            pytest.skip("creating symlinks needs Developer Mode or admin rights")
        raise
