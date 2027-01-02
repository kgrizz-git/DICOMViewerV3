# Release Checklist

**Last updated:** 2027-01-01

Use this gate list for every tagged release. Commands, tag creation, the
SonarQube pre-push gate, and asset rotation stay in
[RELEASING.md](RELEASING.md); this file is the tick list, not a second copy of
that procedure. The GitHub release body starts from
[RELEASE_NOTES_TEMPLATE.md](RELEASE_NOTES_TEMPLATE.md).

## Before the tag

- [ ] Every feature and fix planned for this release is merged to `main`.
- [ ] `CHANGELOG.md` is final: move `[Unreleased]` entries into a new
      `[X.Y.Z] - YYYY-MM-DD` section, keep an empty `[Unreleased]`, update the
      compare links, and make the **Current version** line match
      `src/version.py`.
- [ ] `src/version.py` `__version__` is bumped to the release version using
      [SEMANTIC_VERSIONING_GUIDE.md](info/SEMANTIC_VERSIONING_GUIDE.md).
- [ ] [BUNDLED_PACKAGES_AND_FONTS_LICENSES.md](info/BUNDLED_PACKAGES_AND_FONTS_LICENSES.md)
      has a current **Last updated** date and basis version.
- [ ] Attribution files are settled:
      the root `LICENSE` ships in every archive. A generated
      `THIRD_PARTY_LICENSES.md` is **not yet in the repository**
      ([License & Library Compliance Plan](plans/supporting/LICENSE_AND_COMPLIANCE_PLAN.md)
      Phase 3a). Until it exists, release archives carry the tracked
      [BUNDLED_PACKAGES_AND_FONTS_LICENSES.md](info/BUNDLED_PACKAGES_AND_FONTS_LICENSES.md)
      notice. Do not present that as a commercially cleared release; the blocker
      stays open.
- [ ] All tests pass locally and in CI, and the pre-push SonarQube gate passes
      for the exact release commit ([RELEASING.md](RELEASING.md) step 6).
- [ ] Manual smoke test on at least one platform: open a folder, view images,
      export, open 3D, use fusion, and run pylinac QA.

## Tag and publish

- [ ] Version bump and changelog finalization are committed.
- [ ] The tag is annotated and is exactly `v` plus `__version__`, including any
      pre-release suffix (version `1.2.3-rc1` requires tag `v1.2.3-rc1`).
      `prepare_release` runs `scripts/check_release_version.py` and stops the
      build before a mismatch can be released.
- [ ] `vX.Y.Z` is pushed and the **Build Executables** workflow succeeds.
- [ ] The GitHub Release assets exist for all three platforms:
      `RadishDICOMViewer-X.Y.Z-Windows.zip`,
      `RadishDICOMViewer-X.Y.Z-macOS.dmg`, and
      `RadishDICOMViewer-X.Y.Z-x86_64.AppImage`. A pre-release keeps its suffix in the name
      (tag `v0.5.0-rc1` gives `RadishDICOMViewer-0.5.0-rc1-Windows.zip`).
- [ ] Each archive contains `CHANGELOG.md` and a third-party notice
      (`THIRD_PARTY_LICENSES.md` when generated, otherwise
      `BUNDLED_PACKAGES_AND_FONTS_LICENSES.md`), and `LICENSE`.
- [ ] The app folder has `resources/licenses/third_party/INDEX.txt`, and the tracked
      texts there still fit the VTK, SimpleITK, GDCM, and Qt versions.
- [ ] Each platform's `release-sbom-<os>` artifact exists and is path-free;
      the SBOMs, `python-gdcm-wheel-<os>.json`, and
      `THIRD_PARTY_LICENSES-<os>.md` are attached to the release, and the Grype
      summary (report-only, artifact-only) has been reviewed.
- [ ] Release notes are prepared from [RELEASE_NOTES_TEMPLATE.md](RELEASE_NOTES_TEMPLATE.md).
- [ ] Each platform's downloaded executable is smoke-tested from the release page.
- [ ] The macOS DMG is signed, notarized, and stapled: on an online Mac,
      download `RadishDICOMViewer-X.Y.Z-macOS.dmg` in a browser (so it is
      quarantined), run `xcrun stapler validate RadishDICOMViewer-X.Y.Z-macOS.dmg`
      and `spctl --assess --type open --context context:primary-signature
      --verbose=2 RadishDICOMViewer-X.Y.Z-macOS.dmg`, then mount it and run `xcrun
      stapler validate` and `spctl --assess --type execute --verbose=2` on the
      enclosed `RadishDICOMViewer.app` (keep networking on: `stapler validate`
      fetches the latest ticket from Apple's service). Separately, on a
      **fresh Mac or VM** that has never assessed or launched the app,
      download the DMG in a browser, disconnect all networking **before**
      mounting it, drag the app to `/Applications`, and launch it: the routine
      "downloaded from the Internet" first-launch confirmation is expected; a
      blocking Gatekeeper dialog is a failure.
- [ ] The minimum macOS version is verified and filled into the release notes
      (`[MIN_MACOS]`). The bundle sets no `LSMinimumSystemVersion`, so the
      `.app` declares and reports no minimum; the bundled binaries carry their
      own `minos`, and only the launch test establishes the floor. PySide6 is pinned to 6.11.3,
      whose binding modules (`QtWidgets.abi3.so`, `Shiboken.abi3.so`) are built
      with `minos 15.0` and whose Qt frameworks with `minos 13.0` (checked
      2027-01-01 in the PyPI wheels), so the expected
      floor is macOS 15. `build.yml` fails if any file in the app is built for a newer
      macOS than that (`scripts/check_macos_minimum.py`). Launch the release DMG on the oldest macOS you intend to support
      before stating a floor. The maintainer's oldest available Mac is a MacBook Air
      on macOS 15.8; a pass there verifies 15.8, not 15.0, so state the tested
      version.

## After the release

- [ ] Start a fresh `[Unreleased]` section in `CHANGELOG.md`.
- [ ] Advance `src/version.py` to the next development version (for example,
      `0.6.0-dev` after a `0.5.0` release) and keep the changelog **Current
      version** line in sync.
- [ ] Rotate old release assets per [RELEASING.md](RELEASING.md) step 8.

## Deferred

These are intentionally not part of the current release path:

- **Windows installer (NSIS/Inno Setup):** zip-only for the first release;
  revisit after the first release ships.
- **README download badge/section:** tracked in [TO_DO.md](TO_DO.md) under Release / Product.
