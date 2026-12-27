"""Focused state, transform, and synchronization contracts for ViewStateManager."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import numpy as np
import pytest
from PySide6.QtCore import QPointF

from core.view_state_inversion import get_persisted_user_inversion
from gui.view_state_manager import ViewStateManager
from gui.window_level_controls import WindowLevelControls


def _dataset(study: str = "study", series: str = "series", number: int = 2):
    return SimpleNamespace(
        StudyInstanceUID=study,
        SeriesInstanceUID=series,
        SeriesNumber=number,
        Modality="CT",
    )


def _manager() -> ViewStateManager:
    viewer = MagicMock()
    viewer.current_zoom = 1.25
    viewer.image_inverted = False
    viewer.image_item = object()
    viewer.parent.return_value = None
    viewer.get_viewport_center_scene.return_value = QPointF(10.0, 20.0)
    viewer.horizontalScrollBar.return_value.value.return_value = 7
    viewer.verticalScrollBar.return_value.value.return_value = 9

    manager = ViewStateManager(
        dicom_processor=MagicMock(),
        image_viewer=viewer,
        window_level_controls=MagicMock(),
        main_window=MagicMock(),
        overlay_manager=MagicMock(),
    )
    manager.current_window_center = 40.0
    manager.current_window_width = 400.0
    manager.redisplay_slice_callback = MagicMock()
    return manager


def test_empty_pi_sequence_is_unspecified_for_inversion_migration() -> None:
    """Only an actual MONOCHROME1 value triggers legacy-state suppression."""
    defaults = {"image_inverted": True}
    assert get_persisted_user_inversion(defaults, []) is True


def test_setters_update_callbacks_and_navigator_reference() -> None:
    manager = _manager()
    callback = MagicMock()
    navigator = object()

    manager.set_redisplay_slice_callback(callback)
    manager.set_series_navigator(navigator)
    manager._redisplay_current_slice(True)

    assert manager.series_navigator is navigator
    callback.assert_called_once_with(True)


def test_apply_context_preset_updates_state_without_user_modified_flag() -> None:
    manager = _manager()

    manager.apply_window_level_from_context_menu_preset(55.0, 550.0, 2)

    assert (manager.current_window_center, manager.current_window_width) == (55.0, 550.0)
    assert manager.current_preset_index == 2
    assert manager.window_level_user_modified is False
    manager.redisplay_slice_callback.assert_called_once_with(True)


def test_series_identity_and_new_series_detection() -> None:
    manager = _manager()
    first = _dataset()
    manager.current_series_identifier = manager.get_series_identifier(first)

    assert manager.is_new_study_or_series(first) is False
    assert manager.is_new_study_or_series(_dataset(series="other")) is True


def test_initial_fit_zoom_prefers_saved_series_default() -> None:
    manager = _manager()
    manager.current_dataset = _dataset()
    manager.initial_fit_zoom = 1.5
    manager.series_defaults[manager.get_series_identifier(manager.current_dataset)] = {
        "initial_fit_zoom": 2.75
    }

    assert manager.get_initial_fit_zoom() == 2.75


def test_store_initial_view_state_captures_global_fallbacks_only_once() -> None:
    manager = _manager()
    manager.initial_zoom = 9.0
    manager.current_series_identifier = "series-id"

    manager.store_initial_view_state()

    assert manager.initial_zoom == 9.0
    assert manager.initial_h_scroll == 7
    assert manager.initial_v_scroll == 9
    assert manager.initial_scene_center == QPointF(10.0, 20.0)
    assert manager.series_defaults["series-id"]["scene_center"] == QPointF(10.0, 20.0)


def _manager_showing_series_with_defaults() -> ViewStateManager:
    manager = _manager()
    manager.set_current_series_identifier("series-id")
    manager.series_defaults["series-id"] = {
        "window_center": 40.0,
        "window_width": 400.0,
        "use_rescaled_values": True,
        "window_level_defaults_set": True,
        "zoom": 1.0,
    }
    manager.use_rescaled_values = True
    return manager


@pytest.mark.parametrize("matches_preset", [False, True])
def test_delayed_initial_state_keeps_an_early_window_level_change(matches_preset: bool) -> None:
    """The timer after a series is shown must not undo a change made before it fires."""
    manager = _manager_showing_series_with_defaults()
    if matches_preset:
        # The old value matches a preset, which leaves window_level_user_modified False.
        manager.window_level_presets = [(40.0, 400.0, True, "Default")]
    manager.handle_window_changed(300.0, 1500.0)
    assert manager.window_level_user_modified is not matches_preset

    manager.store_initial_view_state()

    assert (manager.current_window_center, manager.current_window_width) == (300.0, 1500.0)
    manager.window_level_controls.set_window_level.assert_not_called()
    defaults = manager.series_defaults["series-id"]
    assert (defaults["window_center"], defaults["window_width"]) == (40.0, 400.0)
    assert defaults["zoom"] == 1.25


def test_delayed_initial_state_keeps_an_early_preset_choice() -> None:
    manager = _manager_showing_series_with_defaults()
    manager.apply_window_level_from_context_menu_preset(55.0, 550.0, 2)

    manager.store_initial_view_state()

    assert (manager.current_window_center, manager.current_window_width) == (55.0, 550.0)


def test_delayed_initial_state_keeps_an_early_rescale_toggle() -> None:
    manager = _manager_showing_series_with_defaults()
    manager.rescale_slope, manager.rescale_intercept = 1.0, -1024.0
    convert = manager.dicom_processor.convert_window_level_rescaled_to_raw
    convert.return_value = (1064.0, 400.0)
    manager.current_dataset = _dataset()
    manager.dicom_processor.get_pixel_value_range.return_value = (0.0, 2000.0)
    manager.handle_rescale_toggle(False)

    manager.store_initial_view_state()

    assert (manager.current_window_center, manager.current_window_width) == (1064.0, 400.0)


def test_range_change_for_a_new_series_is_not_an_early_user_change(qapp) -> None:
    """Showing a series clips the previous series' values to the new slider range."""
    manager = _manager_showing_series_with_defaults()
    controls = WindowLevelControls()
    controls.set_ranges((0.0, 60000.0), (1.0, 60000.0))
    controls.set_window_level(50000.0, 60000.0, block_signals=True)
    manager.window_level_controls = controls
    controls.window_changed.connect(manager.handle_window_changed)
    manager.current_window_center, manager.current_window_width = 40.0, 400.0

    controls.set_ranges((-1000.0, 1000.0), (1.0, 2000.0))

    assert (manager.current_window_center, manager.current_window_width) == (40.0, 400.0)
    assert manager.window_level_user_modified is False
    assert manager._wl_changed_since_series_shown is False
    assert controls.signalsBlocked() is False


def test_reset_view_discards_an_early_change_before_the_timer() -> None:
    manager = _manager_showing_series_with_defaults()
    dataset = _dataset()
    manager.current_dataset = dataset
    manager.dicom_processor.get_pixel_value_range.return_value = (0.0, 2000.0)
    series_id = manager.get_series_identifier(dataset)
    manager.series_defaults[series_id] = manager.series_defaults.pop("series-id")
    manager.set_current_series_identifier(series_id)
    manager.handle_window_changed(300.0, 1500.0)

    manager.reset_view()

    assert manager._wl_changed_since_series_shown is False
    manager.store_initial_view_state()
    assert (manager.current_window_center, manager.current_window_width) == (40.0, 400.0)


def test_early_change_does_not_carry_over_to_the_next_series() -> None:
    manager = _manager_showing_series_with_defaults()
    manager.handle_window_changed(300.0, 1500.0)
    manager.series_defaults["next"] = {
        **manager.series_defaults["series-id"],
        "window_center": 50.0,
        "window_width": 500.0,
    }

    manager.set_current_series_identifier("next")
    manager.store_initial_view_state()

    assert (manager.current_window_center, manager.current_window_width) == (50.0, 500.0)


def test_reset_view_returns_when_no_reset_zoom_is_available() -> None:
    manager = _manager()
    manager.current_dataset = _dataset()
    manager.initial_zoom = None
    manager.initial_window_center = 40.0
    manager.initial_window_width = 400.0

    manager.reset_view()

    manager.redisplay_slice_callback.assert_not_called()
    manager.window_level_controls.set_window_level.assert_not_called()


def test_reset_view_recalculates_missing_window_level_from_series_range() -> None:
    manager = _manager()
    manager.current_dataset = _dataset()
    manager.current_study_uid = "study"
    manager.current_series_uid = "series"
    manager.current_studies = {"study": {"series": [_dataset()]}}
    manager.series_defaults[manager.get_series_identifier(manager.current_dataset)] = {
        "zoom": 1.0,
        "window_center": None,
        "window_width": None,
        "use_rescaled_values": False,
    }
    manager.dicom_processor.get_series_pixel_value_range.return_value = (0.0, 100.0)
    manager.dicom_processor.get_series_pixel_median.return_value = 60.0
    manager.dicom_processor.get_window_level_from_dataset.return_value = (None, None, False)
    manager.dicom_processor.get_pixel_value_range.return_value = (0.0, 100.0)

    manager.reset_view(skip_redisplay=True)

    assert (manager.current_window_center, manager.current_window_width) == (60.0, 100.0)
    manager.window_level_controls.set_ranges.assert_called_once_with((0.0, 100.0), (1.0, 100.0))


def _manager_with_rescale_turned_off(center: float | None, width: float | None) -> ViewStateManager:
    """Show a CT series whose defaults are in HU, then switch the display to raw values."""
    manager = _manager()
    dataset = _dataset()
    manager.current_dataset = dataset
    manager.current_study_uid = "study"
    manager.current_series_uid = "series"
    manager.current_studies = {"study": {"series": [dataset]}}
    manager.rescale_slope, manager.rescale_intercept = 1.0, -1024.0
    manager.series_defaults[manager.get_series_identifier(dataset)] = {
        "zoom": 1.0,
        "window_center": center,
        "window_width": width,
        "use_rescaled_values": True,
    }

    processor = manager.dicom_processor

    def pixel_range(_data, apply_rescale):
        return (-1024.0, 976.0) if apply_rescale else (0.0, 2000.0)

    processor.get_pixel_value_range.side_effect = pixel_range
    processor.get_series_pixel_value_range.side_effect = pixel_range
    processor.convert_window_level_rescaled_to_raw.side_effect = (
        lambda wc, ww, slope, intercept: ((wc - intercept) / slope, ww / slope)
    )
    manager.use_rescaled_values = True
    manager.current_window_center, manager.current_window_width = -600.0, 1500.0
    manager.handle_rescale_toggle(False)
    assert manager.current_window_center == 424.0
    return manager


def test_reset_view_after_rescale_off_restores_window_level_in_stored_mode() -> None:
    manager = _manager_with_rescale_turned_off(-600.0, 1500.0)

    manager.reset_view(skip_redisplay=True)

    assert manager.use_rescaled_values is True
    assert (manager.current_window_center, manager.current_window_width) == (-600.0, 1500.0)


def test_reset_view_after_rescale_off_restores_control_ranges() -> None:
    """A raw-value range would clip a negative HU centre."""
    manager = _manager_with_rescale_turned_off(-600.0, 1500.0)

    manager.reset_view(skip_redisplay=True)

    manager.window_level_controls.set_ranges.assert_called_with((-1024.0, 976.0), (1.0, 2000.0))
    assert manager.get_series_pixel_range() == (-1024.0, 976.0)


def test_reset_view_does_not_report_the_range_change_as_a_user_change(qapp) -> None:
    """The raw centre 1524 lies above the padded HU range, so set_ranges clips it."""
    manager = _manager_with_rescale_turned_off(500.0, 2000.0)
    controls = WindowLevelControls()
    controls.set_ranges((0.0, 2000.0), (1.0, 2000.0))
    controls.set_window_level(1524.0, 2000.0, block_signals=True)
    manager.window_level_controls = controls
    changes: list[tuple[float, float]] = []
    controls.window_changed.connect(lambda center, width: changes.append((center, width)))

    manager.reset_view(skip_redisplay=True)

    assert changes == []
    assert controls.signalsBlocked() is False
    assert controls.get_window_level() == (500.0, 2000.0)


def test_reset_view_before_the_zoom_is_stored_restores_mode_and_window_level() -> None:
    """Window/level defaults exist from the first display, but zoom waits for the timer."""
    manager = _manager_with_rescale_turned_off(-600.0, 1500.0)
    (series_id, defaults), = manager.series_defaults.items()
    del defaults["zoom"]
    defaults["window_level_defaults_set"] = True
    manager.current_series_identifier = series_id

    manager.reset_view()
    after_reset = (manager.use_rescaled_values, manager.current_window_center)
    manager.store_initial_view_state()
    after_timer = (manager.use_rescaled_values, manager.current_window_center)

    assert after_reset == after_timer == (True, -600.0)
    assert manager.current_window_width == 1500.0


def test_reset_view_without_stored_zoom_keeps_the_current_pixel_range() -> None:
    manager = _manager_with_rescale_turned_off(None, None)
    assert manager.current_dataset is not None
    manager.series_defaults[manager.get_series_identifier(manager.current_dataset)] = {
        "image_inverted": True
    }

    manager.reset_view(skip_redisplay=True)

    assert manager.use_rescaled_values is False
    assert manager.get_series_pixel_range() == (0.0, 2000.0)


def test_reset_view_after_rescale_off_recalculates_missing_window_level_in_stored_mode() -> None:
    manager = _manager_with_rescale_turned_off(None, None)
    manager.dicom_processor.get_window_level_from_dataset.return_value = (40.0, 400.0, True)

    manager.reset_view(skip_redisplay=True)

    assert manager.use_rescaled_values is True
    assert (manager.current_window_center, manager.current_window_width) == (40.0, 400.0)


@patch("core.view_state_handlers.update_zoom_wl_status_from_view_state")
def test_window_level_drag_clamps_and_redisplays(mock_status: MagicMock) -> None:
    manager = _manager()
    manager.image_viewer.right_mouse_drag_start_center = 50.0
    manager.image_viewer.right_mouse_drag_start_width = 100.0
    manager.window_level_controls.center_range = (0.0, 100.0)
    manager.window_level_controls.width_range = (10.0, 150.0)
    manager.window_level_controls.set_window_level = MagicMock()
    manager.window_level_presets = []

    manager.handle_window_level_drag(75.0, 100.0)

    manager.window_level_controls.set_window_level.assert_called_once_with(
        100.0, 150.0, block_signals=True
    )
    manager.redisplay_slice_callback.assert_called_once_with(True)
    mock_status.assert_called_once_with(manager)


def test_window_level_drag_without_initialized_start_is_ignored() -> None:
    manager = _manager()
    manager.image_viewer.right_mouse_drag_start_center = None
    manager.image_viewer.right_mouse_drag_start_width = 10.0

    manager.handle_window_level_drag(1.0, 1.0)

    manager.window_level_controls.set_window_level.assert_not_called()


def test_right_mouse_press_captures_control_values_and_ranges() -> None:
    manager = _manager()
    manager.window_level_controls.get_window_level.return_value = (40.0, 400.0)
    manager.window_level_controls.center_range = (-100.0, 100.0)
    manager.window_level_controls.width_range = (1.0, 800.0)

    manager.handle_right_mouse_press_for_drag()

    manager.image_viewer.set_window_level_for_drag.assert_called_once_with(
        40.0, 400.0, (-100.0, 100.0), (1.0, 800.0)
    )


def test_transform_and_zoom_updates_are_guarded_without_dataset() -> None:
    manager = _manager()
    manager.current_dataset = None
    transform = MagicMock()
    transform.m31.return_value = 0.0
    transform.m32.return_value = 0.0
    manager.image_viewer.transform.return_value = transform

    manager.handle_zoom_changed(2.0)
    manager.handle_transform_changed()

    manager.overlay_manager.update_overlay_positions.assert_not_called()


def test_transform_and_zoom_updates_refresh_overlay_with_dataset() -> None:
    manager = _manager()
    manager.current_dataset = _dataset()
    transform = MagicMock()
    transform.m31.return_value = 0.0
    transform.m32.return_value = 0.0
    manager.image_viewer.transform.return_value = transform

    manager.handle_zoom_changed(2.0)
    manager.handle_transform_changed()

    assert manager.overlay_manager.update_overlay_positions.call_count == 2
    manager.overlay_manager.update_overlay_positions.assert_called_with(manager.image_viewer.scene)


def test_viewport_resize_capture_guard_and_overlay_focus_policy() -> None:
    manager = _manager()
    manager.image_viewer.image_item = None
    manager.current_dataset = None
    manager.overlay_manager.use_widget_overlays = False
    manager.handle_viewport_resizing()
    manager.handle_viewport_resized()

    assert manager.saved_scene_center is None
    assert manager._viewport_pixel_size_at_last_resize is None
    manager.overlay_manager.update_overlay_positions.assert_not_called()


def test_user_window_level_cache_requires_modified_complete_state() -> None:
    manager = _manager()
    manager.current_series_identifier = "series-id"
    manager.window_level_user_modified = True

    manager.save_user_window_level()

    assert manager.get_user_window_level("series-id") == {
        "window_center": 40.0,
        "window_width": 400.0,
    }
    manager.clear_user_window_level("series-id")
    assert manager.get_user_window_level("series-id") is None


def test_reset_state_clears_window_level_series_and_pixel_range() -> None:
    manager = _manager()
    manager.window_level_presets = [(1.0, 2.0, False, "preset")]
    manager._wl_preset_objects = [object()]
    manager.series_defaults["series-id"] = {"zoom": 1.0}
    manager._user_wl_cache["series-id"] = {"window_center": 1.0, "window_width": 2.0}
    manager.set_series_pixel_range(1.0, 9.0)

    manager.reset_window_level_state()
    manager.reset_series_tracking()

    assert manager.current_window_center is None
    assert manager.window_level_presets == []
    assert manager.current_series_identifier is None
    assert manager.series_defaults == {}
    assert manager.get_series_pixel_range() == (None, None)


def test_rescale_conversion_and_control_refresh_preserve_window_level() -> None:
    manager = _manager()
    manager.current_dataset = _dataset()
    manager.rescale_slope = 2.0
    manager.rescale_intercept = -10.0
    manager.rescale_type = "HU"
    manager.dicom_processor.convert_window_level_raw_to_rescaled.return_value = (70.0, 800.0)
    manager.dicom_processor.get_pixel_value_range.return_value = (-20.0, 200.0)

    with patch("core.view_state_handlers.update_zoom_wl_status_from_view_state"):
        manager.handle_rescale_toggle(True)

    assert manager.use_rescaled_values is True
    assert (manager.current_window_center, manager.current_window_width) == (70.0, 800.0)
    manager.window_level_controls.set_unit.assert_called_with("HU")
    manager.redisplay_slice_callback.assert_called_once_with(True)


def test_single_slice_fallback_uses_nonzero_median_and_rescale() -> None:
    manager = _manager()
    dataset = _dataset()
    manager.dicom_processor.get_pixel_value_range.return_value = (0.0, 20.0)
    manager.dicom_processor.get_pixel_array.return_value = np.array([0, 4, 8], dtype=np.int16)
    manager.dicom_processor.get_rescale_parameters.return_value = (2.0, 10.0, "HU")

    center, width = manager._wl_from_single_slice_fallback(dataset, use_rescaled=True)

    assert (center, width) == (18.0, 20.0)


def test_inversion_and_orientation_guards_use_current_series() -> None:
    manager = _manager()
    manager.current_series_identifier = "series-id"
    manager.image_viewer._flip_h = False
    manager.image_viewer._flip_v = False
    manager.image_viewer._rotation_deg = 0

    assert manager.get_series_inversion_state() is False
    manager.set_series_inversion_state(inverted=True)
    assert manager.get_series_inversion_state() is True
    manager.save_orientation()
    manager.restore_orientation()

    assert manager.series_defaults["series-id"]["flip_h"] is False
    manager.image_viewer._apply_view_transform.assert_called_once_with()


def test_monochrome1_legacy_inversion_is_not_promoted_by_generic_view_state_writes() -> None:
    """Only an explicit inversion action may mark a series as migrated."""
    manager = _manager()
    manager.current_series_identifier = "series-id"
    manager.series_defaults["series-id"] = {
        "image_inverted": True,
        "window_center": 40.0,
        "window_width": 400.0,
        "use_rescaled_values": False,
        "window_level_defaults_set": False,
    }

    manager._upsert_series_defaults_from_current_view(None)

    defaults = manager.series_defaults["series-id"]
    assert "image_inversion_schema_version" not in defaults
    assert manager.get_series_inversion_state("series-id", pi="MONOCHROME1") is False
    assert manager.get_series_inversion_state("series-id", pi="MONOCHROME2") is True

    manager.set_series_inversion_state("series-id", True)

    assert defaults["image_inversion_schema_version"] == 1
    assert manager.get_series_inversion_state("series-id", pi="MONOCHROME1") is True
