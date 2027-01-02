# Architecture — Radish DICOM Viewer

**Last updated:** 2026-11-07
**Audience:** Engineers and AI agents. This is the top-level map; file-level detail lives in **[`dev-docs/SOURCE_LAYOUT.md`](dev-docs/SOURCE_LAYOUT.md)**.

---

## Product shape

Desktop **PySide6** DICOM viewer: multi-pane layouts, series navigator, MPR, fusion, ROI/measurement/annotation tools, structured reports, local encrypted study index, pylinac QA, and export pipelines. Entry point: **`src/main.py`** (`DICOMViewerApp`).

---

## Domains and packages

| Domain | Primary location | Responsibility |
|--------|------------------|----------------|
| **App shell** | `src/main.py`, `src/main_app_*.py`, `src/gui/app_handler_bootstrap.py`, `src/gui/app_signal_wiring.py` | Lifecycle, handler wiring, global signals |
| **GUI / chrome** | `src/gui/` | Main window, menus, toolbar, dialogs, themes (`DESIGN.md`) |
| **View / display** | `src/core/slice_display_*.py`, `src/gui/image_viewer*.py`, `src/core/subwindow_*` | Pixels, W/L, overlays, multi-window layout |
| **Window / level** | `dicom_window_level.py`, `slice_display_lut.py`, `wl_preset_catalog.py`, `window_level_preset_handler.py` | Raw vs rescaled W/L alignment, preset catalog, context-menu apply |
| **Slice sync / reference lines** | `slice_geometry.py`, `slice_sync_coordinator.py`, `slice_location_line_*` | Anatomic linked-pane sync; cross-view slice-location reference lines |
| **Loading / organize** | `src/core/loading_*`, DICOM organizer, `FileOperationsHandler` | Open folder/files, navigator population |
| **Compressed-pixel decode** | `decoder_capabilities.py`, `dicom_loader.py`, `dicom_pixel_array.py` | Transfer-syntax labels, installed-handler detection, safe decode-failure messages; `python-gdcm` for classic JPEG |
| **MPR** | `src/core/mpr_*.py`, `src/gui/mpr_*.py`, `core/slice_sync_coordinator.py` | Volume build, reslice; session/view registry (several sessions, detached and duplicate views, linked scrolling); admission limits and approximate memory estimate; navigator tiles |
| **Fusion** | `src/core/fusion_*`, `fusion_handler_io.py` | 2D/3D registration display |
| **ROI / tools** | `src/roi/`, `src/tools/`, `src/gui/roi_*` | ROIs, measurements, annotations, crosshair |
| **Metadata / tags** | `src/metadata/`, `dicom_parser.py`, tag export union/catalog | Panel, tag viewer, export presets |
| **Structured report** | `src/core/sr_*.py`, `rdsr_*.py`, `gui/dialogs/structured_report_*` | SR detection, dose events, browser |
| **Study index** | `src/core/study_index/` | SQLCipher + FTS5 local index |
| **QA (pylinac)** | `src/qa/`, `qa_app_facade.py` | ACR CT/MRI workflows |
| **Export / cine** | `export_*`, `cine_*`, `roi_export_service.py`, `spreadsheet_safety.py` | Static images, video, MPR DICOM save, ROI statistics export (TXT/CSV/XLSX) |
| **3-D volume rendering** | `src/gui/volume_viewer_widget.py`, `src/gui/volume/` | Render surface, interactor bridge, first-paint path, presets, overlay text |
| **Privacy / PHI** | `src/utils/privacy/`, `src/core/privacy_controller.py` | Redaction, privacy-mode propagation, PHI-safe output boundaries |
| **Config / utils** | `src/utils/config/`, `config_manager.py` | Persisted preferences by feature mixin |

---

## Dependency rules (partly machine-enforced)

Agents should respect these edges when adding imports or new modules:

```text
utils/          →  (stdlib, third-party only; no gui/, core/, main, roi/, metadata/, tools/)
core/           →  utils/, other core/, tools/; NOT gui/ (keep Qt out of pure modules)
gui/            →  core/, utils/, roi/, metadata/, tools/; NOT main
roi/, metadata/ →  core/, utils/, gui/ (widgets), tools/; NOT main
tools/          →  core/, utils/; Qt widgets permitted (ROI and measurement items are QGraphicsItems)
qa/             →  utils/, other qa/; entry points reached through `src/gui/qa_app_facade.py`
main.py         →  all domains; thin delegation preferred (facades)
```

**What is actually enforced.** `scripts/check_architecture_boundaries.py` runs in
CI and on pre-commit, but it rejects only these edges: `core/ → gui/`,
`utils/ → {gui, core, main, roi, metadata, tools}`, `gui/ → main`, and
`{roi, metadata} → main`. Everything else above is convention that no check will
catch, so a reviewer has to. It also supports a baseline file
([`dev-docs/architecture_boundary_baseline.txt`](dev-docs/architecture_boundary_baseline.txt))
for grandfathering pre-existing edges; that file currently holds no entries, so
every enforced edge above is clean.

The `core/ → tools/` edge is deliberate rather than aspirational:
`src/core/roi_export_service.py` imports `tools.measurement_items` and
`tools.angle_measurement_items`. Do not "fix" it by tightening the rule without
first moving that dependency.

| Rule | Rationale |
|------|-----------|
| **No `gui` → `main` imports** | Avoid circular app shell |
| **Pure I/O in `*_io.py` / `*_geometry.py`** | Testable without Qt (fusion, MPR math) |
| **Facades for menu slots** | `*_app_facade.py` keeps `main.py` small |
| **Signal wiring only in `app_signal_wiring.py`** | Single place to audit connections |
| **Config via `ConfigManager` mixins** | One persistence path per feature domain |
| **MPR results are owned by `MprSessionRegistry`** | Sessions own the `MprResult`; `subwindow_data` is only the live adapter of an attached view (flushed into its view before any transfer). Views are addressed by stable view ID, never by pane index or negative key. Navigator drags carry a versioned payload (view ID, operation, per-controller origin token) |
| **One canonical MPR slice setter** | `MprController.set_view_slice` / `set_pane_slice` (`gui/mpr_view_links.py`) is the only navigation path; it moves a link group once. `display_mpr_slice` is redraw-only and must never propagate. The setter never calls the global-sync coordinator, which in turn dedupes targets by explicit link group |

Custom structural linting has an incremental guard: **`scripts/check_architecture_boundaries.py`** blocks new high-risk import edges while allowing the current legacy baseline in **`dev-docs/architecture_boundary_baseline.txt`**. Remove baseline entries as modules are refactored toward this map.

### `DICOMViewerApp` mixin composition

`DICOMViewerApp` in **`src/main.py`** composes **plain mixin classes** from five **`src/main_app_*.py`** modules (no `QObject` base, no mixin `__init__`). `QObject` remains the sole Qt base; PySide6 `Signal` declarations (e.g. `tag_export_union_ready`) stay on `DICOMViewerApp` in `main.py`. Mixins access shared app state via `self` after `DICOMViewerApp.__init__` runs the explicit `_init_*` / `_setup_*` orchestration in **`InitializationMixin`** (`main_app_initialization.py`); the other mixins hold menu slots and delegation seams. Method ownership per mixin is recorded in the archived **`dev-docs/plans/completed/MAIN_PY_REFACTOR_PLAN.md`** Appendix A. A compact mixin map and test pointers live in **[`dev-docs/SOURCE_LAYOUT.md`](dev-docs/SOURCE_LAYOUT.md#dicomviewerapp-mixin-modules)**.

**Typing note:** basedpyright rejects annotating mixin methods as `self: DICOMViewerApp` (`self` must be a *supertype* of the mixin class). The repo therefore uses the same file-level pragma pattern as `ImageViewer` mixins (`reportAttributeAccessIssue` / `reportArgumentType` / `reportUninitializedInstanceVariable`), with **no** `TYPE_CHECKING` import of `main` from `main_app_*.py`. Combined with `reportUnknown*=none` in `pyrightconfig.json`, mixin `self.<app-attr>` access is **not** type-checked for typos (accepted tradeoff vs 364 basedpyright errors). Rely on the Phase 0 behavioral suite and careful moves. Shared study-map typing lives in **`gui.tag_export_union_host.StudiesNestedDict`**.

---

## Where to change what

| Task | Start here |
|------|------------|
| New menu action / shortcut | `src/gui/actions/` (view/dialog actions; `src/core/actions/` holds only customization actions), `src/gui/main_window_menu_builder.py`, then `app_signal_wiring.py` |
| File open / folder load | `FileOperationsHandler`, loading pipeline, `DICOMOrganizer` |
| Compressed DICOM decode errors | `decoder_capabilities.py`, `dicom_loader.py`, `dicom_pixel_array.py` |
| Frozen-build decoder smoke | `decoder_fixture_smoke.py`, `decoder_fixture_contract.py`, `tests/fixtures/dicom_decoder/` |
| Navigator / thumbnails | `src/gui/series_navigator_*` |
| Overlay text / Spacebar cycle | `overlay_config`, `KeyboardEventHandler`, `OverlayManager` |
| MPR behavior | `src/gui/mpr_controller.py` and its helpers (`mpr_controller_sessions.py`, `mpr_controller_transactions.py`, `mpr_activation.py`, `mpr_view_duplication.py`, `mpr_view_links.py`, `mpr_admission.py`, `mpr_worker_fencing.py`, `mpr_source_closure.py`), `core/mpr_session_registry.py`, `core/mpr_navigator_thumbnail.py` |
| Slice sync / linked groups | `slice_sync_coordinator.py`, `utils/config/slice_sync_config.py`, `gui/dialogs/slice_sync_dialog.py` |
| Slice location reference lines | `slice_location_line_helper.py`, `gui/slice_location_line_coordinator.py`, `gui/slice_location_line_manager.py` |
| ROI statistics export | `roi_export_service.py`, `gui/dialogs/export_roi_statistics_dialog.py` |
| Window/level presets | `wl_preset_catalog.py`, `window_level_preset_handler.py`, `dicom_window_level.py` |
| Privacy / PHI display | `privacy_controller.py`, `view_actions.on_privacy_view_toggled` |
| Study index search | `src/core/study_index/`, `study_index_search_dialog.py`, `study_index_search_panels.py`, `study_index_search_model.py`, `study_index_about_dialog.py`, `study_index_missing_studies_dialog.py`, `study_index_dialog_common.py` |
| SR / RDSR | `rdsr_dose_sr.py`, `structured_report_browser_dialog.py` |
| Pylinac QA | `qa_app_facade.py`, `src/qa/` |
| User-visible defaults | `src/utils/config/*.py`, `config_manager.default_config` |
| Version / release | `src/version.py`, `CHANGELOG.md`, `dev-docs/RELEASING.md` |

---

## Repository knowledge map (progressive disclosure)

| Need | Document |
|------|----------|
| Agent quick ops (venv, test, CI) | [`AGENTS.md`](AGENTS.md) |
| Harness tooling & smoke | [`dev-docs/HARNESS.md`](dev-docs/HARNESS.md) |
| Module tree & signal wiring | [`dev-docs/SOURCE_LAYOUT.md`](dev-docs/SOURCE_LAYOUT.md) |
| Backlog | [`dev-docs/TO_DO.md`](dev-docs/TO_DO.md) |
| Implementation plans | [`dev-docs/plans/`](dev-docs/plans/) |
| Design / UX tokens | [`DESIGN.md`](DESIGN.md) |
| Human contributor workflow | [`dev-docs/CONTRIBUTING.md`](dev-docs/CONTRIBUTING.md) |
| Developer doc index | [`dev-docs/README.md`](dev-docs/README.md) |
| End-user docs | [`user-docs/USER_GUIDE.md`](user-docs/USER_GUIDE.md) |
| Compressed DICOM / decoder strategy | [`dev-docs/info/DICOM_SUPPORT_ANALYSIS.md`](dev-docs/info/DICOM_SUPPORT_ANALYSIS.md) §3, [`dev-docs/info/PYLIBJPEG_ALTERNATIVES_AND_DICOM_DECODER_STRATEGY.md`](dev-docs/info/PYLIBJPEG_ALTERNATIVES_AND_DICOM_DECODER_STRATEGY.md) |

---

## Quality and verification

| Gate | Command / location |
|------|-------------------|
| Unit tests | `python -m pytest tests/ -v` (activate `.venv` first) |
| User-docs links | `python scripts/check_user_docs_links.py` |
| Repo harness | `python scripts/check_repo_harness.py` |
| Architecture boundaries | `python scripts/check_architecture_boundaries.py` |
| Agent smoke (imports + fixture) | `python scripts/agent_smoke_harness.py` |
| `main.py` mixin delegation | `python -m pytest tests/test_main_mixin_delegation.py tests/test_main_mixin_composition.py -v` |
| Type check | `.venv/bin/python scripts/check_basedpyright_errors.py` (CI / pre-push; basedpyright) |
| Security (local/CI) | Semgrep, Grype, CodeQL SARIF uploads; see [`dev-docs/HARNESS.md`](dev-docs/HARNESS.md#code-scanning-sarif-uploads) and `CONTRIBUTING.md` |
