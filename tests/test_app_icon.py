"""Tests for utils.app_icon (dev and frozen path resolution, app-wide icon)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from utils import app_icon


def test_dev_path_points_at_repo_icon() -> None:
    path = app_icon.app_icon_path()
    assert path.is_file()
    assert path.parts[-3:] == ("resources", "icons", "app-icon.png")


def test_frozen_path_uses_meipass(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    assert app_icon.app_icon_path() == tmp_path / "resources" / "icons" / "app-icon.png"


def test_frozen_without_meipass_falls_back_to_repo(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.delattr(sys, "_MEIPASS", raising=False)
    assert app_icon.app_icon_path().is_file()


def test_apply_sets_window_icon(qapp) -> None:
    assert app_icon.apply_app_icon(qapp) is True
    assert not qapp.windowIcon().isNull()


def test_apply_missing_file_returns_false(
    qapp, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(app_icon, "app_icon_path", lambda: tmp_path / "missing.png")
    assert app_icon.apply_app_icon(qapp) is False
