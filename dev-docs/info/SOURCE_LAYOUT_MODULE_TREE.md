# Detailed source module tree

**Last updated:** 2027-01-01
**Purpose:** On-demand file-level navigation. Paths in this document are repository-relative. Read [`../SOURCE_LAYOUT.md`](../SOURCE_LAYOUT.md) first for bootstrap and signal-wiring rules, then read only the relevant domain below.

## Application shell

| Path | Responsibility |
|---|---|
| `src/main.py` | `DICOMViewerApp` Qt shell, signals, run/event filter |
| `src/main_app_initialization.py` | Core-manager through post-init orchestration |
| `src/main_app_subwindow_management.py` | Pane layout, subwindows, MPR navigation |
| `src/main_app_ui_and_files.py` | Menus, dialogs, file/series loading |
| `src/main_app_display_settings.py` | Overlays, projection, display settings |
| `src/main_app_tag_roi.py` | Tag edit/export and ROI workflows |
| `src/gui/main_app_key_event_filter.py` | App `eventFilter`: layout-shortcut focus gating and `KeyboardEventHandler` dispatch |
| `src/gui/app_handler_bootstrap.py` | Construct coordinators/handlers after widgets exist |
| `src/gui/app_signal_wiring.py` | `wire_all_signals`: app-level `DICOMViewerApp` signal wiring |

Mixin forwarding seams: `tests/test_main_mixin_delegation.py` (see [`../SOURCE_LAYOUT.md`](../SOURCE_LAYOUT.md#dicomviewerapp-mixin-modules)).

## Core processing and coordination

| Area | Key paths |
|---|---|
| Action/signal infrastructure | `src/core/actions/`, `src/gui/app_handler_bootstrap.py`, `src/gui/app_signal_wiring.py`, `src/core/session_reset_controller.py` |
| Loading/decoding | `src/core/dicom_loader_file.py`, `src/core/dicom_loader.py`, `src/core/dicom_pixel_array.py`, `src/core/decoder_capabilities.py`, `src/core/decoder_fixture_*.py`, `src/core/loading_progress_manager.py` |
| Display/window level | `src/core/slice_display_*.py`, `src/core/slice_window_level_resolver.py`, `src/core/dicom_window_level.py`, `src/core/wl_preset_catalog.py`, `src/core/window_level_preset_handler.py` |
| MPR/slice coordination | `src/gui/mpr_controller.py`, `src/core/mpr_geometry.py`, `src/core/mpr_navigator_thumbnail.py`, `src/core/slice_geometry.py`, `src/core/slice_sync_coordinator.py`, `src/core/slice_location_line_helper.py` |
| MPR sessions, views, links | `src/core/mpr_session_registry.py` + `mpr_session_types.py` (pure registry, reservations, link groups); `src/gui/mpr_controller_sessions.py` (pane/view adapters, public per-view API), `mpr_controller_transactions.py` (move/attach/detach/rollback), `mpr_activation.py` (new-build activation), `mpr_view_duplication.py`, `mpr_view_links.py` (canonical slice setter, link/unlink), `mpr_admission.py` (live limits, usage line), `mpr_worker_fencing.py`, `mpr_source_closure.py`, `mpr_pane_teardown.py` |
| MPR navigator tiles and drag | `src/core/mpr_view_drag.py` (versioned payload), `mpr_tile_label.py`, `mpr_navigator_thumbnail.py` (tile reconcile); `src/gui/mpr_thumbnail_widget.py`, `mpr_duplicate_menu.py`, `series_navigator_model.py`, `sub_window_container.py` (drop) |
| MPR memory estimate and limits | `src/core/mpr_memory_estimate.py`, `src/utils/config/mpr_session_config.py`, `src/gui/dialogs/settings_dialog.py` (MPR Limits) |
| Per-pane lifecycle | `src/core/subwindow_lifecycle_controller.py`, `src/gui/subwindow_manager_factory.py`, `src/gui/subwindow_image_viewer_sync.py`, `src/gui/layout_window_slot_controller.py` |
| Export/tags | `src/gui/export_manager.py`, `src/gui/export_rendering.py`, `src/gui/export_app_facade.py`, `src/core/tag_export_*.py`, `src/core/roi_export_*.py`, `src/core/spreadsheet_safety.py` |
| Privacy | `src/core/privacy_controller.py`; shared privacy helpers remain in `src/utils/privacy/` |
| Study index (core) | `src/core/study_index/` (`sqlcipher_store`, `index_service`, `port.py`, `portability`, `index_*_thread.py`, `metadata_extract`, `fts_doc`) |
| Study index (GUI) | `src/gui/study_index_consent.py`, `study_index_info.py`; dialogs `study_index_search_dialog.py`, `study_index_search_panels.py` (mixin), `study_index_search_model.py`, `study_index_missing_studies_dialog.py`, `study_index_about_dialog.py`, `study_index_dialog_common.py`, `study_index_passphrase_warning_dialog.py` |
| SR / navigation | `src/core/study_navigation_handlers.py`, `src/core/sr_*.py`, `src/core/rdsr_*.py` |
| QA/cine/projection | `src/gui/qa_app_facade.py`, `src/gui/qa_app_batch_flows.py`, `src/gui/qa_app_results.py`, `src/core/cine_app_facade.py`, `src/core/projection_app_facade.py` |

## Qt interface and feature controllers

| Area | Key paths |
|---|---|
| Main window | `src/gui/main_window.py`, `src/gui/main_window_*_builder.py`, `src/gui/main_window_*_controller.py` |
| Loading/navigator | `src/gui/file_series_*`, `src/gui/series_navigator_*`, `src/gui/slice_navigator.py` |
| Overlay/crosshair | `src/gui/overlay_*`, `src/gui/crosshair_*`, `src/gui/slice_location_line_manager.py`, `src/gui/slice_location_line_coordinator.py` |
| Dialogs | `src/gui/dialogs/`; inspect the named dialog before changing its action/controller path |
| Metadata and ROI controllers | `src/metadata/metadata_controller.py`, `src/roi/roi_measurement_controller.py` |
| Tools | `src/tools/` for ROI, measurement, annotation, crosshair, and clipboard persistence |
| 3-D volume rendering | `src/gui/volume_viewer_widget.py`; `src/gui/volume/` for the render surface, interactor bridge, first-paint path, presets, and overlay text |

## QA and shared utilities

| Area | Key paths |
|---|---|
| Pylinac/medical physics | `src/qa/`; app entry points and single-run orchestration in `src/gui/qa_app_facade.py`; batch/compare workflows in `src/gui/qa_app_batch_flows.py`; preflight, result UI and exports in `src/gui/qa_app_results.py` |
| Config persistence | `src/utils/config_manager.py`, `src/utils/config/` feature mixins |
| Diagnostics | `src/utils/debug_flags.py` (all flags default to `False`) |
| User-doc links | `src/utils/doc_urls.py` |
| Undo/redo | `src/utils/undo_redo.py`, `src/utils/undo_redo_tag_commands.py` |

## Search examples

```bash
rg --files src/core
rg "wire_all_signals|_connect_.*signals" src
rg "class .*Controller|def .*export" src/core src/gui
```

Use the focused verification map in [`../HARNESS.md`](../HARNESS.md#change-routing-and-focused-verification) after locating the relevant owner.
