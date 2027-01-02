"""
Per-subwindow manager graph construction for Radish DICOM Viewer.

Builds the full dict of ROI, measurement, annotation, overlay, view-state,
slice-display, fusion, and coordinator objects for one ``SubWindowContainer``.
Extracted from ``main.DICOMViewerApp`` so the composition root stays smaller
while preserving identical wiring and lambda closures.

Inputs:
    app: ``DICOMViewerApp`` instance (duck-typed: attributes referenced below).
    idx: Subwindow index (0..N-1) used in lambdas and callbacks.
    subwindow: ``SubWindowContainer`` with ``image_viewer`` set.

Outputs:
    ``managers`` dict keyed by string names (``roi_manager``, ``slice_display_manager``, etc.).

Requirements:
    PySide6; same modules as ``main.py`` for managers and coordinators.
    This module does **not** import ``main`` (avoids circular import).
"""

from __future__ import annotations

from typing import Any

from core.dicom_lut_sequences import voi_lut_supported
from core.fusion_handler import FusionHandler
from core.lut_series_state import (
    get_mpr_effective_lut,
    get_series_lut,
    get_series_voi_from_dicom,
    set_mpr_lut_override,
    set_series_lut,
    set_series_voi_from_dicom,
)
from core.photometric_polarity import dataset_photometric_interpretation
from core.sr_sop_classes import is_structured_report_dataset
from gui.arrow_annotation_coordinator import ArrowAnnotationCoordinator
from gui.crosshair_coordinator import CrosshairCoordinator
from gui.fusion_coordinator import FusionCoordinator
from gui.lut_library import default_resolver
from gui.lut_pane_label import LutPaneLabel
from gui.measurement_coordinator import MeasurementCoordinator
from gui.overlay_coordinator import OverlayCoordinator
from gui.overlay_manager import OverlayManager
from gui.roi_coordinator import ROICoordinator
from gui.slice_display_manager import SliceDisplayManager
from gui.sub_window_container import SubWindowContainer
from gui.text_annotation_coordinator import TextAnnotationCoordinator
from gui.view_state_manager import ViewStateManager
from tools.arrow_annotation_tool import ArrowAnnotationTool
from tools.crosshair_manager import CrosshairManager
from tools.measurement_tool import MeasurementTool
from tools.roi_manager import ROIManager
from tools.text_annotation_tool import TextAnnotationTool


def build_managers_for_subwindow(
    app: Any,
    idx: int,
    subwindow: SubWindowContainer,
) -> dict[str, Any]:
    """
    Build the full set of per-subwindow managers for the given subwindow.
    Used by ``_initialize_subwindow_managers`` and ``_create_managers_for_subwindow``.
    """
    image_viewer = subwindow.image_viewer
    scroll_mode = app.config_manager.get_scroll_wheel_mode()
    image_viewer.set_scroll_wheel_mode(scroll_mode)

    managers: dict[str, Any] = {}
    managers["roi_manager"] = ROIManager(config_manager=app.config_manager)
    managers["measurement_tool"] = MeasurementTool(config_manager=app.config_manager)
    managers["text_annotation_tool"] = TextAnnotationTool(config_manager=app.config_manager)
    managers["arrow_annotation_tool"] = ArrowAnnotationTool(config_manager=app.config_manager)
    managers["crosshair_manager"] = CrosshairManager(config_manager=app.config_manager)
    managers["crosshair_manager"].set_privacy_mode(app.privacy_view_enabled)
    font_size = app.config_manager.get_overlay_font_size()
    font_color = app.config_manager.get_overlay_font_color()
    font_family = app.config_manager.get_overlay_font_family()
    font_variant = app.config_manager.get_overlay_font_variant()
    managers["overlay_manager"] = OverlayManager(
        font_size=font_size,
        font_color=font_color,
        font_family=font_family,
        font_variant=font_variant,
        config_manager=app.config_manager,
    )
    managers["overlay_manager"].set_privacy_mode(app.privacy_view_enabled)
    managers["overlay_manager"].set_mode(app.config_manager.get_overlay_mode())
    managers["overlay_manager"].set_visibility_state(
        app.config_manager.get_overlay_visibility_state()
    )
    managers["view_state_manager"] = ViewStateManager(
        app.dicom_processor,
        image_viewer,
        app.window_level_controls,
        app.main_window,
        managers["overlay_manager"],
        overlay_coordinator=None,
        roi_coordinator=None,
        display_rois_for_slice=None,
    )

    def open_structured_report_browser(ds):
        """SR storage / Modality SR → structured report browser; otherwise flat tag viewer."""
        if is_structured_report_dataset(ds):
            app.dialog_coordinator.open_structured_report_browser(
                ds,
                get_privacy_enabled=app.config_manager.get_privacy_view,
                open_tag_viewer_callback=lambda d: app.dialog_coordinator.open_tag_viewer(
                    d, privacy_mode=app.config_manager.get_privacy_view()
                ),
            )
        else:
            app.dialog_coordinator.open_tag_viewer(ds, privacy_mode=app.privacy_view_enabled)

    managers["slice_display_manager"] = SliceDisplayManager(
        app.dicom_processor,
        image_viewer,
        app.metadata_panel,
        app.slice_navigator,
        app.window_level_controls,
        managers["roi_manager"],
        managers["measurement_tool"],
        overlay_manager=managers["overlay_manager"],
        view_state_manager=managers["view_state_manager"],
        text_annotation_tool=managers.get("text_annotation_tool"),
        arrow_annotation_tool=managers.get("arrow_annotation_tool"),
        update_tag_viewer_callback=app._update_tag_viewer,
        open_structured_report_browser_callback=open_structured_report_browser,
        display_rois_callback=None,
        display_measurements_callback=None,
        roi_list_panel=app.roi_list_panel,
        roi_statistics_panel=app.roi_statistics_panel,
        update_roi_statistics_overlays_callback=None,
        annotation_manager=app.annotation_manager,
        dicom_organizer=app.dicom_organizer,
        config_manager=getattr(app, "config_manager", None),
    )
    managers["crosshair_coordinator"] = CrosshairCoordinator(
        managers["crosshair_manager"],
        image_viewer,
        get_current_dataset=lambda i=idx: app._get_subwindow_dataset(i),
        get_current_slice_index=lambda i=idx: app._get_subwindow_slice_index(i),
        undo_redo_manager=app.undo_redo_manager,
        update_undo_redo_state_callback=app._update_undo_redo_state,
        get_use_rescaled_values=lambda i=idx: (
            managers["view_state_manager"].use_rescaled_values
            if managers["view_state_manager"]
            else False
        ),
    )
    managers["roi_coordinator"] = ROICoordinator(
        managers["roi_manager"],
        app.roi_list_panel,
        app.roi_statistics_panel,
        image_viewer,
        app.dicom_processor,
        app.window_level_controls,
        app.main_window,
        get_current_dataset=lambda i=idx: app._get_subwindow_dataset(i),
        get_current_slice_index=lambda i=idx: app._get_subwindow_slice_index(i),
        get_rescale_params=lambda i=idx: app._get_subwindow_rescale_params(i),
        set_mouse_mode_callback=app._set_mouse_mode_via_handler,
        get_projection_enabled=lambda i=idx: (
            m.projection_enabled if (m := app._get_subwindow_slice_display_manager(i)) else False
        ),
        get_projection_type=lambda i=idx: (
            m.projection_type if (m := app._get_subwindow_slice_display_manager(i)) else "aip"
        ),
        get_projection_slice_count=lambda i=idx: (
            m.projection_slice_count if (m := app._get_subwindow_slice_display_manager(i)) else 4
        ),
        get_current_studies=lambda: app.current_studies,
        get_mpr_pixel_array=lambda i=idx: app._get_subwindow_mpr_pixel_array(i),
        get_mpr_output_pixel_spacing=lambda i=idx: app._get_subwindow_mpr_output_pixel_spacing(i),
        undo_redo_manager=app.undo_redo_manager,
        update_undo_redo_state_callback=app._update_undo_redo_state,
        crosshair_coordinator=managers["crosshair_coordinator"],
    )
    managers["measurement_coordinator"] = MeasurementCoordinator(
        managers["measurement_tool"],
        image_viewer,
        get_current_dataset=lambda i=idx: app._get_subwindow_dataset(i),
        get_current_slice_index=lambda i=idx: app._get_subwindow_slice_index(i),
        undo_redo_manager=app.undo_redo_manager,
        update_undo_redo_state_callback=app._update_undo_redo_state,
    )
    managers["text_annotation_coordinator"] = TextAnnotationCoordinator(
        managers["text_annotation_tool"],
        image_viewer,
        get_current_dataset=lambda i=idx: app._get_subwindow_dataset(i),
        get_current_slice_index=lambda i=idx: app._get_subwindow_slice_index(i),
        undo_redo_manager=app.undo_redo_manager,
        update_undo_redo_state_callback=app._update_undo_redo_state,
    )
    managers["arrow_annotation_coordinator"] = ArrowAnnotationCoordinator(
        managers["arrow_annotation_tool"],
        image_viewer,
        get_current_dataset=lambda i=idx: app._get_subwindow_dataset(i),
        get_current_slice_index=lambda i=idx: app._get_subwindow_slice_index(i),
        undo_redo_manager=app.undo_redo_manager,
        update_undo_redo_state_callback=app._update_undo_redo_state,
    )
    managers["overlay_coordinator"] = OverlayCoordinator(
        managers["overlay_manager"],
        image_viewer,
        get_current_dataset=lambda i=idx: app._get_subwindow_dataset(i),
        get_current_studies=lambda: app.current_studies,
        get_current_study_uid=lambda i=idx: app._get_subwindow_study_uid(i),
        get_current_series_uid=lambda i=idx: app._get_subwindow_series_uid(i),
        get_current_slice_index=lambda i=idx: app._get_subwindow_slice_index(i),
        get_multiframe_overlay_context=lambda dataset=None, study_uid=None, series_uid=None, i=idx: (
            app.subwindow_managers[i]["slice_display_manager"].get_multiframe_overlay_context(
                dataset=dataset,
                study_uid=study_uid,
                series_uid=series_uid,
            )
            if i in app.subwindow_managers
            and app.subwindow_managers[i].get("slice_display_manager")
            else None
        ),
        hide_measurement_labels=managers["measurement_coordinator"].hide_measurement_labels,
        hide_measurement_graphics=managers["measurement_coordinator"].hide_measurement_graphics,
        hide_roi_graphics=(
            managers["roi_coordinator"].hide_roi_graphics
            if hasattr(managers["roi_coordinator"], "hide_roi_graphics")
            else None
        ),
        hide_roi_statistics_overlays=managers["roi_coordinator"].hide_roi_statistics_overlays,
    )
    managers["fusion_handler"] = FusionHandler()
    managers["fusion_coordinator"] = FusionCoordinator(
        managers["fusion_handler"],
        app.fusion_processor,
        app.fusion_controls_widget,
        get_current_studies=lambda: app.current_studies,
        get_current_study_uid=lambda: app.current_study_uid,
        get_current_series_uid=lambda: app.current_series_uid,
        get_current_slice_index=lambda: app.current_slice_index,
        request_display_update=lambda i=idx: app._redisplay_subwindow_slice(i, preserve_view=True),
        check_notification_shown=lambda uid: app.has_shown_fusion_notification(uid),
        mark_notification_shown=lambda uid: app.mark_fusion_notification_shown(uid),
    )
    managers["slice_display_manager"].fusion_coordinator = managers["fusion_coordinator"]
    managers["view_state_manager"].overlay_coordinator = (
        managers["overlay_coordinator"].handle_overlay_config_applied
    )
    managers["view_state_manager"].roi_coordinator = lambda dataset: managers[
        "roi_coordinator"
    ].update_roi_statistics(managers["roi_manager"].get_selected_roi()) if managers[
        "roi_manager"
    ].get_selected_roi() else None
    managers["view_state_manager"].display_rois_for_slice = (
        lambda preserve_view=False: app._display_rois_for_subwindow(idx, preserve_view)
    )
    managers["view_state_manager"].set_redisplay_slice_callback(
        lambda preserve_view=False: app._redisplay_subwindow_slice(idx, preserve_view)
    )
    managers["view_state_manager"].set_series_navigator(app.series_navigator)
    managers["slice_display_manager"].update_roi_statistics_overlays_callback = managers[
        "roi_coordinator"
    ].update_roi_statistics_overlays

    def on_inversion_state_changed(inverted: bool, _i=idx) -> None:
        if managers["view_state_manager"].current_series_identifier:
            managers["view_state_manager"].set_series_inversion_state(
                managers["view_state_manager"].current_series_identifier,
                inverted,
            )

    image_viewer.inversion_state_changed_callback = on_inversion_state_changed
    image_viewer.redisplay_after_inversion = lambda i=idx: app._redisplay_subwindow_slice(i, preserve_view=True)
    _wire_series_lut(app, idx, managers, image_viewer)

    def on_orientation_changed(_flip_h: bool, _flip_v: bool, _rotation_deg: int, _i=idx) -> None:
        """Persist orientation state whenever the user flips or rotates the image."""
        managers["view_state_manager"].save_orientation()

    image_viewer.orientation_changed_callback = on_orientation_changed
    return managers


def _wire_series_lut(app: Any, idx: int, managers: dict[str, Any], image_viewer: Any) -> None:
    """Store the pane LUT and redisplay. The viewer holds the callbacks the menus call.

    MPR panes keep their LUT in the isolated per-pane override slot instead
    of the shared series slot, so choosing a LUT on a moved or reattached
    view neither recolors the underlying 2-D series nor any sibling pane.
    """

    def _mpr_pane() -> bool:
        mpr = getattr(app, "_mpr_controller", None)
        is_mpr = getattr(mpr, "is_mpr", None)
        if not callable(is_mpr):
            return False
        try:
            return bool(is_mpr(idx))
        except Exception:
            return False

    def apply_series_lut(lut: Any, _i: int = idx) -> None:
        view_state = managers["view_state_manager"]
        if _mpr_pane():
            set_mpr_lut_override(view_state, lut)
            app._redisplay_subwindow_slice(_i, preserve_view=True)
            refresh = getattr(app, "_update_mpr_navigator_thumbnail", None)
            if refresh is not None:
                refresh(_i)
            return
        series_id = getattr(view_state, "current_series_identifier", None)
        if not series_id:
            status = getattr(getattr(app, "main_window", None), "update_status", None)
            if callable(status):
                status("Load a series before choosing a look-up table.")
            return
        set_series_lut(view_state, lut, series_id)
        app._redisplay_subwindow_slice(_i, preserve_view=True)
        refresh = getattr(app, "_update_mpr_navigator_thumbnail", None)
        if refresh is not None:
            refresh(_i)

    def current_series_lut() -> Any:
        view_state = managers["view_state_manager"]
        if _mpr_pane():
            return get_mpr_effective_lut(view_state)
        return get_series_lut(view_state, getattr(view_state, "current_series_identifier", None))

    def lut_display_context() -> dict[str, Any]:
        view_state = managers["view_state_manager"]
        dataset = getattr(managers["slice_display_manager"], "current_dataset", None)
        return {
            "window_center": getattr(view_state, "current_window_center", None),
            "window_width": getattr(view_state, "current_window_width", None),
            "photometric": dataset_photometric_interpretation(dataset) if dataset is not None else "",
            "image_inverted": bool(getattr(image_viewer, "image_inverted", False)),
        }

    image_viewer.apply_series_lut = apply_series_lut
    image_viewer.current_series_lut = current_series_lut
    image_viewer.lut_display_context = lut_display_context
    _wire_dicom_and_defaults(app, idx, managers, image_viewer)


def _wire_dicom_and_defaults(app: Any, idx: int, managers: dict[str, Any], image_viewer: Any) -> None:
    """From DICOM state, modality defaults, a redraw-all hook, and the pane LUT label."""

    def dicom_lut_state() -> tuple[bool, bool]:
        """(the shown dataset has a VOI LUT this build can apply, the series asked for it)."""
        view_state = managers["view_state_manager"]
        dataset = getattr(managers["slice_display_manager"], "current_dataset", None)
        series_id = getattr(view_state, "current_series_identifier", None)
        return voi_lut_supported(dataset), get_series_voi_from_dicom(view_state, series_id)

    def set_dicom_lut(enabled: bool, _i: int = idx) -> None:
        view_state = managers["view_state_manager"]
        series_id = getattr(view_state, "current_series_identifier", None)
        if not series_id:
            return
        set_series_voi_from_dicom(view_state, enabled, series_id)
        app._redisplay_subwindow_slice(_i, preserve_view=True)

    def dicom_lut_applied() -> bool:
        """True when the image on screen went through the file's VOI LUT.

        The menu shows the series' choice; this reports the result. A drawn
        projection and an MPR pane always window, while a projection that fell
        back to the single slice does apply the VOI LUT.
        """
        supported, enabled = dicom_lut_state()
        drawn = bool(getattr(managers["slice_display_manager"], "projection_drawn", False))
        mpr = getattr(app, "_mpr_controller", None)
        windowed_mpr = mpr is not None and bool(mpr.is_mpr(idx))
        return supported and enabled and not drawn and not windowed_mpr

    image_viewer.dicom_lut_state = dicom_lut_state
    image_viewer.dicom_lut_applied = dicom_lut_applied
    image_viewer.set_dicom_lut = set_dicom_lut

    def redisplay_all_panes() -> None:
        """Redraw every pane, for a change such as a modality default that can affect any."""
        for pane in getattr(app, "subwindow_managers", {}) or {}:
            app._redisplay_subwindow_slice(pane, preserve_view=True)

    image_viewer.redisplay_all_panes = redisplay_all_panes

    def current_modality() -> str:
        dataset = getattr(managers["slice_display_manager"], "current_dataset", None)
        return str(getattr(dataset, "Modality", "") or "")

    image_viewer.current_modality = current_modality
    config = getattr(app, "config_manager", None)
    if config is not None:
        managers["view_state_manager"].lut_default_resolver = default_resolver(config, current_modality)
        image_viewer.lut_pane_label = LutPaneLabel(
            image_viewer,
            show_label=config.get_show_lut_label,
            privacy=config.get_privacy_view,
        )
