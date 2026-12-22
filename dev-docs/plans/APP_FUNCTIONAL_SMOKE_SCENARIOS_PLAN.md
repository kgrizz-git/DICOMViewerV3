# App functional smoke scenarios plan

**Created:** 2026-12-21
**Last updated:** 2026-12-21
**Status:** Phase 1 implemented on `fix/mpr-build-and-frozen-resources`; Phase 2 not started.
**Priority:** P1. Two user-facing breaks (MPR never appeared; no toolbar icons in
built apps) shipped while every test passed.

## Problem

Unit tests drive components with mocks. The MPR lifecycle tests used a `MagicMock`
progress dialog, which never emits `canceled` on close, so they could not see that
every finished MPR was dropped (since `88e2bcd`, 2026-10-10). Nothing loaded the
toolbar icons in a built app, where they resolved outside the bundle. Both were found
by hand in the 2026-12-21 MSIX smoke.

## Approach

One scenario module, `src/app_smoke_scenarios.py`, drives the real application. The
same code runs in two places:

| Where | How | Catches |
|---|---|---|
| Every PR, source (Ubuntu required, Windows advisory) | `tests/test_app_functional_smoke.py` builds `DICOMViewerApp` in-process and calls `frozen_app_smoke.run_smoke` | Features broken in code |
| Every `build.yml` run, built app on all three platforms | `scripts/check_frozen_app.py` launches the executable with `--app-smoke` | Missing modules, binaries and resources; frozen-only paths |

Rules: synthetic data only (the decoder fixtures plus a CT series the smoke writes);
reports hold fixed codes, counts and booleans, never paths or DICOM values; each
scenario returns a boolean and an exception fails only that scenario.

## Phase 1 (this branch)

Open a folder (fixtures plus synthetic CT), ROI statistics export (TXT, CSV, XLSX),
toolbar icons, help pages, slice navigation, window/level, PNG export, coronal MPR
build, and cine MP4 through FFmpeg. Verified to fail with the MPR fix reverted and
with the frozen icon path simulated.

## Phase 2 (follow-up PR)

Add one scenario at a time, each checked to fail when its feature is broken:

- DICOM secondary-capture export and anonymized export (fixed-code result only).
- Distance measurement and an angle on the focused pane.
- Tag viewer opens and its search filters rows.
- ~~Study index~~ — done in PR #249 (`study_index` scenario: adds the CT folder to a throwaway encrypted index, finds it, checks it is encrypted, and on Windows/macOS that a credential-store backend is bundled).
- Settings survive a restart (second app instance on the same throwaway profile).
- Window/level preset and a colour LUT.
- A fast pylinac or nuclear-medicine QA run on a synthetic image, if one exists.
- 3D view: source runs only, and only where OpenGL works (not GitHub Windows).

Also consider promoting the scenario list into the release checklist so a failed
scenario names the feature in plain words.

## Verification

- `python -m pytest tests/test_app_functional_smoke.py tests/test_check_frozen_app.py tests/test_frozen_app_smoke.py`
- A `build.yml` dispatch with `build_msix_prototype: true` shows `check_passed: true`
  and every scenario `true` in each `frozen-app-report-*` artifact.
