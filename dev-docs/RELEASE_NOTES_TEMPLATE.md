# Release Notes Template

**Last updated:** 2026-12-09

Copy this file into the GitHub Release body and replace each bracket
placeholder with its release-specific value. Replace every `X.Y.Z` with the
full release version, including any pre-release suffix (for example
`0.6.0-beta.1`). Keep **Highlights** to three user-facing items; the full change
list belongs in `CHANGELOG.md`, which also ships inside every archive.
Release assets are named `DICOMViewerV3-X.Y.Z-Windows.zip`,
`DICOMViewerV3-X.Y.Z-macOS.dmg`, and
`DICOMViewerV3-X.Y.Z-x86_64.AppImage`.

---

## What's New in vX.Y.Z

### Highlights

- [1-3 user-facing highlights]

### All Changes

[Link to the `CHANGELOG.md` section for this version, or paste it here]

### Known Issues

- [Any known issues in this release]

### Installation

- **Windows:** Download `DICOMViewerV3-X.Y.Z-Windows.zip`, extract it, and run
  `DICOMViewerV3\DICOMViewerV3.exe`. No Python installation or administrator
  rights are required.
- **macOS:** Download `DICOMViewerV3-X.Y.Z-macOS.dmg`, open it, and drag
  `DICOMViewerV3.app` to Applications. Signed and notarized builds launch
  normally. If the build is unsigned (signing secrets not configured),
  Gatekeeper blocks it the first time. To allow it:
  1. Open the app once and dismiss the warning.
  2. Open **System Settings → Privacy & Security**.
  3. Scroll to **Security**, click **Open Anyway** next to the DICOMViewerV3
     message, and confirm with your password.
  4. Open the app again and choose **Open**.

  Remove the unsigned-build steps once signed releases are verified.
- **Linux:** Download `DICOMViewerV3-X.Y.Z-x86_64.AppImage`, run
  `chmod +x DICOMViewerV3-X.Y.Z-x86_64.AppImage`, then launch it.

### Bundled Documents

Each archive includes `CHANGELOG.md` and a third-party notice
(`THIRD_PARTY_LICENSES.md` when generated, otherwise
`BUNDLED_PACKAGES_AND_FONTS_LICENSES.md`). `LICENSE` is included once the
project license decision lands.

### System Requirements

- Windows 10/11, macOS [MIN_MACOS]+ (fill in the floor verified for this release; see RELEASE_CHECKLIST.md), Ubuntu 22.04+ (or an equivalent distribution)
- No Python installation required

### License

[License name or "License decision pending"] — see the bundled notice files.
