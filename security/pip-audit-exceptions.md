# Temporary pip-audit Exceptions

**Last reviewed:** 2026-12-25

This file is the single source of truth for dependency-scan suppressions. The `ci.yml` `--ignore-vuln` flags (app and PHI-tooling jobs), with `osv-scanner.toml` (`[[IgnoredVulns]]`, each with a reason and an `ignoreUntil` date) must match it. `tests/test_osv_scanner_config.py` enforces that. OSV also suppresses the aliases of an ignored ID, so `PYSEC-2026-2266` covers `CVE-2026-32711` and `GHSA-v856-2rf8-9f28`, and `GHSA-rr9w-vmjp-9cg9` covers `CVE-2026-137940`.

These exceptions keep the dependency-audit workflow actionable while compatibility work is completed. They are not assertions that the vulnerabilities are harmless, and they do not suppress Grype, Semgrep, or runtime PHI protections.

| Advisory | Affected package | Fixed version | Why the project cannot upgrade yet | Remove the exception when |
|---|---|---:|---|---|
| `PYSEC-2026-2266` | `pydicom 2.4.5` | `2.4.5` (backport) and `3.0.2`; `GHSA-v856-2rf8-9f28` lists both, the PYSEC record only `3.0.2` | **False positive (reviewed 2026-12-25).** A crafted DICOMDIR could make `FileSet` read, copy or move files outside its folder. pydicom 2.4.5 carries the upstream backport of the fix: a DICOMDIR pointing outside its folder is accepted by 2.4.4 and refused with `PermissionError` by 2.4.5 and 3.0.2. The app never uses `pydicom.fileset`. Moving to pydicom 3 stays blocked because `pylinac` declares `pydicom<3` (confirmed in pylinac 3.51.0) and the upgrade requires the documented verification plan. The `pydicom>=2.4.5` floor in `requirements.in` must not be lowered. | The advisory record lists 2.4.5 as fixed and the scanners stop reporting it, **or** a compatible Pylinac release permits pydicom 3 and the dependency-bump / ACR-QA verification is complete. |
| `CVE-2026-137940` / `GHSA-rr9w-vmjp-9cg9` | `pillow 13.0.0` (app locks and the PHI-tooling environment) | `13.1.0` (not yet released, scheduled for 2027-01-02; upstream fix `f1d7ae17507a9131ee5f7599dd045a6ef4d40e08`) | Pillow `ImageMath` integer divide/modulo can trap (`SIGFPE`) on `INT32_MIN / -1` from a crafted mode-`I` TIFF. **Dated reachability review (2026-12-25):** no `ImageMath` divide/modulo caller exists in `src/`, `scripts/`, `tests/`, or the app/PHI venvs. App venv (Pillow 13.0.0) `GifImagePlugin` does not import `ImageMath`, and app code never calls `Image.open` on user-supplied files. Any new `ImageMath` caller or dependency update invalidates this reasoning; re-check reachability before extending the date. The isolated PHI-tooling environment moved to Pillow 13.0.0 with `presidio-image-redactor 0.0.62`; no installed package there imports `ImageMath` (checked 2026-12-24). | Pillow `>= 13.1.0` (or the advisory's actual fixed release) is available. Lock it in the app, remove the `osv-scanner.toml` `GHSA-rr9w-vmjp-9cg9` entry and both `ci.yml` `--ignore-vuln CVE-2026-137940` flags, re-run both audits without them, then remove this row. |

Previously excepted and **removed on 2026-09-07** after a workflow audit found they no longer match anything in the audited dependency set (`requirements.txt`, `requirements-dev.txt`, `requirements-build.txt`): `PYSEC-2026-2132` (click), `CVE-2026-52870` / `CVE-2026-52869` / `CVE-2026-59950` (all `mcp 1.23.3`, a transitive dev-only dependency of Semgrep). Re-run without the corresponding `--ignore-vuln` before re-adding any of them.

Previously excepted and **removed on 2026-12-24**: the PHI-lane rule that tolerated Pillow 12.x advisories fixed in 13.0.0, with its script `audit_phi_tools.py`. `presidio-image-redactor 0.0.62` allows Pillow 13.

## Monitoring and review

- Dependabot checks root Python requirement files monthly (on the 1st, 03:00 UTC) for version updates; security-update PRs for vulnerable dependencies are not tied to that schedule. It already has an open Pylinac update PR; review every Pylinac or Semgrep update PR against this table before merging.
- The `pip-audit` workflow runs weekly at 06:00 UTC and on requirement changes. The blocking-job exceptions are intentional and explicit in the workflow so new findings still fail CI.
- The job resolves package metadata from PyPI live. A PyPI outage can fail it with a `ServiceError` (observed 2026-09-28: `503 … Backend is unhealthy for url: https://pypi.org/pypi/sqlcipher3/0.6.2/json`) — that is infrastructure flakiness, not a security finding; re-run the failed job before investigating dependencies.
- Reassess the Pillow exception no later than **2027-01-31** and the pydicom exception no later than **2027-03-31**, and immediately after a relevant Dependabot PR or upstream security release.
- Dependabot will create a version-update PR when its monthly check finds a qualifying direct-dependency release. To receive that PR and Dependabot security-alert notifications, the repository owner must watch this repository with **All Activity**, or use **Custom** watch settings with at least **Pull requests** and **Security alerts** enabled. Keep at least one Dependabot PR active (merge, close, or otherwise interact with it) within 90 days: GitHub can pause updates for inactive repositories.

## Required removal process

1. Follow [`dev-docs/plans/completed/DEPENDENCY_BUMP_VERIFICATION_PLAN.md`](../dev-docs/plans/completed/DEPENDENCY_BUMP_VERIFICATION_PLAN.md) for the Pylinac/pydicom path, including clinical QA regression checks.
2. Update the affected requirement and run `pip-audit` without the corresponding `--ignore-vuln` option.
3. Remove the matching workflow exception and this row in the same commit.
