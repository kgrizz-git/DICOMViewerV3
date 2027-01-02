# Radish DICOM Viewer

[![CI](https://github.com/kgrizz-git/DICOMViewerV3/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/kgrizz-git/DICOMViewerV3/actions/workflows/ci.yml)
[![Quality Gate Status](https://sonarcloud.io/api/project_badges/measure?project=kgrizz-git_DICOMViewerV3&metric=alert_status)](https://sonarcloud.io/summary/new_code?id=kgrizz-git_DICOMViewerV3)
![Platforms: Windows | macOS | Linux](https://img.shields.io/badge/platforms-Windows%20%7C%20macOS%20%7C%20Linux-blue)

Radish DICOM Viewer, previously called DICOM Viewer V3, is a cross-platform desktop application for reviewing medical
imaging studies locally on Windows, macOS, and Linux. Open studies from files
or folders, review them with multi-window viewing and measurement tools, and export images or derived DICOM — all on your own machine. It is not
a PACS server or archive.

> **Not for diagnostic use.** For research, educational, and workflow use only. Not
> intended for clinical diagnosis or treatment. Radish DICOM Viewer has not been cleared or
> approved by the FDA or any other regulator. Images must be interpreted by qualified
> professionals using cleared diagnostic devices.

<p align="center">
  <img src="resources/readme-screenshots/mpr-roi-workspace.png" width="720" alt="Multi-pane workspace with ROI statistics on a CT QC phantom, coronal MPR, cine controls, and a collapsible DICOM tag sidebar.">
</p>

<p align="center"><em>Multi-pane review with ROIs, MPR, cine playback, and an integrated tag viewer.</em></p>

## Get the app

Download a packaged release for your platform from the
[releases page](https://github.com/kgrizz-git/DICOMViewerV3/releases) and run
the installer or bundle. Inside the app, **Help → Quick Start Guide** gives a
short orientation and **Help → Documentation** opens the full user guide.

## Highlights

| Area | Capabilities |
| --- | --- |
| Viewing | Multi-pane layouts, window/level presets, slice navigation, cine playback, series navigator, configurable overlays, themes and settings. |
| Reconstruction | Create, keep several, duplicate, link, and export MPRs; slab / intensity projections (AIP, MIP, MinIP); optional 3D volume rendering with presets and display controls. |
| Measurement and review tools | ROIs with live statistics, distance/angle measurements, text and arrow annotations, pixel histogram, collapsible tag viewer, and DICOM tag editing. |
| Fusion | PET/SPECT overlays on CT or MR with opacity, alignment, and display controls. |
| Export | Images and screenshots, cine video, derived DICOM (including MPR), tags, ROI statistics, and structured reports. |
| QA (optional) | Automated ACR CT, ACR MRI, and nuclear-medicine phantom workflows powered by [pylinac](https://pylinac.readthedocs.io/). |

Studies you choose to add are kept in an encrypted local study index so
you can find and reopen them quickly. The index stores study metadata and
file paths, not the DICOM images. After opening files, the default is to
ask each time.

## Feature gallery

Screenshots below use QC phantom studies (no patient PHI). Display width is
constrained for readability; full assets live under
`resources/readme-screenshots/`.

<table>
  <tr>
    <td align="center" valign="top" width="50%">
      <img src="resources/readme-screenshots/three-dimensional-volume-rendering.png" width="480" alt="3D volume-rendering workspace with a CT soft-tissue preset and interactive display controls."><br>
      <em>Optional 3D volume rendering with presets and display controls.</em>
    </td>
    <td align="center" valign="top" width="50%">
      <img src="resources/readme-screenshots/dicom-tag-editor.png" width="480" alt="DICOM Tag Viewer/Editor dialog with searchable hierarchical tag groups."><br>
      <em>Search, inspect, and edit DICOM tags.</em>
    </td>
  </tr>
  <tr>
    <td align="center" valign="top" width="50%">
      <img src="resources/readme-screenshots/pixel-histogram.png" width="480" alt="Main viewer with pixel-value histogram overlay, cine controls, and DICOM tag sidebar."><br>
      <em>Pixel-value histogram alongside cine and tag inspection.</em>
    </td>
    <td align="center" valign="top" width="50%">
      <img src="resources/readme-screenshots/annotation-customization.png" width="480" alt="Annotation options and color picker for ROI, measurement, text, and arrow styling."><br>
      <em>Customize ROI, measurement, and annotation appearance.</em>
    </td>
  </tr>
  <tr>
    <td align="center" valign="top" width="50%">
      <img src="resources/readme-screenshots/export-dicom-tags.png" width="480" alt="Export DICOM Tags dialog with series selection and tag filter presets."><br>
      <em>Export selected DICOM tags with presets and filters.</em>
    </td>
    <td align="center" valign="top" width="50%">
      <img src="resources/readme-screenshots/automated-qa-menu.png" width="480" alt="Automated QA menu listing ACR CT Batch, ACR MRI Phantom, and Nuclear Medicine QC pylinac workflows."><br>
      <em>Automated CT, MR, and nuclear-medicine QC with pylinac.</em>
    </td>
  </tr>
</table>

## Documentation for users

- [User guide](user-docs/USER_GUIDE.md)
- [Configuration](user-docs/CONFIGURATION.md)
- [Privacy policy](user-docs/PRIVACY.md)
- [Change log](CHANGELOG.md)

## Run from source

Clone the repository, then double-click [`launch.bat`](launch.bat) (Windows) or
run `bash launch.command` (macOS/Linux). The launcher creates a virtual
environment if needed, installs dependencies, and starts the viewer.

Prefer a manual setup, hit a launcher problem, or want tests and tooling? See
[dev-docs/DEVELOPER_SETUP.md](dev-docs/DEVELOPER_SETUP.md).

## Contributing and project layout

Contributions start with [dev-docs/CONTRIBUTING.md](dev-docs/CONTRIBUTING.md);
architecture lives in [ARCHITECTURE.md](ARCHITECTURE.md), and the full
developer documentation index is [dev-docs/README.md](dev-docs/README.md).
Source is under `src/`, user guides under `user-docs/`, contributor docs and
plans under `dev-docs/`.

## License

Radish DICOM Viewer is **source-available** under the [MIT License with the Commons Clause](LICENSE). It is not open source, because the license does not let anyone else sell it.

- **You may** use it for free, including at work, and you may read, change, and share the code.
- **You may not** sell it, or charge for a product or service whose value comes entirely or substantially from it. That includes paid hosting and paid support.
- **Keep the credit.** Every copy, changed or not, must include the [LICENSE](LICENSE) file with its copyright notice.

This is a summary, and the LICENSE file is what applies. The libraries, fonts, and icons that come with the app stay under their own licenses, and the Commons Clause does not cover them. See the [third-party license list](dev-docs/info/BUNDLED_PACKAGES_AND_FONTS_LICENSES.md).
