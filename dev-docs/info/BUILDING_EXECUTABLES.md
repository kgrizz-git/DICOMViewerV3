# Building Executables for Radish DICOM Viewer

**Last updated:** 2027-01-01

This guide explains how to compile the Radish DICOM Viewer application into standalone executables for macOS, Windows, and Linux.

## Overview

The recommended approach is to use **PyInstaller**, which works well with PySide6/Qt applications and supports all three platforms. PyInstaller bundles your Python application and all its dependencies into a single package that can be distributed without requiring users to install Python or any dependencies.

**Two build methods are available:**
1. **Local builds** (Steps 1-6): Build executables on your local machine for the current platform
2. **Automated builds with GitHub Actions** (Step 7): Automatically build executables for all platforms (Windows, macOS, Linux) using GitHub's servers - ideal if you only have access to one platform but need executables for all three

## Prerequisites

- Python 3.12 or higher installed
- All project dependencies installed (see `requirements.txt`)
- Build requirements installed (see Step 1 below)

## Step 1: Install Build Requirements

Install PyInstaller and other build tools:

```bash
pip install -r requirements-build.txt
```

Alternatively, install PyInstaller directly:

```bash
pip install pyinstaller
```

## Step 2: PyInstaller Spec File

A `RadishDICOMViewer.spec` file is already included in the project root. This file configures how PyInstaller builds the executable.

**Note:** The spec file is already created and ready to use. You can skip to Step 3 if you want to use the default configuration, or modify the spec file if you need custom settings.

### Spec File Location

The spec file is located at: `RadishDICOMViewer.spec` in the project root directory.

### Version Control Note

**Important:** The project's `.gitignore` file currently includes `*.spec`, which ignores all spec files. However, `RadishDICOMViewer.spec` should be committed to version control because:

- It's required for GitHub Actions automated builds
- It ensures reproducible builds across team members
- It documents the build configuration

To include the spec file in Git despite the ignore pattern, use:
```bash
git add -f RadishDICOMViewer.spec
```

See the "Version Control Considerations" section below for more details.

### Spec file layout (authoritative source: `RadishDICOMViewer.spec`)

Do not copy stale excerpts into docs—the real file at the repo root is the source of truth. At a high level it defines:

- **`IS_DARWIN` / `USE_UPX`:** On macOS, **`upx=False`** on `EXE` and `COLLECT` (`USE_UPX = not IS_DARWIN`) so Mach-O layouts stay compatible with **codesign** and **notarization**; Windows/Linux keep UPX when the tool is installed.
- **`Analysis`:** `main.py` via absolute paths, `pathex` including `src/`, `datas` for `resources/`, a long explicit **`hiddenimports`** list (GUI/core/utils, pydicom, codecs, **`matplotlib.backends.backend_qtagg`**, PySide6, etc.), and **`excludes`** for `*.tests` (including **`pylinac.tests`** / common stack test packages when present), **`PIL.ImageTk` / `PIL._tkinter_finder`** (Tk unused; **`PIL.Image`** stays for I/O), plus shared lists in **`scripts/pyinstaller_exclude_lists.py`** (matplotlib backend/writer trims including non-`qtagg` Qt/cairo paths). The historical macOS-only PySide6 submodule trims (WebEngine, Multimedia, **QtPdf**, 3D/Quick, etc.) were a `PYINSTALLER_MACOS_SLIM` opt-in that measured **0 MB saved** (same-commit macOS A/B: 1,178,268 KB for both standard and slim `.app`) and were **retired 2026-08-22** (D1) — the names were never collected by the import graph, so removing the flag changed nothing. **`tests/test_pyinstaller_exclude_audit.py`** still fails CI if `src/` or `tests/` imports any excluded matplotlib backend, excluded PIL Tk helper, or any shared-listed module (AST scan; does not inspect third-party wheels). Size baselines / per-OS **`du`**: **`dev-docs/info/PYINSTALLER_BUNDLE_SIZE_AND_BASELINES.md`**.
- **Distribution shape:** `EXE` with **`exclude_binaries=True`**, then **`COLLECT`**, then **`BUNDLE`** for **`RadishDICOMViewer.app`** on macOS.

Truncated excerpt (structure only—see the spec for the full lists):

```python
IS_DARWIN = sys.platform == "darwin"
USE_UPX = not IS_DARWIN

a = Analysis(
    [main_py_abs],
    pathex=[src_dir_abs],
    datas=[("resources", "resources")],
    hiddenimports=[...],  # gui/core/pydicom/PIL (no Tk helpers)/matplotlib qtagg/python-gdcm/PySide6/...
    excludes=[...],      # *.tests; PIL Tk; matplotlib backends (macOS PySide6 trims retired 2026-08-22, D1 — measured 0 MB saved)
    ...
)

exe = EXE(..., exclude_binaries=True, upx=USE_UPX, console=False, ...)
coll = COLLECT(exe, a.binaries, ..., upx=USE_UPX, ...)
app = BUNDLE(coll, name="RadishDICOMViewer.app", ...)
```

### Spec File Options Explained

- **`datas`**: Includes non-Python files (like images, data files) that need to be bundled
- **`hiddenimports`**: Explicitly includes modules that PyInstaller might not automatically detect
- **`console=False`**: Creates a windowed application (no console window). Set to `True` for debugging
- **`upx`**: In `RadishDICOMViewer.spec`, **`EXE` and `COLLECT` use `upx=USE_UPX`** where **`USE_UPX = not IS_DARWIN`**: UPX runs on Windows/Linux when the tool is installed; on **macOS UPX is off** because packed Mach-O often breaks or complicates **codesign**, **stapling**, and **notarization** (see **`dev-docs/info/CODE_SIGNING_AND_NOTARIZATION.md`**).
- **`icon`**: Path to an icon file (`.ico` for Windows, `.icns` for macOS)

### macOS PySide6 submodule excludes (retired — historical note)

The **`PYINSTALLER_MACOS_SLIM`** env flag and its **`MACOS_PYSIDE6_MODULE_EXCLUDES`** list were a macOS-only opt-in that excluded large unused Qt submodules (WebEngine, Multimedia, **QtPdf**, 3D/Quick, etc.). A same-commit macOS A/B (2026-08-22) measured **0 MB saved** — 1,178,268 KB for both the standard (`PYINSTALLER_MACOS_SLIM` unset) and slim (`=1`) `.app`, byte-identical — because the app's import graph never collected those modules in either build. The flag, list, audit-test case, and CI slim job were **retired (D1)** on 2026-08-22; removing them changed nothing in the produced bundle. Size baselines / per-OS **`du`**: **`dev-docs/info/PYINSTALLER_BUNDLE_SIZE_AND_BASELINES.md`**.

## Step 3: Build Executables

**Note:** Make sure you've installed the build requirements (Step 1) and that the `RadishDICOMViewer.spec` file exists in the project root before proceeding.

**CI vs local checks:** The **Build Executables** workflow runs a **full** `pyinstaller RadishDICOMViewer.spec --clean --noconfirm` on **Windows, macOS, and Ubuntu** on every run. Locally you can sanity-check the toolchain without a full freeze:

```bash
pyinstaller --version
python -m pytest tests/test_pyinstaller_exclude_audit.py -v
```

A full local `pyinstaller RadishDICOMViewer.spec --clean --noconfirm` remains the definitive check that the spec and hooks resolve on your machine.

### LGPL FFmpeg for cine export (release freezes)

**File → Export Cine As…** AVI/MP4/MPG needs an FFmpeg CLI. The pinned **`imageio-ffmpeg`** wheel ships a **GPL** binary that PyInstaller must **not** bundle.

1. **Release / CI:** Run `python scripts/build_lgpl_ffmpeg.py build` before `pyinstaller` (the **Build Executables** workflow does this). It stages `build/ffmpeg-lgpl/ffmpeg` (or `ffmpeg.exe`), `COPYING.LGPLv2.1`, optional `COPYING.LGPLv3` when the configuration includes `--enable-version3`, and `ffmpeg-lgpl-build-manifest.txt`.
2. **Spec:** `RadishDICOMViewer.spec` drops `imageio_ffmpeg/binaries/*` from the analysis output and, when the staged executable exists, adds `ffmpeg/` datas (executable plus any staged license/manifest files that are present).
3. **Runtime:** Frozen builds resolve the CLI at `sys._MEIPASS/ffmpeg/ffmpeg` (or `ffmpeg.exe` on Windows). Confirm that path on each OS when validating a freeze.
4. **Post-freeze checks:** Ensure `dist/` contains no `imageio_ffmpeg/binaries/ffmpeg*` and run the bundled `ffmpeg -version` (CI enforces non-GPL configure flags).
5. **macOS target:** On a Mac, the build sets `MACOSX_DEPLOYMENT_TARGET` to `MACOS_DEPLOYMENT_TARGET` in the script (macOS 15.0). Without it, FFmpeg targets the build machine's own macOS. `scripts/check_macos_minimum.py dist/RadishDICOMViewer.app` checks the finished app, and `build.yml` runs it before signing.
6. **Local zero-binary freeze:** You may run PyInstaller without running the LGPL build; cine video formats will be unavailable unless the user supplies `ffmpeg` on `PATH` or via **`IMAGEIO_FFMPEG_EXE`**. GIF still works.

Packager notice (tarball URL, digest, configure line): **`resources/licenses/FFMPEG_LGPL_BUNDLED_NOTICE.md`**. Regenerate **`THIRD_PARTY_LICENSES.md`** at release (`python scripts/generate_third_party_licenses.py --release`); it is gitignored.

### License texts and the VTK font

`RadishDICOMViewer.spec` runs two steps after the analysis:

- **License texts:** `scripts/collect_bundled_licenses.py` adds a license text for every packaged library and system component. If the build stops with "License texts are incomplete", each line names a component and what to do. See [the inventory](BUNDLED_PACKAGES_AND_FONTS_LICENSES.md#license-texts-in-the-packaged-app). Outside CI this is only a warning; don't distribute such a build.
- **VTK font:** `scripts/blank_vtk_font.py` packages a copy of VTK's text library without its "Arial" font. If the build stops with "Expected 4 files of VTK's Arial font", a VTK update changed the font data; check the new version before you change the script. To check a finished build, run `python scripts/blank_vtk_font.py --check dist`.

### For macOS

1. Navigate to the project root directory
2. Run PyInstaller:
   ```bash
   pyinstaller RadishDICOMViewer.spec
   ```
3. The executable will be created at `dist/RadishDICOMViewer.app`

#### Measuring macOS bundle size

After a local or CI build, measure the `.app` and drill into the bundle layout (same pattern as the **Build Executables** workflow **Log distribution sizes** step on **macos-latest**).

**One-shot script (macOS/Linux/WSL with `bash`):** from the repo root, after a successful `pyinstaller RadishDICOMViewer.spec`:

```bash
bash scripts/report-macos-bundle-size.sh
# Optional: bash scripts/report-macos-bundle-size.sh path/to/RadishDICOMViewer.app
```

**Copy-paste commands:**

```bash
du -sh dist/RadishDICOMViewer.app
du -sh dist/RadishDICOMViewer.app/Contents/* | sort -h
du -sh dist/RadishDICOMViewer.app/Contents/MacOS/* 2>/dev/null | sort -h
du -sh dist/RadishDICOMViewer.app/Contents/Frameworks/* 2>/dev/null | sort -h
# Largest children first (quick regression hints; CI logs the same idea for Frameworks/Resources)
du -sh dist/RadishDICOMViewer.app/Contents/Frameworks/* 2>/dev/null | sort -hr | head -10
du -sh dist/RadishDICOMViewer.app/Contents/Resources/* 2>/dev/null | sort -hr | head -10
```

Use these to spot regressions (Qt frameworks, `Resources`, etc.) without uploading extra artifacts.

#### Creating a DMG (Optional)

To create a distributable DMG file for macOS:

1. Install `create-dmg` (if not already installed):
   ```bash
   brew install create-dmg
   ```

2. Create the DMG:
   ```bash
   create-dmg dist/RadishDICOMViewer.app dist/
   ```

### For Windows

1. Navigate to the project root directory
2. Run PyInstaller:
   ```bash
   pyinstaller RadishDICOMViewer.spec
   ```
3. On Windows, PyInstaller outputs a **folder** `dist/RadishDICOMViewer/` containing `RadishDICOMViewer.exe` and dependencies (see **Verify executable** in `.github/workflows/build.yml`).

#### Adding an Icon (Optional)

1. Create or obtain a `.ico` file for your application
2. Update the spec file:
   ```python
   icon='path/to/your/icon.ico',
   ```
3. Rebuild the executable

### For Linux

1. Navigate to the project root directory
2. Run PyInstaller:
   ```bash
   pyinstaller RadishDICOMViewer.spec
   ```
3. The executable will be created at `dist/RadishDICOMViewer` (executable file)

### Decoder fixture smoke (all platforms)

After a local or CI PyInstaller build, validate that compressed-pixel decoders (especially GDCM native libraries) are bundled correctly:

```bash
# From source (venv active):
python src/main.py --decoder-fixture-smoke tests/fixtures/dicom_decoder

# Frozen executable (path varies by platform):
dist/RadishDICOMViewer/RadishDICOMViewer.exe --decoder-fixture-smoke tests/fixtures/dicom_decoder   # Windows
dist/RadishDICOMViewer.app/Contents/MacOS/RadishDICOMViewer --decoder-fixture-smoke tests/fixtures/dicom_decoder   # macOS
dist/RadishDICOMViewer/RadishDICOMViewer --decoder-fixture-smoke tests/fixtures/dicom_decoder   # Linux
```

The command prints JSON with `passed: true` when all nine reviewed synthetic fixtures decode to the expected pixel hashes. It also enforces the exact allowlisted GDCM stderr diagnostic for the 12-bit JPEG Extended fixture. No paths or PHI appear in the output.

CI runs the frozen check on Windows, macOS, and Linux after the PyInstaller build and before packaging. The checker enforces the same contract, inventories bundle-relative GDCM native assets, and writes the path-free JSON report (for release evidence, point `--report` outside the checkout; a gitignored `tmp/` path is fine for a local check):

```bash
python scripts/check_frozen_decoder.py \
  --executable <frozen-executable> \
  --fixtures tests/fixtures/dicom_decoder \
  --bundle <bundle-root> \
  --report <report-outside-checkout>.json
```

For release evidence, inventory GDCM assets in the bundle:

```bash
python scripts/report_gdcm_bundle_inventory.py dist/RadishDICOMViewer
```

See [`GDCM_DECODER_PRODUCTIONIZATION_PLAN.md`](../plans/supporting/GDCM_DECODER_PRODUCTIONIZATION_PLAN.md) for the full release-validation checklist.

#### Creating an AppImage (Optional)

For maximum portability on Linux, you can create an AppImage:

1. Install `appimagetool`:
   ```bash
   # Download from https://github.com/AppImage/AppImageKit/releases
   # Or install via package manager if available
   ```

2. Create an AppDir structure and package your executable
3. Use `appimagetool` to create the final AppImage

## Step 4: Platform-Specific Considerations

### macOS

#### Code Signing

> **CI does this automatically** when the Apple secrets are configured (see
> [Code signing & notarization](CODE_SIGNING_AND_NOTARIZATION.md#credentials--ci-automation)).
> The steps below are the local fallback for a one-off build.

For distribution outside the Mac App Store, you should code sign your application:

```bash
codesign --deep --force --verify --verbose --timestamp --sign "Developer ID Application: Your Name" dist/RadishDICOMViewer.app
```

**Requirements:**
- Apple Developer account ($99/year)
- Valid code signing certificate

#### Notarization

For macOS Catalina (10.15) and later, you may need to notarize your application to avoid Gatekeeper warnings:

1. Create an app-specific password in your Apple ID account
2. Notarize using `xcrun notarytool`:
   ```bash
   xcrun notarytool submit dist/RadishDICOMViewer.app \
       --apple-id your@email.com \
       --team-id YOUR_TEAM_ID \
       --password YOUR_APP_SPECIFIC_PASSWORD \
       --wait
   ```

3. Staple the notarization ticket:
   ```bash
   xcrun stapler staple dist/RadishDICOMViewer.app
   ```

### Windows

#### Unsigned today: SmartScreen / MotW — and Smart App Control blocks

The current CI zip is **not signed**, and signing is not required for portability — extraction and execution already work without administrator rights. What an unsigned build *does* trigger: because users download it from the internet, Windows flags the download with a Mark-of-the-Web and shows the blue **"Windows protected your PC"** [Microsoft Defender SmartScreen](https://learn.microsoft.com/en-us/windows/security/operating-system-security/virus-and-threat-protection/microsoft-defender-smartscreen/) prompt (**More info → Run anyway**). That's user dismissible; it is a trust/friction issue, not an installation blocker.

**Severity update (verified 2026-12-04, see [`RELEASE_DISTRIBUTION_AND_STORE_RESEARCH.md`](RELEASE_DISTRIBUTION_AND_STORE_RESEARCH.md) §2):** on Windows 11 machines with **Smart App Control** in enforcement mode (which a clean install can transition into via evaluation mode; SAC may also turn itself off during evaluation, so enforcement is a possible, not inevitable, end state), an unsigned executable **that SAC cannot predict to be safe is blocked with no "Run anyway" option** — SAC passes binaries only when Microsoft's cloud intelligence predicts them safe, or they are signed with a certificate from a CA in the Microsoft Trusted Root Program. So on that subset of machines the unsigned zip is a hard install failure, not just a warning (machines still in evaluation mode, or the predicted-safe cases, behave differently). **For a new publisher, no signing method removes the SmartScreen first-run warning faster than reputation** — the warning-free channel is the **Microsoft Store** (§2 of the research note).

#### Code Signing (Optional; removes SmartScreen friction once reputation accrues)

Code signing is tracked as a commercial-release item — see [`COMMERCIAL_RELEASE_READINESS.md`](../COMMERCIAL_RELEASE_READINESS.md) (#10 code signing, #12 signed installer pipeline). Signing approaches for Windows (Authenticode), in increasing order of adoption cost:

1. **Self-signed certificate — testing only.** `signtool` (Windows SDK) or PowerShell `New-SelfSignedCertificate -Type CodeSigning`. The chain isn't trusted by SmartScreen, so it does **not** remove the SmartScreen prompt; useful only to exercise the signing pipeline. See [Microsoft signtool docs](https://learn.microsoft.com/en-us/windows/win32/seccrypto/cryptography-tools).
2. **Commercial CA — OV vs EV.**
   - **OV (Organization Validation)** certs — ~$150–300/year (Microsoft's current guidance, 2026-11). Private key must live on an HSM/USB token (CA/Browser Forum rule since June 2023). Standard Authenticode tool: `signtool sign /fd sha256 /tr <timestamp-url> /td sha256 ...`.
   - **EV (Extended Validation)** certs — ~$400+/year, hardware-token/HSM only.
   - **SmartScreen reality (verified 2026-09, [Microsoft SmartScreen reputation doc](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/smartscreen-reputation)):** SmartScreen is publisher-certificate + file-hash reputation-based. **For a new publisher certificate:** a signed app still shows a warning until reputation accumulates, and per Microsoft *"EV certificates no longer bypass SmartScreen"* — paying a premium for EV **solely** to avoid SmartScreen is no longer justified. Signing is still worthwhile (verified publisher name shown; with a *consistent* identity, certificate reputation can carry across releases so later signed builds may see no warning), but for a new certificate neither OV nor EV removes the first-launch warning on day one.
   - Note on **UPX** (`RadishDICOMViewer.spec` sets `USE_UPX = not IS_DARWIN`): UPX-compressed binaries *can* be Authenticode-signed, but the order matters — **pack with UPX first, then sign, then never touch the file again** (post-signature modifications invalidate the signature). Expect somewhat harsher AV heuristics on UPX-packed binaries regardless; if false positives become a problem, `USE_UPX=False` (larger `dist/`) is the fallback.
   - Our layout is **one-folder**, so signing covers all `*.exe` / `*.dll` / pyd binaries in `dist/RadishDICOMViewer/`, not just the launcher; use `signtool` with recursive enumeration (or script it) — see also onefile discussion in Step 5.
3. **Azure Artifact Signing (formerly Trusted Signing) — recommended low-cost option** ([overview](https://learn.microsoft.com/en-us/azure/artifact-signing/overview), [quickstart](https://learn.microsoft.com/en-us/azure/artifact-signing/quickstart)). Microsoft's fully managed CA: certificates live in FIPS 140-3 HSMs. Pricing (2026-12): ≈**$9.99/month Basic (5,000 signatures)** / $99.99/month Premium (100,000), no pro-rata, requires a paid Azure subscription. Important: per Microsoft's docs, its certificates **also accumulate SmartScreen reputation over time** (no instant bypass) — the advantages here are low cost, no hardware token, and CI-friendly digest signing via the [azure/artifact-signing-action](https://github.com/Azure/artifact-signing-action) GitHub Action (Windows-hosted runners only, OIDC with `id-token: write`) — no PFX secrets to store. Availability (2026-12): **individuals USA/Canada only; organizations USA, Canada, EU, UK**. The most practical route for this repo if we're a US/Canada individual; OV cert if not.
4. **SignPath — free for vetted open-source projects** ([SignPath open source/community program](https://signpath.io/solutions/open-source-community)). Managed signing-as-a-service with CI connectors (GitHub Actions), policy enforcement, audit trail, and Authenticode support — $0 for approved OSS projects (OSI-approved license, public repo, manual approval per release). Note the signing identity is the SignPath Foundation, so reputation accrues to their publisher identity.

**Bottom line on SmartScreen (2026-12, MS docs):** the warning-free channel is the **Microsoft Store** — via **MSIX** (Microsoft re-signs the package after certification; Store installs are "never subject to SmartScreen download warnings") or a **listed MSI/EXE installer** (no SmartScreen prompts during the Store install either, but *you* must Authenticode-sign with a Trusted-Root-Program CA cert, install silently, and host the file). For **new publishers** distributing outside the Store, every signed path — OV, EV, Azure Artifact Signing, SignPath alike — should expect a first-run warning until SmartScreen gathers positive reputation for *either* the publisher certificate *or* the file hash; the two are independent signals, and a "known-good" track record on either one is enough to stop warnings (this typically takes weeks and hundreds of clean downloads per Microsoft; Microsoft publishes no threshold). Publishers with an **established certificate reputation** can have signed releases that show no warning at all — new publishers and changed signing identities cannot count on that. There is **no proactive reputation shortcut** — the WDSI file-submission portal does not affect consumer SmartScreen reputation. EV grants no instant bypass (removed 2024). The zero-cost route to a warning-free Windows release is therefore **Store publication** (Individual Store account is free since 2025-09; MSIX needs no certificate); signing direct downloads remains worthwhile because it lets Smart App Control allow binaries it cannot predict safe, and shows a verified publisher name. See [SmartScreen reputation for Windows app developers](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/smartscreen-reputation) and the research note [`RELEASE_DISTRIBUTION_AND_STORE_RESEARCH.md`](RELEASE_DISTRIBUTION_AND_STORE_RESEARCH.md) §2–3.

**If/when signing is adopted (high-level steps):**

1. Acquire the cert/service (options above; for Artifact Signing: create account → identity validation → Public Trust certificate profile → assign `Artifact Signing Certificate Profile Signer` role).
2. Authenticode-sign every binary in `dist/RadishDICOMViewer/` and any installer (e.g. MSI), always with an RFC 3161 timestamp server (`/tr http://timestamp.digicert.com /td sha256`) so the signature outlives the cert. An ordinary ZIP is not Authenticode-signable — publish a detached signature or a SHA-256 checksum file alongside the zip instead.
3. Extend `.github/workflows/build.yml` — for Artifact Signing, add the `azure/artifact-signing-action@v2` step on `windows-latest` with OIDC (`id-token: write`) and Azure credentials stored as repo secrets; never commit a PFX or password.
4. Bump/release per [RELEASING.md](../RELEASING.md) and update this doc.

#### Certificate expiry, timestamps, and what happens when signing stops

**Ongoing fees buy new signatures, not permission for already-signed builds to
run.** Signature validity and SmartScreen reputation behave differently:

- **Always timestamp Authenticode signatures** with RFC 3161 (`signtool ... /tr
  <timestamp-url> /td sha256`). Per Microsoft's [Authenticode time stamping
  docs](https://learn.microsoft.com/en-us/windows/win32/seccrypto/time-stamping-authenticode-signatures),
  a timestamped signature remains verifiable after the signing certificate
  expires; without a timestamp, the signature becomes invalid when the
  certificate expires and Windows treats the file as unsigned. Revocation is
  separate and can invalidate a signature.
- **OV/EV certificates:** certificates expire on their CA-issued term. Renewal
  issues a new certificate/thumbprint, so update CI or HSM configuration;
  existing timestamped builds do not need re-signing just because the certificate
  expired.
- **Azure Artifact Signing subscriptions:** certificates last about 72 hours and
  renew daily automatically. Signing is zero-touch and keyed to the certificate
  profile's durable EKU, so no CI or HSM update is needed per renewal (only if a
  profile is deleted and recreated). Per the [Azure Artifact Signing
  FAQ](https://learn.microsoft.com/en-us/azure/artifact-signing/faq), cancelling
  the subscription or deleting the account stops certificate renewal and new
  signing, but previously signed, time-stamped files remain valid and can still
  be validated and installed with no subscription or online service check
  (deleting a certificate profile does not revoke its issued certificates).
  Lapsing identity validation also stops renewal/signing. See [Artifact Signing
  certificate management](https://learn.microsoft.com/en-us/azure/artifact-signing/concept-certificate-management).
- **SmartScreen reputation is not a paid entitlement or a subscription:** it is
  Microsoft's cloud reputation for the publisher certificate and file hash,
  accumulated from clean downloads and runs. A valid signature — including EV or
  Artifact Signing — does not guarantee a warning-free first download; EV no
  longer bypasses SmartScreen (2024). Keep a consistent publisher identity;
  changing or renewing a certificate can affect reputation. (Microsoft publishes
  no exact reputation-accumulation threshold and no certificate-renewal transfer
  rule.) Microsoft Store distribution is the warning-free path because Microsoft
  re-signs Store packages and Store installs are not subject to SmartScreen
  download warnings; the Store listing/account is its own ongoing requirement.
- **Windows has no Apple-notary-style ticket or subscription check:** these
  signatures plus SmartScreen reputation are the equivalent. Stopping payment
  does not break already shipped signed builds (absent revocation); it stops
  signing new releases. Already-shipped builds keep their SmartScreen reputation;
  a new signing identity starts with no reputation.

#### Antivirus False Positives

PyInstaller executables sometimes trigger false positives from antivirus software. Code signing helps reduce this, but it may still occur. Consider:
- Submitting your executable to antivirus vendors for whitelisting (e.g. [Microsoft Security Intelligence submission portal](https://www.microsoft.com/en-us/wdsi/filesubmission))
- Using a code signing certificate from a trusted CA (see above)
- Providing clear download instructions to users

### Linux

#### Library Dependencies

PyInstaller usually bundles Qt libraries, but you should test on a clean system to ensure all dependencies are included. If issues occur:

1. Test on a system without Python or Qt installed
2. Check for missing libraries using `ldd` (Linux) or `otool -L` (macOS)
3. Add missing libraries to the spec file's `binaries` section

#### Distribution Formats

Consider creating distribution packages:
- **Debian/Ubuntu**: `.deb` package
- **Red Hat/Fedora**: `.rpm` package
- **Universal**: AppImage (recommended for portability)

## Step 5: One-File vs One-Folder Distribution

The project’s **`RadishDICOMViewer.spec`** already uses a **one-folder** (`onedir`) layout: `EXE` with **`exclude_binaries=True`**, then **`COLLECT`**, then **`BUNDLE`** on macOS. Distribute the whole `dist/RadishDICOMViewer/` directory (or the `.app` on macOS). The **Build Executables** workflow already packages this as a portable, no-install zip (`RadishDICOMViewer-<version>-Windows.zip` — extract and run `RadishDICOMViewer\RadishDICOMViewer.exe`; no administrator rights required). The zip also carries `CHANGELOG.md` and a third-party notice at its root.

The structural idea for the shipped one-folder build matches:

```python
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='RadishDICOMViewer',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,  # RadishDICOMViewer.spec uses upx=USE_UPX (UPX off on macOS)
    console=False,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,  # RadishDICOMViewer.spec uses upx=USE_UPX
    upx_exclude=[],
    name='RadishDICOMViewer',
)
```

### Onefile investigation (2026-09): could we ship a single `.exe`?

We investigated switching the Windows build to PyInstaller **onefile** mode (a single `RadishDICOMViewer.exe` users can copy anywhere). Summary: **feasible but not currently recommended**; the existing one-folder zip is already fully portable and avoids the onefile trade-offs below.

**Pros** ([PyInstaller docs — What PyInstaller Does and How It Does It](https://pyinstaller.org/en/stable/operating-mode.html)):

- Single file to download, copy, and double-click — the most familiar "portable" shape for users.
- No zip-extraction step where a user might move the `exe` away from its `dist/` dependencies (a real support failure mode for one-folder zips).
- Onefile extracts to a per-launch temp folder (`_MEI*xxxxxx*`), so multiple copies can run side by side without interfering.

**Cons / risks:**

- **Slower startup.** The bootloader decompresses the bundled support binaries/resources (the bulk of the payload: Qt/PySide6 and VTK native libraries, `resources/`) into `%TEMP%\_MEI*xxxxxx*` on every launch (pure-Python modules are additionally unpacked from the embedded PYZ archive). For a bundle of this size (~1.1 GB on the macOS baseline; see [`PYINSTALLER_BUNDLE_SIZE_AND_BASELINES.md`](PYINSTALLER_BUNDLE_SIZE_AND_BASELINES.md)) this extraction would likely add seconds to every cold start, and the bulk of the bundle is rewritten to the temp directory each run.
- **Security floor.** Onefile mode has a history of bootloader environment-spoofing issues: [GHSA-9fxf-4qw3-ghmr](https://github.com/pyinstaller/pyinstaller/security/advisories/GHSA-9fxf-4qw3-ghmr) (CVSS 7.8, High) affects onefile executables built with `pyinstaller < 6.22.1` (per the advisory, very old one*dir* builds ≤ 6.7 were affected too; since 6.8 the exposure is onefile-only). The attack condition is narrow — an attacker must be able to run the vulnerable onefile executable *with elevated privileges* (UAC-elevated on Windows, setuid on POSIX) and spoof its `_PYI_*` environment variables; our viewer never runs elevated, so exposure is minimal. Our `requirements-build.in` floor already covers the fix, but onefile still carries a larger bootloader attack surface than onedir, and the PyInstaller docs explicitly warn against giving a onefile executable administrator privileges.
- **Antivirus / SmartScreen noise.** Onefile executables that self-extract to `%TEMP%` at launch are a pattern some antivirus engines flag more aggressively than a plain folder of files; the self-extraction behaviour cannot be disabled.
- **Leftover temp folders.** Per the PyInstaller docs, the `_MEI*xxxxxx*` folder is *not* removed if the app crashes or is killed (Task Manager / Force Quit), so users leak disk space on abnormal termination.
- **macOS stays one-folder.** A macOS `.app` bundle is inherently one-folder (`BUNDLE` requires `COLLECT`); onefile would be a Windows-only divergence, doubling the maintenance surface.

(One upside worth noting: signing scope narrows to a single file instead of hundreds of binaries — pack/sign ordering per the signing section above applies either way.)

**Work required if we ever adopt onefile (Windows only):**

1. **Spec change** in `RadishDICOMViewer.spec`: build a platform-conditional onefile `EXE` — remove `exclude_binaries=True`, pass `a.binaries`, `a.zipfiles`, `a.datas` directly to `EXE`, and skip `COLLECT`/`BUNDLE` on Windows. Keep the current one-folder path for macOS (and probably Linux/AppImage).
2. **CI updates** in `.github/workflows/build.yml`: the Windows *Verify executable* step expects `dist/RadishDICOMViewer/RadishDICOMViewer.exe`; onefile outputs `dist/RadishDICOMViewer.exe`. The packaging step (`python -m zipfile -c ... dist/RadishDICOMViewer`) and artifact upload would need a onefile variant (or skip zipping and upload the raw exe).
3. **Smoke-test path updates**: the decoder fixture smoke and GDCM inventory commands in this doc reference the one-folder path; onefile would run `dist/RadishDICOMViewer.exe --decoder-fixture-smoke tests/fixtures/dicom_decoder`.
4. **App-code check**: resource loading already resolves `sys._MEIPASS` for bundled resources (`gui/main_window_theme.py` and similar loaders), which works identically in onefile — spot-check on a real build before shipping.
5. **Re-verify AV/SmartScreen behaviour** on the packed onefile exe and measure startup regression on a cold machine.
6. **Security posture note**: the [PHI/PII guardrails](../PHI_PII_REPOSITORY_GUARDRAILS.md) and release reporting assume a one-folder layout for bundle inventory (`scripts/report_gdcm_bundle_inventory.py`). The script itself is layout-agnostic (it walks a directory), but a onefile build has no static directory to point it at — inventory would need to run against a one-folder build or an extracted `_MEI*` dir, so keep shipping one-folder for release evidence.

**Decision (2026-09):** stay with one-folder + zip for all platforms. Revisit onefile only if support overhead from "user moved the exe out of the folder" becomes significant, or if code signing makes "one signed file" compelling (see Step 4 → Windows → Code Signing).

## Step 6: Quick Start (Alternative Method)

If you want to quickly test without using the spec file (though the spec file is recommended):

1. First, install build requirements:
   ```bash
   pip install -r requirements-build.txt
   ```

2. Then run PyInstaller directly:
   ```bash
   pyinstaller --name=RadishDICOMViewer \
       --windowed \
       --add-data "resources:resources" \
       --hidden-import=pydicom \
       --hidden-import=numpy \
       --hidden-import=PIL \
       --hidden-import=matplotlib \
       --hidden-import=openpyxl \
       src/main.py
   ```

This creates a basic executable. The spec file approach (using `RadishDICOMViewer.spec`) is recommended for production builds as it provides more control and is already configured for this project.

## Step 7: Automated Builds with GitHub Actions

GitHub Actions provides a convenient way to automatically build executables for all three platforms (Windows, macOS, and Linux) without needing local machines for each platform. This is especially useful if you only have access to one platform (e.g., only a Mac) but need to create Windows and Linux executables.

### What is GitHub Actions?

GitHub Actions is a CI/CD (Continuous Integration/Continuous Deployment) service built directly into GitHub. It provides:

- **Virtual machines (runners)**: GitHub provides free virtual machines running Windows, macOS, and Linux
- **Automated workflows**: Define build processes in YAML files that run automatically
- **Event triggers**: Builds can trigger on pushes, tags, pull requests, or manual dispatch
- **Artifact storage**: Built executables can be stored as downloadable artifacts
- **Release integration**: Executables can be automatically attached to GitHub Releases

### Why Use GitHub Actions for Building?

**Key Advantages:**

1. **Cross-platform builds without local machines**: Build Windows executables on a Mac, Linux executables on Windows, etc.
2. **Automated and consistent**: Every build runs in a clean environment, ensuring reproducibility
3. **Free for public repositories**: Unlimited build minutes for public repos
4. **Parallel builds**: All three platforms build simultaneously, saving time
5. **Easy distribution**: Executables automatically attached to releases for easy download
6. **No setup required**: No need to install Python, dependencies, or build tools on multiple machines

**When to Use:**

- You only have access to one platform but need executables for all three
- You want automated builds on every release
- You want consistent, reproducible builds in a clean environment
- You want to distribute executables easily through GitHub Releases

### Overview

The included GitHub Actions workflow allows you to:
- Build executables on GitHub's servers (Windows, macOS, and Linux runners)
- Automatically build when you push version tags
- Store executables as downloadable artifacts or attach them to releases
- Build all platforms simultaneously

### Benefits

- **No local Windows/macOS/Linux machines needed**: Build Windows executables even if you only have a Mac
- **Automated**: Builds trigger automatically when you push version tags
- **Free for public repositories**: Unlimited build minutes for public repos
- **Consistent builds**: Clean environment for each build ensures reproducibility
- **Easy distribution**: Executables can be automatically attached to GitHub Releases

### Setup

A GitHub Actions workflow file is already included in the project at `.github/workflows/build.yml`. This workflow will:

1. **Trigger automatically** when you push a version tag (e.g., `v1.0.0`)
2. **Build on all platforms** simultaneously (Windows, macOS, Linux)
3. **Upload artifacts** (**30-day** **`retention-days`** in **`build.yml`**; see **`dev-docs/info/GITHUB_ACTIONS_STORAGE_AND_BILLING.md`** for **GB-hour** artifact storage on small plans) for tag pushes and manual runs **without** **Publish to a GitHub Release** checked — **skipped** when a manual run publishes a release. Platform-specific artifact paths: **Windows** `dist/RadishDICOMViewer*` (one-folder PyInstaller output; release assets use a **`RadishDICOMViewer-*-Windows.zip`** instead), **macOS** a `.dmg` containing `RadishDICOMViewer.app` plus the release documents, **Linux** the `.AppImage`. PyInstaller’s **`build/`** folder is **never** uploaded — reproduce analysis issues locally. Per-OS size commands and a **baseline table** template: **`dev-docs/info/PYINSTALLER_BUNDLE_SIZE_AND_BASELINES.md`**. **GitHub Releases** remain the long-lived distribution path.
4. **Log bundle sizes** after each build (`du -sh` on `dist/` outputs; on macOS, drill-down under `.app/Contents/` plus **top 10 largest** entries under `Frameworks/` and `Resources/` via `sort -hr | head -10`) so regressions show up in the Actions log without uploading extra bytes.
5. **Create releases** with executables attached when you push tags
6. **Stage the offline documentation bundle** before freezing (`pip install --require-hashes -r requirements-docs.txt`, then `python scripts/build_offline_docs.py`), and **verify** the frozen output contains `resources/help/docs/index.html` — every run, including plain test builds, so Help → Documentation works offline in shipped executables. See [Release step: staging the offline doc bundle](#release-step-staging-the-offline-doc-bundle).
7. **Validate the release tag before building**: on a tag push or manual publish run, `scripts/check_release_version.py` requires the tag to equal `v` plus `src/version.py` `__version__`, including any `-pre` suffix. Ordinary branch builds skip the check.
8. **Sign and notarize the macOS app and DMG** (the Apple repository secrets are configured) — Developer ID signing of the whole bundle and the DMG itself, `notarytool` submission and stapling of the app and then the DMG, and Gatekeeper assessment of both including the app inside the mounted image. Release builds fail closed if the secrets are missing; see [Code signing & notarization](CODE_SIGNING_AND_NOTARIZATION.md#credentials--ci-automation).

### Release SBOM and vulnerability evidence

After **Verify frozen decoder contract and GDCM inventory**, every build records
phase 2 release evidence and uploads it as the 7-day **`release-sbom-<os>`**
artifact. Publish runs also attach the SBOMs, wheel record, and attribution to
the GitHub Release; Grype output stays in the artifact only.

| File | Content |
|---|---|
| `python-gdcm-wheel-<os>.json` | Exact hash-locked wheel filename, SHA-256, version, and platform tags |
| `python-env-<os>.cdx.json` | CycloneDX SBOM of a clean `requirements.txt` venv |
| `THIRD_PARTY_LICENSES-<os>.md` | `pip-licenses` attribution (summary + license texts) |
| `bundle-<os>.cdx.json` | Syft CycloneDX SBOM of the frozen bundle |
| `grype-<os>.json`, `grype-summary-<os>.md` | Report-only Grype scan of the Syft SBOM |
| `grype-classified-<os>.json`, `grype-classified-<os>.md` | Full classification of every unique finding (python / wheel-native / distro / other) with severity, fixability, and bundle-relative locations; artifact-only |

All JSON/Markdown evidence is checked for host-specific runner, home, and temp paths before upload;
a hit fails the build. Reproduce locally (venv active; Syft/Grype installed):

```bash
mkdir -p tmp/release-evidence
python -m venv tmp/release-sbom-venv
tmp/release-sbom-venv/bin/pip install --require-hashes -r requirements.txt
python scripts/release_sbom.py record-wheel --requirements requirements.txt \
    --name python-gdcm --dest tmp/gdcm-wheel \
    --out tmp/release-evidence/python-gdcm-wheel-local.json
python -m cyclonedx_py environment tmp/release-sbom-venv/bin/python \
    --output-format JSON -o tmp/release-evidence/python-env.cdx.json
python scripts/release_sbom.py sanitize \
    --input tmp/release-evidence/python-env.cdx.json \
    --strip-components cyclonedx-bom,pip-licenses,pip,setuptools,wheel
python scripts/generate_third_party_licenses.py \
    --python tmp/release-sbom-venv/bin/python --release --with-texts \
    --ignore pip setuptools wheel \
    --output tmp/release-evidence/THIRD_PARTY_LICENSES-local.md
syft dir:dist/RadishDICOMViewer -o cyclonedx-json=tmp/release-evidence/bundle.cdx.json
python scripts/release_sbom.py sanitize --bundle dist/RadishDICOMViewer \
    --input tmp/release-evidence/bundle.cdx.json
export GRYPE_DB_CACHE_DIR="$PWD/tmp/release-evidence/grype-db"
grype sbom:tmp/release-evidence/bundle.cdx.json \
    -o json > tmp/release-evidence/grype.json
rewrite=(--rewrite-prefix "$PWD=<workspace>"
         --rewrite-prefix "$GRYPE_DB_CACHE_DIR=<grype-db>")
if [ -n "${HOME:-}" ]; then rewrite+=(--rewrite-prefix "$HOME=<runner-profile>"); fi
if [ -n "${XDG_CACHE_HOME:-}" ]; then rewrite+=(--rewrite-prefix "$XDG_CACHE_HOME=<runner-profile>"); fi
python scripts/release_sbom.py sanitize --input tmp/release-evidence/grype.json "${rewrite[@]}"
python scripts/release_sbom.py grype-summary \
    --json tmp/release-evidence/grype.json \
    --bundle-sbom tmp/release-evidence/bundle.cdx.json \
    --classified-out tmp/release-evidence/grype-classified-local.json \
    --classified-markdown tmp/release-evidence/grype-classified-local.md \
    --platform local \
    --out tmp/release-evidence/grype-summary.md
python scripts/release_sbom.py verify-artifacts --dir tmp/release-evidence
```

### How to Use

#### Option 1: Build on Tag Push (Recommended for Releases)

1. **Create and push a version tag**:
   ```bash
   git tag v1.0.0
   git push origin v1.0.0
   ```

2. **GitHub Actions automatically**:
   - Detects the tag
   - Builds executables on all three platforms
   - Creates a GitHub Release
   - Attaches all executables to the release

3. **Download executables**:
   - Go to your repository on GitHub
   - Click on "Releases" in the right sidebar
   - Download the executables from the latest release

#### Option 2: Manual Trigger

1. Go to your repository on GitHub
2. Click on the "Actions" tab
3. Select "Build Executables" workflow
4. Click "Run workflow" button
5. Select the branch. **Optional:** check **Publish to a GitHub Release** and supply a **`release_tag_name`** (strict `vX.Y.Z` or `vX.Y.Z-pre`); this builds and attaches a release from the run and **skips** the Actions artifact upload on that run only (storage saving). Leave unchecked for a plain test build. Click **Run workflow**.
6. Wait for builds to complete
7. **Download outputs:**
   - **Publish checked:** go to the repository **Releases** page and download assets from the release named for your `release_tag_name` (Windows `.zip`, macOS `.dmg`, Linux `.AppImage`).
   - **Publish unchecked:** open the completed workflow run on the **Actions** tab and download platform artifacts from the **Artifacts** section at the bottom of the run.

### Understanding Artifacts vs Releases

GitHub Actions provides two ways to store and distribute your built executables:

#### Artifacts (Temporary Storage)

**What are Artifacts?**
- Artifacts are files uploaded during a workflow run
- They're stored temporarily and can be downloaded from the Actions tab
- Perfect for testing builds before creating official releases

**Characteristics:**
- **Storage duration**: **30 days** in this repo (`retention-days` in **`build.yml`**); GitHub’s account default is longer (90 days public / 400 days private) when a workflow omits `retention-days`
- **Access**: Available from the "Actions" tab → workflow run → "Artifacts" section
- **Purpose**: Testing, development builds, temporary distribution
- **Size limit**: 10 GB per artifact, 1 GB per file
- **Download**: Must download from GitHub (not direct links)

**When to Use Artifacts:**
- Testing builds before creating a release
- Development or pre-release builds
- Sharing builds with team members for testing
- Quick access to build results without creating a release

**How to Access Artifacts:**

1. Go to your repository on GitHub
2. Click on the "Actions" tab
3. Find the completed workflow run (you'll see a green checkmark if successful)
4. Click on the workflow run to view details
5. Scroll down to the "Artifacts" section at the bottom
6. Download the artifact for your platform:
   - `RadishDICOMViewer-Windows` (contains one-folder PyInstaller output)
   - `RadishDICOMViewer-macOS` (contains macOS `.dmg` with `RadishDICOMViewer.app` and release documents)
   - `RadishDICOMViewer-Linux` (contains `RadishDICOMViewer-<version>-x86_64.AppImage`)

**Note:** Artifacts are ZIP files. After downloading, extract them to access the executables.

#### Releases (Permanent Storage)

**What are Releases?**
- Releases are permanent, versioned distributions of your software
- They appear on your repository's Releases page
- Perfect for official distribution to end users

**Characteristics:**
- **Storage duration**: Permanent (as long as the release exists)
- **Access**: Available from the "Releases" page, visible to all repository visitors
- **Purpose**: Official distribution, version tracking, user downloads
- **Size limit**: No practical limit (GitHub allows very large files)
- **Download**: Direct download links, can be shared publicly
- **Versioning**: Each release has a version tag (e.g., v1.0.0)

**When to Use Releases:**
- Official software releases
- Distributing to end users
- Creating versioned software distributions
- When you want permanent, publicly accessible downloads

**How to Access Releases:**

1. Go to your repository on GitHub
2. Click on "Releases" in the right sidebar (or go to `https://github.com/yourusername/repo/releases`)
3. Find your release (created automatically when you push a version tag)
4. Download executables directly from the release page
5. Each platform's executable is listed as a downloadable asset

**Release Features:**
- Release notes (auto-generated or custom)
- Direct download links
- Version tags (e.g., v1.0.0)
- Changelog tracking
- Public visibility (for public repos)

### Comparison: Artifacts vs Releases

| Feature | Artifacts | Releases |
|---------|-----------|----------|
| **Storage Duration** | **30 days** (this repo; see `build.yml`) | Permanent |
| **Access** | Actions tab only | Public Releases page |
| **Purpose** | Testing, development | Official distribution |
| **Download Links** | Must download from GitHub | Direct, shareable links |
| **Versioning** | No version tags | Version tags (v1.0.0) |
| **Visibility** | Repository contributors | Public (for public repos) |
| **Best For** | Testing builds | User distribution |

### Release asset rotation (repository storage hygiene)

Release assets persist forever and count against **repository** storage (repo-size guidance is ~10 GB advisory). Each release carries roughly a 1.1 GB-class macOS DMG plus the Windows zip and AppImage; keeping three releases is ~6 GB of repository storage — bounded, but only if rotation executes. **Run rotation as part of every release cut** (also recorded in `dev-docs/RELEASING.md`).

- Keep the **latest three releases** with assets; for each older release, delete its assets (keeps the release entry, notes, and tag; frees repo storage). There is **no `--delist` flag** on `gh release edit`; delete assets via the REST endpoint:

  ```bash
  OWNER_REPO=$(gh repo view --json nameWithOwner -q .nameWithOwner)
  # Subshell so listing/deletion failures propagate; empty asset list is a no-op.
  (
    set -euo pipefail
    ASSET_IDS=$(gh api "repos/$OWNER_REPO/releases/tags/<tag>" --jq '.assets[].id')
    while IFS= read -r asset_id; do
      [ -n "$asset_id" ] || continue
      gh api -X DELETE "repos/$OWNER_REPO/releases/assets/$asset_id"
    done <<< "${ASSET_IDS}"
  )
  ```

- If fully retiring a release instead, `gh release delete <tag> --cleanup-tag --yes` removes assets, the release, and the git tag in one command (the tag deletion also unblocks name reuse under the SHA-validation guard in the workflow).
- Pre-release tags created for smoke/CI use are deleted, not rotated.

### Workflow Behavior

The included workflow (`.github/workflows/build.yml`) provides:

1. **Artifacts** (30-day retention in this repo): Created for tag pushes and for manual runs **without** **Publish to a GitHub Release** checked. **Skipped** when a manual run publishes a release (`publish_to_release == true`) — release assets are the distribution path on those runs.
   - Accessible from the Actions tab
   - Useful for testing before an official release

2. **Releases**: Created when you push a version tag (`v*`) **or** when a manual run checks **Publish to a GitHub Release** and supplies `release_tag_name` (validated in the `prepare_release` job before the matrix builds).
   - Windows release assets are a single **`RadishDICOMViewer-*-Windows.zip`** (not loose `dist/` files).
   - Tags with a semver pre-release suffix (`vX.Y.Z-…`) publish as **pre-releases** (derived from the tag name).
   - Permanent repository storage; rotate older release assets per [Release asset rotation](#release-asset-rotation-repository-storage-hygiene) above.

**Recommended workflow:**
1. **Test with artifacts:** Manual trigger, leave **Publish to a GitHub Release** unchecked; download artifacts from the Actions run.
2. **Publish a release:** Manual trigger with **Publish to a GitHub Release** + `release_tag_name`, **or** push a version tag after merging a version bump to `main`.

### Workflow Configuration

The workflow file (`.github/workflows/build.yml`) is configured to:

- **Build on**: Windows, macOS, and Linux
- **Python version**: 3.12
- **Trigger on**: Version tags (`v*`) and manual dispatch
- **Install**: All dependencies from `requirements.txt` and `requirements-build.txt`
- **Build**: Using `RadishDICOMViewer.spec`
- **Output**: Executables in `dist/` directory

### Customizing the Workflow

You can modify `.github/workflows/build.yml` to:
- Change Python version
- Add additional build steps
- Modify artifact names
- Change release settings
- Add code signing (requires additional setup)

### Limitations

- **Requires GitHub repository**: You need to push your code to GitHub
- **Build time**: Free tier includes 2000 minutes/month for private repos (unlimited for public)
- **Code signing**: macOS builds are signed and notarized by CI when the Apple secrets are configured (Windows is still unsigned; the Microsoft Store/MSIX path is planned)
- **Artifact expiration**: Actions artifacts expire after **30 days** in this repo (`retention-days` in **`build.yml`**); release assets persist until rotated or deleted

### Cost

- **Public repositories**: Free, unlimited build minutes
- **Private repositories**: Free tier includes 2000 minutes/month, additional minutes available for purchase

### Troubleshooting GitHub Actions Builds

If builds fail:

1. **Check workflow logs**: Click on the failed workflow run and examine the logs
2. **Test locally first**: Ensure the build works locally before pushing
3. **Verify dependencies**: Make sure all dependencies are in `requirements.txt` and `requirements-build.txt`
4. **Check Python version**: Ensure the Python version in the workflow matches your local version
5. **Remove typing package**: The workflow automatically removes the obsolete `typing` package, but you can do this manually if needed
6. **Release-tag reuse recovery:**
   - **Manual publish (`publish_to_release` checked):** the `prepare_release` job refuses a tag that already exists on origin pointing to a **different** commit than the dispatched SHA. Note the distinction: re-running a previously failed/cancelled workflow run (via GitHub's "Re-run" button) retains the original GITHUB_SHA and GITHUB_REF, while triggering a brand new manual dispatch after pushing a code fix uses the new commit SHA. If you pushed a fix and need to re-dispatch with the same tag name, the new SHA will differ from the tagged commit. Escape hatch: `gh release delete <tag> --cleanup-tag --yes` (removes the release *and* the tag together), then re-dispatch with the same tag name. An idempotent re-run on the *same* SHA is allowed without deletion.
   - **Tag push:** `prepare_release` validation steps do not run; the workflow builds the commit the tag already points to. To rebuild the same tag name from a **different** commit, delete the tag (and release if present) with `gh release delete <tag> --cleanup-tag --yes`, bump/version on `main`, then create and push a fresh tag. Re-run failed jobs on the *same* tagged commit repopulates release assets without deleting the tag.

### Complete Workflow Examples

#### Example 1: Testing Builds with Artifacts (No Release)

For testing builds without creating a release:

1. **Make sure your code is committed and pushed**:
   ```bash
   git add .
   git commit -m "Update for testing"
   git push origin main
   ```

2. **Manually trigger the workflow**:
   - Go to GitHub → Actions tab
   - Select "Build Executables" workflow
   - Click "Run workflow"
   - Select your branch and click "Run workflow"

3. **Wait for builds to complete** (usually 10-20 minutes)

4. **Download artifacts**:
   - Click on the completed workflow run
   - Scroll to "Artifacts" section
   - Download and test each platform's executable

5. **No release is created** - this is just for testing

#### Example 2: Creating an Official Release

For creating a permanent release with executables:

```bash
# 1. Make sure all changes are committed
git add .
git commit -m "Release version 1.0.0"
git push origin main

# 2. Create and push a version tag
git tag v1.0.0
git push origin v1.0.0

# 3. GitHub Actions automatically:
#    - Detects the tag push
#    - Builds executables on all platforms (Windows, macOS, Linux)
#    - Creates a GitHub Release with version v1.0.0
#    - Attaches all executables to the release
#    - Generates release notes automatically

# 4. Access your release:
#    - Go to GitHub → Releases page
#    - Find version v1.0.0
#    - Download executables directly
#    - Share the release URL with users
```

**Result:**
- Permanent release at `https://github.com/yourusername/repo/releases/tag/v1.0.0`
- All three platform executables available for download
- Release notes automatically generated
- Actions artifacts also available (30-day retention) in the Actions tab

#### Example 3: Pre-release Testing Workflow

Recommended workflow for testing before release:

```bash
# 1. Test locally first
pyinstaller RadishDICOMViewer.spec --clean
# Test the local build

# 2. Push code and test with artifacts
git add .
git commit -m "Prepare for release"
git push origin main

# 3. Manually trigger workflow to test
# (Use GitHub Actions manual trigger)

# 4. Download artifacts and test on each platform

# 5. If tests pass, create release
git tag v1.0.0
git push origin v1.0.0
```

## Step 8: Testing Checklist

Before distributing your executable, test thoroughly:

### Basic Functionality
- [ ] Application launches successfully
- [ ] Main window displays correctly
- [ ] All menu items are accessible
- [ ] Keyboard shortcuts work

### File Operations
- [ ] Can open DICOM files
- [ ] Can open DICOM directories
- [ ] Can load multi-frame DICOM files
- [ ] Can navigate between slices
- [ ] Can navigate between series

### Image Display
- [ ] Images display correctly
- [ ] Zoom functionality works
- [ ] Pan functionality works
- [ ] Window/Level adjustments work
- [ ] Image inversion works
- [ ] Overlays display correctly

### Tools and Features
- [ ] ROI drawing works (rectangles, ellipses)
- [ ] Crosshair tool works
- [ ] Measurement tool works
- [ ] Histogram displays correctly
- [ ] Cine playback works (for multi-frame)
- [ ] Intensity projections work

### Export and Save
- [ ] Can export images (PNG, JPEG)
- [ ] Can export to DICOM
- [ ] Can export DICOM tags to Excel/CSV
- [ ] Resource images load correctly (checkmarks)

### Testing Environment
- [ ] Test on a clean system (without Python installed)
- [ ] Test on target operating system version
- [ ] Test with various DICOM file types
- [ ] Test with compressed DICOM files (if supported)

## Troubleshooting

### Resources Not Found

If resource files (like images) aren't loading in the executable:

1. **Check resource paths in code**: The application may need to handle both development and bundled modes
2. **Use `sys._MEIPASS`**: PyInstaller sets this to the temporary directory where resources are extracted
3. **Update resource loading code** to check for bundled mode:
   ```python
   import sys
   import os
   
   def resource_path(relative_path):
       """Get absolute path to resource, works for dev and PyInstaller"""
       if getattr(sys, 'frozen', False):
           # Running in a bundle
           base_path = sys._MEIPASS
       else:
           # Running in development
           base_path = os.path.abspath(".")
       return os.path.join(base_path, relative_path)
   ```

### Missing Imports

If you get "ModuleNotFoundError" at runtime:

1. **Add to hiddenimports**: Add the missing module to the `hiddenimports` list in the spec file
2. **Check for dynamic imports**: Some modules are imported dynamically and PyInstaller can't detect them
3. **Use `--debug=all`**: Run PyInstaller with debug output to see what's being included:
   ```bash
   pyinstaller --debug=all RadishDICOMViewer.spec
   ```

### Large Executable Size

Executables can be large (100-500 MB) due to bundled dependencies. To reduce size:

1. **Exclude unused modules**: Add to `excludes` in the spec file:
   ```python
   excludes=['matplotlib.tests', 'numpy.tests', 'PIL.tests'],
   ```

2. **Use UPX compression**: Already enabled in the spec file, but requires UPX to be installed
3. **Consider one-folder distribution**: Slightly smaller than one-file due to shared libraries

### Debugging Issues

If the executable crashes or doesn't work:

1. **Enable console output**: Set `console=True` in the spec file to see error messages
2. **Check logs**: PyInstaller may create log files in the build directory
3. **Test in development mode**: Ensure the application works when run with `python src/main.py` first
4. **Use `--log-level=DEBUG`**: Get detailed output during the build process:
   ```bash
   pyinstaller --log-level=DEBUG RadishDICOMViewer.spec
   ```

### PySide6/Qt Issues

If Qt-related errors occur:

1. **Check Qt plugins**: Some Qt features require plugins that may not be automatically included
2. **Add Qt plugins explicitly**: In the spec file, add to `binaries`:
   ```python
   binaries=[
       ('path/to/qt/plugins', 'qt_plugins'),
   ],
   ```

3. **Set Qt environment variables**: May need to set `QT_PLUGIN_PATH` in runtime hooks

## Additional Resources

- [PyInstaller Documentation](https://pyinstaller.org/)
- [PyInstaller Manual](https://pyinstaller.org/en/stable/man/pyinstaller.html)
- [PySide6 Deployment Guide](https://doc.qt.io/qtforpython/deployment.html)
- [macOS Code Signing Guide](https://developer.apple.com/documentation/security/notarizing_macos_software_before_distribution)
- [Windows Code Signing / signtool Guide](https://learn.microsoft.com/en-us/windows/win32/seccrypto/cryptography-tools)
- [Microsoft Defender SmartScreen overview](https://learn.microsoft.com/en-us/windows/security/operating-system-security/virus-and-threat-protection/microsoft-defender-smartscreen/)
- [SmartScreen reputation for Windows app developers](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/smartscreen-reputation)
- [Azure Artifact Signing (formerly Trusted Signing)](https://learn.microsoft.com/en-us/azure/artifact-signing/overview) and its [GitHub Action](https://github.com/Azure/artifact-signing-action)
- [SignPath open-source program](https://signpath.io/solutions/open-source-community)
- [PyInstaller GHSA-9fxf-4qw3-ghmr](https://github.com/pyinstaller/pyinstaller/security/advisories/GHSA-9fxf-4qw3-ghmr) (onefile LPE; the floor is in `requirements-build.in`)

## Build Scripts (Optional)

You can create build scripts to automate the process:

### `build_mac.sh`
```bash
#!/bin/bash
pyinstaller RadishDICOMViewer.spec
# Add code signing and notarization steps here
```

### `build_windows.bat`
```batch
@echo off
pyinstaller RadishDICOMViewer.spec
REM Add code signing steps here
```

### `build_linux.sh`
```bash
#!/bin/bash
pyinstaller RadishDICOMViewer.spec
# Add AppImage creation steps here
```

Make scripts executable:
```bash
chmod +x build_mac.sh build_linux.sh
```

## Version Control Considerations

### Should Spec Files Be in Git?

**Recommendation: YES, include spec files in version control**

The `RadishDICOMViewer.spec` file should be committed to your Git repository. Here's why:

**Reasons to Include Spec Files:**

1. **Reproducible builds**: Team members and CI/CD systems need the same spec file to build identical executables
2. **Configuration tracking**: The spec file contains important build configuration that should be version controlled
3. **GitHub Actions**: Automated builds require the spec file to be in the repository
4. **Collaboration**: Multiple developers can contribute to build configuration
5. **Documentation**: The spec file documents how executables are built

**Current Status:**

The project's `.gitignore` file currently includes `*.spec` (line 33), which means spec files are being ignored. However, since this project includes a specific, important spec file (`RadishDICOMViewer.spec`), you should:

1. **Remove `*.spec` from `.gitignore`** (or make it more specific)
2. **Add `RadishDICOMViewer.spec` to Git**:
   ```bash
   git add -f RadishDICOMViewer.spec
   git commit -m "Add PyInstaller spec file to version control"
   ```

**Alternative Approach:**

If you want to keep the general `*.spec` ignore pattern but include the specific file:

1. Keep `*.spec` in `.gitignore`
2. Use `git add -f RadishDICOMViewer.spec` to force-add the specific file
3. The file will be tracked even though `*.spec` is ignored

**What About Auto-Generated Spec Files?**

PyInstaller can auto-generate spec files when you run `pyinstaller` without a spec file. These auto-generated files:
- Should remain ignored (via `*.spec` in `.gitignore`)
- Are regenerated each time and don't need version control
- May differ between developers' environments

**Best Practice:**

- ✅ **Include**: Project-specific, manually created spec files (like `RadishDICOMViewer.spec`)
- ❌ **Ignore**: Auto-generated spec files from PyInstaller
- ✅ **Document**: Keep the spec file in the repository for reproducible builds

### Build Artifacts and Git

**What to Ignore:**

The following build-related files and directories should be in `.gitignore`:

- `build/` - Temporary build directory created by PyInstaller
- `dist/` - Final executables and distribution files
- `*.spec` - Auto-generated spec files (but not your project spec file)
- `__pycache__/` - Python bytecode cache
- `.pyc` files - Compiled Python files

**What to Include:**

- `RadishDICOMViewer.spec` - Your project's build configuration
- `.github/workflows/build.yml` - GitHub Actions workflow
- `requirements.txt` - Runtime dependencies
- `requirements-build.txt` - Build dependencies
- `scripts/build_offline_docs.py` (+ `mkdocs.yml` + `user-docs/`) - Offline docs bundle staging (frozen Help pages)

## Notes

- **Build on target platform**: 
  - **Local builds**: You must build Windows executables on Windows, macOS executables on macOS, etc. (or use cross-compilation tools, which are more complex)
  - **Automated builds**: Use GitHub Actions (see Step 7) to build executables for all platforms without needing local machines for each platform
- **Python version**: Use the same Python version (or compatible) as your target users
- **Dependencies**: 
  - Ensure all runtime dependencies in `requirements.txt` are installed before building
  - Install build requirements from `requirements-build.txt` (includes PyInstaller)
- **File size**: Executables will be large (typically 100-500 MB) due to bundled Python interpreter and libraries
- **Startup time**: One-file executables may have slower startup times as they extract to a temporary directory
- **Spec file**: The `RadishDICOMViewer.spec` file should be committed to version control for reproducible builds
- **GitHub Actions**: A workflow file (`.github/workflows/build.yml`) is included for automated cross-platform builds
- **macOS signing / notarization**: The spec sets **`upx=USE_UPX`** with **`USE_UPX = not IS_DARWIN`** (UPX off on macOS) for release builds that go through Apple’s notary tool; re-enable UPX on macOS only after you have verified signing and notarization end-to-end.

## Bundled vs online documentation (executables)

Frozen builds ship **Help → Quick Start** HTML from `resources/help/`. When a release stages the offline bundle (`resources/help/docs/`, see release step below), **Help → Documentation**, the 3D help button, and the Quick Start `{doc_*}` links open the bundled pages via `file://`; when the bundle is absent (e.g. a build that skipped the staging step), those same entry points fall back to **GitHub** (`user-docs/` on `main`) in the default browser, which requires network access. Scheme gating lives in `QuickStartGuideDialog` (`file` handled alongside `http(s)`) and in `DialogCoordinator` / the 3D viewer (local-first with online fallback); URL construction in `src/utils/doc_urls.py`.

### Release step: staging the offline doc bundle

**Gate cleared 2026-09-14** (audit slice 2a assessed, TRIAGE-038 closed).
Populate `resources/help/docs/` before freezing. **Automated builds** (`.github/workflows/build.yml`) do this on every run — staging plus a frozen-payload check for `resources/help/docs/index.html` — so the steps below are only needed for **local** builds:

1. Install the docs requirements (`pip install --require-hashes -r requirements-docs.txt`).
2. Run `python scripts/build_offline_docs.py` from the repo root. It runs `zensical build --strict` (any warning fails the release step), copies `site/` into `resources/help/docs/` (cleaned first), and verifies `index.html` plus every `mkdocs.yml` nav target is present.
3. Run PyInstaller as usual (`pyinstaller RadishDICOMViewer.spec --clean --noconfirm`). The existing `('resources', 'resources')` datas entry picks up `resources/help/docs/` with no spec changes.
4. Verify the frozen bundle contains `resources/help/docs/index.html` alongside the nav pages before distributing.
