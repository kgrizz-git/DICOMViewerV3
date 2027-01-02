# In-App Sample and Demo DICOM Data Menu Plan

**Status:** Draft — Phase 0 gates pending; supports the **P2** item in [`dev-docs/TO_DO.md`](../../TO_DO.md) (Automated QA & pylinac)
**Last updated:** 2027-01-01
**Related:** [`user-docs/USER_GUIDE_QA_PYLINAC.md`](../../../user-docs/USER_GUIDE_QA_PYLINAC.md#reference-data-for-pylinac-catphan-quart-nm--nmqc), [`dev-docs/info/PYLINAC_CATPHAN_AND_NUCLEAR_MODULES.md`](../../info/PYLINAC_CATPHAN_AND_NUCLEAR_MODULES.md), [`dev-docs/PHI_PII_REPOSITORY_GUARDRAILS.md`](../../PHI_PII_REPOSITORY_GUARDRAILS.md), `src/utils/doc_urls.py`, `src/gui/main_window_menu_builder.py`

---

## Goal and success criteria

Give users a discoverable, safe way to obtain sample DICOM data without leaving the app or hunting through the repository.

Success means:

- **File** has one clearly named entry: **Sample & Demo DICOM Data…**.
- The dialog shows the reviewed in-repo ACR phantom data (`sample-phantom-data-committed/deid-phantoms/`) with actions to **open a local folder** (when a local copy exists), **download** it to a writable location, or **copy/open the GitHub folder link**.
- **Installed/frozen executables work without a repo checkout:** users who download the app (not the source tree) do not ship `sample-phantom-data-committed/` and have no repository root. For them, **Download from GitHub** over HTTPS from a single immutable release asset ZIP is the primary path, links/copy work, and no menu/dialog action depends on a local checkout existing. A local `sample-phantom-data-committed/` copy is only an **Open local folder** convenience shortcut when present.
- The dialog lists select externally hosted demo/sample DICOM sets as links with provenance and dataset notes, without silently downloading third-party data in v1.
- The **File** menu plus the Quick Start Guide/`USER_GUIDE.md` pointer give users a discoverable route to the dialog and data sources; an optional shortcut from the ACR CT/MRI source prompts is deferred to **Slice C** (post-v1, optional, not required for v1 or TO_DO closeout; see T4.1).
- User docs list the same sources and explain what each dataset is, its format, and its licensing/terms.
- No network call blocks the GUI; downloads show progress, can be cancelled, verify expected files, and fail safely with actionable messages.
- Tests cover the catalog, menu/signal wiring, dialog actions, downloader (including path-safety and cancellation), and docs links.

---

## Current state and constraints

- Committed sample data lives at `sample-phantom-data-committed/deid-phantoms/` (`ct/series-001`: 25 instances; `mr/series-001..005`: 2/1/9/22/11 instances; 70 DICOM files, ~20 MB; `sample-phantom-data-committed/` has 71 tracked files including its README). It is de-identified ACR CT/MRI phantom data under PS3.15 Standard share with human pixel review recorded 2026-08-29; exact DICOM paths are allowlisted in `.gitignore`, and SHA-256 hashes are in `security/approved-media-sha256.json`. The sample README marks the files as **not diagnostic studies** and has no separate license text; Phase 0 must confirm the user-facing attribution/licensing wording.
- **`SampleDICOMData/` protection is incomplete** even though existing docs claim the whole tree is ignored (`user-docs/USER_GUIDE_QA_PYLINAC.md` and `CHANGELOG.md`): `.dcm` files inside are ignored by the global `*.dcm` rule, but the directory itself, ZIPs, and extensionless DICOM files are not, and `scripts/check_no_phi_artifacts.py` has no `SampleDICOMData/` forbidden-root or required-ignore entry. The app will **not** use a repo-local default destination (see Design), so this is a documentation/guardrail cleanup task, not a blocker for downloads; reconcile the docs and either add explicit `.gitignore` + artifact-gate protection or reword the docs accurately.
- The PyInstaller spec currently bundles `resources`, not `sample-phantom-data-committed/`; installed/frozen executable users therefore have no local phantom folder and must get the data through GitHub download or links. Do not assume the app is running from a repository checkout, and never use installation directories such as `Program Files` as the default download destination (they are commonly read-only).
- `user-docs/USER_GUIDE_QA_PYLINAC.md` already documents the pylinac CatPhan/Quart bucket and IAEA NMQC archive, but does not yet surface the committed repo folder, `pydicom-data`, or a general public archive pointer.
- Online-doc URLs live in `src/utils/doc_urls.py` (`GITHUB_BLOB_BASE` points at `main` and is asserted by `tests/test_docs_config_alignment.py`). Keep that docs base unchanged; the immutable sample-data release-asset URL is a separate catalog constant in Phase 1 so doc links and sample downloads can use different refs without conflict. Menu actions route through `main_window_menu_builder.py` → `app_signal_wiring.py` → a `FileOperationsMixin` handler in `src/main_app_ui_and_files.py` → `src/gui/actions/dialog_actions.py` → `DialogCoordinator`.
- No bundled sample data should be copied into a user's study index automatically. The dialog only downloads/extracts files; it does not add them to Recent or the study index. Opening a series uses the normal open path, so existing study-index auto-add behavior applies only if the user previously enabled that consent.
- External datasets have their own licenses and terms; the app should link/copy/open them in the browser rather than redistribute or auto-download them in v1. TCIA carries a data-use agreement and clinical-data expectations, so defer it from v1.
- There is no network-fetch code in `src/` today (and no `QStandardPaths` usage); this feature introduces the first user-initiated HTTPS download path and needs an explicit security/privacy review. `requests` is already pinned in `requirements.in`, so no new dependency is needed.
- The TO_DO item's "Collect & curate a demo/test DICOM image set" dependency is already satisfied for the committed ACR CT/MRI set; remaining provenance URLs there are separate docs work and do not block this plan.

---

## Design

### Entry points

1. **File → Sample & Demo DICOM Data…** — primary entry, grouped with the other open actions near **Open Study Index…** in the File menu.
2. **Quick Start Guide and `USER_GUIDE.md` topic link** to the QA reference-data section (Help → Documentation opens the bundled `USER_GUIDE` page when available and otherwise `USER_GUIDE.md` on the GitHub hub; add a hub/topic pointer rather than changing that action's target).
3. **ACR CT/MRI source prompts** — deferred optional secondary button such as **Sample data…** (Slice C, post-v1); v1 ships the File menu plus docs/Quick Start pointer, matching the TO_DO item's "and/or" wording.

### Dialog layout (v1)

A modal `QDialog` with two sections; keep all actions explicit and usable with keyboard:

- **Repository ACR phantom samples**
  - Summary: ACR CT (25 files) and ACR MR series (45 files across five series), total size, provenance note, and a link to the GitHub folder.
  - Actions: **Download from GitHub** (always available in Slice B onward, primary for installed executables), **Open local folder** (enabled only if the folder exists in a source checkout or a previous download), **Open CT series in viewer** / **Open MR series in viewer** for downloaded/local paths, **Copy GitHub link**, and **Open GitHub folder**. When no local copy exists, the row explains that the samples can be downloaded from GitHub and never disables the download/link actions.
  - Download target: always default to a **user-writable** folder, never the repo root or install directory: `[Documents]/RadishDICOMViewer/SampleDICOMData/acr-phantoms/` via `QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation)`, with an app-data fallback if that returns empty; the fixed subfolder avoids mixing with the existing `SampleDICOMData/pylinac_demo_data/` mirror layout. Users may choose another folder with `QFileDialog.getExistingDirectory`; remember the last destination. Promotion target inside that base folder is `ct/series-001/` and `mr/series-001..005/`.
  - Local-checkout detection: add a helper such as `local_sample_root() -> Path | None` that returns `None` whenever `getattr(sys, "frozen", False)` (even if repo markers happen to exist beside the executable) and otherwise checks for repo markers (`sample-phantom-data-committed/deid-phantoms` plus `.git` or `AGENTS.md`) before returning the path. Do not walk parents from `__file__` in frozen builds. Unit-test frozen-simulated (`sys.frozen = True` with markers present), source-checkout, and missing-folder cases.
  - **Open CT/MR series in viewer** for a known path uses `open_files_from_paths_requested.emit([series_path])` → `dialog_actions.open_files_from_paths` → `_file_series_coordinator.open_files_from_paths` (the same path used by the study-index browser), not the payload-less `open_folder_requested` folder picker.
- **Other public sample DICOM**
  - Table/list of external sources: pylinac CatPhan 503/504/600/604 and Quart DVT ZIPs; IAEA NMQC `Simulated_images.zip`; `pydicom-data` test files. Each row states modality/purpose, host, and that terms/licensing belong to the source. TCIA is deferred from v1.
  - Actions per row: **Open in browser** and **Copy link**; no automatic third-party downloads in v1.
  - User-facing provenance/privacy note for the repository samples: PS3.15 Standard-share de-identified ACR phantom data for pylinac QA/decoder testing, **not for diagnostic use**; link to `sample-phantom-data-committed/README.md`; explain download is user-initiated HTTPS to GitHub only, uploads no study data, and has no telemetry.
  - A prominent note: pylinac provides **no** ACR CT/MRI demo, so ACR analysis still requires user-supplied or third-party phantom data.

### Download behavior (repository samples)

- **Single source in v1: one immutable release-asset ZIP**, e.g. `sample-data-v1.zip` on an immutable `sample-data-v1` GitHub Release/tag built from the reviewed committed `deid-phantoms/` folder, with one SHA-256. The expected-member manifest is embedded in the app (see below), not inside the ZIP; the ZIP contains only the 70 approved DICOM files. One request works identically for installed/frozen executables. There is **no raw-URL fallback in v1**; if release-asset publishing is rejected in Phase 0, stop and re-scope the plan rather than silently adding 70 raw requests.
- Publishing/verification: Phase 0 defines and runs a small checked-in build/verify script or workflow step that builds the ZIP from the hash-verified committed folder, checks every member's path/SHA-256 against `security/approved-media-sha256.json` and the catalog, records the ZIP SHA-256, and uploads it to the `sample-data-v1` release. Published assets are immutable; changes create `sample-data-v2` and a catalog update. **Release ordering:** the `sample-data-v1` release asset must exist before any app release/slice that enables the Download button; Slice A (links/open/copy only) can ship before it.
- The runtime catalog/manifest is embedded in the app and never read from the local repo. Do not scrape HTML or accept arbitrary user URLs.
- **Network privacy/security:** only user-initiated HTTPS requests (no study data uploaded, no telemetry); TLS verification stays enabled (never `verify=False`); send a defined `User-Agent`; set connect/read timeouts; enforce response and uncompressed-size caps plus an entry-count cap from the manifest. Allowed host allowlist: initial `github.com` release URL plus the GitHub asset redirect hosts (verify the live chain in Phase 0; expected `objects.githubusercontent.com` and/or `release-assets.githubusercontent.com`). Disable automatic redirects or inspect every hop and reject any other host. Do not log full URLs with query tokens; log host/status/safe messages only.
- Run the download in a background worker following an existing repo Qt worker-thread pattern, stream to a sibling temp directory on the destination filesystem (same-volume rename), show progress, and allow cancel. Validate ZIP members against the embedded exact-name manifest rather than relying only on generic path rules; reject absolute/`..` paths, Windows reserved device names, drive-relative paths, duplicate/case-colliding entries, and symlinks.
- Verify expected relative paths, file count, total size, and SHA-256 hashes before promoting the temp tree to the destination. If the destination already contains a complete verified copy, offer **Open existing** without re-downloading; only re-download on explicit user request. If it exists but is incomplete, require an explicit choice (replace or choose another folder) — never silently merge or overwrite unrelated files. Reject or explicitly resolve symlinked destination directories.
- Define cleanup/shutdown: on cancel, network/checksum failure, dialog close, app quit, or worker teardown, remove the sibling temp tree and wait for the thread; report permission-denied, read-only destination, disk-full, and very-long/non-ASCII destination-path errors clearly.
- After success, offer **Open in Viewer** → emit `open_files_from_paths_requested` for the chosen CT/MR series folder (or let the user pick CT/MR subfolders from the dialog).
- On offline, timeout, partial download, or checksum mismatch, retain no broken partial destination and keep links/copy actions usable.

---

## Task graph and phases

**Suggested delivery slices:**

- **Slice A** = Phase 1 + Phase 2 + T4.2/T4.3 docs (File menu dialog, GitHub link/copy, external links, optional local-copy shortcut). The **Download from GitHub** action is hidden/not wired until Slice B's immutable asset exists.
- **Slice B** = Phase 3 (publish `sample-data-v1` release asset, downloader, frozen smoke).
- **Slice C** = Phase 4 T4.1 optional ACR-prompt affordance, deferred post-v1. It is **not** scheduled or required for the TO_DO item; it exists only as an optional follow-up in this plan. If we decide to implement it later, write a small focused follow-up or update this plan then.

The TO_DO item stays open until Slice A + B land (or is split accordingly); Slice C does not block closeout.

### Phase 0 — Catalog and decisions (blocking)

- [ ] **(P0.1)** Confirm the committed sample manifest (relative paths within `deid-phantoms/` — 70 DICOM files, excluding `sample-phantom-data-committed/README.md`; per-series counts; byte size; SHA-256 values from `security/approved-media-sha256.json`) and decide where the catalog module and expected hashes live so tests catch drift when sample data changes. The runtime catalog must be self-contained and must not require the repository tree on disk.
- [ ] **(P0.2)** **Hard gate — immutable release asset:** approve and define `sample-data-v1` as an immutable GitHub Release asset ZIP built from the reviewed `deid-phantoms/` folder (naming, build/verify script, who publishes it, and member-hash check against `security/approved-media-sha256.json`). Confirm exact GitHub download/redirect hosts from a live chain. There is no raw-URL fallback in v1; if release-asset publishing is rejected, stop and re-scope rather than shipping a non-immutable `main`-ref download. The asset must exist before any app release/slice enables Download.
- [ ] **(P0.3)** Confirm destination/persistence: default `Documents/RadishDICOMViewer/SampleDICOMData/acr-phantoms/` via `QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation)` with an app-data fallback when empty, user-overridable via `QFileDialog.getExistingDirectory`; decide `ConfigManager` persistence vs. per-session. Never use a repo-local or install-directory default. `QStandardPaths` is new to `src/`; include a fallback test.
- [ ] **(P0.4)** Confirm third-party list scope (pylinac bucket, IAEA NMQC, `pydicom-data`; TCIA deferred) and exact user-facing provenance/licensing/privacy wording: repository sample is PS3.15 Standard-share de-identified ACR phantom data, **not for diagnostic use**, source README has no license text (decide whether the app states "provided for QA/decoder testing; see repository README" or records an explicit license); user-initiated HTTPS to GitHub only, no study upload/telemetry.
- [ ] **(P0.5)** Reconcile `SampleDICOMData/` docs/guardrails cleanup (not a blocker for downloads because the app default is user Documents): `.dcm` files inside are already covered by global `*.dcm`, but the directory/ZIPs/extensionless files are not and `scripts/check_no_phi_artifacts.py` has no entry. Choose either adding explicit `.gitignore` + artifact-gate forbidden/required rules + protected-root guidance (`AGENTS.md`, `PHI_PII_REPOSITORY_GUARDRAILS.md`), or correcting the user-guide/CHANGELOG claim to say only `*.dcm` is ignored. Do not repeat the existing "whole tree is gitignored" claim without the fix.
- [ ] **(P0.6)** Gate 0: maintainer sign-off on P0.2–P0.4; record final decisions in this plan (and `dev-docs/info/` if a new reference note is needed) before UI work starts.

### Phase 1 — Qt-free catalog and URL helpers

- [ ] **(T1.1)** Add a Qt-free catalog module (for example `src/utils/sample_dicom_catalog.py`) with structured dataset records: id, title, description, category, modality, relative path, file count, size/size label, GitHub page/tree URL, immutable release-asset ZIP URL/SHA-256, member manifest, and external links. Keep `src/utils/doc_urls.py` / `GITHUB_BLOB_BASE` (docs `main` ref) unchanged so `tests/test_docs_config_alignment.py` stays valid; define the sample asset tag and repo folder URL as separate catalog constants (owner/repo consistent with `GITHUB_BLOB_BASE`). Do not refactor shared doc URL constants in this PR.
- [ ] **(T1.2)** Add unit tests (`tests/test_sample_dicom_catalog.py`) comparing the catalog DICOM manifest with the 70 tracked files under `sample-phantom-data-committed/deid-phantoms/` (excluding the folder README) and `security/approved-media-sha256.json` with no network access; assert every external URL is `https` and no entry has an absolute local path. Add the catalog-vs-`user-docs/USER_GUIDE_QA_PYLINAC.md` URL drift test together with T4.2 in Slice A so the public external-sample URL table and catalog land in the same slice (the committed-folder GitHub URL and immutable release-asset URL stay catalog-only).
- [ ] **(T1.3)** Verify the catalog has no Qt or app-shell import and respects the `utils/` dependency boundary; confirm the planned `src/core/sample_data_download.py` → `utils.sample_dicom_catalog` edge is allowed by `scripts/check_architecture_boundaries.py` before locking module locations.

### Phase 2 — Menu action, signal wiring, and dialog

- [ ] **(T2.1)** Wire the full handler chain: add `sample_dicom_data_requested = Signal()` to `MainWindow` (`src/gui/main_window.py`); add **File → Sample & Demo DICOM Data…** in `src/gui/main_window_menu_builder.py` with status tip; connect it in `src/gui/app_signal_wiring.py` to a `FileOperationsMixin._open_sample_dicom_data` handler in `src/main_app_ui_and_files.py` that delegates to `src/gui/actions/dialog_actions.py` → `DialogCoordinator`. Add a `HandlerCase` in `tests/main_mixin_delegation_cases_handlers.py` and update `tests/test_main_signal_wiring.py` per `src/gui/AGENTS.md`.
- [ ] **(T2.2)** Add `src/gui/dialogs/sample_dicom_data_dialog.py`: two sections with dataset rows, provenance/privacy copy, **Open local folder**, **Open CT series in viewer** / **Open MR series in viewer**, **Copy GitHub link**, **Open GitHub folder**, per-row external **Open in browser** / **Copy link**, and (Slice B) **Download from GitHub**; match existing dialog styling/theme conventions and keep labels accessible. Slice A hides/disables Download until the immutable asset is published.
- [ ] **(T2.3)** Implement `local_sample_root()`: returns `None` whenever `getattr(sys, "frozen", False)` even if repo markers exist beside the executable; otherwise requires repo markers (`sample-phantom-data-committed/deid-phantoms` plus `.git` or `AGENTS.md`). Add saved/downloaded destination detection. **Open in Viewer** emits `open_files_from_paths_requested.emit([series_path])` (existing `dialog_actions.open_files_from_paths` path), not the `open_folder_requested` picker. Keep open/copy-GitHub/external-link actions enabled when no local folder is found.
- [ ] **(T2.4)** Add focused GUI tests (`tests/gui/test_sample_dicom_data_dialog.py`): menu action exists in the File menu and emits the signal; coordinator opens the dialog; mocked `QDesktopServices`/clipboard cover open/copy actions and exact clipboard URL; local-missing vs. local-present states; `sys.frozen = True` returns `None` even with markers; `QStandardPaths` empty fallback; open-in-viewer emits `open_files_from_paths_requested` with the expected folder; no analysis or file I/O on dialog construction.

### Phase 3 — Release asset and in-app repository download

- [ ] **(T3.0)** Add the checked-in build/verify script (or documented command/workflow step) for the `sample-data-v1` asset ZIP: build from the hash-verified committed `deid-phantoms/` folder, verify member paths/SHA-256 against catalog + `security/approved-media-sha256.json` (no network in PR CI), record ZIP SHA-256, upload immutable asset, and document release ordering/versioning (`sample-data-v2` for later changes). Publish `sample-data-v1` before wiring the Download button.
- [ ] **(T3.1)** Add a Qt-free download/verify module (for example `src/core/sample_data_download.py`) for the single immutable release-asset ZIP: HTTPS with TLS verification, manual/validated redirects against the Phase 0 host allowlist (`github.com` plus expected `objects.githubusercontent.com` / `release-assets.githubusercontent.com` asset hops), timeouts, response/uncompressed-size/entry-count caps, ZIP SHA-256 check, and extraction restricted to exact manifest member paths (reject `..`/absolute paths, reserved Windows names, drive-relative paths, duplicate/case-colliding entries, symlinks, extra entries). Use pinned `requests` or stdlib `urllib`; no new dependency and no raw-URL fallback.
- [ ] **(T3.2)** Add a background worker (for example `src/gui/dialogs/sample_data_download_thread.py`) with progress/error signals, following an existing repo Qt worker pattern (`tag_export_union_worker.py` / `cine_export_encode_thread.py`); ensure clean shutdown and `wait()` on dialog close/app quit.
- [ ] **(T3.3)** Wire **Download from GitHub** / cancel / retry / open-existing into the dialog; disable duplicate downloads while active; report success path and offer **Open in Viewer**. Download must not inspect or require a local checkout or `__file__`-relative sample folder.
- [ ] **(T3.4)** If a persisted destination is chosen in Phase 0, add the minimal `ConfigManager` path getter/setter with round-trip tests; otherwise keep the chosen path session-local. Test the empty-`QStandardPaths` app-data fallback.
- [ ] **(T3.5)** Add tests (`tests/test_sample_data_download.py` + GUI worker/dialog tests): mocked ZIP download success with SHA-256 + member verification; checksum mismatch; manifest path escapes/reserved names/drive-relative paths/duplicates/case collisions/symlinks/extra entries; ZIP response/uncompressed-size/entry-count caps; allowed redirect hosts plus rejection of any other redirect hop; HTTP 404/500/malformed `Content-Length`; timeout/network error; disk-full/permission-denied; non-ASCII and very-long Windows destination paths; cancellation cleanup; complete verified copy on second run opens existing without re-downloading; incomplete destination requires explicit choice; dialog/app close and worker shutdown mid-download; no local-repo path available; config persistence; clipboard exact URL; no UI-thread blocking; URLs/query tokens not logged. No live network calls in unit tests.
- [ ] **(T3.6)** Verify the frozen/no-checkout path end to end on **both Windows and macOS** built executables where no `sample-phantom-data-committed/` exists: confirm Download/link actions available, download from the release asset, verify files/checksums, open CT/MR series, and note any macOS Gatekeeper/quarantine behavior (expected no-op for extracted data). Extend the existing `src/frozen_app_smoke.py` / `scripts/check_frozen_app.py` mechanism where non-interactive coverage is practical rather than adding a separate smoke path; record manual results in smoke notes.
- [ ] **(T3.7)** Focused independent privacy/security review of the downloader (host allowlist/redirects, TLS, size/path safety, logging/dialog content) before merge, per `AGENTS.md` optional delegation guidance.

### Phase 4 — Docs, guardrails, and deferred QA affordance

- [ ] **(T4.1) (Slice C, optional post-v1 — not scheduled or required for v1/TO_DO closeout):** optionally add a **Sample data…** helper to the ACR CT/MRI source-prompt `QMessageBox` blocks in `src/gui/qa_app_facade.py` (`open_acr_ct_phantom_analysis` / `open_acr_mri_phantom_analysis`; the batch flows use checkbox-list selectors and are out of scope here). If later adopted, write a small focused follow-up or update this plan, specify that it opens the dialog and returns to the prompt without auto-starting analysis, and cover it in the existing QA flow/dialog tests. Prefer leaving the long prompt blocks unchanged in v1.
- [ ] **(T4.2)** Update `user-docs/USER_GUIDE_QA_PYLINAC.md` reference-data section with: the committed repo folder and GitHub URL, File menu instructions, release-asset download explanation, pylinac bucket links, IAEA NMQC, `pydicom-data`, provenance/licensing/"not for diagnostic use"/privacy notes, and the "pylinac has no ACR CT/MRI demo" note. Add the catalog/docs URL drift test here (as noted in T1.2) so the public external-sample URL table stays in sync with the catalog.
- [ ] **(T4.3)** Update `resources/help/quick_start_guide.html` with a short pointer (and substitute any new `{doc_*}` placeholder in `QuickStartGuideDialog` per `tests/test_doc_urls_resolve.py`), plus a `USER_GUIDE.md` topic pointer to the QA reference-data section.
- [ ] **(T4.4)** Update `dev-docs/orchestration/AGENT_SMOKE.md` with manual smoke steps for source-checkout and installed/no-checkout paths; include Windows + macOS frozen checks from T3.6.
- [ ] **(T4.5)** On completion, add the user-visible `CHANGELOG.md` entry, remove the TO_DO backlog item, update the "Collect & curate a demo/test DICOM image set" item to note this plan resolved the committed-set access and remaining provenance URLs are separate, and move this plan to `dev-docs/plans/completed/` per repository closeout rules.
- [ ] **(T4.6)** Apply the P0.5 `SampleDICOMData/` docs/guardrail cleanup (explicit ignore + artifact-gate entries + protected-root docs, or accurate docs correction), including the stale CHANGELOG claim; never make it the app's download default.

---

## Verification

| Check | Command / test |
|-------|----------------|
| Catalog, URL, and downloader unit tests | `python -m pytest tests/test_sample_dicom_catalog.py tests/test_sample_data_download.py tests/test_doc_urls.py tests/test_docs_config_alignment.py tests/test_user_docs_links.py tests/test_doc_urls_resolve.py -v` |
| GUI/menu/wiring tests | `python -m pytest tests/gui/test_sample_dicom_data_dialog.py tests/test_main_signal_wiring.py tests/test_main_mixin_delegation.py tests/gui/test_dialog_coordinator.py -v` |
| Docs links | `python scripts/check_user_docs_links.py` |
| Repo harness | `python scripts/check_repo_harness.py` |
| Architecture boundaries | `python scripts/check_architecture_boundaries.py` |
| Manual smoke (source checkout) | File → Sample & Demo DICOM Data…: open/copy links, verify local-copy shortcut, download to `Documents/RadishDICOMViewer/SampleDICOMData/acr-phantoms/`, verify checksums, open CT/MR series, complete-copy second run, cancel mid-download, test offline/error message |
| Manual smoke (installed/frozen executable, no repo — Windows + macOS) | Run each built executable where no `sample-phantom-data-committed/` exists: File → Sample & Demo DICOM Data…, confirm download/link actions are available, download from GitHub release asset to a user-writable folder, verify checksums, open CT/MR series, note macOS Gatekeeper/quarantine behavior |

---

## Risks and mitigations

| Risk | Mitigation |
|------|------------|
| GitHub ref or sample files change and in-app download breaks/checksum drift | Immutable `sample-data-v1` release asset (no `main`-ref downloads), central catalog manifest, tests comparing to tracked files + approved hashes with no network, explicit asset verification/versioning, and clear errors on mismatch. |
| UI freezes or partial/broken data on the UI thread | Background worker with progress/cancel, temp staging, same-volume promotion, and no broken partial tree left as complete. |
| Downloaded data accidentally staged or mixed with PHI | App default always writes to user Documents/app-data, never tracked repo paths; reconcile `SampleDICOMData/` docs/guardrails (note `*.dcm` already ignored but directory/ZIPs are not); dialog does not add to Recent/study index; external links only (no third-party redistribution). |
| Third-party licensing/terms or patient-data concerns | Link/copy/open only for external sets, show source/provenance/"not for diagnostic use" notes, defer TCIA from v1, confirm committed-set attribution/license wording in Phase 0, and keep existing PHI/artifact guardrails. |
| Menu/dialog clutter or duplicated URLs | One File entry + Quick Start/`USER_GUIDE.md` pointer; single catalog module feeds UI and docs, with a drift test between catalog URLs and user docs. |
| First network code in `src/` introduces TLS/redirect/SSRF/file-write risks | Single immutable release asset, exact GitHub host/redirect allowlist (including asset redirect hosts), TLS verification always on, timeouts/response/uncompressed/entry caps, exact-manifest zip-slip-safe extraction, no URL token logging, and an independent security/privacy review before merge. |
| Frozen-build path differences: installed users have no repo source or phantom files | Treat GitHub release-asset download/link as primary, keep the manifest/asset URL embedded in the app, resolve destinations via `QStandardPaths` with app-data fallback (never install/repo dirs), test with `sys.frozen = True` and no local folder, and run built-executable smoke tests on Windows and macOS with no checkout present. |

---

## Phase 0 decisions complete the plan

No product questions remain open for implementation: P0.1–P0.6 are the blocking gates, with Gate 0 sign-off on the immutable release asset (P0.2), user-writable destination (P0.3), and provenance/licensing/privacy wording (P0.4). If the release asset is rejected at P0.2, stop and re-scope rather than substituting 70 raw-URL requests.

---

## Changelog (this plan file)

| Date | Change |
|------|--------|
| 2026-12-21 | Initial draft for File menu sample/demo DICOM data dialog, in-repo download, and user-docs links |
| 2026-12-21 | Incorporated reviewer findings: `SampleDICOMData/` protection, release-asset ZIP vs raw-URL fallback, `open_files_from_paths_requested` path, `local_sample_root()` frozen detection, full menu/mixin wiring, catalog/docs drift test, explicit network/security and destination semantics, expanded tests, delivery slices |
| 2026-12-21 | Second review pass: made immutable `sample-data-v1` release asset a hard gate with no raw fallback, corrected `SampleDICOMData/` ignore wording (`*.dcm` covered, directory/ZIPs not), dropped repo-local default for a user Documents/app-data subfolder, added license/"not diagnostic"/study-index/redirect-host/log-safety details, kept docs URL ref independent, deferred QA prompt button to Slice C, added ZIP caps/second-run/non-ASCII/frozen Windows+macOS smoke details, and fixed test path references |
| 2026-12-21 | Clarified v1 discoverability wording: File menu + Quick Start/`USER_GUIDE.md` are the v1 route; the ACR-prompt **Sample data…** helper is an unscheduled, optional Slice C follow-up only |
| 2026-12-22 | Review pass fixes: aligned action naming (**Open local folder**), corrected destination/promotion path, sequenced the catalog/docs URL drift test with T4.2, corrected Help → Documentation behavior, clarified Slice C prompt scope, and tightened status/changelog wording |
| 2026-12-24 | Clarified that the expected-member manifest is embedded in the app and the release ZIP contains only the 70 approved DICOM files |
