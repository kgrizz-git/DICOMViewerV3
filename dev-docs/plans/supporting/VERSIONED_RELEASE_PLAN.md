# Versioned Release Plan

**Status:** CI/docs path implemented; first signed beta `v0.5.0-beta.2` published 2026-12-19; licensing and cross-platform QA remain<br>
**Priority:** P0<br>
**Last updated:** 2026-12-19<br>
**TO_DO ref:** Release / Product — "Make versioned release with executables"

---

## Goal

Establish a repeatable release process that produces versioned, downloadable executables for Windows, macOS, and Linux, published as GitHub Releases with changelogs and attribution.

### Current state (2026-12-07)

The release mechanics described by this plan are already in the workflow; this
plan was marked "Not started" and is reconciled below so it does not duplicate
them.

- **Release creation:** `.github/workflows/build.yml` builds on `v*` tag pushes
  and manual publish runs. `prepare_release` creates the release shell, and
  each platform matrix job uploads its asset with `softprops/action-gh-release`
  (full commit SHA pin).
- **Versioned assets:** the workflow derives the version from the tag (or
  `release_tag_name`) and names the Windows zip, macOS DMG, and Linux AppImage
  with it.
- **Tag validation:** manual publish validates the strict
  `vX.Y.Z` / `vX.Y.Z-pre` form and refuses to reuse a tag that points at a
  different commit.
- **Version consistency:** `scripts/check_release_version.py` now fails the
  release before any platform build when the tag does not exactly equal `v` plus
  `src/version.py` `__version__`.
- **Archive documents:** `scripts/stage_release_documents.py` adds
  `CHANGELOG.md` and an available third-party notice to each archive without
  changing the frozen app layout.
- **Release process docs:** [RELEASE_CHECKLIST.md](../../RELEASE_CHECKLIST.md)
  and [RELEASE_NOTES_TEMPLATE.md](../../RELEASE_NOTES_TEMPLATE.md) exist and are
  linked from [RELEASING.md](../../RELEASING.md).

**Differences from the original plan, recorded rather than duplicated:**

- Publishing is per platform on the existing matrix jobs, not a terminal
  all-platform `release` job. A failed platform can therefore leave a partial
  release; the checklist verifies all three assets before the release is
  announced.
- The release body uses GitHub's generated release notes instead of a
  `CHANGELOG.md`-section extractor.

### Prior work

- **Version source:** `src/version.py` → `__version__ = "0.5.0"`.
- **Changelog:** `CHANGELOG.md` follows Keep a Changelog + SemVer.
- **SemVer guide:** `dev-docs/info/SEMANTIC_VERSIONING_GUIDE.md`.
- **Releases guide:** `dev-docs/info/GITHUB_RELEASES_AND_VERSIONING.md` — describes tags, releases, and the intended workflow.
- **Build workflow:** `.github/workflows/build.yml` — builds PyInstaller executables on all 3 platforms on tag push and publishes GitHub Releases.
- **Spec file:** `DICOMViewerV3.spec` — PyInstaller config.
- **Release doc:** `dev-docs/RELEASING.md` — release procedure and archive contents.

---

## Phase 1 — Pre-release checklist definition

- [x] Create `dev-docs/RELEASE_CHECKLIST.md`. **Done:** the checklist records the
      pre-tag, tag/publish, and post-release gates, and links to
      [RELEASING.md](../../RELEASING.md) for commands instead of copying them.
      Its attribution item records the open blocker: `LICENSE` and a generated
      `THIRD_PARTY_LICENSES.md` are not in the repository yet
      ([License & Library Compliance Plan](LICENSE_AND_COMPLIANCE_PLAN.md)).

---

## Phase 2 — Automate GitHub Release creation in CI

### 2a. Extend `build.yml` to create a Release

- [x] Release creation is implemented in `.github/workflows/build.yml` as
      per-platform publish steps on the existing three matrix jobs. This is
      simpler than a separate `release` job that downloads all artifacts:
      `prepare_release` creates the release shell synchronously, then each
      platform attaches its own file.
- [x] Assets are attached: `.zip` for Windows, `.dmg` for macOS, `.AppImage`
      for Linux.
- [x] The release title uses the tag name (`Release <tag>`).
- [x] The body uses GitHub's `generate_release_notes: true`; a separate
      `CHANGELOG.md`-section extractor was not added because the generated body
      already satisfies the release-note intent. The release notes template
      links readers to the changelog.
- [x] A `-pre` suffix publishes the release as a pre-release.
- [x] Releases are created only for `v*` tag pushes and explicit manual publish
      runs; ordinary manual/branch runs only upload 30-day artifacts.

### 2b. Version consistency check

- [x] `scripts/check_release_version.py` compares the tag to
      `src/version.py` `__version__`. The comparison is **exact, including any
      `-pre` suffix**: version `1.2.3-rc1` requires tag `v1.2.3-rc1`; the suffix
      is not stripped. The tag is validated with the same strict
      `vX.Y.Z` / `vX.Y.Z-pre` form as the manual publish input.
- [x] The check runs in `prepare_release` for tag pushes and manual publish runs
      and is a no-op for ordinary manual/branch runs.
- [x] Qt-free coverage lives in `tests/test_check_release_version.py`.

---

## Phase 3 — Release notes template

- [x] `dev-docs/RELEASE_NOTES_TEMPLATE.md` defines the release body:
      highlights, full changes, known issues, installation, bundled documents,
      system requirements, and license. It uses the actual asset names and
      points at the third-party notice that ships today.

---

## Phase 4 — Artifact naming and structure

- [x] Assets are versioned by the workflow:
      `DICOMViewerV3-<version>-Windows.zip`,
      `DICOMViewerV3-<version>-macOS.dmg`, and
      `DICOMViewerV3-<version>-x86_64.AppImage`. The version has no leading `v`
      in the filename (for example `DICOMViewerV3-0.5.0-Windows.zip`).
- [x] Version extraction happens in `build.yml`, so `DICOMViewerV3.spec` does
      not need a versioned output name.
- [x] `CHANGELOG.md` and an available third-party notice are included in each
      Windows zip, macOS DMG, and Linux AppImage via
      `scripts/stage_release_documents.py`. The frozen app output is unchanged,
      so the existing verify steps and `msix_prototype` staging still see the
      same `dist/DICOMViewerV3` tree.
- [x] `LICENSE` is copied when present. **Not present today:** the project
      license is undecided ([License & Library Compliance Plan](LICENSE_AND_COMPLIANCE_PLAN.md)
      Phase 1b), so current archives omit it and the checklist keeps the blocker
      visible. `THIRD_PARTY_LICENSES.md` is generated and gitignored, so a normal
      CI checkout ships the tracked
      `dev-docs/info/BUNDLED_PACKAGES_AND_FONTS_LICENSES.md` inventory instead.
- [ ] Windows installer (NSIS/Inno Setup). **Deferred:** zip-only for the first
      release; revisit after it ships.
- [x] macOS signing and notarization. **CI implemented 2026-12-16; app
      stapling 2026-12-18; verified 2026-12-19:** the macOS leg of `build.yml`
      imports the Developer ID certificate, signs the `.app` inside-out with
      hardened runtime, notarizes and staples the app, builds the DMG from the
      stapled app, then signs, notarizes, and staples the DMG and validates the
      inner app from the mounted image with `stapler`/`spctl`. Release builds
      fail closed without the secrets. Rehearsal run `50448618484` (manual
      dispatch, no publish) verified the full path: app and DMG accepted and
      stapled, inner app accepted (`Notarized Developer ID`), downloaded
      artifact checks passed, and the GUI launch smoke passed. The first signed
      beta `v0.5.0-beta.2` was published 2026-12-19 (run `50512953655`). **Guide:**
      [`CODE_SIGNING_AND_NOTARIZATION.md`](../../info/CODE_SIGNING_AND_NOTARIZATION.md#credentials--ci-automation).

---

## Phase 5 — Release execution

- [ ] Complete every item in [RELEASE_CHECKLIST.md](../../RELEASE_CHECKLIST.md).
      **Partial:** `v0.5.0-beta.2` shipped 2026-12-19; cache-cold offline
      first launch, minimum-macOS host verification, and cross-platform QA
      remain tracked in `dev-docs/TO_DO.md`.
- [x] Decide the first release version (`v0.5.0` beta vs `v1.0.0`).
      **Done:** chose `v0.5.0` beta; `v0.5.0-beta.1` shipped 2026-12-12.
- [x] Tag, push, and verify CI creates the release with attached executables.
      **Done (2026-12-19):** annotated `v0.5.0-beta.2` on `34dae32`; run
      `50512953655` succeeded on all 3 platforms and published the GitHub
      Release with 15 assets.
- [ ] Download and smoke-test each platform's release asset. **Partial:**
      published macOS DMG downloaded and verified (`stapler`/`spctl` accepted
      DMG and inner app; Developer ID runtime signature; ticket stapled);
      Windows/Linux asset smoke, cache-cold offline launch, and GUI launch
      smoke remain tracked.
- [ ] Add a README download section/badge. **Deferred:** tracked in
      `dev-docs/TO_DO.md` under Release / Product.

---

## Phase 6 — Post-release process

- [x] Start a new `[Unreleased]` section after a release. **Done for
      `v0.5.0-beta.2`:** the empty `[Unreleased]` section is present; future
      releases follow [RELEASING.md](../../RELEASING.md) and the checklist.
- [ ] Bump `src/version.py` to the next development version after a full
      release. **Deferred:** beta pre-releases keep the beta version; for
      `0.5.0` the suggested next value is `0.6.0-dev`.
- [x] Document the release process in [RELEASING.md](../../RELEASING.md).
      **Done:** added the exact tag/version rule, links to the checklist and
      template, and the archive-document contract.

---

## Open questions

1. **First release version:** `v0.5.0` (beta/pre-release) or `v1.0.0`
   (production)? Recommendation remains `v0.5.0`; deferred to the maintainer.
2. **Code signing:** macOS signing/notarization is implemented in `build.yml`
   (2026-12-16; app stapling 2026-12-18), the Apple secrets are configured
   (2026-12-18), and the first signed beta `v0.5.0-beta.2` was published
   2026-12-19 (run `50512953655`) after the verified rehearsal (run
   `50448618484`). Windows signing remains open.
3. **Windows installer:** zip for the first release; installer deferred.
4. **Update checker:** no in-app update check; deferred to post-first-release.
5. **Dependency on License plan:** still open. `LICENSE` and
   `THIRD_PARTY_LICENSES.md` are not available, so archives carry the tracked
   bundled-packages notice and no project license. This is a blocker for a
   commercially cleared release, not for the CI packaging path.

---

## Files likely touched

| File | Change |
|------|--------|
| `.github/workflows/build.yml` | Existing release publish steps reconciled; version check and archive documents added |
| `scripts/check_release_version.py` | **New** — exact tag/version comparison |
| `scripts/stage_release_documents.py` | **New** — stage changelog, third-party notice, optional license |
| `tests/test_check_release_version.py` | **New** — Qt-free version check tests |
| `tests/test_stage_release_documents.py` | **New** — Qt-free staging tests |
| `dev-docs/RELEASE_CHECKLIST.md` | **New** |
| `dev-docs/RELEASE_NOTES_TEMPLATE.md` | **New** |
| `dev-docs/RELEASING.md` | Links, exact tag rule, archive contents |
| `src/version.py` | Version bump on each release (unchanged here) |
| `CHANGELOG.md` | Finalize `[Unreleased]` → `[x.y.z]` (unchanged here) |
| `README.md` | Download section/badge (deferred) |
