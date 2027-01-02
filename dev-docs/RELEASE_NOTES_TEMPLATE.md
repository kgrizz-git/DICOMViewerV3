# Release Notes Template

**Last updated:** 2026-12-28

Copy this file into the GitHub Release body and replace each bracket
placeholder with its release-specific value. Replace every `X.Y.Z` with the
full release version, including any pre-release suffix (for example
`0.6.0-beta.1`). Keep **Highlights** to three user-facing items; the full change
list belongs in `CHANGELOG.md`, which also ships inside every archive.
Release assets are named `RadishDICOMViewer-X.Y.Z-Windows.zip`,
`RadishDICOMViewer-X.Y.Z-macOS.dmg`, and
`RadishDICOMViewer-X.Y.Z-x86_64.AppImage`.

---

## What's New in vX.Y.Z

### Highlights

- [1-3 user-facing highlights]

### All Changes

[Link to the `CHANGELOG.md` section for this version, or paste it here]

### Intended Use

For research, educational, and workflow use only. Not intended for clinical diagnosis or treatment.
Not cleared or approved by the FDA or any other regulator.

### Known Issues

- [Any known issues in this release]

### Installation

- **Windows:** Download `RadishDICOMViewer-X.Y.Z-Windows.zip`, extract it, and run
  `RadishDICOMViewer\RadishDICOMViewer.exe`. No Python installation or administrator
  rights are required. Windows builds are unsigned, so SmartScreen may show
  "Windows protected your PC"; choose **More info → Run anyway**.
- **macOS:** Download `RadishDICOMViewer-X.Y.Z-macOS.dmg`, open it, drag
  `RadishDICOMViewer.app` to Applications, and launch it. The DMG and app are
  Developer ID signed, notarized, and stapled; the routine first-launch
  "downloaded from the Internet" confirmation is expected.
- **Linux:** Download `RadishDICOMViewer-X.Y.Z-x86_64.AppImage`, run
  `chmod +x RadishDICOMViewer-X.Y.Z-x86_64.AppImage`, then launch it.

### Bundled Documents

Each archive includes `CHANGELOG.md` and a third-party notice
(`THIRD_PARTY_LICENSES.md` when generated, otherwise
`BUNDLED_PACKAGES_AND_FONTS_LICENSES.md`), and `LICENSE`.

### System Requirements

- Windows 10/11, macOS [MIN_MACOS]+ (fill in the floor verified for this release; see RELEASE_CHECKLIST.md), Ubuntu 22.04+ (or an equivalent distribution)
- No Python installation required

### License

Source-available under the MIT License with the Commons Clause: free to use, change, and share, but not to sell. See `LICENSE`. Bundled third-party components keep their own licenses — see the bundled notice files.
