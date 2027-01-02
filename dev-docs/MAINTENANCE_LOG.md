# Maintenance Log

**Last updated:** 2027-01-02

This file records development and repository-maintenance history that is useful to contributors and agents but is not necessarily user-facing release history.

## 2027-01-02

- **Hounddog 3.3.0 to 5.5.0, on request only.** The `main` pre-push hook no longer runs it, because changes reach `main` through pull requests and the step almost never fired. The docs now suggest it before releases and after logging, export, redaction, or patient-field changes. The wrapper requires the version in the tool inventory and stops with an install instruction for any other. It passes `--local` and `--no-error-reports`, turns off self-updates, and keeps Hounddog's new results database (which stores source text) in the temporary workspace. Exit code 1 is now an error, and the report must be format 1. On `src/`, 3.3.0 reported 0 flows and 5.5.0 reports 51, all starting at the redactor in `src/utils/privacy/redaction.py`, which reads the local username in order to remove it. Their fingerprints are in `security/hounddog-baseline.json`, and only other flows are reported, with file, line, data type, and destination. In tests with the real tool, moving code kept every fingerprint, and a leak added to the redactor file and a repeated log line were each reported as new. Informational flows count too, because 5.5.0 rates a medical record number written to a file as informational.

## 2027-01-01

- **Commit email check: bot allowlist, committers, co-authors, and CI.** The pre-push hook blocked existing branches that merged `main` after a commit by the Cursor agent landed there. Four exact bot addresses (Cursor, Claude, Kilo, CodeRabbit) are now allowed (`BOT_EMAILS` in `scripts/git_hook_pre_push_privacy.py`), and any other non-noreply address still blocks. The check now covers committer addresses and `Co-authored-by` lines as well as authors. The required "Detect Secrets" job runs it over the full history of each pull request head and of `main`, so it also covers machines without the hook. If a private address ever reaches `main`, CI fails on `main` and on every branch that contains that commit until the history is fixed. All existing history passes. Outside contributors must commit with their GitHub noreply address.

- **Venv guard for `scripts/sync_dev_environment.py`.** Explicit sync verifies PySide6/Shiboken RECORD files and exact versions from the compiled dev lock (including missing, duplicate, or unlocked Qt distributions), imports PySide6 and the matplotlib QtAgg canvas, and runs `pip check` before reporting success or writing its stamp. It rejects unexpected pip output or execution failures, preserves the two known semgrep exceptions, warns on recognized non-Qt dependency conflicts, and avoids replaying captured pip diagnostics. Verification also runs with a current stamp; `--check` remains a fast stamp-only check. Tests cover coherent but incorrect Qt versions, stale extras, missing/invalid metadata, pip execution errors without path disclosure or a new stamp, and unrelated package names containing Qt-like substrings.

- **Split QA application facade (PR #283).** Keep single-run entry points and shared worker lifecycle in `qa_app_facade.py`; move CT batch/MRI compare orchestration to `qa_app_batch_flows.py` and shared preflight, results, retries, file opening, and exports to `qa_app_results.py`. Typed callback protocols prevent import cycles, and the facade retains its public method signatures. Literal-text protections remain in place. The facade now fits the 750-line cap, so its prior file-length exception and the old result-dialog function complexity exception are removed. Existing cancellation, result ownership, and export tests were retained, with CT batch entry tests added.

- **PySide6 moved to 6.11.3, and held below 6.12.** The grouped Dependabot update in PR #276 raised the exact `PySide6==6.11.2` pin from 2026-12-09 to 6.12.1, whose binding modules are built with `minos 26.0`, so the next macOS build could have needed macOS 26. No release was built from it. `requirements.in` now pins 6.11.3, whose bindings target `minos 15.0` and Qt frameworks 13.0, the same as 6.11.2. It was chosen over 6.11.2 because Qt fixed more than a dozen listed vulnerabilities in it, including an HTTP/2 use-after-free (CVE-2026-95620) and a CBOR conversion crash (CVE-2026-105924); whether the app can reach them was not checked. It is not a fully patched Qt: it is the last 6.11 release, and later flaws such as CVE-2026-116337 in Qt Network are fixed only in 6.12.1 or later. The recompiled locks change only the PySide6 packages; the other updates from #276 stay. Reading the macOS arm64 wheels in the new `requirements.txt` lock found nothing built for anything newer than macOS 15.0, and only PySide6 and Shiboken modules need that. `.github/dependabot.yml` now ignores routine PySide6 minor and major updates. It uses `update-types` rather than a `versions` range, so Dependabot can still open security updates, but PyPI listed no vulnerabilities for PySide6 on this date, so check Qt's own list instead of waiting for one. A test in `tests/test_dependabot_lock_recompile.py` fails if the pin reaches 6.12 or that rule is removed, so a security update that needs 6.12 is a deliberate choice between the fix and older Macs. **Local venvs moving down from 6.12:** recreate the venv with the old folder deleted first (`python -m venv .venv` over an existing folder keeps the old packages); recreating also drops packages installed outside the lock. Running the sync alone is not enough: it leaves the extra `pyside6-pdf` and `pyside6-webengine` 6.12 packages behind, and uninstalling those afterwards breaks PySide6 (see the 2026-12-09 entry). To keep out-of-lock packages, uninstall all five `pyside6*` packages together, then run an unconditional `pip install -r requirements-dev.txt` — the sync itself skips installation while its requirements stamp is current, which would leave PySide6 uninstalled — then run the sync, the RECORD-vs-disk audit, and the PySide6/matplotlib import smoke.
- **The macOS minimum is now read from the files.** New `scripts/check_macos_minimum.py` reads `minos` from every Mach-O file and fails above macOS 15.0. The `macOS minimum version` job in `ci.yml` runs it on the locked packages, and `build.yml` runs it on the finished app before signing. On the PyPI wheels it passes PySide6 6.11.3 and fails 6.12.1. It also fails the FFmpeg in the published `v0.5.0-beta.3` Mac app: `build.yml` compiled it on a macOS 26 runner without a deployment target, so it has `minos 26.0`, and AVI, MP4, and MPG export may not work on older Macs (not tested on one). `scripts/build_lgpl_ffmpeg.py` now sets `MACOSX_DEPLOYMENT_TARGET=15.0`, and the cache key includes it so the old binary is not reused. No Mac build has been run with this yet.
- **Qt advisories reviewed for PySide6 6.11.3.** New `security/qt-advisories.md` lists the 18 published Qt flaws that affect 6.11.3. Reading the code found no route to any of them; nothing was tested with an exploit. Six also affect 6.12.1. The pin comment in `requirements.in` and `DEVELOPER_SETUP.md` now link Qt's current advisories page, because Qt has deprecated the wiki list they linked before.
- **Real license-attribution regression test.** Keep the mocked command/error tests, but also run the installed `pip-licenses` through the actual report generator in normal CI. Defusedxml, py-linq, six, and pydicom exercise legacy and declared license-file layouts; compare full text against the installed wheel for each package/version and reject host paths. The check detects the silent missing-text regression in pip-licenses 6.0.2 without changing any dependency pins or license exceptions.

## 2026-12-30

- **SonarQube scan action v9.0.0 (PR #275).** Updated `sonarqube-scan-action` to v9.0.0 in `ci.yml` with the version comment, refreshed `APPROVED_SONARQUBE_CLOUD_ACTION` and its test fixture, and updated `security/security-tool-inventory.json`. The action's only breaking change drops the Windows unzip dependency; the job runs on `ubuntu-latest`.
- **License step review follow-ups (PR #271).** Removed Liberation Sans from the export font fallback chain so system fallback only selects permissive fonts, added `pyinstaller-hooks-contrib.txt` and always list it with PyInstaller's bootloader text, and added tests for owned and unpinned packages in a repository-local `.venv`.
- **Review fixes for the license step (PR #271).** `scripts/collect_bundled_licenses.py` now takes every text in a package's `dist-info/licenses` folder, whatever its name; before, NumPy's `dragon4_LICENSE.txt` was skipped. With a Linux system Python, libraries under `/usr` now get their Ubuntu notices instead of being credited to Python. The OpenSSL 1.1.1 copyright line and the HarfBuzz copyright holders from Qt 6.11.2 were added. The build now also stops when an Ubuntu notice refers to a common license that isn't installed, and `scripts/stage_release_documents.py` fails without `LICENSE`. The packaging tests now run `DICOMViewerV3.spec` with stand-ins (`tests/spec_build_support.py`) instead of searching its text, so a filter that is commented out fails them. A file in a virtual environment inside the repository now needs a known package too; before, the license step skipped it as the app's own.
- **Stabilize scaling gates against cyclic GC.** `test_widget_population_perf_gate_enhanced_multiframe` failed on the Windows runner at 8.42x CPU time for 4x work (limit 6.8x). Allocation-triggered cyclic GC inflated the larger Qt tree disproportionately, so `tests/perf_budget.py` now suspends GC during each timing sample under `_GC_STATE_LOCK`, re-disables GC after each callback, and restores the exact entry state in `finally` (even if a callback toggles GC). Added `tests/test_perf_budget.py` covering suspension, exact restoration, callback toggles, error paths, and cross-thread serialization, plus an autouse fixture that restores process GC state; noted the behavior in `TESTING_GUIDANCE.md`.

## 2026-12-29

- **Dependabot uv pin guard and workflow test hardening.** `dependabot-recompile-locks.yml` now reads the head `requirements-dev.in` pin as text and refuses to recompile when it differs from the trusted base pin, so lock generation and CI's `check_requirements_lock.py` always use the same uv version; Dependabot ignores `uv`, and `DEVELOPER_SETUP.md` documents the manual install/recompile steps for compiler bumps. Hardened the tests to assert install runs before compile, to parse `ci.yml` and require executable `--install-uv` commands in the four expected jobs, and refreshed the DOC-20/DOC-21 review states.

## 2026-12-28

- **GPL parts removed from the bundle, and a project license added.** The published `v0.5.0-beta.3` packages for Windows, macOS, and Linux contain Qt Virtual Keyboard (GPL-3.0 or commercial only) and Liberation Sans 1.05 (GPL-2.0). PyInstaller collects the keyboard through the `platforminputcontexts` plugin folder, so a module exclude cannot stop it. `DICOMViewerV3.spec` now filters it by name, and `build.yml` fails if any such file is under `dist/`. The published Linux AppImage also contains GNU Readline (GPL-3.0), copied from the build machine through Python's `readline` module; the spec now excludes that module, with a matching `build.yml` check. The changes were checked against the three published packages; a new three-platform build has not been run yet. `LICENSE` is the MIT License with the Commons Clause.
- **License texts, leftover packages, and VTK's Arial font.** A check of every file in the three `v0.5.0-beta.3` packages found parts with no license text: Linux system libraries, code inside VTK, SimpleITK, and GDCM (including the credit lines for GDCM's OpenSSL 1.1.1k on Linux), Qt, and others. The texts that packages don't supply are now in `resources/licenses/third_party/`, and `scripts/collect_bundled_licenses.py` gathers the rest during the build. It stops a CI build when a packaged file has no known source or text, or its package isn't in `requirements.txt`. Eight packages were in the bundle only because the build installs its tools in the same environment (lxml, chardet, Jinja2, MarkupSafe, wcwidth, tomli, setuptools, argcomplete); they are now excluded. The first test build stopped on Windows because of a ninth, tzdata, which the check of the published files had missed; it is excluded too. VTK's built-in "Arial" is URW Gothic L under the Aladdin license, which bars charging for copies. `scripts/blank_vtk_font.py` zeroes it in the build's copy of VTK's text library. The Linux and macOS jobs of that build (run `52414078742`, no release) passed the license, font, decoder, and app checks. The Windows app still needs a build with tzdata excluded.
- **Single-source uv compiler pin and lizard grandfather cap.** `requirements-dev.in` is now the only place the uv compiler version is written: `scripts/compile_requirements.py` reads `UV_VERSION` from it and adds `--install-uv`, all four `ci.yml` install steps use that command, and `dependabot-recompile-locks.yml` reads the trusted compiler pin from the base `requirements-dev.in` and requires it with `--uv-version` (so a pull request cannot select the privileged compiler). Updated `DEVELOPER_SETUP.md`, `HARNESS.md`, and the compile, CI-workflow, and Dependabot-workflow tests. Also moved the multi-line return annotation of `src/core/dicom_organizer.py::_organize_files_into_batch` to a type alias so the pinned lizard 1.26.1 measures its body at CCN 23, and recorded that grandfather cap in `scripts/line_complexity_grandfather.json` so growth above 23 blocks.
- **Release backlog cleanup.** Confirmed `v0.5.0-beta.3` is published (PR #252, Build Executables run `50990846946`, 2026-12-22) and replaces the withdrawn `v0.5.0-beta.1` and `v0.5.0-beta.2`; the old releases are no longer listed. Removed the satisfied "next beta must include the MPR and frozen-resource fixes" and "cut a fixed beta" P0 items from `TO_DO.md`, and pointed the minimum-macOS smoke and latest-release badge item at `v0.5.0-beta.3`.
- **Privacy policy link smoke passed (PR #269).** `Build Executables` run `52227476552` (manual `workflow_dispatch` on `main` `e741f0d`, no publish) succeeded on Windows, macOS, and Linux. In the notarized macOS app, the **Privacy policy** links in the startup disclaimer and in About each opened the bundled `PRIVACY.html`, and the About text stayed in place. From source, scripted clicks on both links requested the GitHub copy without a docs bundle and the local page with one. The policy links in `README.md` and `user-docs/USER_GUIDE.md` point to `PRIVACY.md`. The Windows and Linux packages were built but not clicked through.

## 2026-12-27

- **Flaky window-stacking tests on Windows.** Two advisory Windows runs failed 19 and 20 tests in `tests/gui/test_window_stacking.py`, one of them on a docs-only PR. `test_full_window_guards_report_missing_parent_and_failed_grab` re-shows an application-modal `ScreenshotExportDialog` and never closed it, so the dialog went away only when Python happened to free it. Keeping it alive on purpose reproduces the same failures on macOS. That test file now destroys its windows after each test. The stacking tests also remove any modal an earlier test left open, with a warning that names its type.

## 2026-12-25

- **Dependency-scan exceptions reviewed.** pydicom `PYSEC-2026-2266` is now recorded as a false positive: 2.4.5 carries the upstream backport of the CVE-2026-32711 fix, as GHSA-v856-2rf8-9f28 records, while the PYSEC record lists only 3.0.2 (next review 2027-03-31). Pillow `CVE-2026-137940` still has no fixed release and still has no `ImageMath` caller in the app or its locked dependencies; the fix is on Pillow's `main` and 13.1.0 is scheduled for 2027-01-02 (next review 2027-01-31).

## 2026-12-24

- **GitHub Actions bumps (from Dependabot #224).** CodeQL action 4.39.5, scan-action 7.4.3, TruffleHog 3.100.1, setup-msys2 2.34.0, action-gh-release 3.0.5, create-github-app-token 3.4.0, and sonarqube-scan-action 8.5.1. The SonarQube action is allowlisted by exact commit, so its bump also updates `APPROVED_SONARQUBE_CLOUD_ACTION` in `scripts/check_repo_harness.py`, the version comment in `ci.yml`, and `security/security-tool-inventory.json`. Dependabot changes only the SHA, so its own PRs for this action fail CI.
- **Tag-tree population gates now measure scaling.** `test_panel_population_perf_gate_enhanced_multiframe` failed twice on the Windows runner on unchanged code (6.1 s and 7.5 s CPU against a 6 s budget). It and its tag-viewer sibling now compare 500 vs 2,000 frames with `tests/perf_budget.py` (6.8x limit; a dominant quadratic term is 16x) instead of using CPU-time budgets. The synthetic dataset builder moved to `tests/enhanced_multiframe.py`, shared with the parser gate. **Follow-up 2026-12-26:** Scaling tests now measure CPU time. `test_get_all_tags_mode_b_perf_gate_enhanced_multiframe` failed at 7.6x and 8.8x (limit 6.8x) on unchanged code while other programs had an 18-core Mac at a load above 30. CPU time and call count both grew 4.00x for 4x the frames, so only waiting was non-linear. `fastest_pair` in `tests/perf_budget.py` now uses `time.process_time` and repeats each call for at least 0.2 s, because the Windows CPU clock advances in steps of about 16 ms.
- **Grype PR comment removed.** The `grype` job in `.github/workflows/ci.yml` no longer has a `Comment on PR with CVE results` step, and its `pull-requests: write` permission is removed; the Grype scan, SARIF validation, and SARIF upload to GitHub Security remain. The semgrep PR comment is unchanged. Living docs (`dev-docs/HARNESS.md`, `dev-docs/SECURITY_HARDENING_GUIDE.md`, `dev-docs/plans/supporting/GITHUB_ACTIONS_CI_CD_REVIEW_AND_STORAGE.md`) were updated to match, and the hardening guide's stale claim that Dependabot PRs skip the Semgrep job was removed; historical docs were not rewritten.
- **Python dependency bumps (from Dependabot #221).** Reapplied on current `main`, because #221's locks predated the PySide6 6.11.2 pin and the pypdf 7.2.0 security floor. App: numpy 2.5.5, imageio 2.38.2, imageio-ffmpeg 0.8.1, sqlcipher3 0.6.5, SimpleITK 2.5.8, vtk 9.7.2, pytest 9.2.0. Tooling: uv 0.13.9, ruff 0.17.6, lizard 1.26.1, mkdocs-material 9.8.2, zensical 0.1.3 (cap now `<0.2`), PyYAML 6.0.4. Tests and CI pin the uv, lizard, zensical and PyYAML versions, so those were updated together. **Follow-up 2026-12-26:** Version drift check. `scripts/check_version_references.py` runs inside the repo harness check. It fails when a `package==X` or `>=X` copy in workflows, code, or current-state docs is older than the requirements files, when the security tool inventory disagrees with a lock, or when a direct app dependency has no bundled-license row. `--fix` rewrites the version numbers. CI reads its ruff, lizard and pip-audit versions from `requirements-dev.txt`, docs and docstrings that only repeated a floor or pin now name the package instead, and two tests no longer hard-code versions that change with each bump. The Dependabot recompile workflow runs the new `--fix-inventory` option, so its pull requests also update the inventory. The App keeps Contents access only and cannot edit workflows.
- **PHI-lane Pillow 12 exception lifted.** presidio-image-redactor 0.0.62 allows Pillow 13, so the rule and `audit_phi_tools.py` are removed. The advisory job runs `pip-audit` directly and ignores only CVE-2026-137940, the ImageMath advisory that also applies to the app and has no fixed release. On synthetic images, presidio-analyzer 2.2.366 and presidio-image-redactor 0.0.62 gave the same entity counts and redacted area as 2.2.363 and 0.0.59.

## 2026-12-22

- **pypdf floor 7.2.0 (lock 7.4.2).** `requirements.in` now requires `pypdf>=7.2.0` for CVE-2026-150312 / GHSA-vxwm-8m4v-3m2w (GHSA dated 2026-11-26; fixed in 7.2.0), which failed `pip-audit` and `osv-scanner` after the advisory record was published to the scanners on 2026-12-22. The locks were recompiled to pypdf 7.4.2, the source/code docstrings and integration overview were updated to the new floor, and the isolated PHI artifact-scan parser pin in `privacy-gates.yml` was raised to `pypdf>=7.2.0,<8`.
- **macOS test-job review hardening.** Added `tests/test_ci_workflow_macos_job.py` to pin the advisory `tests-macos` job (advisory wiring, uv-managed Python venv, hostname workaround and `.local`/2 s guard, offscreen pytest command). `tests/test_build_workflow_macos_signing.py` now pins the frozen-app smoke step to GitHub Actions' default success-only failure policy (absent/`success()` `if` forms, no `continue-on-error`) and rejects command-continuation regressions.

## 2026-12-21

- **Dated Pillow `ImageMath` advisory exception (review by 2026-12-31).** `CVE-2026-137940` / `GHSA-rr9w-vmjp-9cg9` (Pillow `ImageMath` integer divide/modulo crash) was published with no fixed release yet (Pillow 13.0.0 is current; 13.1.0 expected). Dated reachability review found no `ImageMath` divide/modulo callers in `src/`, `scripts/`, `tests/`, the app venv, or the isolated `.phi-tools` venv (Pillow 12.3.0's own `GifImagePlugin` uses only multiply/max/convert; Presidio and `dicom-phi-scan` do not use `ImageMath`), so the advisory is effectively unreachable. Added the explicit app-lane row and reachability reasoning in `security/pip-audit-exceptions.md`, the `pip-audit` ignore in `.github/workflows/ci.yml`, the `osv-scanner.toml` entry (both `ignoreUntil = 2026-12-31`), and the reviewed-ID allowlist plus tests in `scripts/audit_phi_tools.py` / `tests/test_audit_phi_tools.py`. Remove the exception when Pillow >= 13.1.0 (or the advisory's fixed release) is locked for the app and Presidio allows `pillow>=13` for the PHI lane, or re-check reachability if any `ImageMath` caller or dependency changes. No Dependabot/GitHub vulnerability alert was open for it at review time.
- **Study-index folder indexing follow-ups from PR #249 review.** `StudyIndexFolderThread` now emits one aggregate `INFO` summary when it skips files, with counts only for read errors, missing Study/SOP Instance UIDs, and metadata-conversion errors; paths, filenames, DICOM values, and exception text are never logged, and the summary is omitted when nothing is skipped or the run is canceled. A `caplog` regression covers all three counters and privacy checks. The Settings width regression test now uses four `long_folder_name` components so its deep path stays under the legacy Windows `MAX_PATH` limit while remaining a Windows-style path regression guard (Qt wraps `/` on POSIX). Plan archived: [study index folder follow-ups](plans/completed/STUDY_INDEX_FOLDER_FOLLOWUPS_PLAN.md).
- **Study index added to the built-app smoke.** A `study_index` scenario adds the synthetic CT folder to a throwaway encrypted index with a fixed test passphrase (never the real key), finds it, checks the file is encrypted, and on Windows and macOS checks that a credential-store backend is bundled. It caught the *Add Folder to Index* bug (every read failed on `defer_size="all"`), which mocked unit tests had hidden since the first release. MSIX Phase 2 second rerun passed (details in the MSIX plan).
- **Windows xdist thread tests use a local event loop.** The advisory Windows pytest job failed four `StudyIndexFolderThread` tests after a `pull_request` branch merged `main`: the helper used the session `qapp.exec()`, which returned immediately in that xdist worker (leaving the queued terminal signal undelivered and the outcome empty). `tests/test_index_folder_thread.py` and the sibling `tests/test_cine_export_encode_thread.py` helper (same `qapp.exec()` pattern) now use a local `QEventLoop` (matching `tests/core/test_loader_worker.py`), so thread tests do not depend on session-wide QApplication loop state.
- **3D tests skipped on the GitHub Windows runner only.** The first run of the advisory `pytest (py3.12, windows)` job passed everything except the 3D view tests: the runner has no OpenGL 3.2 driver, so starting a VTK interactor crashed each test process (access violation), and after 16 crashes pytest-xdist stopped running the rest. That job now sets `DICOMVIEWER_TEST_NO_NATIVE_GL=1`, which makes `tests/conftest.py` skip any test that would start a real interactor, with the reason shown. Ubuntu CI and local runs still run them. The same crash could hit users without a GPU driver; tracked in `TO_DO.md` under 3D volume rendering. The tag-viewer widget-population time limit is 10 s on Windows (5 s elsewhere): that runner measured 6.3-6.4 s CPU on unchanged code, and the O(n^2) regression it guards against takes ~19 s even on Ubuntu.
- **Frozen-build hotfix plan archived** to `plans/completed/` after PR #244 merged. The three-platform `build.yml` run and the MSIX rerun stay open in `TO_DO.md`.
- **Advisory macOS test job added.** CI now runs the test suite on `macos-latest` alongside Ubuntu and Windows (`pytest (py3.12, macos)`); it starts advisory, with promotion to required tracked in `TO_DO.md`. The job creates a uv-managed Python 3.12 venv because setup-python's interpreter stalls ~35 s in `socket.getfqdn()` reverse lookups on macOS 15+/26 (actions/setup-python #1223; runner-images attributes the delay to macOS 15+ local-network-privacy behavior, #14409), and sets a plain HostName plus `/etc/hosts` entry before pytest (actions/runner-images #14568); a fast-fail check verifies the hostname is no longer `.local` and both lookups complete quickly. First green run with the uv-managed interpreter `50759896440`: 5m43s, 8,725 passed, 18 skipped. The built-app smoke already runs on macOS in `build.yml` via `scripts/check_frozen_app.py` after the signing step and before notarization; it runs after signing when signing is enabled, also runs on non-release builds where signing is skipped, and runs on the Windows and Linux legs too. A structural test in `tests/test_build_workflow_macos_signing.py` pins that step ordering and smoke invocation (it does not assert that signing occurred).
- **Core features tested end to end, from source and in every built app.** The MSIX smoke found two breaks that every test missed: finished MPR builds were dropped (closing a `QProgressDialog` emits `canceled`, and the lifecycle tests used a `MagicMock` dialog that never does), and built apps had no toolbar icons (resources resolved from `__file__` land outside the PyInstaller bundle). New `src/app_smoke_scenarios.py` runs toolbar icons, help pages, slice navigation, window/level, PNG export, MPR and cine MP4 after the existing open-and-export smoke, on the decoder fixtures plus a synthetic CT. `tests/test_app_functional_smoke.py` runs it from source on every PR; `scripts/check_frozen_app.py` (report schemas v2) requires every scenario in `build.yml`. Both were verified to fail with each bug reintroduced. Guards: `tests/test_resource_paths.py` allow-lists modules that use `__file__`, and `tests/gui/test_progress_dialog_close.py` uses a real dialog. Follow-up scenarios: [plan](plans/APP_FUNCTIONAL_SMOKE_SCENARIOS_PLAN.md).

## 2026-12-20

- **Frozen builds checked for missing modules and tested by opening a study.** The MSIX Phase 2 smoke showed that the built app could not open anything: PyInstaller does not follow `importlib.import_module()`, and `core.loading_pipeline_async`, `core.loader_worker`, and the three `core.roi_export_*` writers were not in the spec. `tests/test_pyinstaller_dynamic_imports.py` now fails on any PR that adds a first-party dynamic import without a `hiddenimports` entry. `build.yml` now runs `scripts/check_frozen_app.py` on every platform: it opens the synthetic decoder fixtures in the built app and exports ROI statistics in all three formats, and on Windows repeats this with no standard streams. Plan: [frozen build hotfix](plans/completed/FROZEN_BUILD_MISSING_MODULES_HOTFIX_PLAN.md).
- **Test suite made to pass on Windows.** 27 tests failed on a Windows 11 checkout because CI ran the suite on Ubuntu only. Tool fixes: the privacy review wrappers rejected every report on Windows (`load_private_json` read POSIX permission bits that Windows does not provide), drive-less `\Users\...` paths were not redacted in the pylinac spike dump or the shared redactor, and the docs-link checker now prints `/` paths. `.gitattributes` keeps LF in every checkout, so the PHI gate's reviewed hashes match on Windows. The other failures were test assumptions. Symlink tests skip without Developer Mode or admin rights. New advisory CI job: `pytest (py3.12, windows)`.
- **`v0.5.0-beta.1` and `v0.5.0-beta.2` withdrawn.** Both GitHub Releases were returned to draft, so the downloads are no longer public. Tags and assets were kept.

## 2026-12-19

- **First signed macOS rehearsal verified; GUI launch smoke passed.** `Build Executables` run `50448618484` (manual `workflow_dispatch` on `main` `6bd118c`, no publish) succeeded on Windows, macOS, and Linux. The macOS leg signed, notarized, and stapled `DICOMViewerV3.app` (notary `Accepted`), built/signed/notarized/stapled the DMG (`Accepted`), validated the mounted inner app with `stapler validate` + `spctl` (`accepted`, `source=Notarized Developer ID`), and removed the temporary keychain. Downloaded `DICOMViewerV3-latest-macOS.dmg` via `gh` (SHA-256 `f2c85136e5b2315b63c1181583cb709690d35a30b5de35d2c1350eaf04b5bfe4`; the `gh` download had no `com.apple.quarantine` attribute) locally and validated it: DMG and inner app `stapler validate` passed; `spctl` accepted both (`source=Notarized Developer ID`); the DMG is signed by `Developer ID Application: Kevin Grizzard (4L5KZT9954)`; the app passes `codesign --verify --deep --strict` with hardened runtime (`flags=0x10000(runtime)`), `Notarization Ticket=stapled`, and the three `scripts/macos/entitlements.plist` entitlements; the DMG root contains the app, `CHANGELOG.md`, and `BUNDLED_PACKAGES_AND_FONTS_LICENSES.md`. Unquarantined GUI launch smoke on macOS 27.2.1 (the online `spctl` check had already run on this Mac): launched `DICOMViewerV3.app` from the read-only mounted DMG; the main `DICOM Viewer V3` window opened (2508×1382, layer 0), the process stayed alive and idle (~567 MB RSS) with no crash report or app error/fault logs, then exited and the image detached cleanly. The cache-cold quarantined offline first launch on a fresh Mac or VM remains open in `TO_DO.md` Manual Smoke Checks.
- **First signed beta release prep (`0.5.0-beta.2`).** Bumped `src/version.py` and the `CHANGELOG.md` Current version line to `0.5.0-beta.2`, moved `[Unreleased]` entries into `[0.5.0-beta.2] - 2026-12-19` with a signed/notarized macOS build entry and updated compare links, refreshed the `BUNDLED_PACKAGES_AND_FONTS_LICENSES.md` basis version and revision history, updated the code-signing/readiness/versioned-release/TO_DO statuses to record the verified rehearsal, and simplified `RELEASE_NOTES_TEMPLATE.md` macOS installation for signed releases.
- **First signed beta `v0.5.0-beta.2` published.** PR #242 merged to `main` as `34dae32`; annotated tag `v0.5.0-beta.2` was pushed to `34dae32` after a fresh local SonarQube scan (8,694 passed, 15 skipped). Tag-triggered Build Executables run `50512953655` succeeded on Windows, macOS, and Linux and published GitHub Release [`v0.5.0-beta.2`](https://github.com/kgrizz-git/DICOMViewerV3/releases/tag/v0.5.0-beta.2) (prerelease, 2026-12-19T16:51:12Z) with 15 assets: `DICOMViewerV3-0.5.0-beta.2-Windows.zip`, `DICOMViewerV3-0.5.0-beta.2-macOS.dmg`, `DICOMViewerV3-0.5.0-beta.2-x86_64.AppImage`, 6 CycloneDX SBOMs, 3 `python-gdcm-wheel-*.json`, and 3 `THIRD_PARTY_LICENSES-*.md`. The macOS run log shows app notarization `Accepted` (submission `d67397fc-98fb-4e43-8c17-acf94e717081`), app stapled/validated/`spctl` accepted (`source=Notarized Developer ID`), DMG notarization `Accepted` (submission `736317cd-bbd4-41b6-95c7-8fe0f63ce22e`), DMG stapled/validated/`spctl` accepted, and mounted inner-app validation. Downloaded published `DICOMViewerV3-0.5.0-beta.2-macOS.dmg` (SHA-256 `d6aede1f68b8d7673436f7be6ad8e9e4f57b52421c73f2f3799ccc5464e95d1c`) and verified locally: DMG and inner app `stapler validate` passed; `spctl` accepted both (`source=Notarized Developer ID`); app `codesign --verify --deep --strict` passed with hardened runtime (`flags=0x10000(runtime)`), Team `4L5KZT9954`, and `Notarization Ticket=stapled`; DMG root contains the app, `CHANGELOG.md`, and `BUNDLED_PACKAGES_AND_FONTS_LICENSES.md`. The cache-cold quarantined offline first-launch smoke remains open in `TO_DO.md`.

## 2026-12-18

- **macOS signing/notarization follow-ups from the pre-PR reviews; Apple secrets configured.** The maintainer added the five Apple repository secrets (`APPLE_CERTIFICATE_P12`, `APPLE_CERTIFICATE_PASSWORD`, `APPLE_ID`, `APPLE_APP_SPECIFIC_PASSWORD`, `APPLE_TEAM_ID`). Review-driven workflow changes: the signed `.app` is now notarized (ZIP submission) and stapled **before** the DMG is built, then the DMG is notarized/stapled and a mounted-DMG gate validates the inner app's ticket and Gatekeeper assessment; notarization is centralized in `scripts/macos/notarize.sh` (requires JSON status `Accepted`, dumps the `notarytool log` and exits 1 otherwise). Signing keeps `umask 077` for the temporary certificate, and the Mach-O probe uses `grep 'Mach-O' >/dev/null` so `grep -q` cannot SIGPIPE `file` under `pipefail`. `tests/test_build_workflow_macos_signing.py` now asserts exact entitlements via `plistlib`, the fail-closed branch literal, mandatory signing/staple/validation ordering, the inner-app check, and exercises `notarize.sh` against a stub `xcrun` for accepted, rejected, and missing-artifact paths (7/7 mutations killed). Docs updated to record the configured secrets and the first-signed-run/hardened-entitlement follow-ups (P0/P2 in `TO_DO.md`, manual smoke entry, `RELEASE_CHECKLIST.md`, `FFMPEG_REPLACEMENT_PLAN.md`). The first signed CI run is pending merge/rehearsal. CodeRabbit's PR review then caught two valid issues, fixed in the same branch: the DMG is now `codesign --force --timestamp` signed with the imported identity before submission (Gatekeeper's primary-signature check on the disk image needs the DMG's own signature), and the offline-smoke checklist/manual-smoke wording now treats the routine "downloaded from the Internet" confirmation as expected (only a blocking dialog fails), with a quarantined browser download required so Gatekeeper actually evaluates the app. A CodeRabbit unverified-findings pass asked whether `stapler validate` works on the read-only mounted app and whether it needs network: the read-only mount was verified working on macOS 27.2 (exit 0; `stapler(1)`'s writable-folder caveat applies to stapling, not validation), while `stapler(1)` confirms validation contacts Apple's ticket service, so the manual smoke now keeps networking on through the validation checks. It tests the offline Gatekeeper launch on a fresh Mac or VM (network disconnected before mounting) because online `spctl` checks can warm the same machine's Gatekeeper cache.

## 2026-12-16

- **macOS Developer ID signing and notarization wired into Build Executables.** The macOS leg of `.github/workflows/build.yml` now imports the Developer ID Application certificate into a temporary keychain (removed in an `always()` step, original keychain search list restored), signs the PyInstaller `.app` inside-out (every Mach-O file, then framework bundles, then the outer bundle with `scripts/macos/entitlements.plist`), notarizes the DMG with `notarytool --wait`, staples the ticket, and gates the upload on `xcrun stapler validate` plus `spctl --assess`. Signing runs before the SBOM/Grype evidence steps so the evidence describes the shipped binaries, and the identity is selected by SHA-1 hash because common names can be ambiguous. Five repository secrets drive it (`APPLE_CERTIFICATE_P12`, `APPLE_CERTIFICATE_PASSWORD`, `APPLE_ID`, `APPLE_APP_SPECIFIC_PASSWORD`, `APPLE_TEAM_ID`): non-release runs skip with a warning when they are absent, while tag pushes and manual publish runs fail closed. Validation: a local replay against an existing bundle signed 839 Mach-O files plus 16 framework bundles, `codesign --verify --deep --strict` passed, and the signed app's `--decoder-fixture-smoke` passed under hardened runtime with the three entitlements applied. `tests/test_build_workflow_macos_signing.py` locks the step ordering (sign before SBOM evidence, notarize before upload), the fail-closed tag/publish expression, inside-out signing, stapling/assessment, and the `always()` keychain cleanup. The first signed CI run is still pending the secrets. Docs: `CODE_SIGNING_AND_NOTARIZATION.md`, `VERSIONED_RELEASE_PLAN.md`, `COMMERCIAL_RELEASE_READINESS.md`, `RELEASE_CHECKLIST.md`, `RELEASE_NOTES_TEMPLATE.md`, `BUILDING_EXECUTABLES.md`, and `TO_DO.md`.

## 2026-12-15

- **Bundled LGPL FFmpeg pin bumped 7.1.5 → 9.1 (Grype baseline step 2a).** `scripts/build_lgpl_ffmpeg.py` now pins official FFmpeg **9.1** (`https://ffmpeg.org/releases/ffmpeg-9.1.tar.xz`, SHA-256 `1a4d394ae63d190a526cd052eb4415c156b5c5e2df37efab41a7de0b8fde2433`) and updates both Semgrep-safe URL literals. Provenance: upstream publishes no `.sha256` sidecar; the PGP signature `ffmpeg-9.1.tar.xz.asc` verified as a Good signature from ffmpeg.org's release key `FCF986EA15E6E293A5644F10B4322F04D67658D8` before pinning. The configure line, forbidden-flag audit, and required encoders/muxers (`mpeg4`, `mpeg2video`, `mpeg`) are unchanged; a local 9.1 configure/build probe passed with `License: LGPL version 2.1 or later`, `COPYING.LGPLv2.1` present, and no GPL/nonfree/version3 flags. A local imageio-ffmpeg 0.6.0 smoke encoded AVI/MP4/MPG (including a non-16-aligned frame exercising `scale`), and all three decoded cleanly with the 9.1 CLI; the staging audit script passed. Why 9.1: from the 208-finding run 49076887821 baseline, 7.1.6 clears 0 findings, 8.1.4 clears 25 (leaving 2 Criticals), and 9.1 clears all 74 fixed findings including all 3 Criticals; a 2026-12-15 pinned-Grype 0.122.1 replay against the bundle SBOM showed FFmpeg findings falling 235→29 (all remaining have no fix; only `CVE-2026-137076` is from the original 208 IDs). Tests: `tests/test_build_lgpl_ffmpeg.py` now pins the 9.1 version/URL/SHA-256, checks the generated build manifest, and verifies both URL literals. Docs/notices updated: `resources/licenses/FFMPEG_LGPL_BUNDLED_NOTICE.md`, `BUNDLED_PACKAGES_AND_FONTS_LICENSES.md`, `LICENSE_AND_COMPLIANCE_PLAN.md`, `FFMPEG_REPLACEMENT_PLAN.md`, `GDCM_DECODER_PRODUCTIONIZATION_PLAN.md`, `TO_DO.md`, and `CHANGELOG.md`. The three-platform Build Executables `workflow_dispatch` artifact re-check remains to be recorded after the branch is pushed (this implementation batch was not pushed).
- **Qt rich-text handling for DICOM text.** The Structured Report detail pane now escapes every interpolated field and uses `LiteralTextBrowser` in `src/gui/untrusted_text.py`, whose `loadResource` returns an empty image or text resource instead of loading files. The Structured Report warning and fallback labels, DICOM File Info values, the fusion base-series line, and the MPR series-info line use plain-text `QLabel`s; navigator, missing-study, and file-list path tooltips use the new `literal_tooltip` helper. The `scripts/line_complexity_grandfather.json` caps were not raised. Tests: `tests/gui/test_sr_html_escape.py` and the updated navigator/about-file tooltip assertions.

## 2026-12-13

- **Grype findings classified by origin in release evidence.** `scripts/release_sbom.py grype-summary` now classifies every unique finding (deduplicated by vulnerability/package/version) as **python** (PyPI distributions in the bundle), **wheel-native** (PySide6/Qt, vtkmodules, GDCM, numpy.libs, Pillow `.libs`, … matched as path segments with a static distribution→directory map), **distro** (bundled `deb`/`rpm`/`apk` libraries from the build host), or **other** (`bundled-tool` ffmpeg, `runtime` embedded interpreter, `unknown`). A merged finding takes the highest-precedence origin and the maximum severity, with unioned fix versions, aliases, and locations. The step summary carries a concise origin/severity/fixable table plus Top Critical/High; the full `grype-classified-<os>.json/.md` stays in the 7-day artifact (not released). `verify-artifacts` applies the narrow text policy to the classified Markdown and the strict detector to the classified JSON; an unparsable scanner report (`grype-<os>.json`) is removed rather than uploaded, and path-free verification failures can fail the job. Replaying run 49076887821: Linux 510 unique / 1,364 matches (288 distro findings / 1,142 matches; 222 other / 222 matches), macOS 208 (all ffmpeg), Windows 85 unique / 152 matches (runtime). The reviewed-baseline format and future gate (policy-level acceptance plus per-CVE exceptions, severity caps, expiry, fail-closed) are recorded in [GDCM decoder release validation](plans/supporting/GDCM_DECODER_PRODUCTIONIZATION_PLAN.md#grype-baseline-follow-up-steps-23) for steps 2–3. Tests: `tests/test_grype_triage.py` plus the existing release-evidence tests.

## 2026-12-12

- **GDCM Phase 2 release evidence automated in build CI.** The Windows/macOS/Linux build jobs now run, after the frozen decoder check: (1) `scripts/release_sbom.py record-wheel` records the exact hash-locked `python-gdcm` wheel filename/SHA-256/version/platform tags (`python-gdcm-wheel-<os>.json`, hash verified against `requirements.txt`); (2) `cyclonedx-bom 9.0.2` generates a CycloneDX SBOM of a clean `requirements.txt` venv; (3) `scripts/generate_third_party_licenses.py` gained `--python` and produces the `pip-licenses 5.5.5` attribution from that venv; (4) `syft 1.57.2` (pinned `anchore/sbom-action/download-syft` v0.24.4) inventories the frozen bundle; (5) `grype 0.122.1` (pinned `anchore/scan-action/download-grype` v7.4.3) scans the Syft SBOM report-only with a plain step summary; (6) a path-free gate (`sanitize`/`verify-artifacts`) rejects runner, home, and temp paths, and a 7-day `release-sbom-<os>` artifact is uploaded. Publish runs attach the SBOMs, wheel record, and attribution to the GitHub Release; Grype output stays artifact-only. `cyclonedx-bom`/`pip-licenses` joined `requirements-build.in` (locks recompiled with `-c requirements-dev.txt` because CI installs all four locks together for `pip-audit`; `scripts/check_requirements_lock.py` now rejects any package pinned to different versions across locks); the security tool inventory gained `cyclonedx-bom`/`syft`, updated `grype`/`pip-licenses` scope, and lists GitHub Release evidence in `allowed_remote_outputs`. Action pins were validated; ScanCode file-level review and a future blocking Grype threshold remain follow-ups in the GDCM plan. Tests: `tests/test_release_sbom.py`, `tests/test_generate_third_party_licenses.py`, `tests/test_build_workflow_sbom.py`, plus real CycloneDX/pip-licenses/Syft fixtures under `tests/fixtures/sbom/`.

## 2026-12-11

- **Flaky frozen-decoder descendant kill test fixed; checker post-kill reap bounded.** `tests/test_check_frozen_decoder.py::test_real_timeout_kills_sleeping_descendant` raced `_run_smoke(..., timeout=1)` against `/bin/sh` startup and the fake script's `descendant.pid` write: on a loaded `-n auto` + coverage host the group kill could land before the file existed, and the 0.5 s post-mortem poll could never observe a write that never happened. Real-process coverage moved to the new `tests/test_check_frozen_decoder_process.py` (the existing test module stays under the 750-line hook limit at 730): `test_real_process_group_kill_kills_sleeping_descendant` spawns the smoke directly, waits up to 30 s for a *complete* pid (`_read_pid`, because shell redirection creates the file before writing it), then runs the real `_kill_process_tree` and treats pipe EOF from `communicate(timeout=10)` as proof that the pipe-holding grandchild died (a direct-child-only kill leaves that call blocked); `test_real_timeout_kills_smoke_that_never_writes_a_report` covers the real timeout path using `Popen.pid` from a recording spawn wrapper, so it has no file to race. `_process_alive` (`ps -o stat=`) treats only an explicit `Z` as dead, so an unreaped grandchild or a failed/timed-out `ps` cannot fail the wait. `scripts/check_frozen_decoder.py` now bounds the post-kill reap (`POST_KILL_REAP_SECONDS = 30`, `_reap_after_kill`: bounded `communicate`, then `process.kill()` + stream close + bounded `wait`, with a second timeout swallowed so the outcome is still `SMOKE_TIMEOUT`), so a descendant that leaves the process group cannot hang the release gate; `test_post_kill_reap_is_bounded` covers the both-communicate-and-wait-time-out path and still reports `SMOKE_TIMEOUT`. The real pair runs in ~1.1 s. Verified 20/20 serial, 5/5 `-n 4`, and 5/5 `-n auto` runs of both files while 40 CPU burners saturated the 18-core host, and in the full `-n auto` + coverage suite (8,556 passed, 15 skipped, 14 subtests; 49.5 s idle, 118 s on a loaded host). A child-only-kill mutation raises `TimeoutExpired`, so the group-kill assertion is still load-bearing.

## 2026-12-10

- **Frozen decoder smoke automated in release builds.** `.github/workflows/build.yml` now runs `scripts/check_frozen_decoder.py` after the PyInstaller build on Windows, macOS, and Linux, before packaging (step timeout 20 min). The stdlib-only checker invokes `<frozen executable> --decoder-fixture-smoke tests/fixtures/dicom_decoder` in a new process group and kills the group on timeout, then enforces the fixed GDCM release contract: child exit 0, GDCM 3.2.6 for the four classic-JPEG syntaxes, all nine fixtures matching their approved hashes, and per-fixture `diagnostic_matches`/`child_exit_matches`. Its expected contract mirrors the nine approved hashes and the exact `.51` stderr allowance from `src/core/decoder_fixture_contract.py`, and a drift test also pins `EXPECTED_GDCM_VERSION` to the `python-gdcm==` pin in `requirements.in`. Top-level stderr must stay empty; the `.51` allowance remains scoped to that fixture's isolated child process, so accepting the line at the top level is a failure. The checker writes a bundle-relative GDCM native-asset inventory (path, SHA-256, size), rejects forbidden GPL JPEG artifacts (the `pylibjpeg_libjpeg`/`pylibjpeg-libjpeg` package, its `*.dist-info`/`*.libs` containers, `libjpeg-gpl` copies, native libjpeg payloads under `pylibjpeg`, and relocated `_libjpeg*` extension modules), treats other native non-GDCM `libjpeg` copies (Pillow, OpenCV) as review-only, and uploads the path-free JSON report as a 7-day artifact. Asset selection and forbidden/review-only classification are shared with `scripts/report_gdcm_bundle_inventory.py` through `scripts/gdcm_bundle_assets.py`, so the CI gate and release inventory cannot disagree; forbidden paths are excluded from both `gdcm_assets` and the review list. The bundle walk propagates directory-read errors so a denied subtree fails as `INVENTORY_READ_FAILED` instead of producing a partial inventory. The path-free guard detects POSIX, drive-letter, backslash, forward-slash UNC, and rooted-backslash tokens anywhere in a report string and refuses to write a leaking report; top-level read failures print a fixed message instead of a traceback. Tests: `tests/test_check_frozen_decoder.py`, `tests/test_frozen_decoder_guards.py`, and `tests/scripts/test_report_gdcm_bundle_inventory.py`. Plan: [`GDCM_DECODER_PRODUCTIONIZATION_PLAN.md`](plans/supporting/GDCM_DECODER_PRODUCTIONIZATION_PLAN.md). The clean-environment record, startup/bundle-size record, and private-corpus run stay manual.

## 2026-12-09

- **Flaky perf-gate tests.** Three tests passed alone but failed intermittently in the full `-n auto` + coverage run on a loaded host. `tests/perf_budget.py` adds `fastest_pair` (interleaved small/large timing, fastest observation per side) and `assert_near_linear`; `test_get_all_tags_mode_b_perf_gate_enhanced_multiframe` now compares 1,000 vs 4,000 enhanced frames (6.8x limit; a dominant quadratic term is 16x, and a quadratic term comparable to the linear cost at 1,000 frames is also caught), while `test_panel_stripe_recompute_scales_near_linearly` keeps 40 vs 320 tags (24x limit) because that 8x size ratio already makes a comparable quadratic term about 33x (with the measured fixed overhead). The pylinac nuclear e2e test replaces the 30 s wall-clock poll loop with a `QEventLoop` and a 120 s hang guard, then always joins the worker before result assertions; on a timeout it requests interruption and quits, and terminates as a last resort, so a running `QThread` cannot outlive the test and abort the xdist worker. Verified 5/5 alone and in full runs: 8,461 passed, 15 skipped, 70.7 s with coverage. Guidance: [`TESTING_GUIDANCE.md`](info/TESTING_GUIDANCE.md#timing-and-performance-regressions).
- **PySide6 pinned to 6.11.2.** `vtool -show-build` on the PyPI wheels showed PySide6 6.12.0 and 6.12.1 binding modules (`QtWidgets.abi3.so`, `Shiboken.abi3.so`) built with `minos 26.0` and Qt frameworks with `minos 14.4`, despite the `macosx_14_0` tag. 6.11.2 targets 15.0 and 13.0. `pip-audit` shows no known PySide6 advisory for 6.11.2. `requirements.in` now pins `PySide6==6.11.2` (was `>=6.11.2`); the recompiled locks change only the PySide6 packages (6.12's separate `pyside6-pdf`/`pyside6-webengine` fold back into `pyside6-addons`). Full suite and basedpyright pass. **Local venvs moving down from 6.12:** `sync_dev_environment.py` leaves the extra `pyside6-pdf`/`pyside6-webengine` 6.12 packages installed, and they share files with `pyside6-addons`. Recreate the venv, or uninstall those two and then force-reinstall the four locked PySide6 packages.

## 2026-12-07

- **Versioned release CI/docs reconciled and completed.** `dev-docs/plans/supporting/VERSIONED_RELEASE_PLAN.md` no longer says "Not started": the tag/manual-publish release creation, versioned asset names, strict tag form, and per-platform release steps already in `.github/workflows/build.yml` are recorded instead of duplicated. New `scripts/check_release_version.py` (Qt-free) runs in `prepare_release` for tag pushes and manual publish runs and fails before any build unless the tag exactly equals `v` plus `src/version.py` `__version__`, including any `-pre` suffix; it is a no-op for ordinary branch runs. New `scripts/stage_release_documents.py` adds `CHANGELOG.md` and an available third-party notice to the Windows zip, macOS DMG, and Linux AppImage without modifying `dist/DICOMViewerV3`, so the existing verify steps and `msix_prototype` staging are unchanged. `LICENSE` and a generated `THIRD_PARTY_LICENSES.md` do not exist in the repository, so archives ship the tracked `dev-docs/info/BUNDLED_PACKAGES_AND_FONTS_LICENSES.md` notice and omit `LICENSE`; that licensing blocker stays open. New `dev-docs/RELEASE_CHECKLIST.md` and `dev-docs/RELEASE_NOTES_TEMPLATE.md` are linked from `dev-docs/RELEASING.md`, which also documents the exact tag rule and archive contents. No new GitHub Action was added. Installer, macOS signing/notarization, first-release execution, and the README download badge remain deferred in the plan. Tests: `tests/test_check_release_version.py` and `tests/test_stage_release_documents.py`.

## 2026-12-06

- **MSIX prototype CI job (Phase 1).** `build.yml` gained a manual-only `msix_prototype` job (input `build_msix_prototype`, off by default, skipped when `publish_to_release` is set, `contents: read`). It stages the manifest with `scripts/build_msix_manifest.py`, runs `makeappx` validation and pack, signs with an ephemeral self-signed cert whose subject is the manifest Publisher, installs, and boot-smokes through the AppUserModelId with a `GetPackageFullName` identity proof. It uploads the `.msix`, the public `.cer`, and a redacted summary; the private key is never exported. WACK stays a Phase 2 local check. The non-UPX variant is a PE-section scan, since the workflow never installs UPX. Not yet run on a hosted runner. Plan: [`MSIX_PACKAGING_PROTOTYPE_PLAN.md`](plans/supporting/MSIX_PACKAGING_PROTOTYPE_PLAN.md).
- **MSIX prototype Phase 2 automation.** The `msix_prototype` boot-smoke step now also records `private_storage_location`, snapshots the install directory before and after the run (`install_dir_unchanged`, failure category `install-dir-modified`), and checks uninstall, leftover redirect folder, and same-package reinstall (`reinstall-failed`). Summary lines are fixed strings and booleans only. New `scripts/msix_local_smoke.ps1` is the maintainer's Windows VM runbook for the rest of Phase 2. Neither has been run yet; the PowerShell was not executed locally (no `pwsh`).

## 2026-12-05

- **filelock 4.3.3.** A batch of advisories against `filelock` 4.2.4 (CVE-2026-144333 through CVE-2026-144405, fixed in 4.3.0) failed `pip-audit` and `osv-scanner` on every branch. `filelock` is a dev-only transitive dependency via `cachecontrol`. `requirements-dev.in` now sets the floor `filelock>=4.3.0`. Recompiling changed only `filelock` in `requirements-dev.txt`, which resolved to 4.3.3.
- **`pull_request_target` Actions policy.** GitHub began blocking `pull_request_target` by default in public repositories on 2026-12-02, so `dependabot-recompile-locks.yml` hit `startup_failure`. Repository Actions policy 24326 now allows that event for that workflow file only. Its allowed actors are `dependabot[bot]` and the maintainer account. The maintainer is allowed so that runs on the maintainer's PRs start and skip instead of failing at startup. Runs triggered by the lock-bot App's push are still blocked. The job would skip those runs anyway.

## 2026-12-02

- **Study index navigation docs.** `dev-docs/SOURCE_LAYOUT.md` and `dev-docs/info/SOURCE_LAYOUT_MODULE_TREE.md` now document the post-split Study Index dialog modules (mixin composition, open/remove/relocate semantics, tests, and plan pointers). `ARCHITECTURE.md` already listed the dialog paths after PR #219; the gap was file-level layout detail in SOURCE_LAYOUT.

## 2026-11-07

- **Study index search dialog split.** The study index search dialog was split into `study_index_search_dialog.py`, `study_index_search_panels.py`, `study_index_search_model.py`, `study_index_about_dialog.py`, `study_index_missing_studies_dialog.py`, and `study_index_dialog_common.py` so the dialog file is at or under 600 lines. The pre-commit ratchet removes the file's line-count grandfather entry on the finishing commit. The function caps for `_open_row` (17) and `_remove_studies_at_rows` (22) stay. Not user-visible, so no changelog bullet and no `src/version.py` bump.

## 2026-11-06

- **Stale line-count backlog item.** Removed the Maintenance to-do that asked for `scripts/check_file_line_counts.py` and claimed the repo had no line-count hook. `scripts/git_hook_line_complexity.py` already warns at 600 lines, blocks at 750, runs from pre-commit, and runs in the CI `lizard` job. The study-index dialog split plan records that decision so a second script is not added.
- **Study-index FTS delete triggers.** Schema version 4 replaces `study_index_entry_ad` and `study_index_entry_au` so the FTS5 delete command includes `old.doc`, then rebuilds `study_index_entry_fts`. A path-only update no longer leaves the external-content index inconsistent. Existing databases migrate on the next open.
- **Fusion base display complexity.** `FusionProcessor._base_display_rgb` was already over Sonar's cognitive-complexity limit of 15 (16 on `main`) and the grayscale display-final branch raised it to 17. The RGB and grayscale scale paths now live in `_rgb_display_unit` and `_gray_display_rgb`, so the method itself is under 15. Blend results are unchanged. The pre-commit hook did not catch this: it measures lizard cyclomatic complexity, and that method's CCN stayed at 9.

## 2026-11-01

- **pypdf 6.21.4.** `requirements.in` requires `pypdf>=6.21.4` for CVE-2026-119203 through CVE-2026-119209 (fixed in 6.21.3 and 6.21.4), which failed `pip-audit` and `osv-scanner` on `main`. The locks were recompiled. 6.21.4 was four days old; the Dependabot cooldown does not apply to security fixes.
- **Dependabot lock recompile.** `.github/workflows/dependabot-recompile-locks.yml` runs on Dependabot pull requests from the base branch. It downloads the base compiler and the head requirement files through the API, regenerates the four hashed locks, and commits them with the Git data API. It does not check out the pull request: Semgrep rejects `pull_request_target` combined with `actions/checkout`. A `GITHUB_TOKEN` commit does not start `pull_request` workflows, and checks from a `workflow_dispatch` run do not satisfy ruleset required checks, so the job pushes with a GitHub App installation token (Contents read/write only; client ID and private key in both the Actions and Dependabot secrets `DEPENDABOT_LOCKS_APP_CLIENT_ID` and `DEPENDABOT_LOCKS_APP_PRIVATE_KEY`). Without those secrets it pushes with `GITHUB_TOKEN`, dispatches an informational CI run, and comments that a maintainer must close and reopen the pull request. `requirements-phi-tools.txt` stays a direct pin file. A uv pin bump in `requirements-dev.in` still needs `UV_VERSION` and the `ci.yml` pin updated together. The job is gated on the pull request author being `dependabot[bot]`, the head branch being in this repository, and the branch starting with `dependabot/pip/`; `github.actor` alone can be spoofed by a fork whose own Dependabot pushes to the pull request branch. It compiles with `scripts/compile_requirements.py --untrusted-inputs` (reject index/URL/path/editable lines, `--only-binary :all:` except `SDIST_ONLY`, `--no-config`), so the pull request's requirement files cannot run build code with the write token.
- **CodeRabbit auto-request removed.** The `request-coderabbit-review` CI job posted `@coderabbitai review` after the privacy gate, but CodeRabbit ignores review commands from bot accounts, so it no longer started reviews. The job and its test (`tests/test_ci_workflow_security.py`) were removed; request a review by commenting `@coderabbitai review` yourself.
- **Python patch/minor floors, recompiled with uv 0.13.5.** Dependabot PR #214 failed CI because it rewrote `requirements*.txt` without `uv pip compile --universal` at the pinned compiler. The pytest job then rejected that lock (`no trusted hash was provided for pip`), and **Requirements locks match** rejected it as stale. The floors are now `imageio==2.38.1`, `lizard==1.24.3`, `mkdocs-material>=9.8.0`, `ruff>=0.17.2`, `zensical>=0.0.72,<0.1`, and `uv==0.13.5` (also `UV_VERSION` and the CI pin). Recompiling kept the universal markers (`colorama`, `cffi`, `cryptography`, `pefile`, `macholib`) and resolved ruff 0.17.3 and zensical 0.0.74, which are the newest releases inside those floors. `requirements-phi-tools.txt` pins presidio-analyzer 2.2.365 and presidio-image-redactor 0.0.61; the image redactor still caps `pillow<13`, so the PHI-lane Pillow exception stays.

## 2026-10-24

- **Local SonarQube docs aligned with the running server.** `tools/sonarqube/README.md` and `dev-docs/DEVELOPER_SETUP.md` now describe the live Colima stack: Compose project `sonarqube-local` from `~/MyCode/MyPySkinDose/compose.sonarqube.yaml`, image `sonarqube:26.9.0.129388-community`, Postgres volume `sonarqube-local_postgresql_data`. The embedded-H2 `docker run` instructions are marked historical. The October 2026 eMudhra/emSign trust-store workaround is applied on that compose service; the Postgres volume was kept (same project, user, and token counts). No hook behavior changed.
- **Qt test-worker teardown:** Confirmed that the baseline and export-only patched full suites crashed workers during PySide interpreter cleanup despite green pytest controller summaries. The export module now scopes its widgets; the shared session-finish hook also deletes remaining top-level widgets while QApplication and Python callbacks are alive. A diagnostic full run found 947 surviving widgets and completed worker exit handlers after explicit cleanup. Subprocess regressions cover the export leak and retained parent/child/parentless widgets with either a new QApplication or one created by an earlier plugin. The latter reproduced a skipped-cleanup path, fixed by retaining the existing application in `_QAPP`. Final four-worker coverage run: 8,367 passed, 15 skipped, 84% coverage; controller and all four workers completed the observer after PySide cleanup, with no matching crash reports. Focused tests, Ruff, harness, architecture, smoke, and diff checks passed. No production code or dependency versions change. Details and verification limits: [investigation](qt-test-teardown-2026-10-24.md).

## 2026-10-22
- **pypdf floor.** `requirements.in` requires `pypdf>=6.21.2` for CVE-2026-115572, CVE-2026-115580 and CVE-2026-115585, and the four locks were recompiled. The launchers now pass `--require-hashes` explicitly for the app lock install; `tests/test_compile_requirements.py` asserts it.
- **PHI-lane Pillow exception is now a rule.** The advisory `pip-audit-phi-tools` job runs `scripts/audit_phi_tools.py` instead of eight `--ignore-vuln` IDs, which kept going stale as Pillow advisories landed. The script tolerates only Pillow 12.x findings whose lowest fix is 13.0.0 (the presidio `pillow<13` cap). It fails on other packages, unfixed or differently fixed Pillow findings, Pillow below 12.0.0, and Pillow 13 or later (stale exception). Review by 2026-12-31; see `security/pip-audit-exceptions.md`.

## 2026-10-21
- **OSV scan of the locks.** The advisory **osv-scanner (locked dependencies)** CI job scans the four committed locks with a SHA-256-pinned osv-scanner 2.7.0 release binary, not the Docker action or reusable workflow (mutable image, SARIF permissions). It uploads nothing and has `contents: read` only. Against the locks it reported only `PYSEC-2026-2266` (pydicom), with no phantom `pip 9.0.3` findings, and it lists the win32 and darwin pins that Linux `pip-audit` skips. `osv-scanner.toml` holds the one ignore. `security/pip-audit-exceptions.md` stays the source of truth, checked by `tests/test_osv_scanner_config.py`. The tool is in `security/security-tool-inventory.json`. Promotion to required is tracked in `TO_DO.md`.
- **Hashed universal requirements locks.** `requirements*.txt` became hash-pinned locks compiled from new `requirements*.in` floor files by `scripts/compile_requirements.py` (`uv pip compile --universal --python-version 3.12 --generate-hashes`, uv pinned to 0.13.4). `pip-compile` was rejected because it resolves only for the host: a Linux lock dropped `colorama`, `pywin32-ctypes`, `pefile` and `macholib`, which the Windows and macOS builds need under `--require-hashes`. The **Requirements locks match** CI job (`scripts/check_requirements_lock.py`) fails on a missing or non-uv lock, packages not in the resolution, pins outside the floors, and hash or format drift. It keeps existing pins, An in-range bump of an app pin made only in `requirements.txt` is caught, because the dev, build, and docs recompiles are constrained by the app lock. The check does not catch a package pinned solely in the dev, build, or docs lock, because that bump is still a valid resolution. The docs CI job, the offline-docs bundle, the action-pins job, and both launchers install zensical and PyYAML with `pip install --require-hashes -r requirements-docs.txt`, a fourth lock compiled from `requirements-docs.in` with `-c requirements-dev.txt` (replacing a bare `name==version` copied from the dev lock, which dropped hashes and left transitives unpinned); both launchers refuse to create or install into a venv older than Python 3.12. Dependabot support for uv-generated locks is unverified; on the first Dependabot PR, check that it touches both the `.in` and the `.txt` and that its hashes are valid.
- **Pillow 13 and the PHI-lane exception.** `requirements.in` now requires `Pillow>=13.0.0` (nine image-decoder advisories; the locks already pinned 13.0.0). `presidio-image-redactor 0.0.60` caps `pillow<13`, so the isolated PHI-tooling environment stays on Pillow 12.x. The advisory `pip-audit-phi-tools` step runs `scripts/audit_phi_tools.py`, a rule that tolerates only Pillow 12.x advisories fixed in 13.0.0 (the OSV-only `GHSA-8g5g-8vmr-9782` has no ignore anywhere: the app lane is fixed by Pillow 13.0.0, so OSV reports nothing, and the PHI-tools venv is neither scanned by OSV nor reported by pip-audit for that advisory); the blocking `pip-audit` job has no Pillow exception. The exception is recorded in `security/pip-audit-exceptions.md` (review by 2026-12-31) and lifts when a presidio release allows Pillow 13. Semgrep transitives (`mcp`, `pyjwt`) get no floors in `requirements-dev.in`, following PR #167. Plan: [`OSV_DEPENDENCY_TRIAGE_AND_LOCKS_PLAN.md`](plans/completed/OSV_DEPENDENCY_TRIAGE_AND_LOCKS_PLAN.md).

## 2026-10-18
- **README badges.** `README.md` shows the `main` CI status, the SonarQube Cloud quality gate, and a static platforms badge.
- **Action pin YAML and default branch.** `scripts/check_action_pins.py` parses workflows with PyYAML instead of a line search, and a pin must be contained by one of its version tags or by the action repository's default branch. A compare 404 for unrelated histories is a finding, not an API error, so release-branch actions such as `msys2/setup-msys2` pass. Redirects from the GitHub API are refused. The **Action pins exist** job installs `PyYAML` from `requirements-dev.txt`.
- **Action pin key matching.** `uses` is a YAML mapping key, including a quoted key, space before the colon, and a flow mapping whose spec stops before `}`. A `run` value that contains the text `uses:` is not a pin. A missing `--workflows` directory fails the check; an existing empty directory still has nothing to scan.
- **Action pin comment parsing.** A full-line `#` comment is not a `uses:`. A version comment is a required tag only when the comment is that tag alone (`# v4.2.2`) or the tag is in parentheses (`(v8.3.0)`). Wording such as `Node v20` is not a tag.
- **macOS FFmpeg collection type.** The staged `ffmpeg` executable is a PyInstaller `BINARY` entry. `DATA` would land in `Contents/Resources`, which `codesign --deep` does not sign. License files stay `DATA`.
- **Three-OS LGPL FFmpeg freeze.** Build Executables run 39093453422 passed on Windows, macOS, and Ubuntu at commit `0a2f1ce`. Windows compiled FFmpeg from source after the compiler-test fix. Configure reported LGPL 2.1 or later, and each frozen bundle passed the wheel-strip check and the LGPL audit. Signing and a launched-process `_MEIPASS` check stay open.

## 2026-10-17
- **Action pin check Semgrep finding.** `scripts/check_action_pins.py` refuses any URL that is not under `https://api.github.com/` and loads it with `urllib.request.build_opener`, not `urlopen`. Semgrep's dynamic-urllib rule matches every non-literal `urlopen`, and its HTTPSConnection rule matches `http.client` even when the host is fixed.
- **Action pin check.** `scripts/check_action_pins.py` and the **Action pins exist** CI job require every remote `uses:` under `.github/workflows/` to be a commit that exists, and a version comment to match that tag. zizmor still only checks advisories and does not catch a pin that is not a commit. The job is not a required check until it is added to KGRuleset1.
- **Windows LGPL FFmpeg compiler test.** Build Executables run 39089774784 passed on macOS and Ubuntu. Windows failed in FFmpeg configure (`gcc is unable to create an executable file`) while `MSYS2_ARG_CONV_EXCL=*` was exported. That setting blocks MSYS path conversion, so mingw `gcc` cannot open the configure test sources. The Windows build step now leaves conversion on, sets `TMPDIR=.`, clears the setup-python `PKG_CONFIG_PATH`, and prints `ffbuild/config.log` if configure fails.
- **Build workflow action pins.** `actions/cache` v4.2.2 and `msys2/setup-msys2` v2.28.0 were pinned to commits that do not exist, so every OS job failed at setup. The pins are now the tag commits `d4323d4df104b026a6aa633fdb11d772146be0bf` and `40677d36a502eb2cf0fb808cc9dec31bf6152638`.
- **LGPL FFmpeg configure line.** `--disable-autodetect` is part of the pinned configure line so a build host cannot link extra libraries it happens to have installed. Built-in `mpeg4` and `mpeg2video` stay available. The packager notice and replacement plan quote the same line.
- **LGPL FFmpeg download Semgrep finding.** GitHub code scanning alerts on SARIF results even when Semgrep marks them `nosemgrep`. The dynamic-urllib rule also ignores a literal URL when `timeout=` is present. The download now calls `urlopen` with only the pinned URL literal and sets the 600 second limit on the socket default for that call.
- **Dev-wheel FFmpeg path type.** `resolve_ffmpeg_exe` builds the wheel path from `str()` of the package resource so basedpyright accepts it as a filesystem path. Lookup behavior is unchanged.
- **Cine export S3776.** `encode_cine_video_from_png_paths` shares one frame-append helper, and `CineExportDialog.__init__` delegates loop bounds and the missing-FFmpeg notice. Compared with the 2026-10-16 local archive, those were the only two added or moved `python:S3776` findings.
- **FFmpeg packager notice is scanned.** `resources/licenses/` is now part of the user-docs link checker's living Markdown set, so `FFMPEG_LGPL_BUNDLED_NOTICE.md` is not an unscanned tracked file.

## 2026-10-15
- **zizmor report moved out of the checkout.** In the `vulnerable-actions` job, the zizmor JSON report is now written to `$RUNNER_TEMP` instead of the checkout, so a PR that commits a `zizmor.json` symlink cannot make the shell redirect truncate a workflow file before zizmor scans it (hiding a vulnerable action).
- **zizmor check fails closed without a token.** The `vulnerable-actions` step now errors when `GH_TOKEN` is empty (without a token zizmor silently skips its online audits, including `known-vulnerable-actions`, and would pass), and per-finding location parsing tolerates findings without a local path instead of raising `KeyError`.
- **Known-vulnerable GitHub Actions check (zizmor).** GitHub's Dependabot alerts are generated only for actions referenced by semver tag, never for actions pinned by commit SHA, and every action here is SHA-pinned, so a vulnerable pinned action was never reported. `ci.yml` gains a `vulnerable-actions` job (**Known-vulnerable actions (zizmor)**, gated on `privacy-gates` like every other job) that installs `zizmor==1.31.0` and fails only on its `known-vulnerable-actions` audit, which resolves each SHA pin to its release tag and checks GitHub's advisory database. A zizmor tool error (exit other than 0 or 10-14) also fails the job. It runs on push, PR and the existing weekly schedule; it is not added to the required checks. zizmor is recorded in `security/security-tool-inventory.json`; see `HARNESS.md` → Known-vulnerable GitHub Actions.

## 2026-10-13
- **Dependabot version updates moved from weekly to monthly; Copilot reviewer request removed.** `.github/dependabot.yml` now runs pip and github-actions version updates on the 1st of each month, and no longer lists `GitHub-Copilot` under `reviewers` (Dependabot has retired that option in favor of `CODEOWNERS`, which already requests `@kgrizz-git`). Security-update PRs are controlled by the repository's Dependabot security updates setting, not this schedule, and CI still runs pip-audit and Grype on every PR.
- **Scanner pins bumped by hand (replaces Dependabot PR #194).** `ci.yml` pins `sonarqube-scan-action` to v8.3.0 and the harness allowlist and its test match that commit; `privacy-gates.yml` pins TruffleHog to v3.98.0 in both the action SHA and the `version` input (Dependabot had bumped only the SHA). Dependabot's PR failed **Detect Secrets** because its commit message carries a compare URL for the Sonar action, which TruffleHog's SonarCloud detector reads as a token — the same false positive as #131.
- **TruffleHog SonarCloud detector excluded in CI.** Both TruffleHog steps in `privacy-gates.yml` now pass `--exclude-detectors=SonarCloud`, so future Dependabot bumps of the Sonar action no longer fail on that false positive. Reproduced locally with TruffleHog 3.98.0 on #194's commit: exit 183 (one SonarCloud hit) without the flag, exit 0 with it. Real Sonar token assignments remain covered by Gitleaks' `sonar-api-token` rule in the same job and by Semgrep. The local pre-push filesystem scan is unchanged. At the maintainer's direction this replaces the earlier `TO_DO.md` policy (from Dependabot PR #35) of not suppressing the detector and waiting for an upstream fix; that backlog item is removed.

## 2026-10-11
- **MPR duplicates and linked scrolling (PR-C, the last slice of the split).** Restores the reviewed tree for duplicates, link groups, Unlink View and Slice Sync deduplication, so the merged end state is the reviewed `feature/multiple-mpr-sessions` tree plus two review fixes: the ProbeWorker join wait (PR #185) and announcing a tile drag before its nested drag loop (PR #186). The slice A and B entries below and their documentation assessments are kept as history.
- **MPR parking, tiles and drags (PR-B of the three-way split of the multi-session work).** Restores parked (detached) views, navigator MPR tiles keyed by stable view ID, and tile drags that move or attach a view by ID (`core/mpr_view_drag.py`, `core/mpr_tile_label.py`, `gui/mpr_thumbnail_widget.py`, `gui/series_navigator_model.py`, `gui/sub_window_container.py`, and the move/attach/detach transactions). **Clear This Window** parks an MPR again and the pane-reset safety nets detach the mapped view, which closes the engine slice's interim contract; `tests/gui/test_mpr_clear_window_interim.py` is replaced by the reviewed pane-reset tests. Duplicate, link and unlink surfaces stay out until the last slice; the tile tooltip's right-click hint lists only **Clear MPR**.
- **Complexity manifest.** Reviewed raises in `scripts/line_complexity_grandfather.json` to the slice's actual sizes: `mpr_controller.py` 1241 → 1431, `series_navigator.py` 1035 → 1108, `subwindow_signal_wiring.py` 753 → 755. All stay at or below the reviewed end-state caps (1457 / 1114 / 755).
- **Identity target.** The ProbeWorker join fix from the engine slice's review was also committed to `feature/multiple-mpr-sessions` (`af0e578`, tree `498a4966…`) at the maintainer's direction, so the final slice's restore keeps it.

## 2026-10-10
- **MPR sessions engine (PR-A of the three-way split of the multi-session work).** The single detached-MPR slot and per-pane `mpr_result` ownership were replaced by a pure `MprSessionRegistry` (sessions own the `MprResult`; views have stable IDs; reservations enforce the 8-session / 16-view defaults). `MprController` stays far under its grandfathered size cap by delegating to small helpers: `mpr_controller_sessions` (admission + pane/view adapters), `mpr_controller_transactions` (install validation and rollback), `mpr_activation` (fenced builds with the failure bracket from the review fixes), `mpr_view_links` (single-view canonical slice setter), `mpr_admission` (live limits and usage line), `mpr_worker_fencing` / `mpr_source_closure`, `mpr_pane_teardown`, `mpr_dicom_save_flow` and `mpr_loaded_series`. Pure helpers moved to `core/` (`mpr_memory_estimate`, `mpr_overlay_dataset`). Review fixes folded in: pre-install activation failures release their reservation exactly once (no leaked admission token), registry confirms roll back on post-consume failures, and `format_mib` rounds the half-MiB boundary per its docstring.
- **Interim UX contract (parking arrives with the next slice).** The navigator carries no MPR representation in this slice, and **Clear This Window** is disabled on MPR panes (only **Clear MPR View** applies); pane-reset safety nets discard the mapped view rather than orphaning it. A regression note ships in the PR description only if a release is cut before the parking slice lands.
- **Test-suite changes that matter to maintainers.** The real-`QThread` retirement tests use `threading.Event` start/release gates instead of sleeps; controller tests share `tests/gui/mpr_lifecycle_harness.py`; the interim Clear-Window contract is pinned by `tests/gui/test_mpr_clear_window_interim.py` (that file is replaced by the parking slice).
- **Split provenance.** This PR is slice A of a three-way stacked split of PR #184 applied per the AGENTS.md over-100-files rule; the full review history (three independent reviews plus fixes) attaches to the end-state tree, which is required to be byte-identical to `feature/multiple-mpr-sessions` @ `2c9bf7e`.

## 2026-10-09
- **MPR multi-session work: engineering structure and verification record.** The single detached-MPR slot and per-pane `mpr_result` ownership were replaced by a pure `MprSessionRegistry` (sessions own the `MprResult`; views have stable IDs; reservations enforce the 8-session / 16-view defaults). `MprController` stays under its grandfathered size cap by delegating to small helpers: `mpr_controller_sessions` (pane/view adapters), `mpr_controller_transactions` (snapshot/rollback transfers), `mpr_activation`, `mpr_view_duplication`, `mpr_view_links` (the one canonical slice setter), `mpr_admission` (live limits and usage line), `mpr_worker_fencing` / `mpr_source_closure`, `mpr_pane_teardown`, `mpr_dicom_save_flow` and `mpr_loaded_series`. Pure helpers moved to `core/` (`mpr_view_drag`, `mpr_tile_label`, `mpr_memory_estimate`, `mpr_overlay_dataset`). On the original single branch no grandfather limit was raised and no hook was edited; the commit hook only ratcheted baselines down (`mpr_controller.py` 1911 → 1457 lines, `series_navigator.py` 1145 → 1114, and the `close_all_files` and `on_slice_changed` complexity caps 26 → 23 and 20 → 18). The stacked split changed the path but not the end state: slice A ratcheted the two file caps down to its sizes (1241 / 1035), and slices B and C raised them back in reviewed manifest edits (1431 / 1108, then 1457 / 1114). The final caps are still below the pre-change 1911 / 1145.
- **Test-suite changes that matter to maintainers.** The real-`QThread` retirement tests now use `threading.Event` start/release gates instead of sleeps (the earlier version raced when the thread finished before the retain check). Controller tests share `tests/gui/mpr_lifecycle_harness.py`, which builds a real controller, slice navigator, `CinePlayer` and `SliceSyncCoordinator`; the linked-scroll and global-sync tests drive the production `on_slice_changed` path. New guards were fault-injected (each mutation fails the suite) rather than trusted on a first green run. Two latent gaps were found and fixed on the way: `test_session_reset_controller` stubs lacked `release_all_mpr`, and an additive load overwrote an MPR window's `current_datasets`.
- **Full-suite result at `01acdda` (run independently of the implementation).** `python -m pytest tests/ -v`: **8126 passed, 15 skipped, 14 subtests passed, 34 failures — all worker crashes in four native VTK files** (`test_volume_interactor_bridge.py`, `test_volume_render_surface.py`, `test_volume_shortcuts.py`, `test_volume_surface_factory.py`; macOS VTK has no EGL/OSMesa fallback in the sandbox, as `AGENTS.md` documents). The documented escalated native-graphics retry of those four files (`-v -n0 --no-cov`) passed **all 77**. No genuine failure remains. Both logs are in the gitignored `tmp/` (`mpr-full-regression.log`, `mpr-native-vtk-retry.log`); the original sandbox run is recorded as it happened, not replaced by the retry.
- **Independent review and final correction.** Review passed 999 focused tests with no reproducible correctness bug. The source-generation fence was verified independently; the formerly unused helper now serves closure paths. Explicit linked-peer slider synchronization uses the existing blocked-signal seam, including after failed redraws. At `6e2438c`, the primary's 104 focused tests and the reviewer's 19 new slider/fencing tests passed. The reviewer found no regression in the final delta. Failed-move focus/warning behavior and the existing Settings save ordering remain non-blocking UX notes.
- **Still pending, not claimed:** manual smoke on a real display (tracked in `TO_DO.md` → Manual Smoke Checks, steps in `orchestration/AGENT_SMOKE.md`). Automated Qt smoke and 77 documentation/harness tests passed, but Computer Use could not access its trusted service, so no real-display run is claimed. The P1 plan is archived as implementation and review complete, manual smoke pending; the unrelated P2 navigator-thumbnail fallback remains untouched.
- **Version decision.** `src/version.py` stays `0.5.0`. The last released version is `0.4.0`; `0.5.0` is already an unreleased minor increment (set when the LUT feature landed), and this work is backward-compatible features and fixes inside that same unreleased minor. Per `CHANGELOG.md` ("bump both together when you cut a release or intentionally advance the project version") and the SemVer guide, no second minor bump applies.

## 2026-10-07
- **Removed a stale TO_DO item: basedpyright already runs in the local pre-push hook.** `.githooks/pre-push` runs `scripts/check_basedpyright_errors.py` as an error gate that matches CI, so the P2 item asking for that hook was already done.

## 2026-10-06
- **h11 security floor in the optional PHI-tools environment.** Aikido flagged h11 0.14.0 (`CVE-2025-43859`) in `requirements-phi-tools.txt`, reached via presidio/spaCy -> weasel -> httpx -> httpcore. A normal resolve already picks h11 0.16.0, but httpcore 1.0.0-1.0.8 cap `h11<0.15`, so Aikido's minimum-version resolve lands on 0.14.0. Added `httpcore>=1.0.9` and `h11>=0.16.0` floors. The app, dev and build requirement files do not depend on h11.

## 2026-10-05
- **pytest now uses `--dist worksteal`, and the CI test job installs with uv.** Across five CI runs with logs, the test step spent ~80s on startup/collection under coverage and 72-81s on the first 95% of tests. The last 5% took 50-67s on normal runs and 218-341s on slow ones. On the slow runs one xdist worker drew a cluster of Qt main-window tests (`test_main_event_filter.py`, `test_metadata_table_model.py`, `test_metadata_panel_tree_chrome.py`) that take 10-20s each on CI while the other three idled. `worksteal` rebalances that tail; locally at 4 workers with coverage it measured 53-56s against 80-88s for the default `load`. Separately, `pip install -r requirements-dev.txt` took ~45s even with a warm cache, so the test job now uses pinned `uv` (`uv pip install --system`). Other jobs and the launch scripts keep pip. Coverage's faster `sysmon` core was ruled out: with `branch = True` it needs Python 3.14+ and silently falls back on 3.12.
- **Semgrep and the Grype upload now run on Dependabot PRs.** The 2026-10-01 `KGRuleset1` edit added Semgrep OSS to the `code_scanning` rule, closing the follow-up recorded below. But `ci.yml` skipped the Semgrep job for `dependabot[bot]`, so Dependabot PRs never uploaded Semgrep results and sat `BLOCKED` with every status check green (PRs #175-#177). The job-level skip and the Grype upload/comment skips are removed. Dependabot PR tokens honour the job's `security-events: write`; CodeQL SARIF uploads already succeed on those PRs.

## 2026-10-02
- **Two CodeRabbit findings on the Markdown coverage work, both correct.** First, `_repo_wide_doc_files` iterated `DOC_SUBDIRS_EXCLUDED` and *added* `sample-phantom-data-committed/` to the scan, the opposite of the policy its own comment and the entry below describe. The loop is gone. Second, the real-repo guard pruned every hidden directory except `.github/`, so a new tracked dot-directory would have been invisible. The guard no longer walks the disk at all: it enumerates tracked Markdown with `git ls-files`, because a disk walk either prunes hidden directories wholesale or fails on each contributor's untracked tool caches. Exclusions are `.agents/`, `.claude/`, `.cursor/` and `DOC_SUBDIRS_EXCLUDED`, imported from the checker. The test skips only when git or a work tree is absent and fails on any other git error. Mutation-verified: a newly tracked `.githooks/NOTE.md` fails it. This supersedes the "walks the tree" wording in the 2026-10-01 entry below.

## 2026-10-01
- **The final review verdict closed the round, and its one live finding was an error of mine — the same error class twice.** Having wrongly claimed no scanner's check stays green on a fork PR, I then over-corrected and generalised the opposite: I wrote that "the scan itself still runs on fork PRs and still gates" in a paragraph opening "the semgrep and grype jobs", implying Grype gates too. It does not. Grype runs `fail-build: false` with `severity-cutoff: high`, so its scan is non-blocking by design and, with the upload skipped, a Grype finding genuinely does leave that check green. That also contradicted another line of the same document. Corrected to separate the two: Semgrep gates via `--error`, Grype does not, and both lose the SARIF upload and the PR comment.

  Worth naming the shape: I have now twice taken a fact about one scanner and generalised it to all three — first claiming none of them gates, then claiming both of them do. Neither reading survived checking the YAML. The paragraph now states each scanner's behaviour separately with the setting that produces it.

- **The scan rules and the exclusion rule now share one predicate.** `_living_dev_doc_files` enumerated ``dev-docs`` and ``dev-docs/info`` non-recursively while `_is_excluded` treated everything unlisted as live — two rules describing the same universe, which is the structural reason seven subdirectories could be absent from the scan yet not excluded from blocking. It is now a recursive walk with the living/historical split delegated entirely to `_is_excluded`, so a new directory is classified rather than silently skipped. Verified behaviour-identical before keeping it: 304 files scanned and 176 in the blocking set, identical either way, with all 60 link-checker tests passing. The real-repo guard tests remain as the backstop, since a shared predicate cannot catch a directory that both rules agree to ignore.

- **An eighth instance, and the widest: 16 tracked Markdown files were never scanned at all.** Found by walking the whole tree rather than reasoning about it. Invisible: `SECURITY.md`, `DESIGN.md`, `CODE_OF_CONDUCT.md`, `.github/CONTRIBUTING.md`, `.github/PULL_REQUEST_TEMPLATE.md`, `tests/README.md`, `security/pip-audit-exceptions.md`, `tools/sonarqube/README.md`, and five `tests/fixtures/*/README.md`. Root-level Markdown plus `DOC_SUBDIRS` (`.github/`, `security/`, `tools/`, `tests/`) are now scanned. `.agents/`, `.claude/` and `.cursor/` are deliberately excluded — agent tooling configuration owned by other tools, not documentation of this project — and `sample-phantom-data-committed/` is left to the PHI artifact gate that owns that tree.

  **All sixteen were clean.** Zero findings. So this closes a risk rather than fixing rot, and that distinction is worth recording honestly: the gap was invisible in both directions, with nothing reporting those files and nothing checking them. An exhaustive real-repo guard now walks the tree and fails if any Markdown file is neither scanned nor on the documented exclusion list, which is the only form that catches the next one. Mutation-verified.

- **A seventh instance, and the only one that was live rather than latent: three nested `AGENTS.md` files had never been scanned.** `src/core/AGENTS.md`, `src/gui/AGENTS.md` and `src/qa/AGENTS.md` — absent from the scan set rather than excluded from it. Adding them immediately surfaced rot in a *live agent instruction file*: `src/qa/AGENTS.md` told the next agent to "start at `src/core/qa_app_facade.py`", which does not exist; `dev-docs/info/SOURCE_LAYOUT_MODULE_TREE.md` records the facade as living in `src/gui/`. Only the directory prefix was wrong, and the file exists. Corrected. This is the same shape as the `tests/core/test_slice_geometry.py` error I made myself earlier this session — module present, path wrong — and it is the argument for checking *whether a path exists* rather than deleting a citation the moment the exact string fails.

  These are scanned and **blocking**, not advisory, and the distinction matters: the other six instances involved historical material where a stale name is an accurate record, but a nested instruction file is live. The root `AGENTS.md` instructs agents to run named scripts and paths, so a wrong one sends the next agent to a command that cannot run. Two tests added — a fixture and a real-repo guard asserting no `src/**/AGENTS.md` escapes the scan set; mutation-verified by dropping `_nested_agents_files` from the scan set.

- **What seven instances of one pattern actually means.** The dead `.githooks/` arm, the non-recursive `supporting/` glob, the non-recursive `completed/` glob, `_is_excluded` disagreeing with the advisory scan, seven unscanned `dev-docs` directories, and now three unscanned `AGENTS.md` files were each found by *comparing the thing against reality* rather than by reading it. Six of the seven were latent, which is exactly why review rounds kept missing them: nothing breaks, so nothing looks wrong. The fix for that class is not another sweep but the real-repo guard tests now in place, which fail when a new directory or instruction file appears unclassified.

- **A sixth drift instance, and the purest: seven `dev-docs` subdirectories had never been added to the scan set.** Not excluded on purpose — simply absent. Found by comparing every `dev-docs/**` subdirectory against `iter_markdown_files` rather than trusting the set, which is the check that has now found each of these: `bug-investigations/` (8 files), `investigations/` (4), `ux-assessments/` (3), `assessments/`, `code-assessments/`, `orchestration/`, `testing-assessments/`. Inside them were **12 stale `src/` references** across four files — `src/gui/slice_window_level_resolver.py`, `src/core/file_operations_handler.py`, `src/core/export_manager.py`, `src/core/slice_display_manager.py` — invisible to the checker in both modes. The sharpest form of the gap: `AGENTS.md`'s *link* to `orchestration/AGENT_SMOKE.md` was checked because `AGENTS.md` is scanned, while the target file's own contents never were. All seven are dated investigation and assessment records, so they joined `SNAPSHOT_SUBDIRS` — scanned and advisory. Blocking would mean correcting a 2026 bug investigation to match today's module layout, which is rewriting the record; unscanned repeats the failure this branch has been fixing all along, where nobody can tell "checked and clean" from "never looked at". Two tests added: one on a fixture, one that runs against the real repository and asserts no `dev-docs/` subdirectory holding Markdown is unaccounted for. A fixture cannot catch a directory that exists only in the repo, which is precisely how these seven were missed, so the real-repo guard is the one that matters; mutation-verified by deleting `bug-investigations` from `SNAPSHOT_SUBDIRS`.

- **Round-4 review (step-3.7-flash) found a BLOCKER in my own previous fix, plus a rot class the checker structurally cannot see.** Both are fixed here.

- **The advisory banner claimed success on a failing run.** `9e01f49` moved the advisory report ahead of the status decision so historical debt would still print when live-document rot exists. That worked, but it meant the banner — which is prefixed `OK:` — could print immediately after a `Broken documentation references:` block, on a run that exits 1. Exit status was always correct, so CI was never misled; a human skimming stderr had to work out which line mattered. The advisory header no longer leads with `OK:`, and when blocking findings are present it now states `(live-document rot above is blocking)`. The all-clear banner is unchanged and still goes to **stdout** while the advisory header goes to **stderr** — they are deliberately not symmetric, which the new test pins.

- **A blind spot in the checker's own design, found by sweeping all tracked Markdown rather than only what it scans.** `KNOWN_REPO_PATH_PATTERN` requires backticks *and* the `.github/workflows/` prefix. `dev-docs/QUICK_REFERENCE_SECURITY.md` — a living, blocking-set document — listed this repo's own CI as bare `#`-comment filenames under a `# Location: .github/workflows/` banner: `semgrep.yml`, `grype.yml`, `security-checks.yml`. Three dead names, invisible to the checker on both counts. Corrected to `ci.yml (semgrep)`, `ci.yml (grype)` and `privacy-gates.yml`, each verified against the actual job in `ci.yml` / `privacy-gates.yml` rather than assumed. The prefix requirement is deliberate — dropping it would false-positive on prose and on the `templates-generalized/` examples, which are filenames a hypothetical project's example would be *saved as* and must stay as they are — so the limitation is now documented in `HARNESS.md` instead of being left as a silent gap.

- **Priority C came back clean.** The reviewer cross-checked `_is_excluded`, `is_plan_document`, `_historical_files`, `_active_plan_files`, `_living_dev_doc_files`, `_root_doc_files`, `_markdown_under`, `SNAPSHOT_SUBDIRS` and `HISTORICAL_RECORD_FILES` against each other and found no fifth instance of the drift pattern: the scan set and the exclusion set describe the same universe for completed plans, the snapshot directories and the dated records. That is the first round in which the predicate/glob class came back empty, though the structures remain parallel and could still drift in future.

- **The HARNESS fork section now covers all three scanners.** It documented the Semgrep fork guard in detail while leaving a reader to assume Semgrep was uniquely gated; Grype uses the same pattern and CodeQL needs no guard because the action checks the token itself. Stated explicitly so the three are comparable.

- **CodeRabbit caught the same asymmetry a third time, in `plans/completed/`.** `_is_excluded` treats the whole `completed/` subtree as historical via `is_relative_to`, but the advisory scan globbed it non-recursively. The two therefore disagreed: a nested plan would be excluded from the blocking pass *and* never scanned in the advisory pass — invisible, the failure mode this work has treated as worse than measurable debt. Latent rather than live, since `completed/` has no subdirectory today, which is precisely how the dead `.githooks/` arm and the non-recursive `supporting/` glob each survived an earlier round. Verified with a scratch tree before changing anything: a nested completed plan holding a stale workflow reference reported zero times, while its top-level sibling reported once. Now recursive, with a mutation-verified regression test. Counts unchanged at 199/269 — a latent bug, not a live one. Third instance of the same shape, which is the argument for making the two sides share one predicate rather than three parallel ones.

- **Round-3 review (claude-opus-5, re-review of the same instance) confirmed six of seven findings fixed, and caught that satisfying the check had itself caused drift.** Its two most useful results were independent confirmations rather than new faults: it rebuilt the documented contract as a monolithic oracle and showed `iter_markdown_files` matches it set-for-set in both modes with no historical file leaking into the blocking set, and it mutation-tested every guard and killed each. Its findings that mattered:

- **A "repair" that destroyed true information.** `SOURCE_LAYOUT.md` cited tests/core/test_slice_geometry.py, which does not exist — but `tests/test_slice_geometry.py` does, and only the `core/` prefix was wrong. The checker flagged a path, I checked that the exact path was missing, and deleted the citation instead of correcting it. The document then implied the geometry layer had no dedicated test when it has one: the precise drift-between-prose-and-reality this work exists to catch, introduced while satisfying the check. Restored as `tests/test_slice_geometry.py`. The generalisable lesson is that "the path is stale" and "the thing does not exist" are different claims, and the checker only ever reports the first.

- **The `TO_DO`/`FUTURE_WORK` exemption was the wrong instrument, and the checker's own contract already said so.** I exempted those two files wholesale to avoid flagging four *correct* proposal sentences. But they hold 17 code-path references of which 13 exist today and are descriptive, so the exemption let 13 real claims rot silently to save four prose edits — and it contradicted the rule the checker states at its own line 81: "prose proposing a file to create will be flagged; write such names as a directory, a glob, or plain prose." The exemption is gone, plans-only as before, and the four proposals were rewritten as plain prose. A guard test now pins both directions, plus one asserting that a real path in the backlog is still checked so the hole cannot be reopened to silence the next false positive.

- **Three of six pattern arms were still untested, and the test claimed otherwise.** My arm-coverage test listed `pytest.ini`, `ruff.toml` and `.coveragerc` as *present-only*, and that direction asserts exit 0 — which passes identically whether the arm matches an existing file or never matches at all. The docstring said "one assertion per arm, for the existing and the missing case"; it did the opposite for three of them. Same vacuity class as the dead `.githooks` arm, one level down, inside the test written to prevent it. The test now deletes each arm's file in turn and requires that arm to be reported, and all six arms are individually mutation-killed.

- **Two claims of mine were wrong and are corrected here.** The advisory-debt entry said the checker counts five backticked workflow names in that entry; it counts two, because the pattern requires the `.github/workflows/` prefix and the other three are written bare. The 199 -> 203 movement was also misattributed to this entry's own back-references when four of the six are pre-existing log text the new `scripts`/`tests` arm newly covers. `templates-generalized/` was confirmed *correct* as advisory: its three names are example filenames inside fenced YAML for a hypothetical new project, so repointing them at this repo's consolidated `ci.yml` would mislead.

- **The advisory pass had no automated runner.** `HARNESS.md` claimed the snapshot directories are "scanned and advisory on purpose — outside the scanned set a reviewer cannot tell 'checked and clean' from 'never looked at'", while nothing in CI passed `--include-completed-plans`. The claim held only for whoever typed the flag by hand. A `continue-on-error` step now runs it every build: the figure is always reported and never turns red. Pre-existing for completed plans and `CHANGELOG.md`, so not a regression — but the documentation asserted more than the pipeline delivered. Also corrected three surviving `src/`-only wordings, including the success line the checker prints on every clean run.

- **Round-2 correction: the sweep numbers published above were wrong.** Measuring the pattern across all tracked Markdown puts the figure at **20** stale references on merge-base `main`, not 15. The error came from scoping the sweep to the directories the checker could see, then reporting the result as if it were repo-wide — the two are not the same, and conflating them is precisely the defect this work set out to remove. Four of the twenty are in `SECURITY_IMPLEMENTATION_SUMMARY.md` and include `codeql.yml`, which the earlier entry did not mention at all; one more is in `plans/completed/DOCUMENTATION_STRUCTURE_AND_COMPLETENESS_PLAN.md` naming `user-docs-links.yml`. Caught by claude-opus-5 recounting the class independently rather than trusting the log.

- **`scripts/*.py` and `tests/*.py` joined the plan-exempt code-path class; two more proposals exempted.** Reviewing the closed set, opus correctly identified a higher-value gap than `.coveragerc`: 184 backticked `scripts/*.py` and 671 `tests/*.py` references exist across the docs, `AGENTS.md` instructs agents to *run* named scripts, and 5 in blocking files were stale. `SRC_PATH_PATTERN` became `CODE_PATH_PATTERN` (renamed because "src" would now be false) covering `src|scripts|tests`, and it is plan-exempt because a plan or backlog legitimately proposes a gate script or a test file it has not written. Applying it surfaced 5 stale references, and inspecting each showed only one was genuine rot — `SOURCE_LAYOUT.md` listed four slice-sync tests of which tests/core/test_slice_geometry.py does not exist (repaired). The other four were proposals: `TO_DO.md` says "Add a scripts/check_file_line_counts.py + CI step" and "Missing test coverage ... the tests/gui/test_lut_curve_editor.py suite", and `FUTURE_WORK_DETAIL_NOTES.md` describes a scripts/register_windows.py that "must be generated dynamically". Flagging those would have made the gate permanently red for text that is *correct*, so the exemption widened from plans to `is_proposal_bearing_document()`, which admits `TO_DO.md` and `FUTURE_WORK_DETAIL_NOTES.md` by the same rationale. `pyproject.toml` was deliberately left out of the closed set: two plans propose creating it, so including it would reintroduce exactly this false positive.

- **Mutation testing caught me repeating the gap I was fixing.** Opus noted that four of the five pattern arms had no test, which is why the dead `.githooks/` regex shipped. Adding an arm-coverage test was not sufficient on its own: re-running the mutations showed that dropping `scripts|tests` from `CODE_PATH_PATTERN` still left the entire suite green, because every proposal test sits in an *exempt* document and so cannot tell "the arm exists" from "the arm is absent". Fixed by adding the positive case — a descriptive doc naming a stale `scripts/` and `tests/` path must fail. All five pattern mutations are now caught, as are the `supporting/` recursion, the `TO_DO`/`FUTURE_WORK` exemption, and the snapshot advisory scope. Six new tests; 50 in the file.

- **`HARNESS.md` documentation row was malformed and never rendered.** The previous round appended its explanation *after* the row's closing pipe, creating a third cell in a two-column table with no trailing delimiter. GitHub-flavored Markdown discards cells beyond the header count, so the whole paragraph was invisible on render while `HARNESS.md` still looked correct in the diff — and the surviving cell went on claiming `dev-docs/plans/` "is excluded as historical record", untrue since `a4c04af`. Rebuilt as a single well-formed cell. Worth recording because the failure was silent: the text existed, was accurate, was reviewed by two agents, and appeared nowhere.

- **Documentation debt: advisory 216 across 304 scanned files, blocking 0.** Both counts are
  printed by the checker on every run, so they cannot drift from reality the way the hand-maintained
  figures in this log did — three times in this branch, in both directions. 304 of the 307 tracked
  Markdown files are scanned; the three exceptions are the agent-tooling directories named below.
  Largest contributors:
  73 `refactor-assessments/`, 72 completed plans, 27 `CHANGELOG.md`, 10 `bug-investigations/`,
  8 `security-assessments/`, 6 `doc-assessments/`, 5 `safety-scans/`, 4 `MAINTENANCE_LOG.md`,
  4 `SECURITY_IMPLEMENTATION_SUMMARY.md`, 1 `code-assessments/`. The figure did not move when
  sixteen further files entered the scan set, because all sixteen were clean.

- **Round-2 review (step-3.7-flash + claude-opus-5) found a dead regex, two blind spots, and one wrong claim of mine; all fixed.** The headline item is one I wrote myself and should have caught: the new `KNOWN_REPO_PATH_PATTERN` ended with `|[\w-]+\.githooks/[\w.-]+`, which requires at least one word character *before* a directory whose name begins with a dot — so `` `.githooks/pre-commit` `` could never match. The branch was dead code, and every other alternative in the set *did* match, which is exactly why it survived my own review and the first two rounds. The repo has three real hooks (`commit-msg`, `pre-commit`, `pre-push`) and a dozen docs naming them, none of them checked. Two reviewers' worth of "verified clean" reports never exercised that alternative. Also fixed: `plans/supporting/` was globbed non-recursively, so `supporting/research/` — live analysis — was invisible, and one stale `security-checks.yml` reference there is now repaired to `privacy-gates.yml`; and `safety-scans/`, `security-assessments/`, `doc-assessments/`, `refactor-assessments/` and `templates-generalized/` were outside the scanned set entirely. That last one was worse than advisory debt, because a reviewer could not distinguish "checked and clean" from "never looked at" — so they are now scanned and advisory, which is the honest middle. Four new regression tests, each mutation-verified: reinstating the broken regex, reverting the recursion, and dropping the snapshot scope each fail a distinct test. While verifying, mutation testing also showed I had added the snapshot directories to *both* the default pass and the advisory flag while the flag's help text claimed the flag was what brought them in; the redundant path is gone so code and documented contract agree. **Correction to my own prior entry in this log:** it said the 12 remaining stale references "sit in dated records". That was wrong. Several were in directories the checker never scanned, so they were invisible rather than correctly-classified history; that distinction is the whole point of the change above.

- **`MAINTENANCE_LOG.md` demotion defended on better grounds than originally claimed.** The reasoning recorded earlier was "it is a dated log, so correcting it would rewrite the past". That justification is too broad, and review correctly pushed back: the file is actively maintained (`**Last updated:**` is current), so exempting it wholesale means a *future* entry naming a nonexistent workflow would never be caught. Inspecting the two references resolved it differently. They appear inside the entry that documents the workflow consolidation, in the sentence explaining that the old backlog item "referred to `.github/workflows/grype.yml` and `.github/workflows/semgrep.yml`, which no longer exist". Those are deliberate back-references, not rot, and rewriting them would destroy the meaning of the entry. So the file stays advisory on this specific evidence rather than on a general claim about logs, and the live-entry concern remains real and is better solved by keeping new entries short and specific than by exempting the whole file.

- **Non-`src/` inline paths are now checked, including in active plans, and the dated records are classified.** Sourcery correctly noted that the plan exemption from the inline-path check left stale operational references unnoticed — with one correction: `SRC_PATH_PATTERN` only ever matched `src/...py`, so the exemption removed no coverage of `.github/workflows/*.yml`; nothing checked that class for any document. The gap was real, the causal attribution was not. Closed both ways. A new `KNOWN_REPO_PATH_PATTERN` checks inline references to a closed set of well-known repo files (`.github/workflows/*.yml`, `requirements*.txt`, `pytest.ini`, `ruff.toml`, `.coveragerc`, `.githooks/*`) and is **deliberately not plan-exempt** — unlike a module, a workflow or requirements file is never something a plan proposes to create, so this class is safe to enforce in the plan tree. A closed prefix set rather than "any path-looking token", which would false-positive on prose. That immediately surfaced 15 stale workflow references; the 3 in living documents were fixed (`SECURITY_TOOLS_CLI_GUIDE.md` ×2, `PRIVACY_PHI_PII_LEAKAGE_HARDENING_PLAN.md` ×1, all pointing at the post-consolidation `ci.yml` / `privacy-gates.yml`), and the remaining references sit outside the set the checker scanned, not in dated records - see the correction below. To keep the gate meaningful, `MAINTENANCE_LOG.md` and `SECURITY_IMPLEMENTATION_SUMMARY.md` (dated 2026-03-22, marked COMPLETE) join `CHANGELOG.md` as `HISTORICAL_RECORD_FILES` — their rot is advisory, because "fixing" a dated entry that names `grype.yml` would be rewriting the past. Making them excluded also exposed that `--include-completed-plans` must re-add every historical record, not just completed plans and `CHANGELOG.md`; it did not, so the flag briefly claimed coverage it did not have — the same shape of defect it was introduced to catch. Four new tests pin all of it, including that a plan may still propose a module while a plan naming a missing workflow still blocks.

- **Semgrep is now enforced by the `KGRuleset1` `code_scanning` rule (repository setting).** The ruleset enforced code scanning for **CodeQL only** (`code_scanning_tools: [{tool: CodeQL, ...}]`), so Semgrep gated merges solely by the required status check's exit code. `Semgrep OSS` is now a second entry with `alerts_threshold: "errors"` and `security_alerts_threshold: "high_or_higher"`, mirroring CodeQL. Applied with `PUT /repos/kgrizz-git/DICOMViewerV3/rulesets/19152096` and verified by diffing the full before/after payloads: `name`, `target`, `enforcement`, `conditions`, `bypass_actors`, the rule count (7), and all six other rules' parameters are byte-identical; only `code_scanning` changed. `PUT` replaces the whole ruleset, so that diff is the safety check.

  **On the thresholds.** Measured against Semgrep's own SARIF for CI's four rulesets: **0 of 729 rules carry `security-severity`**, while all 729 carry a `CWE-NNN: …` tag and a bare `security` tag. GitHub derives code-scanning *alert severity* from `security-severity`, which Semgrep OSS does not emit, so `alerts_threshold: "errors"` is set and covers its 233 error-level rules (double-free, XXE, SQLi, weak RNG, dockerfile-user, …); `security_alerts_threshold: "high_or_higher"` is retained to mirror CodeQL in case Semgrep starts emitting `security-severity`. `"high_or_higher"` is **forward cover** for a future Semgrep that emits `security-severity`, not a spare that makes `alerts_threshold` redundant: it compares against a value Semgrep does not emit, and it is set to `high_or_higher` rather than `errors`, so the two are not interchangeable. `alerts_threshold` is therefore the **only** entry that can plausibly match a Semgrep alert today, and dropping it would remove all Semgrep enforcement. This was later confirmed against GitHub's SARIF documentation, which states a result is treated as a *security* result only when its rule **includes** a `security-severity` value — so the `security` and CWE tags Semgrep emits do not change the outcome. `HARNESS.md` states this explicitly.


- **Link-checking policy split, and 84 broken links in active plans repaired.** `check_user_docs_links.py` had excluded the whole `dev-docs/plans/` tree as historical record, which meant archiving a plan was a silent way to break its own links (the coverage-boost archive in PR #170 broke ten that way, caught by CodeRabbit rather than by any gate). The tree is now split by status: **`plans/*.md` and `plans/supporting/*.md` are checked** (active work documents — a broken link misleads whoever implements them), while **`plans/completed/` and `CHANGELOG.md` stay excluded** (a completed plan naming a since-renamed file is an accurate record, not rot). Repaired 84 broken relative links across 16 active plans, mechanical re-rooting plus five that needed judgement: three workflow files that no longer exist (`security-checks.yml` / `semgrep.yml` / `grype.yml`, consolidated into `ci.yml` — the CI/CD plan's whole inventory table was stale and now carries a dated note), one module moved `core/` to `gui/`, and one directory link that lost a level. Blocking set went 0 → 84 → 0, and advisory mode reports historical rot without failing; see the round-2 entry for the current per-directory breakdown.

- **Plans are exempt from the inline `src/...py` existence check, deliberately.** Bringing the plan tree into scope surfaced 183 errors, of which 99 were backticked `src/...py` paths. Of the 33 *distinct* missing paths, 16 are genuine rot (modules moved by the `core/` to `gui/` split) and **17 exist nowhere because a plan is proposing them** ("add `<a module that does not exist yet>`"). Naming it here without backticks is deliberate: quoting a proposed path in backticks inside a non-plan document trips this very check, which is a fair demonstration of how easy the false positive is to hit. The inline check asserts a path names a file that exists *now* — true of descriptive docs, false of a plan's "files to create", as the checker's own contract notes. Gating on it would mean a permanently red build for a reason no edit can fix, so plans get relative-**link** checking only. The check is unchanged for every other document; a new test pins that it still rejects a stale module path outside `dev-docs/plans/`. The 16 stale refs remain as rot and are not gated.

- **Semgrep findings now fail the required check.** `semgrep scan` exits `0` with findings unless `--error` is passed, and it was not — so **Semgrep Security Audit going green proved only that the scan ran**, not that the code was clean. Measured the baseline first, on `main`, with CI's exact four rulesets (`p/security-audit`, `p/owasp-top-ten`, `p/secrets`, `p/python`): **0 findings, 7 non-fatal parser/rule warnings**, and the same run with `--error` exits 0. Adding `--error` is therefore a no-op on today's tree and turns red only on a real regression. The "Comment on PR with results" step gained `always()` in the same change, because `--error` alone would skip the comment exactly when there is something to report. Also corrected the `HARNESS.md` claim added in PR #170 that the scan "still fails on findings" — it did not, and that claim was the reason this looked like a non-issue.

- **The `KGRuleset1` ruleset enforces `code_scanning` for CodeQL only.** Read from the rulesets API, not assumed: `code_scanning_tools: [{tool: CodeQL, alerts_threshold: errors, security_alerts_threshold: high_or_higher}]`. Semgrep is absent, so it now gates merges by exit code via the required status check rather than by Security-tab alert severity. Adding it is a repository-settings mutation, invisible in the diff, so it is tracked as a follow-up rather than bundled into a code change. The same read also corrected an earlier overstatement: fork PRs are not a realistic untrusted-input path here, since every PR in the repository's history is from a collaborator or a bot (`kgrizz-git`, `dependabot[bot]`, `cursor[bot]`).

- **The PHI artifact gate false-positives on common English words.** A CI comment containing a 5-letter colour word was blocked as `patient-name-in-content`: `PATIENT_NAME_TOKENS` in `scripts/privacy_checks/names.py` is name-derived and includes several ordinary colour words (4 of 9 probed). The comment was reworded rather than the gate weakened — the gate was right to stop, and reword is the correct response when the prose is genuinely ambiguous. Recorded as a follow-up to narrow the rule to name-like context, because the correct response is not always available: a variable or product name that happens to be a name cannot be reworded.

## 2026-09-30

- **Grype and Semgrep SARIF uploads are blocking again:** The repository is now **public** and GitHub Code Scanning is receiving results, so the `continue-on-error: true` that the `semgrep` and `grype` jobs carried while the repository was private is removed from both upload steps in `ci.yml`. CodeQL never had the flag. Verified before the change: on `main` run `36791738332` both `Upload SARIF results to GitHub Security` and `Upload Grype SARIF to GitHub Security` concluded `success`, and the Security tab holds five Semgrep OSS alerts on `main` (all `fixed`). Grype showing no alerts is the expected clean state rather than evidence of a failed upload — `fail-build: false` with `severity-cutoff: high` against a `pip-audit`-gated dependency set. Note the distinction this restores: the **uploads** are now blocking, but the **scans** were already non-blocking on findings and remain so — `semgrep scan` runs without `--error` and exits 0 with findings (verified on semgrep 1.177.0), so the required check signals "the scan ran", not "the scan found nothing". Whether that should change is a separate policy decision now tracked in [`TO_DO.md`](TO_DO.md#maintenance), not part of this item, which was scoped to the uploads. The flag existed to stop a broken upload failing the build while Code Scanning could not accept SARIF; that condition is gone, and a failing upload now means the Security tab has silently stopped receiving results for that scanner — a state that reads exactly like "no findings." `HARNESS.md` gained a Code scanning section saying so explicitly. **Correction to the closed backlog item:** it referred to `.github/workflows/grype.yml` and `.github/workflows/semgrep.yml`, which no longer exist — both scanners were consolidated into the `ci.yml` `grype` and `semgrep` jobs, so the edit landed there.

- **`main.py` mixin delegation safety net (`tests/test_main_mixin_delegation.py`):** The extracted facade mixins are almost entirely one-line Qt-signal seams, so their handler modules being well tested left the *wiring* uncovered — a rewired or argument-dropping seam failed silently. 275 tests pin every forwarding method to `(self, *args, **kwargs)`, pin collaborator forwards to their exact arguments and return values, and characterize the compound bodies (per-pane manager creation, slice-sync group colors, the navigation-slider state machine, fusion cache reset, window-slot thumbnails, MPR detached sessions, tag edit/undo/redo fan-out). Nine mixin classes across all five `main_app_*.py` modules are in the net. Two guards keep it from rotting: a route test fails if a mixin method has no route into a case table, and an AST check fails if a single-call forward is parked in the compound allow-list instead of a table (both verified by mutation). Effect on the previously omitted set: `main_app_display_settings` 58%→100%, `main_app_ui_and_files` 47%→98%, `main_app_tag_roi` 35%→95%, `main_app_subwindow_management` 35%→98.8%, `main_app_initialization` 76%→76.5% (in the net, but its `_init_*` bodies construct the app and stay uncovered), and the un-omitted project total 81.61%→**~82.3%** (three parallel runs measured 82.27-82.30%; xdist distribution shifts it a few hundredths, so it is quoted to one decimal), above the **82.16%** measured with the omits in place.

- **Test coverage boost closed out and plan archived:** The tests-only `test/coverage-boost` branch merged as PR #43 (2026-08-04) but the plan was left "Active" with a pending re-measurement that never ran. Re-measured on `main` (`3b91e21`, before this branch's own tests): **7001 passed, 15 skipped in 34.5 s at 82.12%** with the repo `.coveragerc` omits, and **81.61% with the omits removed entirely** (`src/main.py` plus all five `src/main_app_*.py` mixins measured: 1079 statements, 455 missed). Six of the seven Phase 5 "hard GUI" modules cleared their starting point by a wide margin — `image_viewer_input` 16%→84%, `qa_app_facade` 16%→85%, `series_navigator` 26%→84%, `annotation_paste_handler` 24%→75%, `main_window` 56%→72%, `image_viewer_view` 40%→92% — with **no `src/` extraction**, so the plan's premise that these needed a refactor branch was wrong. The seventh **regressed**: `mpr_controller` 61%→56%, whose sink is VTK/dialog reslice plumbing; that follow-up belongs with the MPR work. Plan archived under `plans/completed/`; the surviving `.coveragerc` omit lift and the sub-50% straggler modules are tracked in [`TO_DO.md`](TO_DO.md#static-analysis). Local Sonar was **not** re-run for the archived figures (needs `SONAR_TOKEN` and the Community Build service), so the plan's last Sonar-side figures (56.6/60.5/44.7 at baseline, 64.0/68.5/50.3 after Phase 5) remain the final Sonar numbers; the pytest-cov percentages above are the current truth.

- **Local SonarQube provisional findings archive:** The existing scan token can read issues but receives HTTP 403 from analysis history. The reporter now uses a matching ignored local submission record only for that denial, labels the JSON/Markdown/console output provisional, and retains a null server revision so historical comparisons cannot mistake submission for verified processing. Other API errors remain blocking.

- **Local SonarQube hook freshness:** Pre-commit now advises a new scan and issue review after more than five commits without one. Pre-push blocks ref updates unless the last local scan matches each pushed ref-tip commit exactly; remote ref deletion is exempt. This requires a local SonarQube service and token for pushes. The 14-day analysis-age and weekly server/scanner update checks remain advisory.

- **SonarCloud reliability follow-up after PR #168:** The `main` quality gate reported `pythonbugs:S2583` on the finite-measurement projection's integer type check. Handle integral values before real-valued finite checks, retaining integer count cells and blanking non-finite floating-point cells. A focused regression test covers both paths.

## 2026-09-29

- **ACR QA headline export contract:** One Qt-free projection now drives the CT/MRI CSV and XLSX Summary order, with finite numeric measurement cells, failed-run blanks, retained full detail, and formula-neutralized audit strings. The CT runner harvests MTF@50% directly from the live analyzer, records pylinac extrapolation warnings, and exports both pylinac's median-based CNR and a distinct viewer mean-based CNR with their ROI inputs. The MRI runner checks the serialized low-contrast score against the per-slice scores and flags extrapolated row/column MTF@50% values in both single and batch runs. The additive curated CT metrics retain JSON schema 1.3. The nuclear CSV ordering is class-specific and retains all result keys. The implementation plan is archived under `plans/completed/`.

- **Isolated Semgrep from the app dependency audit:** PR #167's `pip-audit (app dependencies)` check resolved Semgrep's `PyJWT ~=2.13.0` constraint to vulnerable PyJWT 2.13.0 (`CVE-2026-102274`; fixed in 2.14.0). Removed Semgrep and its scanner-only `h11` floor from `requirements-dev.txt`; local Semgrep scans use an isolated uv tool environment, while the existing CI Semgrep job installs it separately. The application audit still covers the app, development, and build requirement files without adding a vulnerability exception.

## 2026-09-28

- **PR #161 SonarCloud reliability follow-up:** Addressed two new Python `S1244` issues in the LUT chord-distance and gamma-transfer paths while preserving their exact boundary behavior. Added a near-one gamma regression test. Investigation: [`SONARCLOUD_PR161_LUT_RELIABILITY_FAILURE.md`](investigations/SONARCLOUD_PR161_LUT_RELIABILITY_FAILURE.md).

## 2026-09-27

- **GitHub Actions patch pins (release, CodeQL, Grype):** `build.yml` pins `softprops/action-gh-release` to v3.0.3. `ci.yml` pins `github/codeql-action` to v4.38.2 and `anchore/scan-action` to v7.4.2. SonarQube and TruffleHog pins stay put; Dependabot PR #131 grouped those scanner bumps with these and failed the secret scan on an unverified SonarCloud result.
- **Scanner pins:** `ci.yml` pins `sonarqube-scan-action` to v8.2.2 and the harness allowlist matches that commit. `privacy-gates.yml` pins TruffleHog to v3.97.9 in both the action SHA and the `version` input. The v8.2.1 pin from #131 is not used: its commit message put a compare URL next to the word sonar, which is what the secret scan flagged.

## 2026-09-24

- **MONOCHROME1 MPR/projection backlog closeout:** The implementation plan is archived under `plans/completed/`; its detailed manual verification remains in [`TO_DO.md`](TO_DO.md#manual-smoke-checks), while the stale duplicate Next-up implementation entry was removed. The queue now promotes the P1 LUT/colormaps plan and retains the separate stored-value MIP/MinIP semantics follow-up under Bugs / Correctness. No new user documentation or tests were needed; the existing focused polarity tests and changelog entry cover the shipped implementation.

## 2026-09-14

- **Offline docs bundle wired into release builds (PR #147):** `build.yml`
  installs the `requirements-dev.txt` zensical pin, runs
  `scripts/build_offline_docs.py` before PyInstaller, and verifies
  `resources/help/docs/index.html` in the frozen payload on all three
  platforms; `BUILDING_EXECUTABLES.md` documents the automated behavior
  (manual steps now local-build only). Closes the TO_DO Next-up slot 3
  installer/release integration item. Reviews: APPROVE from Kilo
  stepfun 3.7 flash (free), Cursor Composer 2.5, and Devin SWE-1.6 Slow
  (all read-only, no blocking findings).

- **Documentation audit slice 2a cleared:** manual UI pass over DOC-01, 06, 07,
  08, 09, 10, 18, 19 found no corrections; inventory rows marked Assessed,
  TRIAGE-038 closed. Lifts the C2 contingency — the offline doc bundle may now
  ship. Remaining audit tail: DOC-11 per-action Help check (TRIAGE-037),
  CHANGELOG compare links (TRIAGE-039).

## 2026-09-13

- **User-docs platform plan archived (A+B+C0+CZ+C2):** adopted Zensical
  (contingent — bundled-site distribution gated on audit slice 2a), CI blocks
  on `zensical build --strict`, shipped the offline-bundle staging script +
  local-first Help fallback + launcher docs option. Plan moved to
  `plans/completed/`; TO_DO slot 3 now tracks slice 2a (TRIAGE-038), the
  remaining distribution gate. PRs #137 (CZ pilot) and #138 (C2 + integration).

## 2026-09-11

- **Docs-impact sync harness (Phase B):** Added `scripts/check_docs_impact.py`
  with unit tests, advisory CI step on the user-docs-links job
  (`fetch-depth: 0`, `GITHUB_PR_BODY`, `--with-feature-coverage`,
  `continue-on-error`), HARNESS/README/PR-template guidance, and parent-plan
  enforcement-gap checkboxes closed for docs-impact + feature-coverage
  surfacing. Escape hatch: `docs-impact: not needed — <reason>`. Review follow-up:
  PR `base.sha` diffs + merge-base SKIP (fork-safe), default-branch detection,
  multi-word waiver, no feature-coverage stderr merge, extra tests.

## 2026-09-07

- **Dependency audit split into blocking and advisory jobs:** `pip-audit`
  became two CI jobs — a blocking application audit and an advisory PHI-tooling
  audit — because the PHI tooling resolves a git-URL dependency and had been
  failing for non-security reasons under a check named "pip-audit (dependency
  CVEs)". Four of five `--ignore-vuln` suppressions were confirmed stale and
  removed.

- **Qt test watchdog timers leak on the failure path:** Three test helpers armed
  a five-second `QTimer` deadline and returned without stopping it. External
  review (agy gemini-3.8-flash-high) correctly challenged the original diagnosis
  here, and the corrected behaviour was then confirmed by experiment. On the
  passing path there is no leak: the unparented timer is destroyed when the
  helper returns, and `~QObject` stops it. The leak is real only when the helper
  raises — pytest retains the traceback, which retains the frame, which keeps
  the timer armed. It can then fire `qapp.exit()` into an unrelated test, since
  the `qapp` fixture is session-scoped, or call `quit()` on the local
  `QEventLoop` that `core/test_loader_worker.py` has already dropped. All three
  helpers now stop the timer and disconnect in a `finally`, wrapped in
  `contextlib.suppress` so cleanup cannot mask the assertion that triggered it.

  This was found while chasing an intermittent CI crash (`[gw2] node down: Not
  properly terminated` in `tests/test_index_folder_thread.py`, three times in
  two days, never reproducible locally). **It does not explain that crash**: the
  crashing test passes, and no test failed ahead of it in that run, so the
  frame-retention path was never taken. The crash cause is still unknown. If it
  recurs, do not treat the timer work as having ruled anything out.

## 2026-09-05

- **Documentation Phase 1 (first-slice scope) complete:** Accuracy assessment
  `doc-assessments/doc-assessment-2026-09-05-111057.md`, TRIAGE-001–036
  dispositions with High remediation, DOC-03 Quick Start canonical decision,
  Muse Swap UI accuracy fixes, and high-risk docstring corrections. Plan
  `DOCUMENTATION_WORKFLOW_AND_FRESHNESS_PLAN.md` advances to Phase 2 freshness
  controls. Ongoing product-doc completeness remains P1 in `TO_DO.md`.

## 2026-09-03

- **Local SonarQube findings archive:** `scripts/report_local_sonarqube_issues.py`
  now defaults to writing timestamped safe-subset JSON dumps (and
  `latest.json`) under ignored `tmp/sonarqube-findings/` for trend monitoring;
  `--no-dump` and optional Markdown `--output` remain available. Docs and
  focused tests updated.

## 2026-09-02

- **Legacy DICOM export hardening:** Disabled standalone `ExportManager`
  `anonymize=True` behavior rather than permitting its limited base
  transformation to write output. Added wholly synthetic serialized normal
  deep-export and fail-closed regressions. This is metadata-behavior coverage,
  not a DICOM-profile, IOD-validity, or legal/privacy conclusion. See the
  [legacy export hardening plan](plans/supporting/LEGACY_DICOM_EXPORT_HARDENING_PLAN.md).

## 2026-09-01

- **De-identification plan reset:** Reordered the reassessment plan around the
  completed, proportionate metadata-de-identification safeguards and moved the
  unresolved PS3.3/IOD and broad PS3.15 profile-conformance work into an
  explicitly opt-in formal track. The active backlog now retains only a change
  trigger: new or materially changed DICOM export behavior must update the
  path inventory, scoped limitation wording, and wholly synthetic serialized
  output evidence before it ships.

- **Practical DICOM metadata-de-identification regression hardening:** Added
  wholly synthetic write/read coverage for nested identifiers, private
  attributes, UID references, group `0004`, free text, and File Meta; extended
  the existing on-disk MPR case to verify that its remapped source-series
  reference is consistent across the derived output. The assertions describe
  observed metadata transformations only, not IOD validity, DICOM-profile
  coverage, or a legal/privacy result. The scoped warnings and
  review-before-sharing guidance were rechecked.

- **PS3.15 action-resolution method:** Added the evidence schema and
  Type/condition/option decision procedure required before assessing an
  individual Table E.1-1 action. It deliberately records no resolved rows or
  formal IOD scope; current transformation behavior remains separate from
  future expected-action and serialized-output evidence.

- **PS3.15 primary-source review record:** Documented two independent checks of
  the source-derived Table E.1-1 inventory: the retained retrieval and a
  separately retrieved snapshot both reproduced its 15-column header, 656 rows,
  and complete requirements array. See the
  [review record](plans/supporting/PS315_E1_PRIMARY_SOURCE_REVIEWS.md). This
  closes an evidence gate only; compound action resolution, IOD validation, and
  any profile or legal/privacy claim remain out of scope.

- **PS3.16 CID 7050 inventory:** Added a reproducible, 13-row inventory from
  the retrieved NEMA PS3.16 2026c CID 7050 page. It records the context-group
  metadata, source fingerprint, retrieval metadata, and unavailable
  edition-archive URL status; the raw source remains ignored. This records
  code values and meanings for later assessment only, without asserting that
  the application implements a DICOM profile or option.

- **DICOM output-scope baseline:** Recorded the user-reachable DICOM writer
  surface before attempting Table E.1-1 action resolution. The ordinary and
  dedicated export paths re-serialize source datasets rather than claiming a
  finite preserved-IOD set; MPR currently emits CT Image Storage, MR Image
  Storage, or Secondary Capture (with modality `OT`) according to its
  source-modality branch. See the
  [output-scope baseline](plans/supporting/DICOM_OUTPUT_SCOPE_BASELINE.md).
  This is a factual inventory and a boundary for later PS3.3 Type/condition work,
  not an IOD-validity or profile-conformance claim.

## 2026-08-31

- **PS3.15 Table E.1-1 inventory bootstrap:** Added a reproducible extractor
  and a 656-row, machine-readable inventory sourced from the retrieved NEMA
  PS3.15 2026c Annex E page. The inventory records byte/source and requirements
  digests, retrieval metadata, and the unavailable edition-archive URL status;
  the raw standards artifact remains ignored. This is evidence infrastructure,
  not a DICOM-profile or legal-compliance claim. The active reassessment plan
  now records the sole-maintainer/no-legal-claim policy and the remaining
  independent-source-review and IOD/action-resolution gates.

## 2026-08-30

- **De-id Type-2 / VR conformance:** The shared group-0010 anonymizer now
  blanks Patient Name, Patient ID, Birth Date, and Sex rather than assigning a
  generic text dummy. Issuer of Patient ID and other non-Type-2 patient
  attributes are removed; focused base/deep anonymizer regressions cover the
  PS3.15 action-Z/action-X split.

- **Post-merge quality-governance closeout:** The first protected-branch CI run
  after the Quality Gate change completed successfully, including the waited
  SonarQube Cloud result. The local and CI complexity ratchet now block CCN
  above 15 through the same canonical checker; 80 existing CCN 16–20 functions
  received narrow current-ceiling grandfather entries, while new or regressed
  functions do not. Archived the completed [closeout plan](plans/completed/POST_MERGE_QUALITY_GOVERNANCE_CLOSEOUT_PLAN.md).
- **Protected-branch SonarQube Quality Gate:** The privacy-gated `sonarqube`
  job now waits up to 600 seconds for its Cloud Quality Gate and fails when it
  is red. Analysis remains limited to `src/` after `main`/`develop` pushes;
  this adds post-push visibility only and does not enable PR analysis.
- **Pylinac ACR plan closeout:** PRs #97 and #98 merged to `main`; archived the completed [full-metrics export and MRI batch plan](plans/completed/PYLINAC_ACR_FULL_METRICS_EXPORT_AND_MRI_BATCH_PLAN.md), removed stale “two PRs remaining” backlog claims, and carried its optional local CT/MRI export verification into `TO_DO.md` Manual Smoke Checks.

## 2026-08-29

- **P0-GATE signed:** Reviewer locked OQ-1–OQ-10 for v1 (two-band wide CSV; no CT SNR; OQ-5/OQ-8 revisit-if-wrong). CT DICOM `SliceThickness` harvest is a P2 TO_DO, not v1 Summary.
- **ACR golden `results_data` dumps:** Committed redacted CT/MRI JSON under `tests/fixtures/qa/` from `deid-phantoms/` (R0-1/R0-2/R0-9). `test_pylinac_results_data_spike.py` covers dump hygiene and G2 family keys (P0-T1, P1-F4). Spikes construct analyzers from the folder path and retry 0/1/2 mm scan extent.
- **R6-2 T1 SNR compare recorded:** Manual vs viewer numbers for tracked `deid-phantoms/mr/series-005` live in `ACR_PHANTOM_QA_METRICS_AND_PYLINAC_GAPS.md` (~7% SNR gap after ROI redo; COL → Left/Right).
- **MRI SNR ghost-free pair mapping:** COL (vertical PE) → noise Left/Right; ROW (horizontal PE) → noise Top/Bottom. Previous mapping was inverted. Missing-tag fallback remains ROW → Top/Bottom; a warning fires when the selected pair is the noisier of the two.
- **Reviewed ACR phantom DICOM admitted:** `sample-phantom-data-committed/deid-phantoms/` (70 PS3.15 Standard-share instances) after human pixel review 2026-08-29; exact-path gitignore allowlist and SHA-256 manifest entries.
- **Artifact gate dummy ``ANONYMIZED``:** `check_no_phi_artifacts.py` treats an identifier whose entire value is exactly ``ANONYMIZED`` as the de-id placeholder (not a populated name/ID). TO_DO tracks a follow-up to blank Type-2 / VR-legal CS instead of stuffing that dummy into Patient's Sex.
- **Pylinac ACR dump redaction (site keys):** Spike `results_data` dumps now omit institution/address/station (and other `SENSITIVE_DICOM_FIELDS`) in addition to absolute paths; spike consoles no longer print folder or dump destinations. Local phantoms are documented only as repo-relative `sample-DICOM-gitignored/CT-phantoms/` and `…/MR-phantoms/`. Tracked DICOM fixtures, if ever added, go through **De-identify & Export DICOM (PS3.15)** first.
- **Hy3 review nits (Phase 6):** Analysis profile `echo_number` is stamped only after auto-highest resolution; MRI spike uses the same auto-highest echo as the runner; SNR harvest failure emits a result warning. Standard-share de-id now strips Performed Station Name / AE Title.
- **Pylinac ACR full-metrics export + MRI batch — Phases 1–5 complete (docs/strings):** Closed the documentation and in-app-string slice of [PYLINAC_ACR_FULL_METRICS_EXPORT_AND_MRI_BATCH_PLAN.md](plans/completed/PYLINAC_ACR_FULL_METRICS_EXPORT_AND_MRI_BATCH_PLAN.md). **P5-D1** user-docs: `USER_GUIDE_QA_PYLINAC.md` now has a dedicated `### ACR MRI batch` section (was a paragraph under `### ACR CT`); single-run CSV/XLSX documented as full flatten (Summary vs Detail); **Embed module images in XLSX** option documented (default on, PDF parity, uncheck skips Images sheet); JSON still carries full `raw_pylinac` (no `metrics_flat`); compare mode unchanged. Hub `USER_GUIDE.md` bullet updated; `CONFIGURATION.md` ACR/pylinac row expanded with the embed-toggle description. **P5-D2** dev-docs: `PYLINAC_INTEGRATION_OVERVIEW.md` ACR CT CNR/batch/XLSX row updated to document canonical flatten (`qa_result_flatten.py`, metrics-overlay-wins, path denylist), wide batch CSV vs single-run metric/value, XLSX Summary/Detail/Images + embed toggle, `ACRMBatchResult` + `QAMRIBatchWorker` (not compare-mode `MRIBatchResult`), MRI batch menu + export; stale "batch for other modalities remain future work" corrected to "shipped for ACR CT and ACR MRI"; Phase 6 SNR was then unshipped. Plan appendix P5-D1/D2/D3/D4 marked `[x]` with honest landed notes; plan status header updated to "Phases 1–5 shipped; Phase 6 (viewer-computed MRI SNR) still open". **P5-D3** in-app strings: audited against the plan's **Documentation updates** table — all strings already landed from P3/P4; **zero Python changed**. **P5-D4** CHANGELOG: existing Unreleased **Added** (minor) + **Fixed** P2-X4 (patch) already cover the ship; no new entry needed. **P5-D5** partial: link checker OK; plan remained active while Phase 6 was open; `TO_DO.md` Next-up retargeted to MRI SNR. Phase 6 later shipped and the plan was archived on 2026-08-30.

## 2026-08-28

- **Privacy hardening plan disposition:** Marked G6 closed (**2026-07-13**
  snapshot root on `origin/main`; development from **2026-07-14** on this
  lineage). PRIV-V1–V3 satisfied by routine CI/hooks; demoted Phase 8 tail to
  P2 optional. Review is maintainer + agents only.
- **Backlog — Manual Smoke Checks section:** Added a dedicated [`TO_DO.md`](TO_DO.md)
  section for human verification after merged implementation work, with workflow
  guidance, a single **Next up** pointer, and a rule that slot 1 stays manual
  smokes while any remain open. Consolidated volume-render, post-load first-paint,
  and W/L preset smokes; removed duplicate 3D sub-bullets and closed the
  refactor-extraction smoke block (all confirmed 2026-06).
- **Pylinac ACR export slice plan:** Added
  [`PYLINAC_ACR_FULL_METRICS_EXPORT_AND_MRI_BATCH_PLAN.md`](plans/completed/PYLINAC_ACR_FULL_METRICS_EXPORT_AND_MRI_BATCH_PLAN.md)
  (full metrics CSV/XLSX, batch CT CSV, multi-series MRI batch); linked from
  `TO_DO.md` Next up.
- **pytest-xdist parallelization — closed:** Fifteen consecutive green CI runs on
  `main` (PRs #79–#92, 2026-08-23 through 2026-08-28) with `-n auto` and the
  80% coverage floor. Archived
  [`TEST_SUITE_PARALLELIZATION_PLAN.md`](plans/completed/TEST_SUITE_PARALLELIZATION_PLAN.md)
  and removed the long Maintenance follow-up from `TO_DO.md`. Optional future
  runtime work stays under [CI test runtime and coverage integrity](plans/CI_TEST_RUNTIME_AND_COVERAGE_INTEGRITY_PLAN.md).

## 2026-08-26

- **3D volume fallback and memory hardening:** Replaced the blank-frame
  boolean with a transfer-function/occupancy-aware three-way outcome, keeping
  legitimately blank CT Bone views on GPU while retaining real CPU fallback.
  Expected-blank probes are transfer-function-dirty rather than reading back
  the framebuffer every render. Eliminated calibration and VTK deep copies,
  retained the shallow VTK NumPy backing safely, and added a pre-allocation
  uniform downsampling guard based on available RAM (20%, capped at 2.5 GiB).
  It preserves patient-space geometry and visibly reports its factor. Synthetic
  512×512×800 measurement with smoothing: 1438 MiB peak RSS (baseline
  3274–3276 MiB). The focused 68-test suite and the serial non-native pytest
  scope both passed (the latter exited 0). A basic native-macOS 3D-view smoke
  was user-confirmed; Windows/Parallels GPU-fallback checks remain in
  [`TO_DO.md`](TO_DO.md) → **Manual Smoke Checks** (plan archived to
  [`completed/VOLUME_RENDER_FALLBACK_AND_MEMORY_HARDENING_PLAN.md`](plans/completed/VOLUME_RENDER_FALLBACK_AND_MEMORY_HARDENING_PLAN.md)).

## 2026-08-25

- **README feature gallery + approved-media update:** Expanded root `README.md`
  Highlights and added a constrained-width gallery (ROI/MPR hero, 3D,
  annotation customization, histogram, tag editor, tag export, automated QA
  menu). Resized PNGs under `resources/readme-screenshots/` and refreshed their
  SHA-256 pins in `security/approved-media-sha256.json`. Fusion and slab/MIP
  screenshot follow-up tracked in `TO_DO.md`.

## 2026-08-24

- **Approved-media manifest hardening:** The artifact gate now validates the
  complete approved-media schema before exempting it from generic content
  scanning: object root, allowed top-level fields, exact purpose, file and
  image-tree paths, SHA-256 digests, and media-entry keys. Malformed manifests
  fail closed without crashing; regression tests cover PHI-like content in
  unknown fields and nested image-tree entries.

- **First-run visual defaults and README showcase:** New installations now use
  larger overlay/annotation text, medium overlay weight, violet accent,
  visible red scale markers and direction labels, and compact icon-plus-label
  toolbar buttons. Stored preferences continue to win without a config-file
  rewrite. The main splitter has an explicit 8 px Qt hit target while keeping
  a 1 px rest-state hairline; the labelled toolbar has a 1348 px uncompressed
  Qt size hint and remains one row at the 1280 px target, protected by a Qt
  regression test. The README now shows two human-approved synthetic-demo
  workflows; their final PNG hashes are pinned in the approved-media manifest.
  The artifact gate now avoids generic text scanning of arbitrary manifest
  hashes while retaining its structured path-and-digest validation, fixing a
  pre-existing false positive on a previously approved media filename.

- **pytest CI hang fixed:** Two manually cancelled PR #82 `pytest` attempts reached 98–99% and then made no progress for 32–40 minutes. Debug logs placed `test_main_privacy_lifecycle.py::test_main_installs_privacy_boundary_before_application_construction` on the same xdist worker 85 seconds before `test_main_window_fullscreen.py::test_fullscreen_chrome_hide_and_restore_splitter` stalled. The former deliberately calls `main()`, which installs the process-global `sys.excepthook`, but did not restore it. A later Qt timer exception during scoped-widget cleanup was consequently routed to `main.exception_hook`; its modal `QMessageBox.critical()` cannot be dismissed in an offscreen worker and nested its event loop indefinitely. The test now scopes and verifies restoration of `sys.excepthook`. The exact CI-style native macOS command (`QT_QPA_PLATFORM=offscreen`, `-n 4`, coverage XML, 80% floor) completed in 54.53s: 6365 passed, 15 skipped, 81.88% coverage. Await the replacement GitHub run before closing the active xdist follow-up.

## 2026-08-23

- **Modeless dialog lifetime:** The Structured Report browser is modeless and uncached, so without `WA_DeleteOnClose` the Qt parent kept every browser alive after the user closed it — one leaked per SR opened, for the life of the session. Fixed in `dialog_coordinator.open_structured_report_browser`, with a regression test that uses a real `QDialog` subclass (a mock would accept `setAttribute` and prove nothing).
- **Correction to the 2026-08-23 dialog-accumulation claim:** the same report also asserted that the ~13 **modal** `dialog.exec()` dialogs leak, citing "20 live `OverlaySettingsDialog` children, +24 MB after 20 opens". That measurement was wrong: the probe constructed and dropped dialogs without ever showing or closing them, which is not the application's path. Exercised through `DialogCoordinator` with a real `exec()` that is then dismissed, the census stays empty — modal dialogs do **not** accumulate. No change was made to those call sites.
- **Qt widget lifetime in tests:** Test suite leaked ~30 top-level widgets per `DICOMViewerApp()` and ~22 per direct `MainWindow(...)`, reaching 902 live windows / 633 MB across 8 modules. Root cause of the intermittent CI `worker 'gwN' crashed` flake. Added `tests/qt_widget_scope.py`; full suite `-n auto` dropped 25-37s to 15.6s.
- **Completed the direct-`MainWindow` cleanup sweep:** Added the existing scoped Qt cleanup fixture to the four remaining real-`MainWindow` test modules (`test_main_window_recent_files.py`, `test_main_window_overlay_options.py`, `test_main_window_toast.py`, and `gui/test_slider_menu_grouping.py`), covering all 25 direct constructions. `widget_scope()` now retains pre-scope widget wrappers so Python cannot reuse an old wrapper's identity for a new widget, and it also covers the parentless QWidget test doubles in `test_pylinac_nuclear_e2e.py` and `gui/test_main_window_layout_helper.py`. The combined 63-test set passed under the crash-prone `-n 2` configuration. A full `-n 2` run then stopped at a VTK native crash: `tests/gui/test_volume_interactor_bridge.py` segfaulted serially in isolation at `vtkGenericRenderWindowInteractor.Initialize()` before its first surface-level assertion. Focused reproduction resolved it as a sandbox limitation: the macOS VTK Cocoa window cannot create an OpenGL context there (no usable EGL/OSMesa fallback), including in standalone VTK without pytest or Qt. With native macOS graphics access, the bridge module passed three times each at `-n 0`, `-n 1`, and `-n 2`; the 58-test real-VTK GUI batch also passed at `-n 0` and `-n 2`. It is independent of the Qt-lifetime sweep and xdist; run real VTK rendering tests outside the sandbox or on a Linux EGL/OSMesa-capable runner.

## 2026-08-22

- **UI-triggered releases — Step 0 evidence (macOS slim flag saves 0 MB; D1 chosen).**
  Recorded for `dev-docs/plans/completed/UI_TRIGGERED_RELEASES_PLAN.md` Step 0. Same-commit
  local A/B on macOS (arm64): standard `PYINSTALLER_MACOS_SLIM` unset vs `=1`
  (`tmp/build_test.sh`, gitignored). `du -sk` measured **1,178,268 KB for both**
  `DICOMViewerV3_standard.app` and `DICOMViewerV3_slim.app` — byte-identical,
  **0 MB saved**. The PyInstaller analysis logs differ only by hook ordering.
  Environment: PyInstaller **6.22.2**, pyinstaller-hooks-contrib **2026.6**,
  PySide6 **6.11.2**, Python **3.12.10** (security floor `pyinstaller>=6.22.1`).
  Why zero: the app imports only QtCore/QtGui/QtWidgets/QtOpenGL + matplotlib
  qtagg; modern PyInstaller traces the import graph, so the
  `MACOS_PYSIDE6_MODULE_EXCLUDES` modules (WebEngine, 3D, Quick, Multimedia, …)
  were never collected in either build. The 200–500 MB figures in
  `completed/pyinstaller-bundle-size-macos-2026-04-09.md` and the baseline doc are
  conditional upper bounds *if* analysis would pull them in — falsified for this
  dependency graph. **Conditionality:** property of the *current* dependency
  graph; a future pylinac/PySide6 bump that imports an excluded module reverses
  it (post-D1 detection relies on a human reading `du` logs vs the baseline
  table — no CI tripwire). **Maintainer sign-off: D1 (full deletion)** chosen —
  remove flag, list, test, job, docs. `git tag` → **(none)**; `gh release list` →
  **(none)** (Assumption 1 verified; zero tags/releases exist). Baseline table in
  `PYINSTALLER_BUNDLE_SIZE_AND_BASELINES.md` filled with the same evidence numbers.

- **Dependency-license exceptions: SPDX / hooks-contrib scope correction.**
  Updated `accepted_exceptions` for `pyinstaller` to
  `GPL-2.0-or-later WITH Bootloader-exception` (upstream COPYING SPDX; replaces
  the non-standard `PyInstaller-Bootloader-CPE` label). Split
  `pyinstaller-hooks-contrib` rationale into GPL-2.0-or-later standard hooks
  (build-time) vs Apache-2.0 `_pyinstaller_hooks_contrib/rthooks` (may embed in
  frozen builds); removed the blanket “not bundled / not shipped” claim.
  Documented freeze-graph candidates for this app (`hook-pydicom`,
  `hook-imageio*`, `hook-cryptography`; likely contrib rthook
  `pyi_rth_cryptography_openssl` when cryptography is collected). Synced
  `DEPENDENCY_LICENSE_POLICY.md` table + guidance note. Validation (project
  `.venv`): JSON load ok; `python scripts/check_dependency_licenses.py` → OK
  (both packages still accepted).

## 2026-08-21

- **Dependency-license policy: accepted build-only PyInstaller exceptions.**
  The pre-commit license gate (`scripts/check_dependency_licenses.py`) flagged
  `pyinstaller` (GPLv2) and `pyinstaller-hooks-contrib` (GPLv2 + Apache) as
  `FORBIDDEN` because `accepted_exceptions` in
  `dev-docs/info/dependency_license_policy.json` was empty. These are
  **build-only** tools in `requirements-build.txt` (not `requirements.txt`)
  with security floor `pyinstaller>=6.22.1` (GHSA-9fxf-4qw3-ghmr; was
  `>=6.21.0`) and are never imported as runtime libraries.
  `pyinstaller-hooks-contrib` is additionally a hard transitive dependency of
  `pyinstaller`. PyInstaller's GPL carries a bootloader exception permitting
  proprietary/frozen builds for the embedded bootloader/loader. Added both to
  `accepted_exceptions` with `reason` + `review_by: 2026-12-31`, and synced the
  "Current accepted exceptions" table in `DEPENDENCY_LICENSE_POLICY.md`. This
  does not undermine the policy's intent (rejecting future strong-copyleft
  *runtime decoder* dependencies); the gate still fails on any new copyleft
  runtime dep. (SPDX label and hooks-contrib embed scope refined 2026-08-22.)
  Validation (project `.venv`, 2026-08-21):
  `python -c "import json; json.load(open('dev-docs/info/dependency_license_policy.json'))"`
  → ok; `python scripts/check_dependency_licenses.py` → OK (158 dists;
  `pyinstaller` 6.22.2 and `pyinstaller-hooks-contrib` 2026.6 accepted);
  `pip show pyinstaller` → Version: 6.22.2 (≥ 6.22.1 floor).

## 2026-08-16

- **W/L presets bit-depth awareness + MONOCHROME1 on-screen inversion:**
  Implemented the full plan at `plans/completed/WL_PRESETS_BIT_DEPTH_AND_MONOCHROME1_PLAN.md`.
  Core render layer (`render_grayscale_image`) now owns MONOCHROME1 inversion;
  export/cine no longer re-invert (single-inversion ownership). Export-render
  ownership moved from `export_rendering.process_image_by_photometric_interpretation`
  to `core.dicom_image_render.render_grayscale_image`. Built-in presets for
  CR/DX/MG/NM/RF/XA/US/ANY derive from the dataset's stored pixel range via a
  new tag-only helper (`core.dicom_pixel_range`). CR/DX HU presets gated behind
  real rescale. An inversion-specific migration key in `ViewStateManager` discards
  pre-upgrade MONOCHROME1 stored inversion state. Status bar shows `(MI)` marker.

## 2026-08-15

- **Test-discovered strict-xfail remediation:** Corrected two production defects
  characterized during coverage work. Recent-list multi-selection moves now
  preserve relative order when moving upward; derived projection exports now
  use DICOM CS-valid `ImageType` values (`MIP`, `AIP`, `MINIP`) while retaining
  descriptive metadata. Both tests are ordinary passing regressions. Full
  parallel coverage verification: 6,193 passed, 15 skipped, 81.52%, with
  `coverage.xml` produced. **Completed plan:** [Test-discovered strict-xfail
  remediation](plans/completed/TEST_DISCOVERED_XFAIL_REMEDIATION_PLAN.md).

## 2026-08-12

- **Parallel test execution (pytest-xdist) and the Qt worker abort:** Added
  `pytest-xdist>=3.8.0` to `requirements-dev.txt` and `-n auto` to the CI
  `pytest` job. Enabling it exposed a nondeterministic worker abort that only
  appeared under sharding.

  **Root cause:** `tests/core/test_subwindow_lifecycle_controller_slice.py`
  constructed a bare `QCoreApplication` when no instance existed, and
  `tests/conftest.py` guarded the session `qapp` fixture on *existence*
  (`instance() is None`) rather than *type*. A worker that received that test
  first ended up owned by a non-GUI application, so the next widget
  construction died with `QWidget: Cannot create a QWidget without
  QApplication` (SIGABRT inside `QWidgetPrivate::init`, not a segfault).
  Serial ordering hid the bug because a GUI test almost always ran first.

  **Fix:** `tests/conftest.py` now creates the `QApplication` in
  `pytest_configure` and holds it in a module-level reference; the `qapp`
  fixture checks `isinstance(app, QApplication)` and raises a diagnostic
  `RuntimeError` if a non-GUI application owns the process; the offending test
  depends on `qapp` instead of building its own. No other bare
  `QCoreApplication` construction remains in `tests/`, `src/`, or `scripts/`.

  **Measured:** serial 8m42s → `-n auto` 37.95s on an 18-core host and ~3m30s
  on CI's 4 cores (~2.5x). Coverage combining across workers verified intact
  (TOTAL 71.01%, above the 65% floor). Note the `ci.yml` comment claiming
  "~67%" is stale.

- **PHI live-repository test made opt-in:** `test_this_repository_is_clean` is
  redundant with the required `privacy-gates / No PHI artifacts tracked` job
  and the `pre-push` hook, which run the same `scripts/check_no_phi_artifacts.py`
  scan over the same tracked files. It now uses `skipif` on `PHI_LIVE_SCAN`
  rather than an unconditional `skip`, so it stays runnable on demand. Measured
  cost ~65s (`check_contents` over 1411 tracked files), ~12% of serial suite
  runtime. No security coverage was removed.

- **`_FakeMenu` monkeypatch leak fixed (pre-existing, found while profiling):**
  `tests/gui/test_image_viewer_context_menu.py` patched the *global*
  `PySide6.QtWidgets.QMenu`, then patched an attribute on `gui.wl_preset_menu`
  while that patch was live — triggering that module's first import so its
  module-level `from PySide6.QtWidgets import QMenu` captured `_FakeMenu`
  permanently. `monkeypatch` cannot undo a copy another module already took, so
  `wl_preset_menu.py:127` built a `_FakeMenu` for every subsequent test,
  failing with `'_FakeMenu' object has no attribute 'aboutToShow'`. Any subset
  run pairing those files broke (5 failed / 1942 passed); the full suite passed
  only because its ordering avoided the pair. Fixed by dropping the global
  patch — the module-local patch suffices — with a comment at the patch site.
  Reproduced identically at `4558a53`, confirming it predated the xdist work.

- **Test-suite profiling correction:** the five `test_main_tag_export_union.py`
  tests were believed to cost ~9s each constructing `DICOMViewerApp()`.
  Measured, construction is ~0.23s; the ~9s only appears after thousands of
  tests have run in the same process, because `QApplication.setStyleSheet()`
  in `main_window._apply_theme` restyles every live widget and widgets
  accumulate across the session. Parallel execution caps that accumulation. The
  planned module-scoped app fixture was therefore dropped as both ineffective
  and a shared-state hazard.

  **Plan:** [Parallelize the CI test suite](plans/completed/TEST_SUITE_PARALLELIZATION_PLAN.md) (closed 2026-08-27).

## 2026-08-10

- **3D first-paint responsiveness:** Added a VTK-free Auto Detail policy,
  cancellable Fast-preview/refinement timers, elapsed-time gating of automatic
  refinement, Fast GPU→CPU blank-frame fallback, visible non-modal progress,
  and idempotent timer-safe cleanup. Added focused widget, renderer, and pure
  policy regressions; manual hardware timing remains required by the active
  responsiveness plan.

## 2026-08-09

- **MainWindow refactor extractions #1–#6:** Split `main_window.py` (~1777 →
  ~1076 lines) into `dialogs/about_dialog.py`, `main_window_toast_controller.py`,
  in-place mouse-mode action maps, `main_window_recent_files_manager.py` (owns
  recent-menu `eventFilter`), `main_window_fullscreen_manager.py`, and
  `main_window_overlay_options.py` mixin. Public contracts retained
  (`show_toast_message`, `set_fullscreen`, `update_recent_menu`, overlay
  `set_*_checked`, etc.). Plan moved to
  `dev-docs/plans/completed/MAIN_WINDOW_REFACTOR_PLAN.md`. Branch:
  `bugfix/post-review-cleanup`.

- **MainWindow refactor Phase 0 (characterization):** Added required regression
  nets before extractions — about dialog, recent-files menu/context menu,
  mouse-mode map, overlay option sync/emit contract, contract `hasattr` suite,
  and fullscreen close/exit cases. Full suite green (4596 passed). Gate
  checklist marked complete in
  `dev-docs/plans/completed/MAIN_WINDOW_REFACTOR_PLAN.md`. Branch:
  `bugfix/post-review-cleanup`.

## 2026-08-08

- **`main.py` mixin split — gate remediation:** Fixed `DICOM_PERF_LOG=1`
  startup `NameError` by moving emit to `DICOMViewerApp._log_startup_perf`.
  Cleared basedpyright (0 errors) using ImageViewer-style mixin pragmas
  (plan’s `self: DICOMViewerApp` is invalid under basedpyright). Ruff clean.
  Consolidated `StudiesNestedDict` on `gui.tag_export_union_host`. Restored
  `main_app_ui_and_files.py` after accidental truncation during re-review
  probes (re-extracted from phase-4 `main.py` backup). Backlog: lift
  `.coveragerc` omit for `main_app_*.py` (`TO_DO.md`).

- **`main.py` mixin split (Phases 6–7):** Removed 114 stale imports from
  `src/main.py` (506 → 334 lines). Regenerated
  `scripts/line_complexity_grandfather.json` for the new file sizes (no new
  `functions` entries for `main_app_*.py`). Updated `SOURCE_LAYOUT.md`,
  `ARCHITECTURE.md` mixin section (verified), `CHANGELOG.md` [Unreleased], and
  plan progress ledger. Branch: `refactor/main-split`.

## 2026-08-07

- **Tag export UX:** extracted preset persistence and Select All / count helpers
  from `tag_export_dialog.py` into `tag_export_dialog_presets.py`,
  `tag_export_dialog_selection.py`, and `tag_export_dialog_helpers.py` so the
  dialog stays within its existing line-count grandfather (1415).

- **CodeRabbit / LongCat follow-ups (PR #49):** skip grandfather ratchet when
  ``ast.parse`` fails (real lizard does not raise on syntax errors); defensive
  ``int()`` on malformed grandfather caps; surface failed ``git add`` of
  ratcheted JSON; fix DEVELOPER_SETUP hook-order docs; extract shared high-CCN
  test fixture; disambiguate duplicate lizard function names with
  ``<function>@<lineno>`` labels.

- Restored **full-history Gitleaks on local pre-push** (same as CI; ~1s on this
  repo). Push-scoped `--from-pre-push-stdin` remains for optional ad-hoc use.

- **CI basedpyright / pytest:** install ``lizard`` in the pyright and pytest jobs
  so the line-complexity hook script and its tests resolve under CI.

- **Grandfather ratchet:** staged line/CCN improvements automatically lower or
  drop caps in `line_complexity_grandfather.json` and `git add` the file into
  the same commit so ceilings cannot climb back up.

- Added **CI full-history Gitleaks** to `privacy-gates.yml` Detect Secrets
  (pinned 8.30.1 binary + redacted wrapper). Raised CI coverage
  floor from 60% to **65%** (measured TOTAL ~67%).

- Moved the **full pytest** gate off local `pre-push` (too slow)
  onto CI `pytest` via `--cov-fail-under` (now 65%). Pre-push still runs privacy,
  PHI, Gitleaks (full history), basedpyright, and advisory lizard/Sonar checks.

- Added a pre-commit **line-count / lizard CCN** gate
  (`scripts/git_hook_line_complexity.py`, wired from `.githooks/pre-commit`) with
  thresholds warn@600 / block@750 lines and block CCN>20. Existing hotspots are
  grandfathered in `scripts/line_complexity_grandfather.json` (40 files, 67
  functions at initial baseline) at their recorded size/CCN: unchanged or
  smaller → warn only; **increase above baseline → block**. `--all` reads the
  worktree; `--staged` reads the index. Documented in `DEVELOPER_SETUP.md` /
  `CONTRIBUTING.md`.

- Documented local SonarQube Community Build persistence (container vs volume,
  generic shared-server naming, restore-first migration, backups) in
  [`tools/sonarqube/README.md`](../tools/sonarqube/README.md) and linked it from
  [`DEVELOPER_SETUP.md`](DEVELOPER_SETUP.md). Branch
  `chore/local-devtools-hooks-and-docs` is the landing place for related local
  hook/docs follow-ups.

Use this log for CI, static analysis, harness changes, dependency-verification passes, repo hygiene, doc-garden cleanup, and other maintainer workflow notes. Use [`../CHANGELOG.md`](../CHANGELOG.md) for user-visible product/release changes. Use [`TO_DO.md`](TO_DO.md) only for active backlog items and near-term follow-ups.

## 2026-08-05

- **Merge and resampling Sonar slice:** completed the automated implementation
  of the two next highest-ranked distinct-file `python:S3776` targets:
  `DICOMOrganizer.merge_batch` (65) and
  `ImageResampler.get_resampled_slice` (63). Characterization coverage now
  locks down additive path/multiframe bookkeeping and sorted-slice, cache, and
  float32 resampling behavior. The fresh local analysis at `c573548` reported
  **236** priority findings (238 → 236), with both target findings cleared.
  Focused tests (117), the full suite (3,639), architecture boundaries, repo
  harness, automated agent smoke, and staged privacy checks passed. The
  contributor completed the additive-load and fusion-scrolling interactive
  smoke successfully; the plan is archived:
  [Merge and resampling slice](plans/completed/SONARQUBE_MERGE_AND_RESAMPLING_SLICE_PLAN_20260805.md).

- **Portable coverage XML configuration:** enabled `relative_files = True` in
  `.coveragerc`, so coverage XML names `src` rather than a workstation or
  scanner-container path. The staged artifact gate now treats this tracked
  text configuration as content-scanned config rather than an opaque
  extensionless asset; regression coverage confirms it still blocks local-path
  content.

- **Top-complexity Sonar slice** on
  `refactor/sonar-top-complexity-rendering-export`: completed the five selected
  `python:S3776` refactors in tag export, presentation-state annotations,
  graphics overlays, and tag-edit dialog construction, with characterization
  coverage. The final local analysis at `9a08fcd` reported **238** priority
  findings (243 → 238); every selected target is absent. The remaining seven
  `S3776` findings in the four touched files remain intentionally deferred.
  The refactor initially introduced an overlay-helper `S107`; grouping its
  shared inputs in a private `OverlayTextContext` cleared it before closeout.
  Plan: [Top-complexity five-function slice](plans/completed/SONARQUBE_TOP_COMPLEXITY_FIVE_FUNCTION_SLICE_PLAN_20260805.md).

- **Sonar new-code coverage batch** on `test/sonar-new-code-coverage` (PR #46,
  22 commits): reorganized `tests/` into source-mirrored suites
  (`tests/core/`, `tests/gui/`, `tests/tools/`, `tests/utils/`) and added unit
  coverage for DICOM processing/loading, FusionHandler, StudyIndex threads,
  annotation clipboard / ROI serialization, and utility modules; synced
  `tests/README.md` and `dev-docs/SOURCE_LAYOUT.md` to the new layout.
  - **Pre-push privacy hook fix** (`scripts/git_hook_pre_push_privacy.py`):
    initial branch pushes now exclude commits already reachable from the target
    remote's tracking refs (`rev-list <local> --not --remotes=<remote>`), so
    legacy history already upstream no longer trips the author-email policy on
    a first push; the remote name now flows through validation with regression
    coverage.
  - Resolved the CodeRabbit review threads from the run on this branch (7 of 8
    findings fixed; the "US vs HU" rescale comment was closed as stale — the
    hook treats `US` as a display-none placeholder). The PR-scoped docstring
    coverage pre-merge warning was left standing: test suites intentionally
    use module-level docstrings only.

## 2026-08-02

- **Engineering documentation sync:** aligned top-level developer docs with the GDCM decoder productionization and launcher incomplete-venv fix. Updated `README.md` technology stack, `ARCHITECTURE.md` decoder domain, `SOURCE_LAYOUT.md` decoder modules, `DEVELOPER_SETUP.md` troubleshooting (venv + compressed DICOM), `HARNESS.md` decoder fixture smoke command, `BUILDING_EXECUTABLES.md` frozen-build decoder validation, and `CODE_DOCUMENTATION.md` / `dev-docs/README.md` index entries.

## 2026-07-30

- **Unused-symbol / correctness cleanup** on `chore/dead-branch-and-unused-cleanup`:
  basedpyright `reportUnusedImport` + `reportUnusedVariable` +
  `reportUnusedParameter` on `src/` went from **93 → 0** (dead imports/locals
  removed or `_`-prefixed; intentional re-exports and keyword-stable params
  kept with safe markers). Also removed the zoom-release dead pan branch,
  bypassed the OVERLAY empty-coordinates gate, clamped palette LUTs per
  channel, and zeroed flat `normalize_to_uint8` arrays. Overlay LSB no-NumPy
  bit-order was already fixed earlier (`annotation_overlay_bitmap.py`); closed
  the stale TO_DO item. See CHANGELOG `[Unreleased]` Fixed/Changed.

## 2026-07-28

- Landed three pylinac ACR CT features on `feature/pylinac-ct-cnr-batch-xlsx`
  (commits 39dcd7a, 20c8f82, 5a5d3ed), plus the `run.py` `sys.path` launcher
  fix folded into the same branch/PR/CI run. Plan:
  `dev-docs/plans/completed/PYLINAC_CT_CNR_BATCH_XLSX_PLAN.md`.
  - **F1 — CNR intermediates:** `_extract_low_contrast_cnr_details` in
    `src/qa/pylinac_acr_ct.py` harvests object ROI mean, background mean/σ, and
    module CNR from the live `low_contrast_module` (dict-valued `rois` /
    `background_rois`; `cnr()` is a method) into `metrics.low_contrast_cnr`.
    `results_data(as_dict=True)` now feeds a structured `raw_pylinac`, and
    `_jsonable` was hardened for non-`float64` numpy scalars.
  - **F3 — XLSX export:** `src/qa/qa_xlsx_export.build_qa_workbook`
    (Summary/Detail/Images, Qt-free, reuses `qa_export._flatten`); transient
    `QARequest.analyzed_image_out_path` / `QAResult.analyzed_image_path` drive
    `analyzer.save_analyzed_image()` inside the runner with facade-owned
    `TemporaryDirectory` lifecycle. Single-run `schema_version` bumped 1.1 → 1.3.
  - **F2 — batch CT:** `QACTBatchWorker` (serial, per-series error isolation,
    cooperative cancel, worker-owned image temp dir), `CTBatchResult`, selection
    and summary dialogs, and the `acr_ct_batch_requested` signal wiring.
  - F1 built with Opus; F3 and F2 implemented by Sonnet subagents in isolated
    worktrees (F3 first for the shared `build_qa_workbook` dependency, then F2),
    reviewed and re-linted before merge. Pre-merge live-phantom numeric value
    check for F1 (against a real CatPhan dataset) is still open.

## 2026-07-26

- Addressed verified CodeRabbit findings on the S3776 PR (RLE UID, cancel
  animation stop, FrameDatasetWrapper local overrides, first-slice guards,
  overlay recreate context, overlay bitmap LSB/pad, export docstring/sanitize,
  MPR assign disconnect). Skipped speculative nitpick refactors.
- Cleared basedpyright push-gate errors introduced by recent S3776 helper
  extractions: typed bare generics, overlay parser null guard, measurement
  `QPointF` casts, and `importlib` loaders for load-pipeline / ROI-export
  modules so import-cycle errors no longer block pre-push.
- Completed a Sonar `python:S3776` slice on overlay bitmap conversion: moved byte
  extraction, LSB-first unpack, coordinate mapping, OpenCV/scipy path extraction,
  and no-NumPy fallback into `src/tools/annotation_overlay_bitmap.py`;
  `AnnotationManager._convert_overlay_bitmap_to_graphics` now delegates to that
  module. Added `tests/tools/test_annotation_overlay_bitmap_sonar_slice.py`.
  Target finding was cognitive complexity ~85 (radon CCN 34 on the method before
  refactor).
- Completed a Sonar `python:S3776` slice on ROI TXT/CSV export: moved TXT
  area-line formatting, slice/series blocks, and CSV row builders / finalize
  logic into `roi_export_txt` and `roi_export_csv`; `write_txt` and `write_csv`
  in `roi_export_service` are thin wrappers. Added
  `tests/core/test_roi_export_txt_csv_sonar_slice.py`. Target findings were
  cognitive complexity 83 / 81 (radon CCN 26 / 31 on `write_txt` / `write_csv`
  before refactor).
- Completed a Sonar `python:S3776` slice on histogram series-frequency
  computation: moved dataset resolution, rescale parsing, and histogram
  accumulation helpers into `src/gui/dialogs/histogram_frequency.py`;
  `HistogramDialog._compute_series_global_frequency_max` now orchestrates only.
  Added `tests/gui/test_histogram_frequency_sonar_slice.py`. Target finding was
  cognitive complexity ~85 (radon CCN 39 on `_compute_series_global_frequency_max`).
- Completed a Sonar `python:S3776` slice on single-file DICOM loading: moved
  compression-label lookup, defer/multiframe messages, memory-estimate pre-load,
  slow-file timing assembly, and exception message builders into
  `dicom_loader_file`; `DICOMLoader.load_file` now orchestrates module-level
  read/annotate/multiframe helpers. Added
  `tests/core/test_dicom_loader_load_file_sonar_slice.py`. Target finding was
  cognitive complexity 88 (radon CCN 39 on `load_file`).
- Completed a Sonar `python:S3776` slice on first-slice (full replace) load:
  moved pre-reset, stale subwindow cleanup, PS/KO load, subwindow-0 display,
  navigator reveal/fit, and deferred paint side effects into
  `src/gui/file_series_first_slice_load.py`;
  `FileSeriesLoadingCoordinator.handle_load_first_slice` now orchestrates only.
  Added `tests/gui/test_file_series_first_slice_load_sonar_slice.py`. Target finding
  was cognitive complexity 87.
- Completed a Sonar `python:S3776` slice on series-transition window/level
  resolution: extracted new-series stored/fallback/cache helpers in
  `slice_window_level_resolver` so `resolve_window_level_for_series_transition`
  orchestrates only. Added
  `tests/core/test_slice_window_level_resolver_sonar_slice.py`. Target finding
  was cognitive complexity 89.
- Completed a Sonar `python:S3776` slice on measurement itemChange handlers:
  moved handle/group position, selection, geometry sync, and debug logging into
  `src/tools/measurement_item_change.py`; both `itemChange` methods now
  orchestrate that module. Added
  `tests/tools/test_measurement_item_change_sonar_slice.py`. Target findings
  were cognitive complexity 92 and 74.
- Ran a fresh local SonarQube analysis on `349ab6f` after the series-navigator
  list slice. CE task succeeded; `scripts/report_local_sonarqube_issues.py`
  reported **242** priority findings (BLOCKER/CRITICAL/MAJOR). Highest remaining
  open `python:S3776`: `measurement_items.itemChange` (92),
  `resolve_window_level_for_series_transition` (89), `dicom_loader.load_file` (88),
  `handle_load_first_slice` (87).
- Completed a Sonar `python:S3776` slice on series navigator list rebuild:
  moved series sorting, section-width, and display-label helpers into
  `series_navigator_model`; `SeriesNavigator.update_series_list` now
  orchestrates clear/append/schedule helpers. Added
  `tests/gui/test_series_navigator_list_update_sonar_slice.py`. Target finding
  was cognitive complexity 94.
- Completed a Sonar `python:S3776` slice on overlay corner text: lifted
  multiframe label, InstanceNumber/slice, thickness, and timing formatters out
  of `get_corner_text` in `overlay_text_builder`. Added
  `tests/gui/test_overlay_text_builder_sonar_slice.py`. Target finding was
  cognitive complexity 94.
- Completed a Sonar `python:S3776` slice on ROI XLSX export: moved workbook
  assembly, series/slice blocks, ROI stats/area/channel rows, and
  crosshair/measurement writers into `src/core/roi_export_xlsx.py`;
  `roi_export_service.write_xlsx` now orchestrates that module. Added
  `tests/core/test_roi_export_xlsx_sonar_slice.py`. Target finding was
  cognitive complexity 99.
- Completed a Sonar `python:S3776` slice on projection enabled handling:
  extracted state-apply, MPR/non-MPR refresh, and DEBUG_PROJECTION helpers in
  `projection_app_facade` so `on_projection_enabled_changed` orchestrates only.
  Covered by existing `tests/core/test_projection_app_facade.py`. Target finding
  was cognitive complexity 107.
- Completed a Sonar `python:S3776` slice on ROI statistics overlays: moved
  text formatting, font resolution, item ensure/flags, scene position, and
  visibility sync into `src/tools/roi_statistics_overlay.py`;
  `ROIManager.create_statistics_overlay` / position update now orchestrate
  those helpers. Added `tests/tools/test_roi_statistics_overlay_sonar_slice.py`.
  Target finding was cognitive complexity 122.
- Completed a Sonar `python:S3776` slice on subwindow layout signal wiring:
  extracted `_disconnect_ignore_missing` / tracked-slot pop helpers and
  fixed signal-pair tables so `connect_subwindow_signals` orchestrates only.
  Added `tests/core/test_subwindow_signal_wiring_sonar_slice.py`. Target finding
  was cognitive complexity 126.
- Completed a Sonar `python:S3776` slice on additive file load:
  moved eviction, PS/KO load, appended-series refresh, empty-pane auto-assign,
  navigator/fusion/status side effects into
  `src/gui/file_series_additive_load.py`;
  `FileSeriesLoadingCoordinator.handle_additive_load` now orchestrates only.
  Added `tests/gui/test_file_series_additive_load_sonar_slice.py`. Target finding
  was cognitive complexity 127.
- Completed a Sonar `python:S3776` slice on `FrameDatasetWrapper.__init__`:
  extracted nested functional-group helpers for plane geometry, pixel measures,
  rescale, and VOI LUT into focused functions in `multiframe_handler`. Added
  `tests/core/test_frame_dataset_wrapper_sonar_slice.py`. Target finding was
  cognitive complexity 133.
- Completed a Sonar `python:S3776` slice on overlay position updates: moved
  widget geometry sync, viewport corner anchors, max-width cache resolution,
  left/right item placement, and deferred repaint into
  `src/gui/overlay_position_updater.py`; `OverlayManager.update_overlay_positions`
  now orchestrates only. Added
  `tests/gui/test_overlay_position_updater_sonar_slice.py`. Target finding was
  cognitive complexity 142 on `update_overlay_positions`.
- Completed a Sonar `python:S3776` slice on the load pipeline: shared helpers
  for merge paths / empty-load errors / failed-file warnings / post-load
  status / progress UI; sync body split from outer exception wrapper; async
  implementation moved to `src/core/loading_pipeline_async.py` (re-exported
  from `loading_pipeline`). Added `tests/test_loading_pipeline_sonar_slice.py`.
  Fresh analysis: `run_load_pipeline_async` (was 146) cleared; no remaining
  `S3776` under `loading_pipeline*`; priority `S3776` count 253 → 251.
- Completed the non-constructor `python:S107` parameter-object sweep (8 sites:
  layout/load, render pipelines, cine + export request dataclasses) and fixed
  the two follow-on `python:S5806` builtin-shadow findings in
  `export_manager` (`format` → `export_format` locals). Documented the six
  remaining DI `__init__` constructors with `# NOSONAR(S107)` (wiring ctors;
  rule remains active for methods): `dialog_coordinator`, `export_dialog`,
  `histogram_dialog`, `keyboard_event_handler`, `roi_coordinator`,
  `slice_display_manager`. Fresh local analysis target: **0 MAJOR** from
  these S107 sites; CRITICAL volume is still dominated by deferred `S3776`.

## 2026-07-25

- **Superseded by the privacy-gated PR/push configuration below:** enabled the
  initial approved SonarQube Cloud CI analysis of `src/` only after protected
  pushes. The current approved scan is the `sonarqube` job in
  `.github/workflows/ci.yml`, pinned to the official action and using only the
  repository `SONAR_TOKEN` secret. Root `sonar-project.properties` excludes
  tests, coverage, artifacts, local data, and generated/cache paths. The
  harness permits only this approved workflow; Automatic Analysis must remain
  disabled in SonarQube Cloud to prevent independent PR analysis.
- Completed the privacy structural-schema SonarQube slice: decomposed metric
  normalization and rendered-value revalidation, schema loading, validator
  parsing, and operation parsing into small fail-closed helpers. Added direct
  normalization and invalid-schema regression coverage. A fresh full-suite,
  coverage-backed local analysis cleared all five
  `utils/privacy/structural_schema.py` `S3776` findings; priority findings are
  now **280** (down from 285).
- Completed a targeted local SonarQube cleanup slice: made the RDSR privacy
  projection's `dataclasses.replace` type preservation explicit (`S5886`) and
  moved the lazy 3D-render eligibility import out of the subwindow wiring loop
  (`S1515`), with regression coverage for both. Documented four `S8572`
  suppressions where raw `logging.exception` would violate the PHI/PII sink
  gate; those paths retain structural/sanitized exception reporting. Fresh
  coverage-backed local analysis: **285** priority findings (down from 291).
- Approved a dormant, source-only SonarQube Cloud scope configuration for a
  future explicit CI workflow on `main`. Cloud analysis remains inactive until
  that workflow and its secret are separately enabled; PR, branch, test,
  coverage, artifact, and local-data uploads remain prohibited.

## 2026-07-24

- Local SonarQube freshness is now advisory-stale when a successful submission
  is older than 14 days or more than five commits behind `HEAD`. Submission
  records include their Git revision so the main pre-push reminder can detect
  code drift without contacting SonarQube.
- Every local pre-push now performs metadata-only Docker Hub/SonarSource checks
  for an updated local SonarQube server image and native scanner at most once
  every seven days. It records an ignored local result and never pulls,
  installs, or restarts anything.

## 2026-07-18

- Completed the fusion coordinator Sonar finish slice
  (`plans/completed/SONARQUBE_FUSION_COORDINATOR_FINISH_SLICE_PLAN_20260718.md`): extracted
  helpers for `_finish_overlay_series_load`, `get_fused_image`, and
  `_update_spatial_alignment`. Extended
  `tests/gui/test_fusion_coordinator_sonar_slice.py`. Fresh analysis: **287**
  priority findings (down from 290); `fusion_coordinator` `S3776` → 0.
- Completed the fusion coordinator Sonar first slice
  (`plans/completed/SONARQUBE_FUSION_COORDINATOR_SLICE_PLAN_20260718.md`): extracted
  helpers for `handle_fusion_enabled_changed`, `_update_base_display`,
  `sync_ui_from_handler_state`, `_update_resampling_status`, and
  `_auto_detect_fusion_candidates`. Added
  `tests/gui/test_fusion_coordinator_sonar_slice.py`. Fresh analysis: **290**
  priority findings (down from 295); five targeted `S3776` cleared (3 remaining
  in-file deferred: overlay load, fused image, spatial alignment).
- Completed the ROI coordinator Sonar finish slice
  (`plans/completed/SONARQUBE_ROI_COORDINATOR_FINISH_SLICE_PLAN_20260718.md`): extracted
  helpers for `handle_roi_drawing_finished`, `handle_roi_delete_requested`,
  `delete_all_rois_current_slice`, and `handle_scene_selection_changed`. Added
  `tests/gui/test_roi_coordinator_sonar_finish_slice.py`. Fresh analysis:
  **295** priority findings (down from 299); `roi_coordinator` `S3776` → 0.
- Completed the MPR controller Sonar finish slice
  (`plans/completed/SONARQUBE_MPR_CONTROLLER_FINISH_SLICE_PLAN_20260718.md`): extracted
  helpers for `prompt_save_mpr_as_dicom`, `attach_floating_mpr`,
  `_on_mpr_requested`, and `_reset_window_level_for_mpr`. Extended
  `tests/gui/test_mpr_controller_sonar_slice.py`. Fresh analysis: **299**
  priority findings (down from 303); `mpr_controller` `S3776` → 0.
- Completed the MPR controller Sonar slice
  (`plans/completed/SONARQUBE_MPR_CONTROLLER_SLICE_PLAN_20260718.md`): extracted helpers
  for `display_mpr_slice`, `_activate_mpr`, `_tear_down_mpr_at_subwindow`,
  `_install_mpr_payload_at_subwindow`, and `_build_overlay_dataset`. Added
  `tests/gui/test_mpr_controller_sonar_slice.py`. Fresh analysis: **303**
  priority findings (down from 308); five targeted `S3776` cleared (`mpr_controller`
  `S3776` 9 → 4 remaining out-of-scope methods).
- Finished non-font `python:S1192` cleanup and added a file-scoped ignore for
  `S1192` on `src/utils/bundled_fonts.py` only
  (`tools/sonarqube/sonar-project.properties` multicriteria
  `bundled_fonts_s1192`) so the font catalog stays readable without demoting
  the rule globally. Fresh analysis: **308** priority findings (down from 347);
  `S1192` at 0 (including fonts ignore).
- Cleared all open `python:S108` empty-block findings and started
  `python:S1192` (duplicate string literals): extracted shared UI/status
  constants in dialogs/widgets/loading paths; left `src/utils/bundled_fonts.py`
  deferred as a font data table. Fresh analysis: **347** priority findings
  (down from 399); `S108` at 0; `S1192` remaining **39** (16 in
  `bundled_fonts`).
- Completed the view state manager Sonar slice
  (`plans/completed/SONARQUBE_VIEW_STATE_MANAGER_SLICE_PLAN_20260718.md`): extracted
  helpers for `store_initial_view_state`, `reset_view`,
  `handle_window_changed`, `handle_rescale_toggle`, and
  `handle_viewport_resized`. Added
  `tests/gui/test_view_state_manager_sonar_slice.py`. Fresh analysis: **399**
  priority findings (down from 408); five targeted `S3776` cleared.
- Completed the Sonar MAJOR mechanical sweep
  (`plans/completed/SONARQUBE_MAJOR_MECHANICAL_SWEEP_PLAN_20260718.md`): cleared all open
  `python:S125`, `python:S1066`, and `python:S1172` findings (commented-out
  code, collapsible ifs, unused parameters with signature-safe removals or
  `_ = param` retention). Fresh analysis: **408** priority findings (down from
  454); targeted three MAJOR rules at 0.
- Completed the slice display manager Sonar slice
  (`plans/completed/SONARQUBE_SLICE_DISPLAY_MANAGER_SLICE_PLAN_20260718.md`): extracted
  helpers for `_render_base_image_pipeline`, `_sync_controls_and_metadata`,
  `_render_scene_overlays_annotations`, `display_rois_for_slice`, and
  `handle_series_navigation`. Added
  `tests/gui/test_slice_display_manager_sonar_slice.py`. Fresh analysis:
  **454** priority findings (down from 461); five targeted `S3776` cleared
  (`python:S3776` 282 → 277).
- Completed the ROI coordinator statistics-path Sonar slice
  (`plans/completed/SONARQUBE_ROI_COORDINATOR_STATS_SLICE_PLAN_20260718.md`): extracted
  projection/spacing/ownership helpers for
  `_get_pixel_array_for_statistics`, `update_roi_statistics`, and
  `update_roi_statistics_overlays`; removed dead closure-debug code. Added
  `tests/gui/test_roi_coordinator_statistics.py`. Fresh analysis: **461**
  priority findings (down from 464); targeted stats-path `S3776` cleared.
- Completed the undo/redo annotation-command Sonar slice
  (`plans/completed/SONARQUBE_UNDO_REDO_ANNOTATION_COMMANDS_SLICE_PLAN_20260718.md`):
  extracted add/remove helpers for `MeasurementCommand`,
  `TextAnnotationCommand`, `ArrowAnnotationCommand`, and `CrosshairCommand`.
  Added `tests/test_undo_redo_annotation_commands.py`. Fresh local analysis +
  scoped reporter: **464** active priority findings (down from 472);
  `undo_redo.py` targeted `S3776` findings cleared (293 → 285 overall).
- Completed the first CRITICAL code-smell remediation slice
  (`plans/completed/SONARQUBE_CRITICAL_CODE_SMELL_FIRST_SLICE_PLAN_20260718.md`):
  - **S5727:** removed redundant `None` guards before
    `FusionCoordinator._update_spatial_alignment` cache writes; every branch
    already assigned `(scale, offset)` tuples. Added
    `tests/gui/test_fusion_coordinator_spatial_alignment.py`.
  - **S3776 (ROICommand only):** extracted add/remove/overlay-restore helpers in
    `utils.undo_redo.ROICommand` without changing undo semantics. Added
    `tests/test_undo_redo_roi_commands.py`.
  - Fresh local analysis + scoped reporter: **472** active priority findings
    (down from 476); remaining CRITICAL/MAJOR backlog stays in `TO_DO.md`.
- Widened the scoped local SonarQube reporter to include all open BLOCKER,
  CRITICAL, and MAJOR issues, regardless of type. The prior CRITICAL query
  filtered to BUG/VULNERABILITY and omitted the dashboard's CRITICAL
  CODE_SMELL findings; regression coverage now locks the all-types scope.
- Local SonarQube runner and scoped reporter now load simple `KEY=VALUE` (or
  `export KEY=VALUE`) entries from the ignored repository-root `.env` file.
  Explicit environment variables still take precedence, the file is parsed
  rather than executed, and token values are never printed. This lets the
  documented `.env` workflow work without a separate shell export.
- Remediated local SonarQube MAJOR findings on branch
  `fix/sonarqube-major-findings-20260718` (analysis
  `2026-07-18T17:12:01+0000` / revision `9484958196fcd183a88407f5f312d77bb521f8df`):
  - **S2245:** `deep_anonymizer` date-shift jitter now uses `secrets.randbelow`.
  - **S3923:** collapsed six identical if/else sites (annotation options colors,
    image-viewer pixel-array ambiguous branch, slice-sync plane lookup via the
    shared dataset→sorted mapper, measurement undo-batch tracking for angle and
    linear items).
  - **S1244:** documented `# NOSONAR(S1244)` suppressions for all 19 float-equality
    findings (DICOM DS-VR RescaleSlope/Intercept guards, VTK empty-scene bounds
    sentinels, flip/zoom/export/angle label sentinels); upgraded the bare
    `# NOSONAR` at `dicom_window_level.py:229` to rule-scoped form. No
    `math.isclose` refactors.
  - Deferred 114 MAJOR CODE_SMELL findings — tracked in `TO_DO.md`.
  - Plan: `plans/SONARQUBE_MAJOR_FINDINGS_REMEDIATION_PLAN_20260718.md`.


- Hardened local SonarQube endpoint handling: `SONAR_HOST_URL` now accepts
  only HTTP(S) loopback hosts, and the Docker-only override accepts only
  `host.docker.internal`. Added regression coverage for `file://`, remote,
  and credential-bearing URL rejection. The two validated `urllib` request
  sinks now have narrow Semgrep suppressions documenting this enforced
  boundary; the targeted security-audit scan returns zero findings.
- Added `scripts/report_local_sonarqube_issues.py`, an opt-in local reporter
  that queries severe SonarQube findings with `componentKeys`, requires every
  returned issue to belong to the requested component, rejects malformed or
  incomplete pagination, and keeps credentials out of command arguments and
  persisted reports. It can assert the latest analysis revision and writes
  detailed metadata only below ignored `tmp/`. Added mocked-HTTP regression
  tests, local-runner documentation, and the inventory entrypoint.
- Corrected a false DICOM Viewer triage report: its ten findings belonged to
  `weekend-digest-free-apis` and `spotibye`. A fresh local analysis processed
  at 2026-07-18 17:12:01 UTC for revision
  `9484958196fcd183a88407f5f312d77bb521f8df` returned zero component-scoped
  BLOCKER or CRITICAL BUG/VULNERABILITY findings. Focused tests (14), Ruff,
  basedpyright, full privacy-output check, security-tool inventory, and repo
  harness passed.

## 2026-07-16

- Added the canonical machine-readable security/privacy tool inventory with
  tested versions, installation scopes, network policies, hook/CI enforcement,
  model hashes, internal control entrypoints, and explicit prohibited external
  services. The repo harness and CI now validate its schema, required coverage,
  and referenced paths. Added a tracked, no-install `.envrc`, safe
  `.env.example`, and privacy-critical ignores/admission blocks for `.env`,
  `.direnv/`, `.scannerwork/`, `.sonar*`, and `.sonarqube*` local state. Direnv
  performs only a network-free requirements-hash check; the explicit
  `scripts/sync_dev_environment.py` command installs changed dependencies and
  stamps the active project venv after success.
- Installed and validated the isolated local PHI review environment
  (`.phi-tools`, approximately 1.7 GB): pinned PhiScan, Presidio plus the pinned English
  spaCy model, DICOM PHI scanner, EasyOCR/PyTorch with environment-local model
  weights, and system Tesseract/ExifTool. Fixed media/DICOM wrappers to resolve
  selected paths before entering protected temporary working directories and
  made the DICOM wrapper fail closed when OCR weights are missing. Added the
  clean private-repository recreation runbook after verifying the 672-commit
  `old-main` archive has no overlap with the 25 commits actually on GitHub. A
  dry-run clean-root export then drove two corrections: force-adding only the
  tracked archive so conservatively ignored packaged icons remain present, and
  allowing reviewed Gitleaks false positives to bind to an exact Git blob,
  rule, and line instead of the root commit identity.
- Added protected-path and conditional local-review enforcement: the blocking
  artifact gate now rejects force-added files under privacy-critical local data,
  screenshot, log, analysis, backup, and temporary roots and validates the
  staged `.gitignore` blob retains every required rule. Pre-commit now invokes
  advisory PhiScan/OCR/Presidio/DICOM wrappers only for matching staged index
  blobs, and successful `main` pre-push flows run local-only Hounddog before the
  existing SonarQube freshness reminder. Optional results remain advisory;
  artifact admission and human hash review remain blocking.

- **Local-first analysis policy:** Removed Codecov coverage upload/configuration
  and SonarQube Cloud repository configuration. CI retains a console-only
  coverage summary. External analysis/telemetry integrations are prohibited by
  the privacy guardrails; the local SonarQube Community Build runner remains
  opt-in.
- **Agent harness simplification:** Removed duplicate project-local general
  skills, specialist role agents, auto-orchestration state/run packets, and the
  test ledger. Retained only the DICOM Viewer-specific agent smoke skill in
  both supported skill locations.
- **Periodic local assurance:** Fixed pre-push ref input reuse so the main-only
  full scanner suite cannot be skipped after the metadata guard consumes
  stdin. Main updates now get a non-blocking reminder when the ignored local
  SonarQube Community Build record is missing or older than 30 days; the check
  never contacts SonarQube or requires a token.

## 2026-07-14

- **Optional local SonarQube Community Build runner:** Added `scripts/run_local_sonarqube.py` plus isolated `tools/sonarqube/sonar-project.properties` for opt-in local analysis. The runner uses `SONAR_TOKEN`, preflights the service, selects a native or Docker scanner, records the last successful submission in ignored `.sonar-local/last-analysis.json`, and offers opt-in pytest coverage. It is intentionally excluded from automatic hook execution and CI because a local scan may be slow. SonarQube Cloud was later removed under the 2026-07-16 local-first policy.

## 2026-07-11

- **Backlog history split:** `TO_DO.md` was converted back to an active-backlog-only checklist: removed the top `Changes:` narrative and removed fully completed `[x]` task rows. Completed user-visible changes belong in `CHANGELOG.md`; maintainer/process changes belong here; detailed implementation records belong in plans, info docs, or bug-investigation notes.

## 2026-06-16

- **Static typing cleanup:** Swept basedpyright back to **0 errors** in `src/` and `scripts/` after the refactor/PS3.15/nuclear work had regressed to 246 errors. Categories included `Tag` to `BaseTag` annotation fixes, `TYPE_CHECKING` app imports, type arguments, Qt builder-pattern directives, and defensive `None` guards. Full pytest at the time: **1008 passed / 17 skipped**.
- **Doc feature coverage tooling:** Added `scripts/check_doc_feature_coverage.py`, a report-only menu/`QAction` label to `user-docs/` coverage heuristic with `--fail-under` support, tests, and HARNESS documentation.
- **Changelog hygiene:** Consolidated duplicate `[Unreleased]` third-level headings in `CHANGELOG.md`; doc-garden duplicate count returned to 0.
- **User-doc coverage:** Added topic guides for de-identified export, measurements/annotations, keyboard shortcuts, multi-window layouts, the general Export dialog, and the DICOM Tag Viewer. Extended repo-harness doc-garden checks to report missing/stale `Last updated:` metadata on required user guides.

## 2026-06-04

- **UX maintenance sweep:** Updated W/L status-bar and preset access notes after status bar center readout changed to numeric W/L, right-pane `Presets...` moved beside `Use rescaled values`, and W/L presets were exposed from the View menu and Quick W/L dialog.
- **Workflow fixes tracked:** Recorded close-out for cut/paste same-slice positioning, ROI resize handle cleanup on delete/cut, large-file cancel-before-load, Edit -> Cut, canceled folder-load index skip/toast, and compact W/L preset labels. User-visible entries remain in `CHANGELOG.md`; implementation details remain in linked plans/tests.
