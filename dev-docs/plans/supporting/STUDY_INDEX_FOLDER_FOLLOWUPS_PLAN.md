# Study Index Folder Follow-ups Plan

**Status:** Draft — follow-ups from CodeRabbit review of PR #249  
**Last updated:** 2026-12-21  
**Related:** PR #249 (`fix/thinner-focus-border`, merged as `b6b708a`), `src/core/study_index/index_folder_thread.py`, `tests/gui/test_settings_dialog_width.py`, `tests/test_index_folder_thread.py`

---

## Purpose

Close the two remaining worthwhile non-inline CodeRabbit comments from PR #249 without changing indexing behavior or user-visible UI:

1. **Observability:** `StudyIndexFolderThread` now skips unreadable/non-DICOM/malformed files per file but logs no aggregate count. The guideline says to skip non-DICOM/truncated files with logged counts.
2. **Windows test robustness:** `tests/gui/test_settings_dialog_width.py` builds an eight-component nested path (~300 chars with the pytest temp root), which can exceed the legacy Windows 260-character path limit on machines without long-path support.

---

## Scope

### 1. Aggregate skipped-file logging (`StudyIndexFolderThread`)

- Keep per-file recovery behavior unchanged: read errors, missing Study/SOP Instance UIDs, and conversion errors skip only that file and valid files continue.
- Track separate counts for:
  - `read_errors` (`dcmread` raised),
  - `missing_uids` (non-DICOM / missing `StudyInstanceUID` or `SOPInstanceUID`),
  - `conversion_errors` (`dataset_to_index_row` raised).
- After the loop, if any file was skipped, emit one aggregate log line with counts only — for example:
  `Folder indexing skipped {skipped} of {total_files} file(s) (read_errors={r}, missing_uids={m}, conversion_errors={c})`.
- Never include file paths, names, DICOM values, or exception text in the summary log.
- Add/extend `tests/test_index_folder_thread.py` with a `caplog` test covering all three skip reasons and asserting the aggregate counts appear while no path/filename values do.

### 2. Shorter Windows-safe path in width regression test

- In `tests/gui/test_settings_dialog_width.py`, shorten `deep` (for example five `long_folder_name` components instead of eight `a_rather_long_folder_name` components) so the path stays well below 260 characters even with a long runner temp root.
- Keep the test meaningful: the shortened path must still be long enough that the old unwrapped-`QLabel` implementation would have expanded the Settings content width beyond the window. Verify by temporarily reverting to the label implementation if needed during implementation.
- No production code change in `privacy_storage_settings.py` or `settings_dialog.py`.

### Out of scope

- Folder-index warning fixed failure text (`src/gui/dialogs/study_index_search_panels.py`): the per-file `try` in `index_folder_thread.py` already keeps malformed metadata exceptions out of the dialog, and existing store-level failures already pass through `sanitize_message(..., redact_paths=True)`. Revisit only if a concrete leak is observed.
- No UI or user-guide behavior change; no `CHANGELOG.md` user-visible entry. Record the internal logging/test follow-up in `dev-docs/MAINTENANCE_LOG.md` and archive this plan under `dev-docs/plans/completed/` at closeout.

---

## Tasks

- [ ] **(T1.1)** Add skip counters and one aggregate, path-free log line to `StudyIndexFolderThread.run`.
- [ ] **(T1.2)** Add a caplog regression test for aggregate counts and absence of paths/names; keep existing recovery tests green.
- [ ] **(T2.1)** Shorten the `deep` path in `tests/gui/test_settings_dialog_width.py` while preserving the width regression's sensitivity.
- [ ] **(T3.1)** Run focused tests, ruff, repo harness, and local SonarQube scan; record maintenance-log entry and move this plan to `dev-docs/plans/completed/` in the PR that lands the changes.

---

## Verification

| Check | Command |
|-------|---------|
| Focused tests | `python -m pytest -n 0 tests/test_index_folder_thread.py tests/test_index_folder_real_files.py tests/gui/test_settings_dialog_width.py tests/gui/test_privacy_storage_settings.py -q` |
| Lint | `ruff check src/core/study_index/index_folder_thread.py tests/test_index_folder_thread.py tests/gui/test_settings_dialog_width.py` |
| Harness / boundaries | `python scripts/check_repo_harness.py` and `python scripts/check_architecture_boundaries.py` |
| Local scan | `python scripts/run_local_sonarqube.py --with-coverage` |
