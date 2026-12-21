# Frozen build missing modules: hotfix and functional smoke plan

**Created:** 2026-12-20
**Last updated:** 2026-12-21
**Status:** Complete. Merged 2026-12-21 in PR #244 after review and a local SonarQube scan. Still open, tracked in `dev-docs/TO_DO.md`: a `build.yml` run on all three platforms before the next beta (Release / Product) and the MSIX Phase 2 rerun (Manual Smoke Checks).
**Priority:** P0. Packaged builds cannot open any file or folder.

## Problem and evidence

Found during the MSIX Phase 2 smoke on a Windows VM, 2026-12-19.

- `src/core/loading_pipeline.py` (`run_load_pipeline_async`) loads
  `core.loading_pipeline_async` with `importlib.import_module("...")`, to avoid a
  type-checker import cycle. PyInstaller's static analysis cannot see that, and
  `DICOMViewerV3.spec` does not list the module.
- `src/core/roi_export_service.py` loads `core.roi_export_txt`,
  `core.roi_export_csv` and `core.roi_export_xlsx` the same way.
- **Observed:** reading the module table of the MSIX prototype's exe shows those
  four modules absent, plus `core.loader_worker` (imported only by
  `loading_pipeline_async`).
- **Observed:** driving that exe outside MSIX and opening a recent folder does
  nothing. With stderr redirected to a file it logs
  `operation=application.unhandled error_class=ModuleNotFoundError` and shows the
  "Fatal Error" dialog. The same folder loads from source (3 studies, 7 series).
- **Inferred, not run:** the loader change (`000dadf`) is in tags
  `v0.5.0-beta.1` and `v0.5.0-beta.2`, and neither tag's spec lists the modules,
  so the published Windows, macOS and Linux downloads should fail the same way.
  ROI exports should fail too.

Why it was silent: the Windows exe is windowed, so `sys.stdout` and `sys.stderr`
are `None`. `install_privacy_streams()` wraps that `None`, and later writes raise
`AttributeError`. **Likely, not proven:** `exception_hook` in `src/main.py` logs
before it shows its dialog, so the logging failure stops the dialog.

Why CI missed it: the frozen decoder smoke exits before the application imports,
and the MSIX boot smoke checks only that the process stays alive.

## Scope

Four fixes on one branch. Out of scope: cutting beta.3, editing the published
release notes, MSIX settings redirection, and replacing the `importlib` calls
(they exist for a reason; the guard test makes them safe).

## Phase 1: bundle the modules

- [x] Add to `hiddenimports` in `DICOMViewerV3.spec`:
  `core.loading_pipeline_async`, `core.loader_worker`, `core.roi_export_txt`,
  `core.roi_export_csv`, `core.roi_export_xlsx`, `core.roi_export_service`. The
  last is already bundled through a static import, but the three writers also load
  it dynamically, so the guard test requires it. `loader_worker` would follow its
  importer; list it anyway for clarity.

## Phase 2: guard test (runs on every PR; fast, no build)

- [x] New `tests/test_pyinstaller_dynamic_imports.py`. Parse `src/**/*.py` with
  `ast`, collect literal arguments to `importlib.import_module(...)`,
  `import_module(...)` and `__import__(...)`, and keep first-party modules (those
  that resolve under `src/`).
- [x] Parse the spec with `ast` (do not execute it), read the string literals in
  `hiddenimports`, and fail with the missing module and its call site.
- [x] Fail on a non-literal first-party-looking call unless it is on a short
  reviewed allowlist. `tools/annotation_overlay_bitmap.py` passes
  `import_module` as a parameter for optional third-party packages; it must not
  trip the test.
- [x] Include a negative case: a synthetic source and spec that must fail.

## Phase 3: make crashes visible without a console

- [x] `src/utils/privacy/streams.py`: when the wrapped stream is `None`, discard
  output safely. `write` returns the text length, `flush` does nothing, and
  attribute access behaves like a text stream. Wrapping a handle on `os.devnull`
  is the simplest way to get all three. Redaction is unchanged for real streams.
- [x] `src/main.py`: `exception_hook` must show its dialog even if logging
  raises. Keep the dialog text unchanged (no private details).
- [x] `install_application_privacy_boundaries()`: call `install_privacy_streams()`
  before `logging.basicConfig`. Today the handler captures the raw `None`, so
  logging would stay dead in windowed builds even after the wrapper fix. Test that
  the root handler's stream is a `PrivacyTextStream`.
- [x] Tests: subprocess with both streams set to `None` before startup; assert
  `print`, a log call, and `exception_hook` do not raise, and that the dialog
  call is reached (patched `QMessageBox.critical`). Add a regression test that
  redaction still applies to a real stream.

## Phase 4: functional smoke of the built app

### When it runs

In `.github/workflows/build.yml` only, so on `v*` tags and manual dispatch, never
on pull requests. One step in the existing Windows, macOS and Linux matrix,
directly after "Verify frozen decoder contract and GDCM inventory", before
notarization and publishing. A failure blocks the release.

### App side

- [x] New `src/core/`-independent module `src/frozen_app_smoke.py` (it needs both
  `gui` and `core`; confirm placement with `check_architecture_boundaries.py`),
  entered from `main()` by `--app-smoke <input-dir> --app-smoke-report <file>`.
  Unlike the decoder smoke, it must run after the normal imports and the normal
  privacy setup, because that is what failed.
- [x] `main()` builds the real `DICOMViewerApp` as usual, then passes that instance
  to the smoke instead of calling `run()`, so the disclaimer does not appear. The
  smoke module must not import `main`: the app runs as `__main__`, so that would
  execute the file twice. Show the main window and run the event loop.
- [x] **Open:** emit `main_window.open_files_from_paths_requested`, the signal
  used by drag-and-drop, so the real handler, worker thread, organiser and
  first-slice display all run. Pass when the expected study, series and instance
  counts are loaded and the focused pane has an image.
- [x] **Export ROI statistics:** add one rectangle ROI through the real ROI
  manager, then call `roi_export_service.run_export` for TXT, CSV and XLSX.
  Reopen each file and check that it contains the ROI row.
- [x] Fail, rather than hang, on an unexpected dialog or an uncaught exception.
  Inside the smoke only, replace the `QMessageBox` static methods and
  `QDialog.exec` with versions that record a failure and return. The checker's
  timeout is the backstop. The loading progress dialog does not use `exec`.
- [x] The smoke flag must add no behaviour to a normal launch.

### Checker side

- [x] New `scripts/check_frozen_app.py`, following `check_frozen_decoder.py`:
  own process group, whole-tree kill on timeout, fixed failure codes and a
  path-free JSON report. Extract the shared process handling instead of copying.
- [x] Give the child temporary `APPDATA`, `LOCALAPPDATA`, `HOME`, `XDG_STATE_HOME`,
  `XDG_CONFIG_HOME` and `XDG_CACHE_HOME`, so it never touches real settings.
- [x] The checker writes the seed `dicom_viewer_config.json` there, with
  `study_index_auto_add_consent` and `study_index_auto_add_on_open` both `false`,
  so the first-open prompt cannot appear and no index is written.
- [x] Return results in a report file, not stdout, so the app can also run
  without usable standard streams. On Windows, run it once that way: this is how
  users run it and what hid the error. Use a detached process with no redirected
  handles; pipes or `DEVNULL` give the app a valid stream and mask the problem. The
  app reports whether its raw streams were `None`, and the checker requires it.
- [x] Input: the existing reviewed synthetic fixtures in
  `tests/fixtures/dicom_decoder/`. Add no new DICOM files.
- [x] `QT_QPA_PLATFORM=offscreen`. A bundle without that plugin fails the check
  because the app cannot start and writes no report.
- [x] Timeout: 5 minutes per launch, 15 for the step. Upload the JSON report with
  short retention, as the decoder step does.

### Tests

- [x] Run the smoke from source in the normal test suite (subprocess, offscreen),
  so it cannot rot between releases.
- [x] Unit-test the checker with fake child processes: pass, missing report,
  failed check, timeout, launch failure.

The checker imports the kill helper from `check_frozen_decoder.py` instead of
extracting it, so the existing release gate and its tests are unchanged.

## Verification

1. Focused tests, then the full suite, `check_basedpyright_errors.py`,
   `check_architecture_boundaries.py`, `check_repo_harness.py`, and the pre-push
   gates in `AGENTS.md`.
2. **Prove the smoke catches this bug.** Build locally with Phases 3 and 4 but
   without the Phase 1 spec change: it must fail. Add Phase 1: it must pass.
3. After the branch is pushed with maintainer approval, dispatch `build.yml` with
   `build_msix_prototype: true` and no publishing. All three platforms must pass.
4. Rerun `scripts/msix_local_smoke.ps1` with the new artifact.

**Result, 2026-12-20 (Windows 11 VM, local PyInstaller builds, step 2):** without the
Phase 1 entries the check failed with
`EXCEPTION:ModuleNotFoundError:core.loading_pipeline_async`; with them it passed (9
studies, all three exports). Both held with and without standard streams.

**Full suite, same VM:** 8,675 passed, 29 failed. 27 of those also fail on `main` at
`60642d0`; the other two are timing gates that pass alone.

## Risks

| Risk | Handling |
|---|---|
| Offscreen Qt differs from a real display | Accepted. This checks packaging and wiring, not rendering; manual smoke stays |
| VTK or GPU failure on CI runners | The smoke does not open the 3D view |
| A flaky smoke blocks a release | Wait on conditions, not fixed sleeps; fixed failure codes name the failing step |
| Smoke code ships to users | Small, behind an explicit flag, path-free output |
| Private data in reports | Synthetic input, fixed strings, counts and booleans only |

## Closeout

- [x] `CHANGELOG.md`: packaged builds can open files again; ROI exports restored;
  errors show a dialog in windowed builds.
- [x] `dev-docs/MAINTENANCE_LOG.md`: new guard test and build smoke.
- [x] `dev-docs/TO_DO.md`: keep the MSIX Phase 2 item open, pointing to the rerun.
- [x] MSIX plan: record the 2026-12-19 run. `config_location` was `real-path`,
  which contradicts the plan's recorded redirect.
- [x] Move this plan to `dev-docs/plans/completed/`.

Separate maintainer decisions: a known-issue note on the beta releases, and
cutting v0.5.0-beta.3.

## Review outcome (2026-12-20)

- An explicit `hiddenimports` list plus the guard test is preferred over
  `collect_submodules`. No other first-party dynamic import was found in `src/`.
- Deferred: a PNG export check through `ExportManager`. Opening a study and
  exporting ROI statistics already exercises every module this hotfix adds.
- The reviewer suggested deferring Phase 4 if time is short. Kept, because it is the
  only check here that would have caught the released bug, and it was requested.
