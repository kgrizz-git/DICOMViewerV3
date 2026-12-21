"""Tests for the in-app frozen-app smoke."""

from __future__ import annotations

import sys
import threading
from pathlib import Path

import pytest
from openpyxl import Workbook
from PySide6.QtWidgets import QDialog, QMessageBox

import frozen_app_smoke
from frozen_app_smoke import (
    EXPORT_FORMATS,
    _export_has_roi,
    _FailureRecorder,
    run_smoke,
)


def _write_xlsx(path: Path, rows: list[list[object]]) -> None:
    workbook = Workbook()
    sheet = workbook.active
    for row in rows:
        sheet.append(row)
    workbook.save(path)
    workbook.close()


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        ("  Rectangle ROI 1\n    Mean       42.50    HU\n    Pixels     4    \n", True),
        ("  Rectangle ROI 1\n    Mean       n/a\n", False),
        ("  Rectangle ROI 1\n", False),
        ("    Mean       42.50    HU\n", False),
    ],
)
def test_txt_export_requires_roi_and_numeric_mean(
    tmp_path: Path, content: str, expected: bool
) -> None:
    path = tmp_path / "roi.txt"
    path.write_text(content, encoding="utf-8")
    assert _export_has_roi(path, "TXT") is expected


@pytest.mark.parametrize(
    ("rows", "expected"),
    [
        ([["  Rectangle ROI 1"], ["Mean", 42.5], ["Pixels", 4]], True),
        ([["  Rectangle ROI 1"], ["Pixels", 4]], True),
        ([["  Rectangle ROI 1"], ["Mean", "n/a"]], False),
        ([["  Rectangle ROI 1"], ["Pixels", 0]], False),
        ([["Mean", 42.5], ["Pixels", 4]], False),
    ],
)
def test_xlsx_export_requires_roi_and_numeric_statistic(
    tmp_path: Path, rows: list[list[object]], expected: bool
) -> None:
    path = tmp_path / "roi.xlsx"
    _write_xlsx(path, rows)
    assert _export_has_roi(path, "XLSX") is expected


def test_recorder_accepts_only_the_known_jpegls_warning(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(sys, "excepthook", sys.excepthook)
    monkeypatch.setattr(threading, "excepthook", threading.excepthook)
    monkeypatch.setattr(QDialog, "exec", QDialog.exec)
    monkeypatch.setattr(QMessageBox, "exec", QMessageBox.exec)
    for name in ("critical", "warning", "information", "question"):
        monkeypatch.setattr(QMessageBox, name, getattr(QMessageBox, name))
    recorder = _FailureRecorder()
    recorder.install()
    assert (
        QMessageBox.warning(
            None,
            "JPEG-LS Image Warning",
            "JPEG-LS transfer syntax detected.\n\nPixel values may not be correct.",
        )
        == QMessageBox.StandardButton.Ok
    )
    assert recorder.failures == []
    QMessageBox.warning(None, "Unexpected Warning", "Something else")
    assert recorder.failures == ["UNEXPECTED_MESSAGE_BOX"]


def test_run_smoke_records_cleanup_failure_before_finalizing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FakeWindow:
        def show(self) -> None:
            pass

        def close(self) -> None:
            raise RuntimeError("cleanup failed")

    class FakeEventLoop:
        def processEvents(self) -> None:
            pass

    class FakeApplication:
        def __init__(self) -> None:
            self.current_studies: dict[str, object] = {}
            self.main_window = FakeWindow()
            self.app = FakeEventLoop()

    monkeypatch.setattr(_FailureRecorder, "install", lambda self: None)
    monkeypatch.setattr(frozen_app_smoke, "_open_folder", lambda *args: True)
    monkeypatch.setattr(
        frozen_app_smoke,
        "_export_roi_statistics",
        lambda *args: dict.fromkeys(EXPORT_FORMATS, True),
    )
    monkeypatch.setattr(frozen_app_smoke, "_input_folder", lambda *args: Path("unused"))
    monkeypatch.setattr(frozen_app_smoke, "run_scenarios", lambda _ctx: {"mpr": True})
    report = run_smoke(FakeApplication(), Path("unused"), streams_missing=False)
    assert report["opened"] is True
    assert report["failures"] == ["EXCEPTION:RuntimeError"]
    assert report["passed"] is False


def test_recorder_uninstall_restores_qt_and_hooks() -> None:
    from PySide6.QtWidgets import QDialog, QMessageBox

    originals = (sys.excepthook, QMessageBox.critical, QDialog.exec, QMessageBox.exec)
    recorder = _FailureRecorder()
    recorder.install()
    assert QMessageBox.critical is not originals[1]
    recorder.uninstall()
    after = (sys.excepthook, QMessageBox.critical, QDialog.exec, QMessageBox.exec)
    assert after == originals


def test_run_smoke_restores_qt_hooks_on_base_exception(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from PySide6.QtWidgets import QDialog, QMessageBox

    class FakeWindow:
        def show(self) -> None:
            pass

    class FakeEventLoop:
        def processEvents(self) -> None:
            pass

    class FakeApplication:
        def __init__(self) -> None:
            self.current_studies: dict[str, object] = {}
            self.main_window = FakeWindow()
            self.app = FakeEventLoop()

    def interrupt(*_args: object) -> bool:
        raise KeyboardInterrupt

    originals = (QMessageBox.critical, QDialog.exec, QMessageBox.exec)
    monkeypatch.setattr(frozen_app_smoke, "_input_folder", lambda *args: Path("unused"))
    monkeypatch.setattr(frozen_app_smoke, "_open_folder", interrupt)
    app = FakeApplication()
    folder = Path("unused")
    with pytest.raises(KeyboardInterrupt):
        run_smoke(app, folder, streams_missing=False)
    after = (QMessageBox.critical, QDialog.exec, QMessageBox.exec)
    assert after == originals
