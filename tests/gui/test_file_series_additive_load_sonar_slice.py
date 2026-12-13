"""
Characterization tests for additive-load helpers (Sonar S3776 slice).

Covers helpers extracted from ``FileSeriesLoadingCoordinator.handle_additive_load``
beyond the existing study-cache eviction suite.
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from pydicom.dataset import Dataset

from core.dicom_organizer import DICOMOrganizer
from gui.file_series_additive_load import (
    auto_assign_first_new_series,
    find_first_empty_subwindow_index,
    finish_additive_load_side_effects,
    handle_additive_noop_refresh,
    invalidate_fusion_resampler_caches_for_series,
    load_ps_ko_for_new_studies,
    maybe_show_navigator_for_new_series,
    refresh_appended_series_subwindows,
    refresh_focused_fusion_series_list,
    show_additive_load_status,
    show_duplicate_skip_toast,
)
from gui.file_series_loading_coordinator import FileSeriesLoadingCoordinator


def _series_dataset(
    instance: int, *, study: str = "1.2.3", series: str = "1.2.3.4"
) -> Dataset:
    dataset = Dataset()
    dataset.StudyInstanceUID = study
    dataset.SeriesInstanceUID = series
    dataset.SeriesNumber = 1
    dataset.InstanceNumber = instance
    return dataset


def _merge(**overrides):
    base = {
        "new_series": [],
        "appended_series": [],
        "skipped_file_count": 0,
        "added_file_count": 0,
    }
    base.update(overrides)
    return SimpleNamespace(**base)


def test_show_duplicate_skip_toast_noop_and_message() -> None:
    app = MagicMock()
    show_duplicate_skip_toast(app, 0)
    app.main_window.show_toast_message.assert_not_called()
    show_duplicate_skip_toast(app, 3)
    app.main_window.show_toast_message.assert_called_once()
    assert "3 file(s)" in app.main_window.show_toast_message.call_args.args[0]


def test_handle_additive_noop_refresh_messages() -> None:
    app = MagicMock()
    app.current_studies = {}
    app.current_study_uid = "s"
    app.current_series_uid = "ser"
    handle_additive_noop_refresh(app, _merge(skipped_file_count=2))
    msg = app.main_window.statusBar().showMessage.call_args.args[0]
    assert "already loaded" in msg
    app.main_window.show_toast_message.assert_called_once()


def test_load_ps_ko_for_new_studies() -> None:
    app = MagicMock()
    app.dicom_organizer.get_presentation_states.side_effect = lambda uid: (
        {"ps": 1} if uid == "A" else None
    )
    app.dicom_organizer.get_key_objects.side_effect = lambda uid: (
        {"ko": 1} if uid == "B" else None
    )
    load_ps_ko_for_new_studies(app, {"A", "B"})
    app.annotation_manager.load_presentation_states.assert_called_once_with({"A": {"ps": 1}})
    app.annotation_manager.load_key_objects.assert_called_once_with({"B": {"ko": 1}})


def test_refresh_appended_series_updates_focused_slice_count() -> None:
    app = MagicMock()
    datasets = [MagicMock(), MagicMock()]
    app.current_studies = {"st": {"ser": datasets}}
    app.focused_subwindow_index = 1
    app.subwindow_data = {
        1: {"current_study_uid": "st", "current_series_uid": "ser", "current_datasets": []},
    }
    app.subwindow_managers = {}
    refresh_appended_series_subwindows(app, [("st", "ser")])
    assert app.subwindow_data[1]["current_datasets"] is datasets
    app.slice_navigator.set_total_slices.assert_called_once_with(2)


def test_refresh_appended_series_updates_all_matching_subwindows() -> None:
    """Every pane showing an appended series must receive the grown dataset list."""
    app = MagicMock()
    datasets = [MagicMock(), MagicMock(), MagicMock()]
    app.current_studies = {"st": {"ser": datasets}}
    app.focused_subwindow_index = 2
    app.subwindow_data = {
        0: {
            "current_study_uid": "st",
            "current_series_uid": "ser",
            "current_datasets": [],
        },
        1: {
            "current_study_uid": "st",
            "current_series_uid": "other",
            "current_datasets": [],
        },
        2: {
            "current_study_uid": "st",
            "current_series_uid": "ser",
            "current_datasets": [],
        },
    }
    app.subwindow_managers = {}
    refresh_appended_series_subwindows(app, [("st", "ser")])
    assert app.subwindow_data[0]["current_datasets"] is datasets
    assert app.subwindow_data[2]["current_datasets"] is datasets
    assert app.subwindow_data[1]["current_datasets"] == []
    app.slice_navigator.set_total_slices.assert_called_once_with(3)


@patch("gui.file_series_additive_load.invalidate_fusion_resampler_caches_for_series")
def test_refresh_appended_series_calls_invalidation(mock_invalidate) -> None:
    app = MagicMock()
    app.current_studies = {"st": {"ser": []}}
    app.subwindow_data = {}
    refresh_appended_series_subwindows(app, [("st", "ser")])
    mock_invalidate.assert_called_once_with(app, {"ser"})


def test_invalidate_fusion_resampler_caches_for_series() -> None:
    app = MagicMock()
    resampler_a = MagicMock()
    resampler_b = MagicMock()
    handler_a = MagicMock(image_resampler=resampler_a)
    handler_a._slice_location_cache = {"ser-a": [1], "ser-b": [2], "other": [3]}
    handler_b = MagicMock(image_resampler=resampler_b)
    # handler_b doesn't have _slice_location_cache to test hasattr safety
    if hasattr(handler_b, "_slice_location_cache"):
        del handler_b._slice_location_cache
    handler_c = MagicMock(image_resampler=None)
    handler_c._slice_location_cache = {"ser-a": [4], "ser-b": [5]}
    app.subwindow_managers = {
        0: {"fusion_handler": handler_a},
        1: {"fusion_handler": handler_b},
        2: {"fusion_handler": handler_c},
        3: {},
    }
    invalidate_fusion_resampler_caches_for_series(app, {"ser-a", "ser-b"})
    resampler_a.clear_cache.assert_any_call(series_uid="ser-a")
    resampler_a.clear_cache.assert_any_call(series_uid="ser-b")
    resampler_b.clear_cache.assert_any_call(series_uid="ser-a")
    resampler_b.clear_cache.assert_any_call(series_uid="ser-b")
    assert "ser-a" not in handler_a._slice_location_cache
    assert "ser-b" not in handler_a._slice_location_cache
    assert "other" in handler_a._slice_location_cache
    assert "ser-a" not in handler_c._slice_location_cache
    assert "ser-b" not in handler_c._slice_location_cache


def test_find_first_empty_subwindow_index() -> None:
    app = MagicMock()
    app.multi_window_layout.get_all_subwindows.return_value = [0, 1, 2]
    app.subwindow_data = {
        0: {"current_dataset": MagicMock()},
        1: {"current_dataset": None},
    }
    assert find_first_empty_subwindow_index(app) == 1


def test_auto_assign_first_new_series_into_empty_focused_pane() -> None:
    app = MagicMock()
    ds0 = object()
    datasets = [ds0]
    app.current_studies = {"st": {"ser": datasets}}
    app.focused_subwindow_index = 0
    app.subwindow_data = {}
    app.subwindow_managers = {}
    sdm = MagicMock()
    vsm = MagicMock()
    managers = {
        "slice_display_manager": sdm,
        "view_state_manager": vsm,
        "roi_coordinator": MagicMock(),
    }

    def _ensure():
        app.subwindow_managers[0] = managers

    app._ensure_all_subwindows_have_managers.side_effect = _ensure

    with patch("gui.file_series_additive_load.QTimer.singleShot"):
        auto_assign_first_new_series(app, 0, ("st", "ser"))

    sdm.display_slice.assert_called_once()
    assert app.subwindow_data[0]["current_dataset"] is ds0
    assert app.current_dataset is ds0
    assert app.current_study_uid == "st"
    assert app.slice_display_manager is sdm
    app._connect_focused_subwindow_signals.assert_called_once()


def test_maybe_show_navigator_and_status_and_fusion() -> None:
    app = MagicMock()
    app.main_window.series_navigator_visible = False
    maybe_show_navigator_for_new_series(app, _merge(new_series=[("a", "s")]))
    app.main_window.toggle_series_navigator.assert_called_once()

    show_additive_load_status(app, _merge(new_series=[("a", "s1"), ("a", "s2"), ("b", "s1")]))
    msg = app.main_window.statusBar().showMessage.call_args.args[0]
    assert "3 new series" in msg and "2 studies" in msg

    show_additive_load_status(
        app, _merge(appended_series=[("a", "s")], added_file_count=4)
    )
    msg = app.main_window.statusBar().showMessage.call_args.args[0]
    assert "4 slice" in msg

    focused = object()
    app.multi_window_layout.get_focused_subwindow.return_value = focused
    app.multi_window_layout.get_all_subwindows.return_value = [focused]
    fusion = MagicMock()
    app.subwindow_managers = {0: {"fusion_coordinator": fusion}}
    refresh_focused_fusion_series_list(app)
    fusion.update_fusion_controls_series_list.assert_called_once()


def test_finish_additive_load_side_effects_schedules_work() -> None:
    app = MagicMock()
    appended = [("st", "ser")]
    with patch("gui.file_series_additive_load.QTimer.singleShot") as shot:
        finish_additive_load_side_effects(app, appended)
    app._slice_sync_coordinator.invalidate_cache.assert_called_once()
    app.dialog_coordinator.refresh_about_this_file.assert_called_once_with(appended)
    app._schedule_tag_export_union_rebuild.assert_called_once()
    assert shot.call_count == 2


def test_eviction_cancel_keeps_appended_files_and_refreshes_file_info() -> None:
    """Cancelling eviction undoes new studies only; appended series stay loaded."""
    app = MagicMock()
    app.dicom_organizer.studies = {"st": {}}
    app.current_studies = app.dicom_organizer.studies
    coordinator = FileSeriesLoadingCoordinator(app)
    merge = _merge(new_series=[("st", "new")], appended_series=[("st", "ser")])
    with (
        patch(
            "gui.file_series_loading_coordinator.maybe_evict_after_additive_load",
            return_value=False,
        ),
        patch("gui.file_series_loading_coordinator.finish_additive_load_side_effects") as finish,
    ):
        coordinator.handle_additive_load(merge)

    app.dialog_coordinator.refresh_about_this_file.assert_called_once_with([("st", "ser")])
    finish.assert_not_called()


def test_eviction_cancel_retains_appended_files_end_to_end() -> None:
    """Real merge + real undo: appended files stay, the new study is removed."""
    organizer = DICOMOrganizer()
    studies = organizer.organize(
        [_series_dataset(1), _series_dataset(2)],
        ["/data/a1.dcm", "/data/a2.dcm"],
    )
    study_uid = next(iter(studies))
    series_key = next(iter(studies[study_uid]))

    merge = organizer.merge_batch(
        [
            _series_dataset(3),
            _series_dataset(1, study="9.9.9", series="9.9.9.1"),
        ],
        ["/data/a3.dcm", "/data/new.dcm"],
    )
    assert merge.appended_series == [(study_uid, series_key)]
    new_study_uid = merge.new_series[0][0]

    app = MagicMock()
    app.dicom_organizer = organizer
    app.current_studies = organizer.studies
    study_cache = MagicMock()
    study_cache.get_memory_budget_mb.return_value = 0
    study_cache.max_studies = 10
    study_cache.estimate_total_loaded_mb.return_value = 1
    study_cache.would_exceed_memory.return_value = False
    study_cache.get_eviction_candidates_by_size.return_value = ["another-study"]
    app.study_cache = study_cache

    coordinator = FileSeriesLoadingCoordinator(app)
    with patch("core.study_cache.show_eviction_confirmation", return_value=False):
        coordinator.handle_additive_load(merge)

    assert len(organizer.studies[study_uid][series_key]) == 3
    assert new_study_uid not in organizer.studies
    study_cache.remove.assert_called_once_with(new_study_uid)
    app.dialog_coordinator.refresh_about_this_file.assert_called_once_with(
        merge.appended_series
    )


def test_handle_additive_load_orchestrates_helpers() -> None:
    app = MagicMock()
    app.dicom_organizer.studies = {"st": {}}
    app.current_studies = app.dicom_organizer.studies
    coordinator = FileSeriesLoadingCoordinator(app)
    merge = _merge(new_series=[("st", "ser")], appended_series=[("st", "ser")])

    with (
        patch(
            "gui.file_series_loading_coordinator.maybe_evict_after_additive_load",
            return_value=True,
        ) as evict,
        patch("gui.file_series_loading_coordinator.load_ps_ko_for_new_studies") as ps_ko,
        patch(
            "gui.file_series_loading_coordinator.refresh_appended_series_subwindows"
        ) as refresh_appended,
        patch(
            "gui.file_series_loading_coordinator.find_first_empty_subwindow_index",
            return_value=None,
        ),
        patch(
            "gui.file_series_loading_coordinator._get_first_new_series_by_dicom",
            return_value=None,
        ),
        patch("gui.file_series_loading_coordinator.refresh_navigator_after_additive") as nav,
        patch("gui.file_series_loading_coordinator.maybe_show_navigator_for_new_series"),
        patch("gui.file_series_loading_coordinator.refresh_focused_fusion_series_list"),
        patch("gui.file_series_loading_coordinator.show_additive_load_status"),
        patch("gui.file_series_loading_coordinator.finish_additive_load_side_effects") as finish,
    ):
        coordinator.handle_additive_load(merge)

    evict.assert_called_once()
    ps_ko.assert_called_once()
    refresh_appended.assert_called_once_with(app, merge.appended_series)
    nav.assert_called_once()
    finish.assert_called_once()
