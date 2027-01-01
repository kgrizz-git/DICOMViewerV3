"""Shared QA preflight, result dialogs, file opening and result exports.

Inputs: application, QA warnings/results and requested export destinations.
Outputs: plain-text dialogs, JSON/CSV/XLSX results and deferred file opening.
Requirements: Qt and QA export helpers. No runtime import of the facade.
"""

from __future__ import annotations

import json
import os
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any, Protocol

from pydicom.dataset import Dataset
from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QInputDialog, QMessageBox

from gui.untrusted_text import literal_text
from qa.analysis_types import (
    MRIBatchResult,
    QARequest,
    QAResult,
)
from qa.mri_compare_export import build_mri_compare_json_document
from qa.preflight import collect_slice_position_warnings, modality_preflight_warning
from qa.qa_export import (
    build_metrics_csv,
    build_single_run_document,
    extract_low_contrast_cnr_values,
)
from qa.qa_xlsx_export import build_qa_workbook
from version import __version__ as APP_VERSION


class QAResultCallbacks(Protocol):
    """The two facade callbacks needed by result-related prompts."""

    def open_path_in_system_viewer(self, path: str) -> None: ...

    def start_qa_worker(
        self,
        request: QARequest,
        *,
        progress_title: str,
        progress_label: str,
        result_dialog_title: str,
        json_default_stem: str,
        json_inputs: dict[str, Any] | None,
        allow_extent_retry: bool,
    ) -> None: ...


_UTC_TIMESTAMP_FMT = "%Y%m%dT%H%M%SZ"


def build_preflight_warnings(
    expected_modality: str,
    use_focused: bool,
    folder_path: str | None,
    datasets: list[Dataset],
    modality: str,
) -> list[str]:
    """Collect Stage 1c preflight warnings (slice order, modality, folder mode)."""
    warnings: list[str] = []
    if folder_path:
        warnings.append(
            "Slice geometry was not verified from DICOM tags (folder input). "
            "Ensure axial stack order matches what pylinac expects."
        )
    elif use_focused and datasets:
        warnings.extend(collect_slice_position_warnings(datasets))
    modality_warn = modality_preflight_warning(modality, expected_modality)
    if modality_warn:
        warnings.append(modality_warn)
    return warnings


def user_confirms_preflight(app: Any, warnings: list[str]) -> bool:
    """If warnings exist, show them and return True only if the user continues."""
    if not warnings:
        return True
    text = "Preflight warnings:\n\n- " + "\n- ".join(warnings)
    text += "\n\nContinue with analysis?"
    box = QMessageBox(app.main_window)
    box.setWindowTitle("QA preflight")
    box.setTextFormat(Qt.TextFormat.PlainText)
    box.setText(text)
    box.setIcon(QMessageBox.Icon.Warning)
    box.setStandardButtons(
        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
    )
    box.setDefaultButton(QMessageBox.StandardButton.No)
    box.setWindowFlags(box.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)
    box.activateWindow()
    box.raise_()
    return box.exec() == int(QMessageBox.StandardButton.Yes)


def show_qa_result_dialog(app: Any, title: str, result: QAResult) -> None:
    """Show a compact final status dialog for Stage 1 QA runs.

    Nuclear runs use a dedicated per-frame table dialog; ACR runs use the
    shared status message box (which includes PDF / stock-pylinac lines that
    do not apply to nuclear).
    """
    profile = result.pylinac_analysis_profile or {}
    if profile.get("module") == "pylinac.nuclear" or str(
        result.analysis_type
    ).startswith("nuclear_"):
        from gui.dialogs.nuclear_result_dialog import show_nuclear_result_dialog

        show_nuclear_result_dialog(app.main_window, title, result)
        return
    summary = format_qa_result_summary(result)
    box = QMessageBox(app.main_window)
    box.setWindowTitle(title)
    box.setTextFormat(Qt.TextFormat.PlainText)
    box.setText(summary)
    box.setIcon(
        QMessageBox.Icon.Information if result.success else QMessageBox.Icon.Warning
    )
    box.setWindowFlags(box.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)
    box.activateWindow()
    box.raise_()
    box.exec()


def format_qa_result_summary(result: QAResult) -> str:
    """Format the text of an ACR QA result independently of its message box."""
    status_text = "Completed successfully." if result.success else "Analysis failed."
    warning_text = ""
    if result.warnings:
        warning_text = "\nWarnings:\n- " + "\n- ".join(result.warnings[:5])
    error_text = ""
    if result.errors:
        error_text = "\nErrors:\n- " + "\n- ".join(result.errors[:5])
    pdf_text = (
        f"\nPDF: {result.pdf_report_path}"
        if result.pdf_report_path
        else "\nPDF: not generated"
    )
    profile = result.pylinac_analysis_profile or {}
    vanilla_note = ""
    if profile:
        vanilla_note = "\nStock pylinac mode: " + (
            "yes" if profile.get("vanilla_pylinac") else "no"
        )
    nonvanilla = ""
    if not profile.get("vanilla_equivalent", True):
        nonvanilla = (
            "\nNon-stock pylinac path: see JSON field pylinac_analysis_profile."
        )
    cnr_text = format_low_contrast_cnr_summary(result)
    summary = (
        f"{status_text}\n"
        f"Study UID: {result.study_uid or '(folder run)'}\n"
        f"Series UID: {result.series_uid or '(folder run)'}\n"
        f"Input images: {result.num_images}\n"
        f"Pylinac: {result.pylinac_version or 'unknown'}"
        f"{vanilla_note}"
        f"{pdf_text}"
        f"{nonvanilla}"
        f"{cnr_text}"
        f"{warning_text}"
        f"{error_text}"
    )
    return summary


def format_low_contrast_cnr_summary(result: QAResult) -> str:
    """Format the F1 CNR intermediates (object mean / bg mean / bg σ / CNR).

    Returns an empty string when the metrics are absent (e.g. MRI runs or a
    pylinac version whose attributes drifted), so it is safe to append to
    the shared status summary unconditionally.
    """
    obj_mean, bg_mean, bg_std, cnr = extract_low_contrast_cnr_values(result.metrics)
    lines: list[str] = []
    if obj_mean is not None:
        lines.append(f"Object ROI mean: {obj_mean:.2f}")
    if bg_mean is not None:
        lines.append(f"Background mean: {bg_mean:.2f}")
    if bg_std is not None:
        lines.append(f"Background noise (σ): {bg_std:.2f}")
    if cnr is not None:
        lines.append(f"CNR: {cnr:.2f}")
    if not lines:
        return ""
    return "\nCNR intermediates:\n- " + "\n- ".join(lines)


def offer_open_single_run_pdf(
    app: Any, facade: QAResultCallbacks, result: QAResult
) -> None:
    """
    After a successful single CT/MRI pylinac run, ask whether to open the PDF.

    Compare mode exposes **Open PDF** on the results window; single-run
    flow uses this modal prompt so behavior is consistent when a PDF path
    was chosen before analysis.
    """
    if not result.success:
        return
    path = (result.pdf_report_path or "").strip()
    if not path:
        return
    box = QMessageBox(app.main_window)
    box.setWindowTitle("Open PDF report")
    box.setText("Open the pylinac PDF report now?")
    box.setIcon(QMessageBox.Icon.Question)
    box.setStandardButtons(
        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
    )
    box.setDefaultButton(QMessageBox.StandardButton.Yes)
    box.setWindowFlags(box.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)
    box.activateWindow()
    box.raise_()
    if box.exec() == int(QMessageBox.StandardButton.Yes):
        facade.open_path_in_system_viewer(path)


def export_qa_results(
    app: Any, result: QAResult, default_stem: str, inputs: dict[str, Any] | None = None
) -> None:
    """
    Offer a single save dialog for a finished QA run as JSON, CSV, or XLSX.

    One prompt with all three filters (defaults to XLSX). The format is
    chosen by the saved file's extension: ``.csv`` writes a
    headline-first ``metric,value`` CSV; ``.xlsx``
    writes a workbook (Summary/Detail/Images sheets -- see
    ``qa.qa_xlsx_export.build_qa_workbook``) with the analyzed CT image
    embedded when one was captured for this run; anything else writes the
    JSON document.
    """
    timestamp = datetime.now(UTC).strftime(_UTC_TIMESTAMP_FMT)
    path = app._prompt_save_path(
        "Save QA Results (XLSX, JSON, or CSV)",
        f"{default_stem}-{timestamp}.xlsx",
        "Excel Files (*.xlsx);;JSON Files (*.json);;CSV Files (*.csv)",
        remember_pylinac_output_dir=True,
    )
    if not path:
        return
    if path.lower().endswith(".csv"):
        with open(path, "w", encoding="utf-8", newline="") as handle:
            handle.write(build_metrics_csv(result))
        app.main_window.update_status(f"Saved QA CSV: {path}")
        return
    if path.lower().endswith(".xlsx"):
        workbook = build_qa_workbook([result], app_version=APP_VERSION)
        workbook.save(path)
        app.main_window.update_status(f"Saved QA XLSX: {path}")
        return
    if not path.lower().endswith(".json"):
        path = f"{path}.json"
    payload = build_single_run_document(result, app_version=APP_VERSION, inputs=inputs)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)
    app.main_window.update_status(f"Saved QA JSON: {path}")


def export_qa_json(
    app: Any, result: QAResult, default_stem: str, inputs: dict[str, Any] | None = None
) -> None:
    """Offer JSON export for a finished Stage 1 QA run."""
    timestamp = datetime.now(UTC).strftime(_UTC_TIMESTAMP_FMT)
    json_path = app._prompt_save_path(
        "Save QA Results JSON",
        f"{default_stem}-{timestamp}.json",
        "JSON Files (*.json)",
        remember_pylinac_output_dir=True,
    )
    if not json_path:
        return

    payload = build_single_run_document(result, app_version=APP_VERSION, inputs=inputs)
    with open(json_path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)
    app.main_window.update_status(f"Saved QA JSON: {json_path}")


def offer_extent_retry(
    app: Any,
    facade: QAResultCallbacks,
    request: QARequest,
    json_inputs: dict[str, Any] | None,
    *,
    progress_title: str,
    progress_label: str,
    result_dialog_title: str,
    json_default_stem: str,
) -> None:
    """After a strict scan-extent failure, offer a relaxed retry (one tier)."""
    mb = QMessageBox(app.main_window)
    mb.setWindowTitle("Scan extent")
    mb.setText(
        "Pylinac reported that the DICOM stack does not fully cover the "
        "phantom module positions (strict z-extent check). This sometimes "
        "happens when tags round slightly short of the true range.\n\n"
        "Retry with a small tolerance? This uses viewer integration mode and is recorded "
        "in the JSON export."
    )
    b_retry = mb.addButton(
        "Retry with 1.0 mm tolerance", QMessageBox.ButtonRole.ActionRole
    )
    b_choose = mb.addButton("Choose tolerance…", QMessageBox.ButtonRole.ActionRole)
    mb.addButton(QMessageBox.StandardButton.Close)
    mb.setIcon(QMessageBox.Icon.Question)
    mb.setWindowFlags(mb.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)
    mb.activateWindow()
    mb.raise_()
    mb.exec()
    clicked = mb.clickedButton()
    tol: float | None = None
    if clicked == b_retry:
        tol = 1.0
    elif clicked == b_choose:
        val, ok = QInputDialog.getDouble(
            app.main_window,
            "Scan extent tolerance",
            "Tolerance (mm):",
            1.0,
            0.5,
            2.0,
            2,
        )
        if ok:
            tol = float(val)
    if tol is None:
        return
    new_req = replace(
        request,
        scan_extent_tolerance_mm=tol,
        vanilla_pylinac=False,
        qa_attempt=request.qa_attempt + 1,
        parent_attempt_outcome="failed_strict_extent",
        module_images_out_dir=None,
    )
    merged: dict[str, Any] = dict(json_inputs or {})
    merged["scan_extent_tolerance_mm"] = tol
    merged["vanilla_pylinac"] = False
    merged["qa_attempt"] = new_req.qa_attempt
    merged["parent_attempt_outcome"] = new_req.parent_attempt_outcome
    facade.start_qa_worker(
        new_req,
        progress_title=progress_title,
        progress_label=progress_label,
        result_dialog_title=result_dialog_title,
        json_default_stem=json_default_stem,
        json_inputs=merged,
        allow_extent_retry=False,
    )


def open_path_in_system_viewer(app: Any, path: str) -> None:
    """
    Open a file path with the OS default application (PDF viewer, etc.).

    Uses ``QDesktopServices.openUrl`` on the next event-loop tick (via
    ``QTimer.singleShot``) so the UI stays responsive; falls back to
    ``os.startfile`` / ``xdg-open`` if Qt cannot launch the handler.
    """
    resolved = os.path.normpath(os.path.abspath(path))
    if not os.path.isfile(resolved):
        QMessageBox.warning(
            app.main_window,
            "Open file",
            literal_text(f"File not found:\n{resolved}"),
        )
        return

    def deferred_open() -> None:
        """Run after the event loop idles — avoids Qt/UI re-entrancy freezes with ShellExecute."""
        if QDesktopServices.openUrl(QUrl.fromLocalFile(resolved)):
            return
        try:
            try:
                os.startfile(resolved)  # type: ignore[attr-defined]
            except AttributeError:
                import subprocess

                subprocess.Popen(["xdg-open", resolved])
        except Exception:
            QMessageBox.warning(
                app.main_window,
                "Open file",
                "Could not open the file. Details were withheld to protect private data.",
            )

    QTimer.singleShot(0, deferred_open)


def export_mri_compare_json(
    app: Any, batch: MRIBatchResult, inputs: dict[str, Any] | None = None
) -> None:
    """
    Offer JSON export for a finished compare-mode MRI batch.

    Produces schema_version '1.2' with compare_mode=true and a 'runs'
    array.  Single-run exports keep schema_version '1.1'.

    Args:
        batch: MRIBatchResult from QABatchWorker.
        inputs: Top-level inputs dict to embed (from json_inputs).
    """
    timestamp = datetime.now(UTC).strftime(_UTC_TIMESTAMP_FMT)
    json_path = app._prompt_save_path(
        "Save QA Compare Results JSON",
        f"qa-acr-mri-compare-{timestamp}.json",
        "JSON Files (*.json)",
        remember_pylinac_output_dir=True,
    )
    if not json_path:
        return

    payload = build_mri_compare_json_document(batch, inputs, app_version=APP_VERSION)
    with open(json_path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)
    app.main_window.update_status(f"Saved QA compare JSON: {json_path}")
