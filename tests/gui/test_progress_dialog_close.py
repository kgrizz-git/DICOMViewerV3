"""Finishing work must not look like a cancel (real ``QProgressDialog``).

``QProgressDialog`` emits ``canceled`` from its close event. Closing a build's
progress dialog when the build finishes therefore ran the cancel handler, and
every finished MPR was dropped as stale. The lifecycle tests used a
``MagicMock`` dialog, which never emits anything, so they could not see it.
These tests use a real dialog wired exactly as the app wires it.
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from mpr_lifecycle_harness import (
    FakeWorker,
    _make_controller,
    _make_result,
    _register_worker,
)
from PySide6.QtWidgets import QProgressDialog

from gui.progress_dialog_utils import close_progress_dialog


def _dialog() -> QProgressDialog:
    dialog = QProgressDialog("Working", "Cancel", 0, 100)
    dialog.setMinimumDuration(0)
    dialog.setAutoClose(True)
    dialog.setAutoReset(True)
    dialog.show()
    return dialog


def test_plain_close_emits_canceled(qapp) -> None:
    """Documents the Qt behaviour the helper exists for."""
    dialog = _dialog()
    hits: list[int] = []
    dialog.canceled.connect(lambda: hits.append(1))
    dialog.close()
    assert hits == [1]


def test_close_progress_dialog_does_not_emit_canceled(qapp) -> None:
    dialog = _dialog()
    hits: list[int] = []
    dialog.canceled.connect(lambda: hits.append(1))
    close_progress_dialog(dialog)
    assert hits == []
    assert not dialog.isVisible()
    assert not dialog.signalsBlocked()


def test_close_progress_dialog_accepts_none_and_test_doubles() -> None:
    close_progress_dialog(None)

    class _Double:
        closed = False

        def close(self) -> None:
            self.closed = True

    double = _Double()
    close_progress_dialog(double)
    assert double.closed


def test_finished_mpr_build_is_activated_with_a_real_dialog(qapp) -> None:
    ctrl, _app = _make_controller()
    worker = FakeWorker()
    _register_worker(ctrl, 0, worker)
    dialog = _dialog()
    dialog.canceled.connect(lambda: ctrl._cancel_mpr_worker(0))  # as in the app
    with patch.object(ctrl, "_activate_mpr") as activate:
        ctrl._on_mpr_build_finished(
            0, worker, 0, ("ST", "SE"), 0, _make_result(), None, "Axial", dialog,
        )
    activate.assert_called_once()
    assert not dialog.isVisible()


def test_failed_mpr_build_still_reports_its_error_with_a_real_dialog(qapp) -> None:
    ctrl, _app = _make_controller()
    worker = FakeWorker()
    _register_worker(ctrl, 0, worker)
    dialog = _dialog()
    dialog.canceled.connect(lambda: ctrl._cancel_mpr_worker(0))
    with patch("gui.mpr_controller.QMessageBox") as box:
        ctrl._on_mpr_build_error(
            0, worker, 0, ("ST", "SE"), 0, "/private/path/boom", dialog
        )
    box.critical.assert_called_once()
    message = box.critical.call_args.args[2]
    assert "withheld" in message
    assert "boom" not in message
    assert "/private/path" not in message


def test_cancel_click_still_retires_the_mpr_build(qapp) -> None:
    ctrl, _app = _make_controller()
    worker = FakeWorker()
    _register_worker(ctrl, 0, worker)
    dialog = _dialog()
    dialog.canceled.connect(lambda: ctrl._cancel_mpr_worker(0))
    dialog.canceled.emit()  # what the Cancel button does
    assert 0 not in ctrl._workers
    with patch.object(ctrl, "_activate_mpr") as activate:
        ctrl._on_mpr_build_finished(
            0, worker, 0, ("ST", "SE"), 0, _make_result(), None, "Axial", dialog,
        )
    activate.assert_not_called()


def test_successful_qa_run_does_not_report_cancelled(qapp, monkeypatch) -> None:
    import gui.qa_app_facade as facade_module
    from gui.qa_app_facade import QAAppFacade
    from qa.analysis_types import QARequest, QAResult

    class _Signal:
        def __init__(self) -> None:
            self._callbacks = []

        def connect(self, callback) -> None:
            self._callbacks.append(callback)

        def emit(self, *args) -> None:
            for callback in self._callbacks:
                callback(*args)

    class _Worker:
        def __init__(self) -> None:
            self.result_ready = _Signal()
            self.finished = _Signal()
            self.started = False

        def start(self) -> None:
            self.started = True

    dialogs: list[QProgressDialog] = []
    real_dialog = QProgressDialog

    def _make_dialog(*args):
        args = list(args)
        args[-1] = None  # fake app has no QWidget parent
        dialog = real_dialog(*args)
        dialogs.append(dialog)
        return dialog

    worker = _Worker()
    monkeypatch.setattr(facade_module, "QProgressDialog", _make_dialog)
    monkeypatch.setattr(facade_module, "QAAnalysisWorker", lambda _request: worker)
    monkeypatch.setattr(QAAppFacade, "show_qa_result_dialog", lambda *args: None)
    monkeypatch.setattr(QAAppFacade, "offer_open_single_run_pdf", lambda *args: None)
    monkeypatch.setattr(QAAppFacade, "export_qa_results", lambda *args, **kwargs: None)
    app = SimpleNamespace(
        main_window=MagicMock(),
        _prompt_save_path=MagicMock(return_value=""),
        _qa_worker=None,
    )

    QAAppFacade(app).start_qa_worker(
        QARequest("acr_ct"),
        progress_title="Synthetic",
        progress_label="Synthetic run",
        result_dialog_title="Synthetic result",
        json_default_stem="synthetic",
    )
    dialog = dialogs[0]
    assert worker.started
    assert dialog.isVisible()
    worker.result_ready.emit(
        QAResult(success=True, analysis_type="acr_ct", num_images=1)
    )
    assert not dialog.isVisible()
    worker.finished.emit()
    assert not any(
        "cancelled" in str(call.args[0]).lower()
        for call in app.main_window.update_status.call_args_list
    )
