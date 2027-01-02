# Radish logo files

**Last updated:** 2027-01-01

Logos and icons for Radish DICOM Viewer. Nothing in this folder ships inside the app. The app uses
`resources/icons/app-icon.png`, `.ico`, and `.icns`, and the Linux AppImage uses
`AppDir/RadishDICOMViewer.png`. Those files are the selected icon below.

| Folder | What it holds |
|---|---|
| `selected/` | The logo in use: icon **R21B** (teal trefoil, radish center, charcoal) with the **F13** wordmark (Sora) |
| `selected/app-icon/` | The icon with rounded corners, square corners, and the margins macOS expects |
| `selected/with-the-name/` | Banner, square, and social card |
| `selected/transparent/` | Symbol, name, and logo without a background, in full color, and in one color: `one-color-light` is for dark pages and `one-color-dark` for light ones |
| `alternates/icons/` | The other icons that were kept: R20, R20B, R20C, R21, R21C, R25, R26, R26B, and R26C |
| `alternates/with-the-name/` | Each icon except R26C with the wordmark in **F9** (Outfit), **F11** (Mona Sans, wide), **F12** (Archivo, wide), or **F13** (Sora) |

## Which file to use

- **Dark page or slide:** a file ending in `for-dark-backgrounds`.
- **Light page or print:** a file ending in `for-light-backgrounds`.
- **32 pixels or smaller:** the icon ending in `for-32px-and-smaller`. Its shapes are simpler, so it stays clear.
- **GitHub social preview:** `selected/with-the-name/SELECTED_R21B-F13_social-card_1280x640.png`.

The lettering is stored as shapes, so no font has to be installed. All four fonts are under the SIL Open
Font License.

## Changing the selected logo

1. Export the new icon as `app-icon.png` (1024 px), `app-icon.ico` (16 to 256 px), and `app-icon.icns`
   (32 to 1024 px), and replace the three files in `resources/icons/`.
2. Replace `AppDir/RadishDICOMViewer.png` with a 256 px version.
3. Look at every changed image, then update its hash in `security/approved-media-sha256.json` as described in
   [`PHI_PII_REPOSITORY_GUARDRAILS.md`](../dev-docs/PHI_PII_REPOSITORY_GUARDRAILS.md).
