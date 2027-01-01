"""
ACR CT/MRI pylinac QA flows for DICOMViewerApp.

Keeps single-run entry points and shared worker/retry orchestration here.
Batch/compare flows live in ``qa_app_batch_flows``; preflight, result dialogs,
and exports live in ``qa_app_results``. Existing facade methods delegate to
those modules, preserving the application signal and callback contracts.

Inputs:
    - ``DICOMViewerApp`` reference: ``main_window``, ``file_dialog``,
      ``config_manager``, ``_prompt_save_path``, ``_resolve_focused_series_ordered_paths``,
      worker/dialog attributes, etc.

Outputs:
    - UI dialogs, JSON/PDF path prompts, worker threads.

Requirements:
    - Same Qt / pydicom / qa package stack as the main application.
"""

from __future__ import annotations

import os
import tempfile
import uuid
from collections.abc import Callable
from datetime import datetime
from typing import Any

from pydicom.dataset import Dataset
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMessageBox, QProgressDialog

from gui import qa_app_batch_flows, qa_app_results
from gui.dialogs.acr_ct_qa_dialog import prompt_acr_ct_options
from gui.dialogs.acr_mri_qa_dialog import prompt_acr_mri_options
from gui.dialogs.nuclear_qa_dialog import prompt_nuclear_options
from gui.progress_dialog_utils import close_progress_dialog
from gui.qa_module_image_tempdir import (
    assign_module_images_out_dir,
)
from qa.analysis_types import (
    CTBatchResult,
    MRIBatchResult,
    MRICompareRequest,
    QARequest,
    QAResult,
    is_physical_scan_extent_failure,
)
from qa.preflight import modality_preflight_warning
from utils.config.qa_nuclear_config import (
    CENTER_OF_ROTATION_CLASS,
    FOUR_BAR_RESOLUTION_CLASS,
    MAX_COUNT_RATE_CLASS,
    NUCLEAR_CENTER_OF_ROTATION,
    NUCLEAR_FOUR_BAR_RESOLUTION,
    NUCLEAR_MAX_COUNT_RATE,
    NUCLEAR_PLANAR_UNIFORMITY,
    NUCLEAR_QUADRANT_RESOLUTION,
    NUCLEAR_SIMPLE_SENSITIVITY,
    NUCLEAR_TOMOGRAPHIC_CONTRAST,
    NUCLEAR_TOMOGRAPHIC_RESOLUTION,
    NUCLEAR_TOMOGRAPHIC_UNIFORMITY,
    PLANAR_UNIFORMITY_CLASS,
    QUADRANT_RESOLUTION_CLASS,
    SIMPLE_SENSITIVITY_CLASS,
    TOMOGRAPHIC_CONTRAST_CLASS,
    TOMOGRAPHIC_RESOLUTION_CLASS,
    TOMOGRAPHIC_UNIFORMITY_CLASS,
)

# Map the selected nuclear class -> (analysis_type, JSON/CSV filename stem).
_NUCLEAR_CLASS_ROUTING = {
    PLANAR_UNIFORMITY_CLASS: (NUCLEAR_PLANAR_UNIFORMITY, "qa-nuclear-planar-uniformity"),
    FOUR_BAR_RESOLUTION_CLASS: (
        NUCLEAR_FOUR_BAR_RESOLUTION,
        "qa-nuclear-four-bar-resolution",
    ),
    QUADRANT_RESOLUTION_CLASS: (
        NUCLEAR_QUADRANT_RESOLUTION,
        "qa-nuclear-quadrant-resolution",
    ),
    CENTER_OF_ROTATION_CLASS: (
        NUCLEAR_CENTER_OF_ROTATION,
        "qa-nuclear-center-of-rotation",
    ),
    TOMOGRAPHIC_RESOLUTION_CLASS: (
        NUCLEAR_TOMOGRAPHIC_RESOLUTION,
        "qa-nuclear-tomographic-resolution",
    ),
    MAX_COUNT_RATE_CLASS: (NUCLEAR_MAX_COUNT_RATE, "qa-nuclear-max-count-rate"),
    TOMOGRAPHIC_UNIFORMITY_CLASS: (
        NUCLEAR_TOMOGRAPHIC_UNIFORMITY,
        "qa-nuclear-tomographic-uniformity",
    ),
    TOMOGRAPHIC_CONTRAST_CLASS: (
        NUCLEAR_TOMOGRAPHIC_CONTRAST,
        "qa-nuclear-tomographic-contrast",
    ),
    SIMPLE_SENSITIVITY_CLASS: (
        NUCLEAR_SIMPLE_SENSITIVITY,
        "qa-nuclear-simple-sensitivity",
    ),
}
from qa.worker import QAAnalysisWorker, QACTBatchWorker
from version import __version__ as APP_VERSION

_BTN_USE_FOCUSED_SERIES = "Use Focused Series"
_BTN_CHOOSE_FOLDER = "Choose Folder"

class QAAppFacade:
    """Cohesive ACR QA / pylinac entry paths cut from ``DICOMViewerApp``."""

    __slots__ = ("_app",)

    def __init__(self, app: Any) -> None:
        self._app = app

    def build_preflight_warnings(
        self,
        expected_modality: str,
        use_focused: bool,
        folder_path: str | None,
        datasets: list[Dataset],
        modality: str,
    ) -> list[str]:
        """Collect Stage 1c preflight warnings (slice order, modality, folder mode)."""
        return qa_app_results.build_preflight_warnings(
            expected_modality, use_focused, folder_path, datasets, modality
        )

    def user_confirms_preflight(self, warnings: list[str]) -> bool:
        """If warnings exist, show them and return True only if the user continues."""
        return qa_app_results.user_confirms_preflight(self._app, warnings)

    def show_qa_result_dialog(self, title: str, result: QAResult) -> None:
        """Show a compact final status dialog for Stage 1 QA runs."""
        qa_app_results.show_qa_result_dialog(self._app, title, result)

    @staticmethod
    def _format_low_contrast_cnr_summary(result: QAResult) -> str:
        """Format the F1 CNR intermediates (object mean / bg mean / bg σ / CNR)."""
        return qa_app_results.format_low_contrast_cnr_summary(result)

    def offer_open_single_run_pdf(self, result: QAResult) -> None:
        """After a successful single CT/MRI pylinac run, ask whether to open the PDF."""
        qa_app_results.offer_open_single_run_pdf(self._app, self, result)

    def export_qa_results(
        self,
        result: QAResult,
        default_stem: str,
        inputs: dict[str, Any] | None = None,
    ) -> None:
        """Offer a single save dialog for a finished QA run as JSON, CSV, or XLSX."""
        qa_app_results.export_qa_results(self._app, result, default_stem, inputs)

    def export_qa_json(
        self,
        result: QAResult,
        default_stem: str,
        inputs: dict[str, Any] | None = None,
    ) -> None:
        """Offer JSON export for a finished Stage 1 QA run."""
        qa_app_results.export_qa_json(self._app, result, default_stem, inputs)

    def offer_extent_retry(
        self,
        request: QARequest,
        json_inputs: dict[str, Any] | None,
        *,
        progress_title: str,
        progress_label: str,
        result_dialog_title: str,
        json_default_stem: str,
    ) -> None:
        """After a strict scan-extent failure, offer a relaxed retry (one tier)."""
        qa_app_results.offer_extent_retry(
            self._app, self, request, json_inputs,
            progress_title=progress_title, progress_label=progress_label,
            result_dialog_title=result_dialog_title, json_default_stem=json_default_stem,
        )

    def start_qa_worker(
        self,
        request: QARequest,
        *,
        progress_title: str,
        progress_label: str,
        result_dialog_title: str,
        json_default_stem: str,
        json_inputs: dict[str, Any] | None = None,
        allow_extent_retry: bool = True,
        analyzed_image_temp_dir: tempfile.TemporaryDirectory[str] | None = None,
        module_images_cleanup: Callable[[], None] | None = None,
    ) -> None:
        """
        Show progress, run QA in a background thread, then results + save prompt.

        ``analyzed_image_temp_dir`` is a caller-owned temp dir holding the
        analyzed-image PNG; kept open until export completes, then cleaned here.
        ``module_images_cleanup`` (P2-I3) releases the module-images dir in the
        same finally.
        """
        app = self._app
        progress = QProgressDialog(progress_label, "Cancel", 0, 0, app.main_window)
        progress.setWindowTitle(progress_title)
        progress.setWindowModality(Qt.WindowModality.WindowModal)
        progress.setWindowFlags(progress.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)
        progress.show()
        progress.activateWindow()
        progress.raise_()

        state = {"cancelled": False}

        def on_cancel() -> None:
            state["cancelled"] = True
            app.main_window.update_status("QA analysis cancelled (best-effort).")
            progress.close()

        progress.canceled.connect(on_cancel)

        app._qa_worker = QAAnalysisWorker(request)

        def on_result(result: QAResult) -> None:
            if state["cancelled"]:
                app.main_window.update_status("Ignored late QA result after cancellation.")
                if analyzed_image_temp_dir is not None:
                    analyzed_image_temp_dir.cleanup()
                if module_images_cleanup is not None:
                    module_images_cleanup()
                return
            try:
                close_progress_dialog(progress)
                profile = result.pylinac_analysis_profile or {}
                if profile.get("module") == "pylinac.nuclear" or str(
                    result.analysis_type
                ).startswith("nuclear_"):
                    # Nuclear results carry their own Export JSON/CSV buttons, so we
                    # skip the ACR-style save prompt and PDF offer.
                    from gui.dialogs.nuclear_result_dialog import (
                        show_nuclear_result_dialog,
                    )

                    show_nuclear_result_dialog(
                        app.main_window,
                        result_dialog_title,
                        result,
                        inputs=json_inputs,
                        app_version=APP_VERSION,
                        default_stem=json_default_stem,
                        prompt_save_path=app._prompt_save_path,
                        on_status=app.main_window.update_status,
                    )
                    return
                self.show_qa_result_dialog(result_dialog_title, result)
                self.offer_open_single_run_pdf(result)
                self.export_qa_results(result, json_default_stem, json_inputs)
                if (
                    allow_extent_retry
                    and not result.success
                    and is_physical_scan_extent_failure(result.errors)
                    and float(request.scan_extent_tolerance_mm or 0) <= 0.0
                    and not bool(getattr(request, "vanilla_pylinac", False))
                    and request.qa_attempt < 2
                ):
                    self.offer_extent_retry(
                        request,
                        json_inputs,
                        progress_title=progress_title,
                        progress_label=progress_label,
                        result_dialog_title=result_dialog_title,
                        json_default_stem=json_default_stem,
                    )
            finally:
                # Keep temp PNG alive through export_qa_results (XLSX embeds it).
                # A scan-extent retry starts a *new* worker without this dir, so
                # the retry's XLSX export degrades to a note cell (accepted).
                if analyzed_image_temp_dir is not None:
                    analyzed_image_temp_dir.cleanup()
                if module_images_cleanup is not None:
                    module_images_cleanup()

        app._qa_worker.result_ready.connect(on_result)
        app._qa_worker.finished.connect(lambda: close_progress_dialog(progress))
        app._qa_worker.start()

    def open_acr_ct_phantom_analysis(self) -> None:
        """Open the Stage 1 ACR CT (pylinac) analysis flow."""
        app = self._app
        study_uid, series_uid, modality, ordered_paths, datasets = (
            app._resolve_focused_series_ordered_paths()
        )

        use_focused = bool(ordered_paths)
        if use_focused:
            choice = QMessageBox(app.main_window)
            choice.setWindowTitle("ACR CT Analysis Source")
            choice.setText("Use the focused series or choose a folder?")
            choice.addButton(_BTN_USE_FOCUSED_SERIES, QMessageBox.ButtonRole.AcceptRole)
            choice.addButton(_BTN_CHOOSE_FOLDER, QMessageBox.ButtonRole.ActionRole)
            choice.addButton(QMessageBox.StandardButton.Cancel)
            choice.setWindowFlags(choice.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)
            choice.activateWindow()
            choice.raise_()
            choice.exec()
            clicked = choice.clickedButton()
            if clicked is None or clicked == choice.button(QMessageBox.StandardButton.Cancel):
                return
            if clicked.text() == _BTN_CHOOSE_FOLDER:
                use_focused = False
            elif clicked.text() == _BTN_USE_FOCUSED_SERIES:
                use_focused = True
            else:
                return

        folder_path = None
        if not use_focused:
            folder_path = app.file_dialog.open_folder(app.main_window)
            if not folder_path:
                return
            study_uid = ""
            series_uid = ""
            modality = modality or "CT"
            ordered_paths = []
            datasets = []

        if use_focused and not ordered_paths:
            QMessageBox.warning(
                app.main_window,
                "ACR CT Analysis",
                "No DICOM file paths could be resolved for the focused series.",
            )
            return

        preflight = self.build_preflight_warnings(
            "CT", use_focused, folder_path, datasets, modality or "CT"
        )
        if not self.user_confirms_preflight(preflight):
            return

        vanilla_def = app.config_manager.get_acr_qa_vanilla_pylinac()
        embed_def = app.config_manager.get_acr_qa_embed_module_images_in_xlsx()
        ct_opts = prompt_acr_ct_options(
            app.main_window, vanilla_pylinac_default=vanilla_def,
            embed_module_images_default=embed_def,
        )
        if ct_opts is None:
            return
        ct_scan_tol, ct_origin_slice, ct_vanilla, ct_embed = ct_opts
        app.config_manager.set_acr_qa_vanilla_pylinac(ct_vanilla)
        app.config_manager.set_acr_qa_embed_module_images_in_xlsx(ct_embed)

        pdf_path = app._prompt_save_path(
            "Optional PDF Report Output",
            f"acr-ct-report-{datetime.now().strftime('%Y%m%d-%H%M%S')}.pdf",
            "PDF Files (*.pdf)",
            remember_pylinac_output_dir=True,
        )
        if not pdf_path:
            pdf_path = None

        modality_eff = modality or "CT"

        image_temp_dir = tempfile.TemporaryDirectory(prefix="qa-ct-image-")
        image_out_path = os.path.join(image_temp_dir.name, f"{uuid.uuid4().hex}.png")

        request = QARequest(
            analysis_type="acr_ct",
            dicom_paths=ordered_paths,
            folder_path=folder_path,
            origin_slice=ct_origin_slice,
            output_pdf_path=pdf_path,
            analyzed_image_out_path=image_out_path,
            study_uid=study_uid,
            series_uid=series_uid,
            modality=modality_eff,
            preflight_warnings=preflight,
            scan_extent_tolerance_mm=float(ct_scan_tol),
            vanilla_pylinac=ct_vanilla,
            embed_module_images_in_xlsx=ct_embed,
        )
        assign_module_images_out_dir(request=request, composite_image_temp_dir=image_temp_dir)
        json_inputs: dict[str, Any] = {
            "origin_slice_override": ct_origin_slice,
            "scan_extent_tolerance_mm": float(ct_scan_tol),
            "vanilla_pylinac": ct_vanilla,
            "embed_module_images_in_xlsx": ct_embed,
            "qa_attempt": request.qa_attempt,
            "options": {},
            "preflight_warnings": preflight,
        }
        self.start_qa_worker(
            request,
            progress_title="ACR CT Phantom Analysis",
            progress_label="Running ACR CT analysis...",
            result_dialog_title="ACR CT Phantom Analysis",
            json_default_stem="qa-acr-ct",
            json_inputs=json_inputs,
            analyzed_image_temp_dir=image_temp_dir,
        )

    def open_acr_ct_batch_analysis(self) -> None:
        """Open the Stage 1 batch ACR CT (pylinac) analysis flow (Feature 2)."""
        qa_app_batch_flows.open_acr_ct_batch_analysis(self._app, self)

    def start_ct_batch_worker(
        self,
        requests: list[QARequest],
        labels: list[str],
    ) -> None:
        """Launch a ``QACTBatchWorker`` for a batch ACR CT run."""
        qa_app_batch_flows.start_ct_batch_worker(self._app, self, requests, labels)

    def show_ct_batch_result_dialog(
        self,
        worker: QACTBatchWorker,
        batch: CTBatchResult,
    ) -> None:
        """Show the non-modal batch summary and keep its worker temp dirs until"""
        qa_app_batch_flows.show_ct_batch_result_dialog(self._app, self, worker, batch)

    def export_ct_batch_xlsx(self, batch: CTBatchResult) -> None:
        """Offer XLSX export for a finished ACR CT batch (Feature 3 reuse)."""
        qa_app_batch_flows.export_ct_batch_xlsx(self._app, batch)

    def export_ct_batch_json(self, batch: CTBatchResult) -> None:
        """Offer JSON export for a finished ACR CT batch (per-run document array)."""
        qa_app_batch_flows.export_ct_batch_json(self._app, batch)

    def export_ct_batch_csv(self, batch: CTBatchResult) -> None:
        """Offer headline-first CSV export for a finished ACR CT batch."""
        qa_app_batch_flows.export_ct_batch_csv(self._app, batch)

    def open_acr_mri_phantom_analysis(self) -> None:
        """Open the Stage 1 ACR MRI Large (pylinac) analysis flow."""
        app = self._app
        study_uid, series_uid, modality, ordered_paths, datasets = (
            app._resolve_focused_series_ordered_paths()
        )

        use_focused = bool(ordered_paths)
        if use_focused:
            choice = QMessageBox(app.main_window)
            choice.setWindowTitle("ACR MRI Analysis Source")
            choice.setText("Use the focused series or choose a folder?")
            choice.addButton(_BTN_USE_FOCUSED_SERIES, QMessageBox.ButtonRole.AcceptRole)
            choice.addButton(_BTN_CHOOSE_FOLDER, QMessageBox.ButtonRole.ActionRole)
            choice.addButton(QMessageBox.StandardButton.Cancel)
            choice.setWindowFlags(choice.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)
            choice.activateWindow()
            choice.raise_()
            choice.exec()
            clicked = choice.clickedButton()
            if clicked is None or clicked == choice.button(QMessageBox.StandardButton.Cancel):
                return
            if clicked.text() == _BTN_CHOOSE_FOLDER:
                use_focused = False
            elif clicked.text() == _BTN_USE_FOCUSED_SERIES:
                use_focused = True
            else:
                return

        folder_path = None
        if not use_focused:
            folder_path = app.file_dialog.open_folder(app.main_window)
            if not folder_path:
                return
            study_uid = ""
            series_uid = ""
            modality = modality or "MR"
            ordered_paths = []
            datasets = []

        if use_focused and not ordered_paths:
            QMessageBox.warning(
                app.main_window,
                "ACR MRI Analysis",
                "No DICOM file paths could be resolved for the focused series.",
            )
            return

        cm = app.config_manager
        lc_method_default = cm.get_acr_mri_low_contrast_method()
        lc_vis_default = cm.get_acr_mri_low_contrast_visibility_threshold()
        lc_sanity_default = cm.get_acr_mri_low_contrast_visibility_sanity_multiplier()
        vanilla_def = cm.get_acr_qa_vanilla_pylinac()
        embed_def = cm.get_acr_qa_embed_module_images_in_xlsx()
        mri_opts = prompt_acr_mri_options(
            app.main_window,
            low_contrast_method=lc_method_default,
            low_contrast_visibility_threshold=lc_vis_default,
            low_contrast_visibility_sanity_multiplier=lc_sanity_default,
            vanilla_pylinac_default=vanilla_def,
            embed_module_images_default=embed_def,
        )
        if mri_opts is None:
            return
        (echo_number, check_uid, origin_slice, mri_scan_tol, lc_method, lc_vis,
         lc_sanity, compare_request, mri_vanilla, mri_embed) = mri_opts
        cm.set_acr_qa_vanilla_pylinac(mri_vanilla)
        cm.set_acr_qa_embed_module_images_in_xlsx(mri_embed)
        cm.set_acr_mri_low_contrast_method(lc_method)
        cm.set_acr_mri_low_contrast_visibility_threshold(lc_vis)
        cm.set_acr_mri_low_contrast_visibility_sanity_multiplier(lc_sanity)

        preflight = self.build_preflight_warnings(
            "MR", use_focused, folder_path, datasets, modality or "MR"
        )
        if not self.user_confirms_preflight(preflight):
            return

        pdf_path = app._prompt_save_path(
            "Optional PDF Report Output",
            f"acr-mri-report-{datetime.now().strftime('%Y%m%d-%H%M%S')}.pdf",
            "PDF Files (*.pdf)",
            remember_pylinac_output_dir=True,
        )
        if not pdf_path:
            pdf_path = None

        modality_eff = modality or "MR"

        request = QARequest(
            analysis_type="acr_mri_large",
            dicom_paths=ordered_paths,
            folder_path=folder_path,
            origin_slice=origin_slice,
            output_pdf_path=pdf_path,
            study_uid=study_uid,
            series_uid=series_uid,
            modality=modality_eff,
            echo_number=echo_number,
            check_uid=check_uid,
            preflight_warnings=preflight,
            scan_extent_tolerance_mm=float(mri_scan_tol),
            vanilla_pylinac=mri_vanilla,
            embed_module_images_in_xlsx=mri_embed,
            low_contrast_method=lc_method,
            low_contrast_visibility_threshold=float(lc_vis),
            low_contrast_visibility_sanity_multiplier=float(lc_sanity),
        )
        json_inputs = {
            "origin_slice_override": origin_slice,
            "scan_extent_tolerance_mm": float(mri_scan_tol),
            "vanilla_pylinac": mri_vanilla,
            "embed_module_images_in_xlsx": mri_embed,
            "low_contrast_method": lc_method,
            "low_contrast_visibility_threshold": float(lc_vis),
            "low_contrast_visibility_sanity_multiplier": float(lc_sanity),
            "qa_attempt": request.qa_attempt,
            "options": {
                "echo_number": echo_number,
                "check_uid": check_uid,
            },
            "preflight_warnings": preflight,
        }

        if compare_request is not None:
            self.start_mri_batch_worker(
                request,
                compare_request,
                json_inputs=json_inputs,
            )
        else:
            module_images_cleanup = assign_module_images_out_dir(request=request)
            self.start_qa_worker(
                request,
                progress_title="ACR MRI Phantom Analysis",
                progress_label="Running ACR MRI Large analysis...",
                result_dialog_title="ACR MRI Phantom Analysis",
                json_default_stem="qa-acr-mri",
                json_inputs=json_inputs,
                module_images_cleanup=module_images_cleanup,
            )

    def open_nuclear_qc_analysis(self) -> None:
        """Open the nuclear-medicine QC (pylinac.nuclear) analysis flow.

        Nuclear classes take a single DICOM file, so this resolves one input
        path (focused image or file picker), collects PlanarUniformity options,
        and reuses the shared worker/result path with nuclear export buttons.
        """
        app = self._app
        study_uid, series_uid, modality, ordered_paths, _datasets = (
            app._resolve_focused_series_ordered_paths()
        )

        input_path: str | None = None
        use_focused = bool(ordered_paths)
        if use_focused:
            choice = QMessageBox(app.main_window)
            choice.setWindowTitle("Nuclear QC Source")
            choice.setText("Use the focused image or choose a DICOM file?")
            choice.addButton("Use Focused Image", QMessageBox.ButtonRole.AcceptRole)
            choice.addButton("Choose File", QMessageBox.ButtonRole.ActionRole)
            choice.addButton(QMessageBox.StandardButton.Cancel)
            choice.setWindowFlags(choice.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)
            choice.activateWindow()
            choice.raise_()
            choice.exec()
            clicked = choice.clickedButton()
            if clicked is None or clicked == choice.button(QMessageBox.StandardButton.Cancel):
                return
            if clicked.text() == "Use Focused Image":
                input_path = ordered_paths[0]
            else:
                use_focused = False

        if not use_focused:
            picked = app.file_dialog.open_files(app.main_window)
            if not picked:
                return
            input_path = picked[0]
            # Focused-series identity does not apply to an arbitrary picked file;
            # read identity/modality best-effort so the NM preflight has teeth.
            assert input_path is not None
            study_uid, series_uid, modality = self._read_identity(input_path)

        if not input_path:
            return

        preflight: list[str] = []
        modality_warn = modality_preflight_warning(modality, "NM")
        if modality_warn:
            preflight.append(modality_warn)
        if not self.user_confirms_preflight(preflight):
            return

        options = prompt_nuclear_options(app.main_window)
        if options is None:
            return

        analysis_type, default_stem = _NUCLEAR_CLASS_ROUTING.get(
            options.analysis_class,
            (NUCLEAR_PLANAR_UNIFORMITY, "qa-nuclear"),
        )
        request = QARequest(
            analysis_type=analysis_type,
            dicom_paths=[input_path],
            study_uid=study_uid,
            series_uid=series_uid,
            modality=modality,
            preflight_warnings=preflight,
            nuclear_options=options,
        )
        json_inputs: dict[str, Any] = {
            "input_path": input_path,
            "nuclear_analysis_class": options.analysis_class,
            "options": options.analyze_kwargs(),
            "preflight_warnings": preflight,
        }
        self.start_qa_worker(
            request,
            progress_title="Nuclear Medicine QC",
            progress_label="Running nuclear QC analysis...",
            result_dialog_title="Nuclear Medicine QC",
            json_default_stem=default_stem,
            json_inputs=json_inputs,
        )

    @staticmethod
    def _read_identity(path: str) -> tuple[str, str, str]:
        """Best-effort (study_uid, series_uid, modality) from a DICOM file header."""
        try:
            import pydicom

            ds = pydicom.dcmread(path, stop_before_pixels=True, force=True)
            return (
                str(getattr(ds, "StudyInstanceUID", "") or ""),
                str(getattr(ds, "SeriesInstanceUID", "") or ""),
                str(getattr(ds, "Modality", "") or ""),
            )
        except Exception:
            return "", "", ""

    def start_mri_batch_worker(
        self,
        base_request: QARequest,
        compare_request: MRICompareRequest,
        *,
        json_inputs: dict[str, Any] | None,
    ) -> None:
        """Launch a QABatchWorker for compare-mode MRI analysis."""
        qa_app_batch_flows.start_mri_batch_worker(
            self._app, self, base_request, compare_request, json_inputs=json_inputs
        )

    def note_mri_compare_dialog_closed(self, *_args: Any) -> None:
        """Clear compare-results dialog reference after WA_DeleteOnClose."""
        qa_app_batch_flows.note_mri_compare_dialog_closed(self._app, *_args)

    def open_path_in_system_viewer(self, path: str) -> None:
        """Open a file path with the OS default application (PDF viewer, etc.)."""
        qa_app_results.open_path_in_system_viewer(self._app, path)

    def show_mri_compare_result_dialog(
        self,
        batch: MRIBatchResult,
        *,
        json_inputs: dict[str, Any] | None = None,
    ) -> None:
        """Show a non-modal compare summary matching plan section 1.6."""
        qa_app_batch_flows.show_mri_compare_result_dialog(
            self._app, self, batch, json_inputs=json_inputs
        )

    def export_mri_compare_json(
        self,
        batch: MRIBatchResult,
        inputs: dict[str, Any] | None = None,
    ) -> None:
        """Offer JSON export for a finished compare-mode MRI batch."""
        qa_app_results.export_mri_compare_json(self._app, batch, inputs)
