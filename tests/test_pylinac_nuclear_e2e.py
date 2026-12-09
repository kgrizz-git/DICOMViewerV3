"""
Gate B end-to-end smoke for the nuclear QC flow (plan Gate B).

Drives the REAL QAAppFacade.open_nuclear_qc_analysis path: real options ->
real QAAnalysisWorker thread -> real pylinac.nuclear -> real JSON export, on a
local IAEA NMQC image when available, otherwise a reviewed synthetic planar
fixture in CI. Only the modal prompts are auto-answered (the options
dialog is stubbed; the result message box is recorded instead of shown), which
is exactly what a manual tester would click through.

The IAEA archive is never downloaded in CI.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from qt_widget_scope import widget_scope

import gui.qa_app_facade as facade_mod
from gui.qa_app_facade import QAAppFacade
from qa.analysis_types import PlanarUniformityOptions, QAResult

pytestmark = pytest.mark.qt

_SAMPLE_ROOT = os.environ.get("DICOMVIEWER_NMQC_SAMPLE_PATH")

_UNIFORMITY = "Uniformity/UNIFORMIDAD_1_Ok.dcm"
_SYNTHETIC_PLANAR = (
    Path(__file__).parent / "fixtures" / "dicom_nuclear" / "synthetic_nm_planar_uniformity.dcm"
)


def _preferred_planar_sample() -> Path:
    """Use the configured IAEA sample locally; CI uses the synthetic fixture."""
    if _SAMPLE_ROOT:
        candidate = Path(_SAMPLE_ROOT) / _UNIFORMITY
        if candidate.exists():
            return candidate
    return _SYNTHETIC_PLANAR


@pytest.fixture(autouse=True)
def _destroy_leaked_widgets():
    """Destroy the parentless QWidget test double created by this module."""
    with widget_scope():
        yield


def _make_main_window():
    """A real QWidget so it can parent QMessageBox/QProgressDialog."""
    from PySide6.QtWidgets import QWidget

    class _MainWindow(QWidget):
        def __init__(self):
            super().__init__()
            self.status: list[str] = []

        def update_status(self, msg: str) -> None:
            self.status.append(msg)

    return _MainWindow()


class _FileDialog:
    def __init__(self, path: str):
        self._path = path

    def open_files(self, parent=None):
        return [self._path]


class _FakeApp:
    def __init__(self, sample_path: str, json_out: str):
        self.main_window = _make_main_window()
        self.file_dialog = _FileDialog(sample_path)
        self._json_out = json_out
        self._qa_worker = None

    def _resolve_focused_series_ordered_paths(self):
        # No focused series -> facade falls through to the file picker.
        return "", "", "", [], []

    def _prompt_save_path(self, title, default_name, filter_text, *, remember_pylinac_output_dir=False):
        return self._json_out


def test_nuclear_qc_end_to_end_preferred_iaea_or_synthetic(qapp, tmp_path, monkeypatch) -> None:
    import contextlib

    from PySide6.QtCore import QEventLoop, QTimer
    from PySide6.QtWidgets import QApplication

    sample = _preferred_planar_sample()
    assert sample.exists(), f"missing nuclear fixture: {sample.name}"

    json_out = str(tmp_path / "nuclear_e2e.json")
    app = _FakeApp(str(sample), json_out)
    fac = QAAppFacade(app)

    # Auto-answer the options dialog (manual tester clicks OK with defaults).
    monkeypatch.setattr(
        facade_mod, "prompt_nuclear_options", lambda parent=None: PlanarUniformityOptions()
    )

    # The facade imports show_nuclear_result_dialog locally from the dialog
    # module; stub it there. Instead of exec()-ing the modal, build the REAL
    # dialog and drive its real Export JSON handler (manual tester clicks it).
    import gui.dialogs.nuclear_result_dialog as nrd

    captured: dict[str, QAResult] = {}

    def _fake_show(parent, title, result, **kwargs):
        captured["result"] = result
        dlg = nrd.NuclearResultDialog(result, title=title, parent=parent, **kwargs)
        dlg._export_json()
        dlg.deleteLater()

    monkeypatch.setattr(nrd, "show_nuclear_result_dialog", _fake_show)

    fac.open_nuclear_qc_analysis()

    # Wait on the event loop for the queued cross-thread result. The watchdog
    # only guards against a hung worker; it is not a performance budget. The
    # full suite runs one coverage-instrumented process per core, so a normally
    # ~2 s analysis can spend a long time waiting for CPU on a loaded host.
    worker = app._qa_worker
    assert worker is not None, "worker was not started"
    timed_out = {"value": False}
    if "result" not in captured and not worker.isFinished():
        loop = QEventLoop()
        watchdog = QTimer()
        watchdog.setSingleShot(True)

        def _on_watchdog() -> None:
            timed_out["value"] = True
            loop.quit()

        watchdog.timeout.connect(_on_watchdog)
        worker.result_ready.connect(loop.quit)
        worker.finished.connect(loop.quit)
        try:
            # Deliver a result that was emitted just before these connections
            # were added: Qt snapshots receivers at emit time, so that emission
            # cannot call loop.quit().
            QApplication.processEvents()
            if "result" not in captured and not worker.isFinished():
                watchdog.start(120_000)
                loop.exec()
        finally:
            watchdog.stop()
            for signal, slot in (
                (watchdog.timeout, _on_watchdog),
                (worker.result_ready, loop.quit),
                (worker.finished, loop.quit),
            ):
                with contextlib.suppress(RuntimeError, TypeError):
                    signal.disconnect(slot)
    QApplication.processEvents()

    # Always join before asserting. run() emits the result as its final
    # statement, so a joined worker is about to exit; an unjoined one can be
    # destroyed with this test frame, and "QThread: Destroyed while thread is
    # still running" aborts the whole xdist worker. The escalation below runs
    # only when the watchdog has already reported a stuck analysis.
    if not worker.wait(5_000):
        worker.requestInterruption()
        worker.quit()
        stopped = worker.wait(5_000)
        if not stopped:
            worker.terminate()
            stopped = worker.wait(5_000)
        raise AssertionError(
            "QA worker outlived the result wait and was stopped during teardown "
            f"(stopped: {stopped}, running: {worker.isRunning()}, "
            f"watchdog fired: {timed_out['value']})"
        )

    # Result captured and successful.
    result = captured.get("result")
    assert result is not None, (
        "no result reached the result dialog "
        f"(watchdog fired: {timed_out['value']})"
    )
    assert result.success is True, result.errors
    assert result.metrics["frame_count"] >= 1
    assert result.pylinac_analysis_profile["module"] == "pylinac.nuclear"

    # JSON export was written with the nuclear payload.
    assert Path(json_out).exists(), "JSON export was not written"
    with open(json_out, encoding="utf-8") as handle:
        doc = json.load(handle)
    assert doc["run"]["analysis_type"] == "nuclear_planar_uniformity"
    assert doc["run"]["status"] == "success"
    assert doc["pylinac_analysis_profile"]["nuclear_analysis_class"] == "PlanarUniformity"
    assert "Frame 1" in doc["raw_pylinac"]
    assert doc["inputs"]["nuclear_analysis_class"] == "PlanarUniformity"

    app.main_window.deleteLater()
