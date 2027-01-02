<!--
⚠️ No patient data (PHI/PII): never add DICOM files, pixel data, study
screenshots, or logs with identifiers. Tests must use synthetic/de-identified
fixtures only.
-->

## Summary

<!-- What does this change do, and why? -->

## Related issues

<!-- e.g. Closes #123 -->

## Changes

<!-- Bullet the notable changes. -->

## Testing

<!-- How did you verify this? Commands, new/updated tests, manual checks. -->

## Checklist

- [ ] No PHI/PII or DICOM study data added anywhere (code, tests, fixtures, screenshots).
- [ ] `ruff`, `basedpyright`, and the test suite pass locally.
- [ ] Documentation impact recorded: relevant `DOC-###` rows in `dev-docs/DOCUMENTATION_INVENTORY.md` were reviewed; canonical docs and mirrors were updated, or a `TRIAGE-###` deferred follow-up is linked. If UI/help-sensitive paths changed with no docs update, include `docs-impact: not needed — <reason>` in this PR body (see `scripts/check_docs_impact.py`).
- [ ] For new/changed visible actions or workflows, `python scripts/check_doc_feature_coverage.py` was reviewed and any decision is in `dev-docs/DOCUMENTATION_TRIAGE.md`; for user-doc changes, `python scripts/check_user_docs_links.py` passes.
- [ ] Public or high-risk contract docstrings changed in this PR were verified against code and tests.
- [ ] Documentation assessment: for a minor/major release or substantial UI/Help change, link a timestamped assessment under `dev-docs/doc-assessments/` (or record a dated waiver with reason and bounded follow-up only when that triggered assessment cannot be completed); otherwise record a dated N/A documentation-impact decision.
- [ ] Commits use GitHub noreply emails (author, committer, and co-authors).
