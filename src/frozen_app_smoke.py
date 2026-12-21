"""Functional smoke of the real application, for checking built executables.

Run by ``scripts/check_frozen_app.py`` as
``<app> --app-smoke <input-dir> --app-smoke-report <file>``. It opens a folder
through the drag-and-drop signal, draws an ROI and exports its statistics in
every format, then runs the core-feature scenarios from ``app_smoke_scenarios``.
It runs after normal startup so that missing modules, worker threads and stream
handling behave as they do for users.

The report holds fixed strings, counts, booleans and module names only: no paths,
DICOM values or exception text. This module must not import ``main``, which is
already running as ``__main__``.
"""

from __future__ import annotations

import csv
import itertools
import json
import math
import re
import shutil
import sys
import tempfile
import threading
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from PySide6.QtCore import QPointF
from PySide6.QtWidgets import QDialog, QMessageBox

from app_smoke_scenarios import ScenarioContext, run_scenarios, write_synthetic_ct
from core.roi_export_service import run_export

SMOKE_FLAG = "--app-smoke"
REPORT_FLAG = "--app-smoke-report"
REPORT_SCHEMA = "frozen-app-smoke/v2"
LOAD_TIMEOUT_SECONDS = 120.0
EXPORT_FORMATS = ("TXT", "CSV", "XLSX")
_TXT_MEAN_STATISTIC = re.compile(
    r"^\s*Mean\s+[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:\s|$)", re.MULTILINE
)
_JPEGLS_WARNING_TITLE = "JPEG-LS Image Warning"
_JPEGLS_WARNING_PREFIX = "JPEG-LS transfer syntax detected."
_MESSAGE_BOX_NAMES = ("critical", "warning", "information", "question")


class _FailureRecorder:
    """Record uncaught exceptions and unexpected dialogs instead of blocking."""

    def __init__(self) -> None:
        self.failures: list[str] = []
        self._saved: tuple[Any, ...] | None = None

    def exception_hook(self, exctype: type[BaseException], value: Any, _tb: Any) -> None:
        self.record_exception(exctype, value)

    def record_exception(self, exctype: type[BaseException], value: Any) -> None:
        detail = f"EXCEPTION:{exctype.__name__}"
        if isinstance(value, ModuleNotFoundError) and value.name:
            detail += f":{value.name}"
        self.failures.append(detail)

    def install(self) -> None:
        self._saved = (
            sys.excepthook,
            threading.excepthook,
            {name: QMessageBox.__dict__[name] for name in _MESSAGE_BOX_NAMES},
            {kind: kind.__dict__.get("exec") for kind in (QDialog, QMessageBox)},
        )
        sys.excepthook = self.exception_hook
        threading.excepthook = lambda args: self.record_exception(
            args.exc_type, args.exc_value
        )

        def message_box(*args: Any, **kwargs: Any) -> QMessageBox.StandardButton:
            title = args[1] if len(args) > 1 else kwargs.get("title", "")
            text = args[2] if len(args) > 2 else kwargs.get("text", "")
            # The decoder fixture folder includes JPEG-LS; displaying it raises
            # the app's known JPEG-LS warning, which is not a smoke failure.
            if (
                title == _JPEGLS_WARNING_TITLE
                and isinstance(text, str)
                and text.startswith(_JPEGLS_WARNING_PREFIX)
            ):
                return QMessageBox.StandardButton.Ok
            self.failures.append("UNEXPECTED_MESSAGE_BOX")
            return QMessageBox.StandardButton.Cancel

        def dialog_exec(*_args: Any, **_kwargs: Any) -> int:
            self.failures.append("UNEXPECTED_DIALOG")
            return int(QDialog.DialogCode.Rejected.value)

        for name in _MESSAGE_BOX_NAMES:
            setattr(QMessageBox, name, staticmethod(message_box))
        for dialog_type in (QDialog, QMessageBox):
            dialog_type.exec = dialog_exec

    def uninstall(self) -> None:
        """Restore everything :meth:`install` replaced."""
        if self._saved is None:
            return
        excepthook, thread_hook, boxes, execs = self._saved
        sys.excepthook, threading.excepthook = excepthook, thread_hook
        for name, original in boxes.items():
            setattr(QMessageBox, name, original)
        for kind, original in execs.items():
            if original is None:
                delattr(kind, "exec")
            else:
                kind.exec = original


def _pump_until(app: Any, done: Callable[[], bool], timeout: float) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        app.app.processEvents()
        if done():
            return True
        time.sleep(0.01)
    return False


def _counts(app: Any) -> dict[str, int]:
    studies = app.current_studies or {}
    series = [datasets for group in studies.values() for datasets in group.values()]
    return {
        "studies": len(studies),
        "series": len(series),
        "instances": sum(len(datasets) for datasets in series),
    }


def _image_shown(app: Any) -> bool:
    viewer = app.image_viewer
    return (
        viewer is not None
        and viewer.image_item is not None
        and not viewer.image_item.pixmap().isNull()
    )


def _input_folder(fixtures: Path, scratch: Path) -> Path:
    """Copy the fixtures beside a synthetic CT series so one open loads both."""
    combined = scratch / "input"
    combined.mkdir()
    for source in fixtures.glob("*.dcm"):
        shutil.copy2(source, combined / source.name)
    write_synthetic_ct(combined)
    return combined


def _open_folder(app: Any, folder: Path, recorder: _FailureRecorder) -> bool:
    expected = sum(1 for _ in folder.glob("*.dcm"))
    app.main_window.open_files_from_paths_requested.emit([str(folder)])
    _pump_until(
        app,
        lambda: bool(recorder.failures)
        or (_counts(app)["instances"] >= expected and _image_shown(app)),
        LOAD_TIMEOUT_SECONDS,
    )
    return (
        expected > 0 and _counts(app)["instances"] == expected and _image_shown(app)
    )


def _draw_roi(app: Any) -> tuple[str, str] | None:
    """Draw one rectangle on the focused pane and return its series key."""
    index = app.focused_subwindow_index
    managers = app.subwindow_managers[index]
    data = app.subwindow_data[index]
    key = (data["current_study_uid"], data["current_series_uid"])
    roi_manager = managers["roi_manager"]
    roi_manager.set_current_slice(*key, data["current_slice_index"])
    roi_manager.start_drawing(QPointF(8, 8), "rectangle")
    roi_manager.update_drawing(QPointF(40, 32), app.image_viewer.scene)
    return key if roi_manager.finish_drawing() is not None else None


def _row_has_roi_statistic(cells: Sequence[object]) -> bool:
    for label, value in itertools.pairwise(cells):
        if not isinstance(label, str):
            continue
        normalized = label.strip()
        if normalized not in {"Mean", "Pixels"}:
            continue
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            continue
        if not math.isfinite(float(value)):
            continue
        if normalized == "Pixels" and value <= 0:
            continue
        return True
    return False


def _xlsx_has_roi_statistic(path: Path) -> bool:
    from openpyxl import load_workbook

    workbook = load_workbook(path, read_only=True)
    has_roi = False
    has_numeric_stat = False
    try:
        for sheet in workbook.worksheets:
            for row in sheet.iter_rows(values_only=True):
                cells = list(row)
                if any(isinstance(cell, str) and "ROI 1" in cell for cell in cells):
                    has_roi = True
                if not has_numeric_stat:
                    has_numeric_stat = _row_has_roi_statistic(cells)
                if has_roi and has_numeric_stat:
                    return True
        return False
    finally:
        workbook.close()


def _export_has_roi(path: Path, format_key: str) -> bool:
    if format_key == "TXT":
        text = path.read_text(encoding="utf-8")
        return "ROI 1" in text and bool(_TXT_MEAN_STATISTIC.search(text))
    if format_key == "CSV":
        with path.open(encoding="utf-8-sig", newline="") as stream:
            # Column 4 is the shape and column 10 the pixel count.
            return any(
                len(row) > 10
                and row[4] == "rectangle"
                and row[10].isdigit()
                and int(row[10]) > 0
                for row in csv.reader(stream)
            )
    return _xlsx_has_roi_statistic(path)


def _export_roi_statistics(app: Any, recorder: _FailureRecorder) -> dict[str, bool]:
    results: dict[str, bool] = dict.fromkeys(EXPORT_FORMATS, False)
    key = _draw_roi(app)
    if key is None:
        recorder.failures.append("ROI_NOT_CREATED")
        return results
    with tempfile.TemporaryDirectory() as folder:
        for format_key in EXPORT_FORMATS:
            target = Path(folder) / f"roi.{format_key.lower()}"
            try:
                run_export(
                    str(target),
                    format_key,
                    [key],
                    app.current_studies,
                    app.subwindow_managers,
                    False,
                )
                results[format_key] = _export_has_roi(target, format_key)
            except Exception as error:
                recorder.record_exception(type(error), error)
    return results


def run_smoke(app: Any, folder: Path, *, streams_missing: bool) -> dict[str, object]:
    """Drive the application and return a path-free report."""
    recorder = _FailureRecorder()
    recorder.install()
    opened = False
    exports: dict[str, bool] = dict.fromkeys(EXPORT_FORMATS, False)
    scenarios: dict[str, bool] = {}
    try:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as scratch:
            try:
                app.main_window.show()
                opened = _open_folder(
                    app, _input_folder(folder, Path(scratch)), recorder
                )
                if opened:
                    exports = _export_roi_statistics(app, recorder)
                    context = ScenarioContext(
                        app, Path(scratch), recorder.failures.append
                    )
                    scenarios = run_scenarios(context)
            except Exception as error:
                recorder.record_exception(type(error), error)
        # Snapshot UI state before closing; finalize the report only after cleanup
        # so a recorded cleanup/slot failure can still fail the run.
        counts = _counts(app)
        try:
            app.main_window.close()
            app.app.processEvents()
        except Exception as error:
            recorder.record_exception(type(error), error)
    finally:
        recorder.uninstall()
    passed = opened and all(exports.values()) and all(scenarios.values())
    return {
        "schema": REPORT_SCHEMA,
        "passed": passed and bool(scenarios) and not recorder.failures,
        "frozen": bool(getattr(sys, "frozen", False)),
        "streams_missing": streams_missing,
        "opened": opened,
        "counts": counts,
        "exports": exports,
        "scenarios": scenarios,
        "failures": list(dict.fromkeys(recorder.failures)),
    }


def main(app: Any, argv: Sequence[str], *, streams_missing: bool) -> int:
    """Run the smoke for ``--app-smoke <dir> --app-smoke-report <file>``."""
    arguments = list(argv)
    if len(arguments) != 4 or arguments[0] != SMOKE_FLAG or arguments[2] != REPORT_FLAG:
        return 2
    report = run_smoke(app, Path(arguments[1]), streams_missing=streams_missing)
    Path(arguments[3]).write_text(
        json.dumps(report, sort_keys=True, separators=(",", ":")), encoding="utf-8"
    )
    return 0 if report["passed"] else 1
