# Bundled packages, fonts, and licenses (inventory)

**Purpose:** Living checklist of **third-party Python packages**, **vendored native binaries**, and **shipped fonts** that may appear in a **PyInstaller** (or source) distribution of Radish DICOM Viewer, with pointers to **authoritative license text**.  
**Status:** Maintainer reference — **not** legal advice; product owners remain responsible for compliance, attribution, and source-offer obligations where licenses require them.  
**Last updated:** 2027-01-01

---

## Most restrictive components (built app only)

**Scope:** What typically ships in an **end-user frozen build** (PyInstaller-collected Python deps, **`resources/`** including fonts, and vendored FFmpeg). **Excluded:** test runners (**pytest**), dev-only tools, and **PyInstaller** itself (build host only).

### Summary assessment (commercial vs proprietary closed source)

**Basis:** Application version **`0.5.0-beta.3`** ([`src/version.py`](../../src/version.py); the beta.3 spec changes only add hidden imports of already-listed packages), **`requirements.txt`** / wheel **`METADATA`**, and bundled fonts as reviewed on **2026-07-29**. PySide6 / Qt was re-reviewed at the pinned **`6.11.3`** on **2027-01-01**: the 6.11.3 release ships as **`pyside6`**, **`pyside6-essentials`**, **`pyside6-addons`**, and **`shiboken6`**, with the **QtPdf** and **QtWebEngine** modules inside **`pyside6-addons`** (unlike 6.12, which splits them into separate `pyside6-pdf` / `pyside6-webengine` packages); all four 6.11.3 wheels declare `License: LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only`. The runtime packages whose locks changed after the 2026-12-15 review were re-checked on **2026-12-25** by comparing old and new wheel licence metadata: **numpy** 2.5.5, **SimpleITK** 2.5.8, **vtk** 9.7.2, **sqlcipher3** 0.6.5, **imageio** 2.38.2, **imageio-ffmpeg** 0.8.1, **pypdf** 7.4.2, and **PyYAML** 6.0.4. No licence changed, and no package was added or removed. The FFmpeg frozen-build row was revised on **2026-12-15** (FFmpeg 9.1). Refresh this basis on every release after pin or bundle changes.

**Not legal advice** — distribution strategy needs qualified **IP counsel** for your exact binary layout and markets.

- **Two different axes:** **Commercial** means for-profit use (sales, paid services, internal use at a company). **Proprietary closed source** means you do **not** publish your application’s source under an open license. They are **orthogonal**: many products are **commercial + closed source**; open source can also be commercial (e.g. paid support). Copyleft cares about **redistribution and combination**, not “do you charge money?” alone.
- **Most direct Python dependencies** are **MIT / BSD / Apache-style**. Those generally **allow commercial distribution** and **do not force you to open-source your own code**, subject to **attribution / license-file** requirements.
- **PySide6 / Qt (LGPL path)** — Common pattern for **commercial, closed-source** desktop apps: comply with **LGPL** (notices, delivery/relinking rules as applicable per Qt documentation). That is **not** “must publish all viewer source on GitHub.”
- **FFmpeg (cine export)** — **Frozen builds** bundle a static **LGPL** FFmpeg 9.1 CLI from `scripts/build_lgpl_ffmpeg.py` (see `resources/licenses/FFMPEG_LGPL_BUNDLED_NOTICE.md`). **Unfrozen dev** installs may still use the **GPL** binary from the `imageio-ffmpeg` wheel; that wheel binary must not appear in `dist/`. Commercial release readiness item #2 stays open until Windows, macOS, and Linux frozen compliance gates pass (see `COMMERCIAL_RELEASE_READINESS.md`).
- **Classic JPEG decoder** — `pylibjpeg-libjpeg` (GPL-3.0) is no longer in the runtime
  requirements. `python-gdcm` is selected for JPEG Baseline / Extended / Lossless; its
  package metadata declares Apache-2.0. The final frozen-bundle inventory must still capture the
  licenses and notices of the GDCM native libraries and their bundled dependencies.

**Bottom line:** **Commercial** shipping is compatible with much of this stack once frozen builds ship the **LGPL** FFmpeg CLI (not the wheel’s GPL binary) and Qt obligations are met. See `COMMERCIAL_RELEASE_READINESS.md`.

Rough ordering in the table is by **copyleft strength and common redistribution duties**, not a legal ranking—confirm with counsel for your distribution model.

| Priority | Component | License (summary) | Why it stands out |
|----------|-----------|-------------------|-------------------|
| **1** | **FFmpeg** (frozen: `build/ffmpeg-lgpl/`; dev: **`imageio-ffmpeg`** wheel) | **LGPL** (frozen CLI) / **GPL** (dev wheel only) | Frozen releases ship `ffmpeg/` with `COPYING.LGPLv2.1` (+ `COPYING.LGPLv3` when configured), manifest, and packager notice; regenerate **`THIRD_PARTY_LICENSES.md`** at release. See **`resources/licenses/FFMPEG_LGPL_BUNDLED_NOTICE.md`**, **`AGENTS.md`**, **CHANGELOG**. |
| **2** | **Qt** via **`PySide6`** | **LGPL-3.0-only** *or* **GPL-2.0/3.0** (upstream’s OR choice; commercial Qt license is a separate purchase) | Large GUI/native dependency. **LGPL** is **weaker copyleft than GPL** for many app-distribution patterns but still imposes **ongoing compliance** (notices, object code / relinking rules as applicable—see Qt Company LGPL materials). |
| **3** | **`python-gdcm` / GDCM native libraries** | **Apache-2.0** package metadata; inspect the collected release asset | Replaces the GPL JPEG plugin. The exact wheel and its native-library notices must be included in the release SBOM and attribution review. |

**Everything else** in the direct **`requirements.txt`** surface for this app is generally **permissive** (**MIT**, **BSD**, **Apache-2.0**, **MIT-CMU**, **SIL OFL 1.1** for most bundled fonts)—still requires **attribution** where the license says so.

**Caveat:** PyInstaller may **pull transitive wheels** not named in the tables below. For a **release SBOM**, run **`pip freeze`** (or **`pip-licenses`**) on the **exact** venv used to build the installer and scan for **GPL / LGPL / MPL / (L)GPL** family hits.

### `pylibjpeg-libjpeg` replacement decision (JPEG Baseline / Extended)

The GPL-3.0 label applies to this **JPEG plugin**, not to the whole viewer. If you need a **closed-source-friendly** or **simpler-compliance** path for **lossy / lossless JPEG DICOM** (not JPEG 2000 / JPEG-LS), consider **engineering tradeoffs** below and verify against [pydicom compressed pixel data / decoder plugins](https://pydicom.github.io/pydicom/stable/guides/decoding/decoder_plugins.html) for your modality mix.

Detailed engineering strategy and option-by-option risks: [`PYLIBJPEG_ALTERNATIVES_AND_DICOM_DECODER_STRATEGY.md`](PYLIBJPEG_ALTERNATIVES_AND_DICOM_DECODER_STRATEGY.md).

| Direction | License (typical) | Notes |
|-----------|-------------------|--------|
| **Selected: `python-gdcm`** | **Apache-2.0** package metadata; final artifact review required | Broad pydicom classic-JPEG coverage selected by the productionization plan. The release build must inventory native GDCM libraries and include required notices. |
| **Pillow only** (already required) | **MIT-CMU** | **pydicom** may decode **some** JPEG transfer syntaxes via Pillow-related handlers. Coverage and **numerical / reversibility** behavior differ from **pylibjpeg**; it was rejected here for lost extended/lossless coverage. |
| **Omit `pylibjpeg-libjpeg` from a build profile** | Removes that GPL wheel | Ship a variant **without** the plugin only if QA proves **acceptable decode coverage** for your customers (Pillow / other handlers). UX must set expectations if some JPEG instances fail. |
| **`PyTurboJPEG`** against **`libjpeg-turbo`** | **libjpeg-turbo** is commonly **BSD-style** (verify wheel/sdist) | **Not** wired in this repo today; would need **custom integration** with pydicom’s decoding pipeline and PyInstaller packaging validation. |
| **`python-gdcm` (GDCM)** | **Apache-2.0** package metadata; inspect native assets | The selected runtime decoder. It removes the GPL plugin from this requirements set but does not replace release-artifact notice review. |
| **`pylibjpeg-openjpeg`**, **`pyjpegls`** (already in stack) | **MIT** | Cover **JPEG 2000** and **JPEG-LS**; they **do not** replace **Baseline / Extended JPEG** handled by **`pylibjpeg-libjpeg`**. |

---

## How to maintain this document

1. **Primary dependency list:** [`requirements.txt`](../../requirements.txt) (and [`requirements-build.txt`](../../requirements-build.txt) for frozen builds only).  
2. **Authoritative text:** Inspect each wheel’s **`*.dist-info/METADATA`** (`License`, `License-Expression`) and any **`LICENSE*`** files inside the installed package or its sdist — PyPI classifiers can be wrong or incomplete.  
3. **Quick audit (optional):** In an activated venv, tools such as **`pip-licenses`** (if installed) can dump a table; always **spot-check** GPL/LGPL/MPL families against primary sources.  
4. **Fonts:** Shipped files live under **`resources/fonts/`**; the registry in **`src/utils/bundled_fonts.py`** lists which TTFs the app registers. Each font subtree should retain its upstream **`OFL.txt`**, **`LICENSE`**, **`COPYING`**, or **`License.txt`** (do not strip these from releases).  
5. **When to update:** After any **`requirements.in`** floor or pin change (and its recompiled lock), PyInstaller **`datas` / `binaries`** change, or font add/remove — update the tables below and bump **Last updated**.

---

## Python application dependencies

Direct pins from **`requirements.txt`** (versions are minimums or exact pins as in that file). **Transitive** dependencies (not listed) are still bundled when PyInstaller collects the import graph — use **`pip freeze`** on a release venv for a complete bill of materials.

| Package | Typical SPDX / summary (verify in wheel) | Notes |
|---------|------------------------------------------|--------|
| **PySide6** | **LGPL-3.0-only** OR **GPL-2.0-only** OR **GPL-3.0-only** (Qt Company choice); Qt Commercial also offered upstream | GUI stack; large shared libs. Frozen app includes Qt **plugins** and **translations** as collected by PyInstaller. |
| **pydicom** | **MIT** | DICOM I/O. |
| **numpy** | **BSD-3-Clause** (and other permissive components per metadata) | Core numerics. |
| **Pillow** | **MIT-CMU** (HPND-style) | Imaging / export pipeline. |
| **imageio** | **BSD-2-Clause** | Cine / video helpers. |
| **imageio-ffmpeg** | **BSD-2-Clause** (Python wrapper) | Vendors a **GPL** FFmpeg wheel binary for dev; **not** shipped in frozen builds — see [Vendored native binaries](#vendored-native-binaries). |
| **matplotlib** | Project license (BSD-style components + **Matplotlib** license text in wheel) | Histogram and plotting backends (`backend_qtagg`). |
| **openpyxl** | **MIT** | Tag export **.xlsx**. |
| **sqlcipher3** | **Zlib** (binding; **SQLCipher** itself is **BSD-style** upstream — confirm combined notice) | Local encrypted study index. |
| **keyring** | **MIT** | OS credential store for DB passphrase. |
| **SimpleITK** | **Apache-2.0** | Fusion resampling. |
| **vtk** | **BSD-3-Clause** | 3D volume rendering; large native libraries. Binary redistribution must reproduce the copyright notice, conditions, and disclaimer from the wheel's `LICENSE`. |
| **pylinac** | **MIT** (`License-Expression` in current pin) | Phantom QA; pin verified per **`PYLINAC_INTEGRATION_OVERVIEW.md`**. |
| **scipy** | **BSD-3-Clause** (legacy header in metadata) | pylinac / numerics. |
| **scikit-image** | **BSD-3-Clause** | pylinac imaging. |
| **pypdf** | **BSD-3-Clause** | PDF merge for QA reports. |
| **requests** | **Apache-2.0** | HTTP client. The wheel ships a `NOTICE` file to include with redistribution. |
| **dnspython** | **ISC** | Transitive via pylinac; listed directly for a security floor. |
| **defusedxml** | **PSF-2.0** | Hardened XML parsing for repository scripts. |
| **pylibjpeg** | (verify wheel) | JPEG plugin host. |
| **python-gdcm** | **Apache-2.0** (wheel `License-Expression`) | Selected classic JPEG decoder. PyInstaller must collect its native libraries and the release SBOM must inventory their licenses/notices. |
| **pylibjpeg-openjpeg** | **MIT** | JPEG 2000 plugin. |
| **pylibjpeg-rle** | (verify wheel) | RLE plugin. |
| **pyjpegls** | **MIT** | JPEG-LS. |

**Test-only** packages in the same file (**pytest**, **Pygments**) are usually **not** shipped in end-user executables unless accidentally collected — keep PyInstaller **`excludes`** aligned with **`tests/test_pyinstaller_exclude_audit.py`**.

---

## Vendored native binaries

| Component | Source | License (summary) | Notes |
|-----------|--------|-------------------|--------|
| **FFmpeg** CLI | **Frozen:** `scripts/build_lgpl_ffmpeg.py` → PyInstaller `ffmpeg/` (`sys._MEIPASS/ffmpeg/`). **Dev:** optional GPL binary from **imageio-ffmpeg** wheel or user `PATH` / **`IMAGEIO_FFMPEG_EXE`** | **LGPL** (frozen static CLI) / **GPL** (dev wheel) | Frozen tree includes `COPYING.LGPLv2.1`, optional `COPYING.LGPLv3`, `ffmpeg-lgpl-build-manifest.txt`, and the executable. Packager notice: **`resources/licenses/FFMPEG_LGPL_BUNDLED_NOTICE.md`**. CI fails if `imageio_ffmpeg/binaries/ffmpeg*` remains under `dist/`. |
| **Qt Virtual Keyboard** | Collected from the PySide6 wheels by PyInstaller's `platforminputcontexts` plugin rule | **GPL-3.0** or commercial | **Not shipped.** The app never uses it. `RadishDICOMViewer.spec` drops it, and `build.yml` checks `dist/`. |
| **GNU Readline** | Linux build machine, through Python's optional `readline` module | **GPL-3.0** | **Not shipped.** The app never uses it. `RadishDICOMViewer.spec` excludes the module, and `build.yml` checks `dist/`. |
| **URW Gothic L** (VTK's built-in "Arial") | Four font files inside `vtkRenderingFreeType` in the VTK wheels | **Aladdin Free Public License** (bars charging for copies) | **Not shipped.** VTK's 3D code links the library, so the library stays. `scripts/blank_vtk_font.py` zeroes the font in the build's copy, and `build.yml` checks `dist/`. VTK text in its default font shows nothing in a packaged app, so labels use Qt. The library's other two fonts, Courier 10 Pitch and Bitstream Charter, have permissive licenses. |
| **Ubuntu system libraries** (Linux AppImage) | The Linux build machine | Mostly **LGPL**, MIT, and BSD | PyInstaller copies GTK, GLib, Cairo, X11, and others. The build adds each package's copyright file and the licenses it refers to, and `INDEX.txt` says where the source is. |
| **Microsoft C and C++ runtime** (Windows) | Python, the PySide6 wheels, and the build machine | Microsoft redistributable terms | See `resources/licenses/third_party/microsoft-runtime.txt`. |
| **OpenSSL** | Python, cryptography, sqlcipher3, and GDCM | **Apache-2.0** (3.x); **OpenSSL and SSLeay licenses** (1.1.1k in the Linux GDCM wheel) | The 1.1.1k license asks for credit lines. They are in `resources/licenses/third_party/openssl.txt`. |
| **GDCM** (via **python-gdcm**) | Native libraries collected from the `python-gdcm` wheel pinned in `requirements.txt` | Inspect the release wheel and collected files | Required for classic JPEG decoding. The current PyInstaller spec collects `_gdcm` dynamic libraries and data without hard-coded platform paths; the final frozen-artifact/SBOM review remains required. |

---

## License texts in the packaged app

Every packaged component needs a license text inside the app, under `resources/licenses/third_party/`.

- **Tracked texts** cover what a package's own files leave out, such as Qt, VTK's inner libraries, and Python. Each file names its sources. See the [README](../../resources/licenses/third_party/README.md) there.
- **Collected texts** come from the build environment. `scripts/collect_bundled_licenses.py` traces each file that PyInstaller packages to a Python package, Python itself, or an Ubuntu package, and copies its texts. It writes `INDEX.txt`, which lists each of these components and its version.
- **The check:** a CI build stops if a file can't be traced, a component has no text, an Ubuntu notice refers to a license that isn't installed, or a Python package isn't pinned in `requirements.txt`. A local build prints a warning instead. PyInstaller and `pyinstaller-hooks-contrib` are build tools, so the check skips their files; `pyinstaller.txt` and `pyinstaller-hooks-contrib.txt` are always included for them.

The build installs its own tools next to the app's requirements, so PyInstaller also packages optional imports it finds there. `BUILD_ONLY_PACKAGE_EXCLUDES` in `scripts/pyinstaller_exclude_lists.py` keeps the known ones out. For a new one, add it to that list, or to `requirements.in` if the app needs it.

**Not covered:** the check skips files from this repository, such as the fonts in `resources/fonts/`, and FFmpeg, which the spec adds afterwards. Their licenses are kept beside them. Review them yourself when a font or FFmpeg changes.

**Limit:** the check works by package and file. It can't see new code inside a library, so review the tracked text when VTK, SimpleITK, GDCM, or Qt is updated.

---

## Bundled fonts (`resources/fonts/`)

Registered in **`src/utils/bundled_fonts.py`**. **Authoritative** license text is in each directory next to the TTFs.

| Family (app name) | Upstream / style | License file(s) in repo | SPDX / summary |
|-------------------|------------------|-------------------------|----------------|
| **IBM Plex Sans** | IBM Plex | `resources/fonts/IBM_Plex_Sans/OFL.txt` | **SIL OFL 1.1** |
| **Noto Sans** | Google Noto | `resources/fonts/Noto_Sans/OFL.txt` | **SIL OFL 1.1** |
| **Noto Serif** | Google Noto | `resources/fonts/Noto_Serif/OFL.txt` | **SIL OFL 1.1** |
| **Open Sans** | Google Fonts | `resources/fonts/Open_Sans/OFL.txt` | **SIL OFL 1.1** |
| **Inter** | The Inter Project (Rasmus Andersson), release 4.1 | `resources/fonts/Inter/OFL.txt` | **SIL OFL 1.1** |
| **Raleway** | Impallari / collaborators | `resources/fonts/Raleway/OFL.txt` | **SIL OFL 1.1** |
| **Red Hat Text** | Red Hat | `resources/fonts/Red_Hat_Text/OFL.txt` | **SIL OFL 1.1** |
| **Spectral** | Production Type | `resources/fonts/Spectral/OFL.txt` | **SIL OFL 1.1** |
| **DejaVu Sans** | DejaVu project | *(if `DejaVuSans.ttf` / `DejaVuSans-Bold.ttf` are shipped under `resources/fonts/`)* | **Bitstream Vera / DejaVu fonts license** (permissive; confirm **`LICENSE`** next to files when added) |

If **DejaVu** files are absent from the repo but referenced in **`bundled_fonts.py`**, treat them as **optional payload**: either ship with license or remove registry entries until files exist.

---

## Build-only tooling (usually not in app bundle)

| Package | Role | License (typical) |
|---------|------|-------------------|
| **PyInstaller** | Frozen executable | **GPL-2.0-or-later** with bootloader exception — see PyInstaller docs |
| **UPX** (optional) | Compress binaries | **GPL-2.0+** |

See **`dev-docs/info/BUILDING_EXECUTABLES.md`** and **`RadishDICOMViewer.spec`**.

---

## Related project notes

- **Executable size / trims:** [`PYINSTALLER_BUNDLE_SIZE_AND_BASELINES.md`](PYINSTALLER_BUNDLE_SIZE_AND_BASELINES.md)  
- **Code signing / notarization (macOS):** [`CODE_SIGNING_AND_NOTARIZATION.md`](CODE_SIGNING_AND_NOTARIZATION.md)  
- **Release process:** [`../RELEASING.md`](../RELEASING.md), [`SEMANTIC_VERSIONING_GUIDE.md`](SEMANTIC_VERSIONING_GUIDE.md)

---

## Revision history (this file)

| Date | Notes |
|------|--------|
| 2027-01-01 | Refreshed the basis for the **`PySide6==6.11.3`** pin: the license metadata on PyPI for `pyside6`, `pyside6-essentials`, `pyside6-addons`, and `shiboken6` 6.11.3 is unchanged from 6.11.2 (`LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only`), and so is the package layout. The other packages raised in PR #276 were not re-reviewed here. |
| 2026-12-28 | Added **Inter 4.1** (SIL OFL 1.1), ten static TTFs from the official `Inter-4.1.zip` (SHA-256 `9883fdd4a49d4fb66bd8177ba6625ef9a64aa45899767dde3d36aa425756b11e`). |
| 2026-12-28 | Checked every file in the published `0.5.0-beta.3` packages. Added the missing license texts and a build step that requires one for each component, excluded nine packages that only the build needs (tzdata on Windows only), and removed VTK's built-in **URW Gothic L** font (Aladdin license) from the build. |
| 2026-12-28 | Found **GNU Readline 8.3** (GPL-3.0) in the published `0.5.0-beta.3` Linux AppImage, not in the Windows or macOS packages. `RadishDICOMViewer.spec` now excludes Python's `readline` module, and `build.yml` fails if it returns. |
| 2026-12-28 | Found **Qt Virtual Keyboard** (GPL-3.0 or commercial only) in the published `0.5.0-beta.3` packages for Windows, macOS, and Linux. `RadishDICOMViewer.spec` now drops it, and `build.yml` fails if it returns. |
| 2026-12-28 | Removed the bundled **Liberation Sans 1.05** (GPL-2.0 with an embedding exception). Every remaining bundled font is SIL OFL 1.1 or the Bitstream Vera / DejaVu license. |
| 2026-12-25 | Refreshed the basis for the December dependency bumps: compared wheel licence metadata for every runtime package whose lock changed since 2026-12-15 (no licence changes). Corrected the **`sqlcipher3`** binding from MIT to **Zlib**, per the `LICENSE` in its wheel. Added the missing **`vtk`**, **`requests`**, **`dnspython`**, and **`defusedxml`** rows. |
| 2026-12-24 | Verified `imageio-ffmpeg` 0.8.1 wheel FFmpeg 9.0 (macOS arm64) is still a GPL build (`--enable-gpl`, libx264); it stays stripped from frozen builds. |
| 2026-12-19 | Updated the basis version to **`0.5.0-beta.2`** for the first signed pre-release; no dependency or license change since 2026-12-15. |
| 2026-12-15 | Bumped the bundled LGPL FFmpeg CLI from 7.1.5 to **9.1** with the same configure line and PGP-verified digest (`1a4d394…fde2433`); clears the FFmpeg 7.1.5 Grype findings (see `MAINTENANCE_LOG.md` and `resources/licenses/FFMPEG_LGPL_BUNDLED_NOTICE.md`). |
| 2026-12-11 | Updated the basis version to **`0.5.0-beta.1`** for the first 0.5.0 pre-release. The dependency set is unchanged from the 2026-12-09 review. |
| 2026-12-09 | Refreshed basis for the **`PySide6==6.11.2`** pin: verified the 6.11.2 wheel `METADATA` (`License: LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only` for `pyside6`, `pyside6-essentials`, `pyside6-addons`, `shiboken6` — no table change needed), documented the 6.11.2 package layout (QtPdf/QtWebEngine inside `pyside6-addons`; separate `pyside6-pdf` / `pyside6-webengine` packages arrived in 6.12), and updated the application version to **`0.5.0`**. |
| 2026-07-29 | Replaced GPL `pylibjpeg-libjpeg` in runtime requirements with `python-gdcm==3.2.6`; removed its license-policy exception. The wheel metadata declares Apache-2.0; final GDCM native-asset inventory and notices remain release work. |
| 2026-10-17 | Documented LGPL frozen CLI vs GPL dev wheel; packager notice and spec-sidecar shipping (Phase 4). |
| 2026-10-17 | Verified `imageio-ffmpeg` 0.6.0 bundled FFmpeg 7.1 is a GPL build (`--enable-gpl`, libx264, libx265); Tier 0 blocker for frozen wheel binary. |
| 2026-04-17 | Top **Summary assessment** (commercial vs closed source); **`pylibjpeg-libjpeg` alternatives** table (Pillow, omit plugin, TurboJPEG, GDCM, MIT plugins); removed duplicate “Does this block…” prose. |
| 2026-04-17 | After restrictive summary: **Commercial vs proprietary** note with **assessment basis** (`__version__` **0.2.10**, date **2026-04-17**). |
| 2026-04-17 | Added **Most restrictive components (built app only)** summary (GPL/LGPL stack + Liberation fonts + caveat on transitive deps). |
| 2026-04-17 | Initial inventory: Python deps from `requirements.txt`, FFmpeg note, fonts from `bundled_fonts.py` + `resources/fonts/` license files. |
