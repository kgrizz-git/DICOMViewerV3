"""QA CT batch and MRI compare orchestration.

Inputs: the application and its QA facade callbacks, plus batch requests/results.
Outputs: worker/progress lifecycle, result dialog ownership and export callbacks.
Requirements: Qt and the QA workers. No runtime import of the facade.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any, Protocol

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QProgressDialog

from gui.dialogs.acr_ct_qa_dialog import prompt_acr_ct_options
from gui.dialogs.ct_batch_result_dialog import create_ct_batch_result_dialog
from gui.dialogs.ct_batch_select_dialog import prompt_batch_series_selection
from gui.dialogs.mri_compare_result_dialog import create_mri_compare_result_dialog
from gui.progress_dialog_utils import close_progress_dialog
from gui.qa_ct_batch_export import (
    save_ct_batch_csv,
    save_ct_batch_json,
    save_ct_batch_xlsx,
)
from gui.qa_module_image_tempdir import (
    cleanup_batch_worker_temp_dirs,
)
from qa.analysis_types import (
    CTBatchResult,
    MRIBatchResult,
    MRICompareRequest,
    QARequest,
    QAResult,
)
from qa.worker import QABatchWorker, QACTBatchWorker
from version import __version__ as APP_VERSION


class QABatchCallbacks(Protocol):
    """Facade methods invoked by worker and results-dialog callbacks."""

    def start_ct_batch_worker(
        self, requests: list[QARequest], labels: list[str]
    ) -> None: ...
    def show_ct_batch_result_dialog(
        self, worker: QACTBatchWorker, batch: CTBatchResult
    ) -> None: ...
    def export_ct_batch_xlsx(self, batch: CTBatchResult) -> None: ...
    def export_ct_batch_json(self, batch: CTBatchResult) -> None: ...
    def export_ct_batch_csv(self, batch: CTBatchResult) -> None: ...
    def show_mri_compare_result_dialog(
        self, batch: MRIBatchResult, *, json_inputs: dict[str, Any] | None = None
    ) -> None: ...
    def export_mri_compare_json(
        self, batch: MRIBatchResult, inputs: dict[str, Any] | None = None
    ) -> None: ...
    def open_path_in_system_viewer(self, path: str) -> None: ...
    def note_mri_compare_dialog_closed(self, *_args: Any) -> None: ...


def open_acr_ct_batch_analysis(app: Any, facade: QABatchCallbacks) -> None:
    """
    Open the Stage 1 batch ACR CT (pylinac) analysis flow (Feature 2).

    Prompts a checkbox-list series selection (plus "Add folder..."),
    collects one shared CT options set applied to every selected series,
    then runs ``QACTBatchWorker`` and shows the batch summary dialog. No
    per-series modal -- all failures are collected into the final dialog.
    """
    selection = prompt_batch_series_selection(
        app.main_window,
        app.dicom_organizer,
        app._file_series_coordinator.get_file_path_for_dataset,
        open_folder=lambda: app.file_dialog.open_folder(app.main_window),
    )
    if selection is None:
        return
    requests, labels = selection

    vanilla_def = app.config_manager.get_acr_qa_vanilla_pylinac()
    embed_def = app.config_manager.get_acr_qa_embed_module_images_in_xlsx()
    ct_opts = prompt_acr_ct_options(
        app.main_window,
        vanilla_pylinac_default=vanilla_def,
        embed_module_images_default=embed_def,
    )
    if ct_opts is None:
        return
    ct_scan_tol, ct_origin_slice, ct_vanilla, ct_embed = ct_opts
    app.config_manager.set_acr_qa_vanilla_pylinac(ct_vanilla)
    app.config_manager.set_acr_qa_embed_module_images_in_xlsx(ct_embed)

    requests = [
        replace(
            req,
            origin_slice=ct_origin_slice,
            scan_extent_tolerance_mm=float(ct_scan_tol),
            vanilla_pylinac=ct_vanilla,
            embed_module_images_in_xlsx=ct_embed,
        )
        for req in requests
    ]

    facade.start_ct_batch_worker(requests, labels)


def start_ct_batch_worker(
    app: Any, facade: QABatchCallbacks, requests: list[QARequest], labels: list[str]
) -> None:
    """
    Launch a ``QACTBatchWorker`` for a batch ACR CT run.

    Shows an N-of-M progress dialog updated on ``series_completed``, then
    the batch summary dialog on ``batch_result_ready``.
    """
    total = len(requests)
    progress = QProgressDialog(
        f"Running ACR CT batch analysis (0 of {total})...",
        "Cancel",
        0,
        total,
        app.main_window,
    )
    progress.setWindowTitle("ACR CT Phantom Analysis — Batch")
    progress.setWindowModality(Qt.WindowModality.WindowModal)
    progress.setWindowFlags(progress.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)
    progress.show()
    progress.activateWindow()
    progress.raise_()

    worker = QACTBatchWorker(requests, labels, app_version=APP_VERSION)
    app._qa_ct_batch_worker = worker

    def on_cancel() -> None:
        worker.cancel()
        app.main_window.update_status(
            "ACR CT batch analysis cancelled (best-effort); finishing in-flight series."
        )

    progress.canceled.connect(on_cancel)

    def on_series_completed(done: int, total_: int, _result: QAResult) -> None:
        progress.setValue(done)
        progress.setLabelText(f"Running ACR CT batch analysis ({done} of {total_})...")

    def on_batch_result(batch: CTBatchResult) -> None:
        close_progress_dialog(progress)
        facade.show_ct_batch_result_dialog(worker, batch)

    worker.series_completed.connect(on_series_completed)
    worker.batch_result_ready.connect(on_batch_result)
    worker.finished.connect(lambda: close_progress_dialog(progress))
    worker.start()


def show_ct_batch_result_dialog(
    app: Any, facade: QABatchCallbacks, worker: QACTBatchWorker, batch: CTBatchResult
) -> None:
    """
    Show the non-modal batch summary and keep its worker temp dirs until
    this dialog is destroyed. A late destroy clears the app slot only
    while that slot still points at this dialog.
    """
    if not batch.run_results:
        cleanup_batch_worker_temp_dirs(worker)
        return

    if app._ct_batch_result_dialog is not None:
        app._ct_batch_result_dialog.close()
    dialog = create_ct_batch_result_dialog(
        app.main_window,
        batch,
        on_save_xlsx_clicked=lambda: facade.export_ct_batch_xlsx(batch),
        on_save_json_clicked=lambda: facade.export_ct_batch_json(batch),
        on_save_csv_clicked=lambda: facade.export_ct_batch_csv(batch),
    )

    def on_dialog_destroyed(*_args: Any) -> None:
        """Leave a replacement dialog in the slot when this one is destroyed late."""
        if app._ct_batch_result_dialog is dialog:
            app._ct_batch_result_dialog = None
        cleanup_batch_worker_temp_dirs(worker)

    dialog.destroyed.connect(on_dialog_destroyed)
    app._ct_batch_result_dialog = dialog
    dialog.activateWindow()
    dialog.raise_()
    dialog.show()


def export_ct_batch_xlsx(app: Any, batch: CTBatchResult) -> None:
    """Offer XLSX export for a finished ACR CT batch (Feature 3 reuse)."""
    save_ct_batch_xlsx(app, batch)


def export_ct_batch_json(app: Any, batch: CTBatchResult) -> None:
    """Offer JSON export for a finished ACR CT batch (per-run document array)."""
    save_ct_batch_json(app, batch)


def export_ct_batch_csv(app: Any, batch: CTBatchResult) -> None:
    """Offer headline-first CSV export for a finished ACR CT batch."""
    save_ct_batch_csv(app, batch)


def start_mri_batch_worker(
    app: Any,
    facade: QABatchCallbacks,
    base_request: QARequest,
    compare_request: MRICompareRequest,
    *,
    json_inputs: dict[str, Any] | None,
) -> None:
    """
    Launch a QABatchWorker for compare-mode MRI analysis.

    Shows a progress dialog, then on completion calls the compare result
    dialog and JSON export.

    Args:
        base_request: Base QARequest carrying shared options (DICOM paths,
            echo, scan-extent, etc.).  The first run's LC config overrides
            the LC fields on this request inside the batch runner.
        compare_request: MRICompareRequest with 1-3 LcRunConfig rows.
        json_inputs: Dict of top-level inputs to embed in the compare JSON.
    """
    n_runs = len(compare_request.run_configs)
    progress = QProgressDialog(
        f"Running ACR MRI Large compare analysis ({n_runs} run(s))...",
        "Cancel",
        0,
        0,
        app.main_window,
    )
    progress.setWindowTitle("ACR MRI Phantom Analysis — Compare Mode")
    progress.setWindowModality(Qt.WindowModality.WindowModal)
    progress.setWindowFlags(progress.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)
    progress.show()
    progress.activateWindow()
    progress.raise_()

    state = {"cancelled": False}

    def on_cancel() -> None:
        state["cancelled"] = True
        app.main_window.update_status("QA batch analysis cancelled (best-effort).")
        progress.close()

    progress.canceled.connect(on_cancel)

    app._qa_batch_worker = QABatchWorker(
        base_request, compare_request, app_version=APP_VERSION
    )

    def on_batch_result(batch: MRIBatchResult) -> None:
        if state["cancelled"]:
            app.main_window.update_status(
                "Ignored late QA batch result after cancellation."
            )
            return
        close_progress_dialog(progress)
        facade.show_mri_compare_result_dialog(batch, json_inputs=json_inputs)

    app._qa_batch_worker.batch_result_ready.connect(on_batch_result)
    app._qa_batch_worker.finished.connect(lambda: close_progress_dialog(progress))
    app._qa_batch_worker.start()


def note_mri_compare_dialog_closed(app: Any, *_args: Any) -> None:
    """Clear compare-results dialog reference after WA_DeleteOnClose."""
    app._mri_compare_result_dialog = None


def show_mri_compare_result_dialog(
    app: Any,
    facade: QABatchCallbacks,
    batch: MRIBatchResult,
    *,
    json_inputs: dict[str, Any] | None = None,
) -> None:
    """
    Show a non-modal compare summary matching plan section 1.6.

    Presents a table (metrics × runs) including low-contrast score,
    pylinac ``vanilla_equivalent`` (from ``pylinac_analysis_profile``),
    LC parameters, and warning summaries; a details area lists full
    warnings/errors. User saves JSON via **Save comparison JSON**;
    **Open PDF** appears when a combined PDF path exists.

    Args:
        batch: MRIBatchResult from ``QABatchWorker``.
        json_inputs: Top-level inputs dict for optional JSON export.
    """
    if not batch.run_configs:
        return

    if app._mri_compare_result_dialog is not None:
        app._mri_compare_result_dialog.close()
        app._mri_compare_result_dialog = None

    dialog = create_mri_compare_result_dialog(
        app.main_window,
        batch,
        on_save_json_clicked=lambda: facade.export_mri_compare_json(batch, json_inputs),
        on_open_pdf=facade.open_path_in_system_viewer,
        on_destroyed=facade.note_mri_compare_dialog_closed,
    )
    app._mri_compare_result_dialog = dialog
    dialog.activateWindow()
    dialog.raise_()
    dialog.show()
