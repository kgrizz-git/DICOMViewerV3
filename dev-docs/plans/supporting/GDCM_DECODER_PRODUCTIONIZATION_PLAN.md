# GDCM Decoder Release Validation Plan

**Status:** In progress — release evidence and cross-platform validation remaining
**Last updated:** 2026-12-15  
**Priority:** P0 — commercial-release Tier 0 blocker  
**Branch:** `plan/gdcm-decoder-productionization`  
**TO_DO ref:** Release / Product → “Replace GPL `pylibjpeg-libjpeg` with selected `python-gdcm` + verify decode”

## Purpose

The GPL decoder has been replaced locally by `python-gdcm==3.2.6`. This plan covers only the
remaining release evidence: clean builds, independent frozen-artifact validation, corpus testing,
and native-asset license/SBOM review. The completed implementation, decisions, and local evidence
are preserved in the [archived implementation record](../completed/GDCM_DECODER_PRODUCTIONIZATION_LOCAL_IMPLEMENTATION_2026-07-29.md).

## Fixed release contract

- Runtime classic-JPEG support uses `python-gdcm==3.2.6`; JPEG 2000, JPEG-LS, and RLE retain their
  existing non-GPL handlers. Do not reintroduce `pylibjpeg-libjpeg` or a custom GPL decoder.
- The approved synthetic matrix is the canonical frozen smoke input. Lossless outputs require exact
  hashes; the reviewed RGB `.50` and 12-bit JPEG Extended `.51` cases require their independently
  confirmed GDCM/DCMTK/dcm4che hashes.
- The `.51` frozen child process may write exactly `Unsupported JPEG data precision 12\n` to stderr
  and must return the approved pixel hash. Any other stdout/stderr, changed line ending, non-zero
  child exit, or hash mismatch blocks release. Do not suppress process stderr in application code.
- Decoder smoke reports may contain fixture names, transfer-syntax UIDs, handler/package versions,
  shapes, dtypes, hashes, and aggregate metrics only. They must not contain file paths, DICOM
  identity attributes, pixels, or raw native exceptions. Native-asset inventory reports may contain
  bundle-relative asset paths and hashes, as required by Phase 2, but no local paths or DICOM data.

## Completion criteria

1. Clean macOS, Windows, and Linux release environments install the locked requirements and build
   the final PyInstaller artifact successfully.
2. Each frozen executable passes `--decoder-fixture-smoke` with the fixed contract above, then the
   approved private corpus has no unreviewed regression.
3. Every bundle inventories GDCM assets, has no `pylibjpeg-libjpeg`/`pylibjpeg_libjpeg` artifact,
   and records comparable bundle-size and startup results.
4. The release SBOM, attribution texts, native-library notices, and vulnerability report are
   reconciled and reviewed by the release/compliance owner.
5. The normal regression suite, privacy/artifact gates, and relevant manual loading smoke pass in
   the exact release environment.

## Phase 1 — Clean release builds and frozen decode checks

For each macOS, Windows, and Linux target:

- [ ] **Manual (release environment):** Create a clean, requirements-only release environment.
      Record Python, OS, CPU, exact wheel filenames/SHA-256 values, and installed package versions;
      do not record local paths. CI does not provide this record.
- [ ] Run the focused synthetic tests before packaging, then build with `RadishDICOMViewer.spec`.
- [ ] **CI-automated:** Run the frozen executable, not the build interpreter:

  ```text
  <frozen-executable> --decoder-fixture-smoke <reviewed-synthetic-fixture-directory>
  ```

  Preserve the path-free JSON report outside the checkout. It must report GDCM 3.2.6 and pass all
  nine fixtures, including the isolated `.51` diagnostic/hash contract.

  The `Verify frozen decoder contract and GDCM inventory` step in
  [`.github/workflows/build.yml`](../../../.github/workflows/build.yml) now runs
  `scripts/check_frozen_decoder.py` on every Windows, macOS, and Linux build after the
  PyInstaller build and before packaging. It enforces the contract above, records a bundle-relative
  GDCM native-asset inventory (SHA-256 and sizes), rejects any `pylibjpeg-libjpeg`/
  `pylibjpeg_libjpeg`/libjpeg-GPL artifact, and uploads the path-free JSON report as the
  `frozen-decoder-report-<os>` artifact (7-day retention). Leave this unchecked until a run on each
  target is reviewed for release evidence.
- [ ] Record startup result and before/after bundle size using the same build mode.
- [ ] **Manual (private corpus, not in CI):** Run the approved private corpus through the frozen
      artifact. Record only safe aggregate outcomes; any new failure, unexpected native output, or
      reference mismatch blocks release.

**Local evidence, not release sign-off:** a macOS/arm64 PyInstaller 6.21.0 build passed the nine
synthetic fixtures and reported GDCM 3.2.6. Repeat it in a clean release environment; Windows and
Linux are still unvalidated.

## Phase 2 — Native asset, SBOM, and notice review

**CI automation (2026-12-12):** `.github/workflows/build.yml` now records the
locked `python-gdcm` wheel, generates a CycloneDX SBOM of a clean release venv,
produces `pip-licenses` attribution, scans the frozen bundle with Syft, runs
Grype against that SBOM (report-only), verifies the evidence is path-free, and
uploads it as the 7-day `release-sbom-<os>` artifact (publish runs attach the
SBOMs, wheel record, and attribution to the GitHub Release; Grype output stays
artifact-only). The boxes below stay unchecked until the artifacts from a real
release build have been reviewed on all three targets.

- [ ] Preserve the exact `python-gdcm` wheel filename, SHA-256, version, and build platform.
      *(CI-automated: `python-gdcm-wheel-<os>.json`; pending reviewed run.)*
- [ ] Generate a bundle-relative GDCM inventory with file hashes:

  ```text
  python scripts/report_gdcm_bundle_inventory.py <bundle>
  ```

  Keep the JSON report outside the checkout. The preliminary macOS report found no
  `pylibjpeg_libjpeg` paths. It found Pillow `libjpeg` copies, which need attribution under Pillow
  and are not, by filename alone, evidence of the removed GPL plugin.
- [ ] Produce and reconcile four complementary artifacts:

  | Tool | Required evidence |
  |---|---|
  | `pip-licenses` / project generator | Human-readable attribution and license texts from the clean release environment |
  | CycloneDX Python | Machine-readable dependency graph for that release environment |
  | Syft | CycloneDX or SPDX inventory of the final frozen artifact |
  | ScanCode Toolkit | File-level license/notice review of the exact GDCM wheel and collected native assets |

  *(The first three are CI-automated per OS; ScanCode remains a follow-up:
  file-level review of the exact GDCM wheel/native assets is not automated.)*
  Differences are review findings, not automatic failures.
- [ ] Run Grype against the Syft SBOM for the release vulnerability report. It is a vulnerability
      check, not a license/notice validator. *(CI-automated, report-only for vulnerability
      findings: the summary and the origin-classified table (`grype-classified-<os>.json/.md`)
      are in the `release-sbom-<os>` artifact. Classified JSON/Markdown are produced only when
      classification succeeds; with no parsable Grype report only the summary is written.
      Vulnerability findings never block, but the path-free verification step can fail the job on
      unsafe paths or unreadable classified evidence. The severity baseline gate remains future
      work.)*
- [ ] Reconcile every GDCM/native asset with its actual license and notice source. Do not infer
      distribution rights solely from `python-gdcm` package metadata. Obtain release/compliance
      review before shipment.

### Grype baseline follow-up (steps 2–3)

Step 1 ships origin classification (`scripts/grype_triage.py`) and the
`grype-classified-<os>.json/.md` evidence. Remaining work, tracked in
[`TO_DO.md`](../../TO_DO.md) under Maintenance:

1. ~~Bump the LGPL ffmpeg pin in `scripts/build_lgpl_ffmpeg.py` to an upstream
   release that clears the macOS/Linux ffmpeg findings (208 unique findings at
   ffmpeg 7.1.5 on each platform; many already report an upstream fix).~~ **Done
   in code 2026-12-15:** pin bumped from 7.1.5 to **9.1** (PGP-verified SHA-256,
   same configure line, `mpeg4`/`mpeg2video`/`mpeg` audit). Local 2026-12-15
   Grype 0.122.1 replay on the bundle SBOM drops FFmpeg findings 235→29
   (clears 207 of the 208 original IDs and all 3 Criticals; remaining findings
   have no fix). The three-platform Build Executables `workflow_dispatch`
   artifact re-check is pending branch push; see `MAINTENANCE_LOG.md` §
   2026-12-15.
2. Move the build's embedded Python from 3.12.10 to the latest 3.12 patch on
   macOS and Windows (the Windows runtime findings are Python/SQLite/zlib).
3. Populate `security/grype-baseline.json` for the remainder using policy-level
   acceptance plus per-CVE exceptions (severity caps, expiry, removal
   conditions) and enable the new-Critical/High gate: fail closed on a
   missing/invalid Grype report, treat severity escalation as fatal, and report
   stale/expired records.

   **Baseline file shape (`security/grype-baseline.json`, not yet added):**

   ```json
   {
     "schema_version": 1,
     "tool": "grype",
     "reviewed": "YYYY-MM-DD",
     "policies": [
       {"os": "any|linux|macos|windows", "origin": "other",
        "detail": "bundled-tool", "package": "ffmpeg",
        "fix_state": ["wont-fix", "not-fixed", "unknown"],
        "max_severity": "High", "reason": "...",
        "removal_condition": "...", "reviewed": "YYYY-MM-DD",
        "reviewer": "maintainer", "expires": "YYYY-MM-DD"}
     ],
     "entries": [
       {"os": "...", "id": "CVE-...", "aliases": ["GHSA-..."],
        "package": "...", "version": "...", "origin": "...",
        "severity": "Critical", "reason": "...",
        "removal_condition": "...", "reviewed": "YYYY-MM-DD",
        "reviewer": "maintainer", "expires": "YYYY-MM-DD"}
     ]
   }
   ```

   Policies accept a class of findings only while `os`, `origin`, optional
   `detail`/`package`, the `fix_state` set, the severity cap (`max_severity`),
   and `expires` all match; broad policies list only non-fixable states so a
   finding with an available fix always surfaces for a per-CVE decision.
   Per-CVE entries match `(os|any, id-or-alias, package, version)` with
   observed severity at or below the recorded severity. Every record needs
   `reason`, `removal_condition`, `reviewed`, `reviewer`, and `expires`;
   classifier changes that affect policies are reviewed in the same PR.

   **Gate rule (step 3):** per platform, fail closed when the Grype report is
   missing, empty, or unparsable (never treat that as green). Accept a finding
   only through an unexpired per-CVE entry or a matching policy with observed
   severity ≤ its cap. Fail on any unaccepted Critical/High, on severity
   escalation above a cap, and on expired records; report stale entries and
   policies with zero matches as non-blocking removal notes. Medium and below
   stay advisory.

## Phase 3 — Final release gate

- [ ] Run `python -m pytest tests/ -v`, `python scripts/check_dependency_licenses.py`, repo harness,
      architecture, privacy/artifact, and required manual smoke checks in the release environment.
- [ ] Update the commercial readiness gate, bundled-package notices, generated
      `THIRD_PARTY_LICENSES.md`, maintenance/release records, and this plan with per-platform
      evidence and any resolved notice obligations.
- [ ] Move this plan to `plans/completed/` only after all three release targets and the compliance
      owner have cleared the criteria above.

## References

- [Archived local implementation record](../completed/GDCM_DECODER_PRODUCTIONIZATION_LOCAL_IMPLEMENTATION_2026-07-29.md)
- [Decoder replacement spike](DECODER_REPLACEMENT_SPIKE_PLAN.md)
- [License & library compliance plan](LICENSE_AND_COMPLIANCE_PLAN.md)
- [Bundled packages and fonts licenses](../../info/BUNDLED_PACKAGES_AND_FONTS_LICENSES.md)
- [Commercial release readiness](../../COMMERCIAL_RELEASE_READINESS.md)
