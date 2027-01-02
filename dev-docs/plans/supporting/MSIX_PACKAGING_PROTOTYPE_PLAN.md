# MSIX Packaging Prototype Plan

> **Names:** this plan records the prototype as it was built, under the old name. Since 2027-01-01 the app is
> Radish DICOM Viewer, and the current package, program, and artifact names start with `RadishDICOMViewer`.

**Status:** Phase 1 passed in CI (2026-12-06); Phase 2 VM smoke checks complete for the tested artifact (2026-12-21), but Phase 2 stays open until a local Windows App Certification Kit (WACK) result is recorded (a pass, or each failure with a remediation); Phase 3 open. The Store Individual account exists (2026-12-27).
**Priority:** P1
**TO_DO ref:** Release / Product — "Prepare for distributed release" §3 (Microsoft Store)
**Last updated:** 2027-01-01

## Goal

Empirically determine whether this repository's **PyInstaller one-folder Windows
output** (`dist/DICOMViewerV3/`) can be packaged as a **full-trust MSIX desktop
app** that installs and runs — the one remaining technical UNKNOWN in
[`info/RELEASE_DISTRIBUTION_AND_STORE_RESEARCH.md`](../../info/RELEASE_DISTRIBUTION_AND_STORE_RESEARCH.md)
§3 ("no Microsoft page blesses PyInstaller one-folder output specifically").

This matters because the Microsoft Store is the **warning-free Windows
channel** (MSIX is re-signed by Microsoft; a Store-listed MSI/EXE installer is
also warning-free at install time but needs our own CA certificate), and
Windows 11 **Smart App Control in enforcement mode blocks unsigned executables
it cannot predict to be safe** — our current unsigned zip hard-fails on that
subset of machines.

## Context (verified 2026-12-04; sources in the research note)

- Full-trust packaged desktop apps (`uap10:TrustLevel="mediumIL"`,
  `uap10:RuntimeBehavior="packagedClassicApp"`) are **not sandboxed**; they run
  as a normal native process with package identity and some virtualization.
- The MSIX install directory is **read-only**; writes to user-profile locations
  work for full-trust apps, but AppData writes can be redirected
  (copy-on-write) to per-package private storage — where config, the study
  index, and diagnostics actually land is what the prototype must measure.
- Our config already writes to `%APPDATA%\DICOMViewerV3`
  (`src/utils/config_manager.py`), and private storage to `%LOCALAPPDATA%` /
  `~/.local/state` equivalents (`src/utils/privacy/safe_storage.py`) — so the
  read-only constraint is satisfied, but the real-path-vs-redirect question
  stays open until measured.
- Bundled `ffmpeg.exe` (cine export) subprocess spawn and VTK/OpenGL are
  expected to work under full trust, but this is exactly what the prototype
  must *measure*.
- Public PyInstaller→MSIX precedents exist (82phil 2025-04: PyInstaller →
  `makeappx pack`; PruneLab 2026-04: PyInstaller → Inno → MSIX Packaging Tool →
  Store) — this plan takes the direct (no-installer) route since our zip is
  already a working "installation".

## Scope

**In:** packaging the existing Windows frozen output as MSIX, installing it,
and smoke-testing the app inside the package; a workflow_dispatch-only CI job
(no change to tag-release flow); recording the verdict in docs.

**Out (explicitly):** Partner Center account/submission; the rename (identity
strings are placeholders); signing adoption (self-signed ephemeral cert for the
prototype only); replacing the zip as the release artifact; onefile-vs-folder
decision; Inno/NSIS installer work; file associations (**deferred** — the app
does not yet handle files passed via startup/activation arguments; declare and
test them only once that handling exists); macOS/Store work; **ARM64 builds**
(`windows-latest` is
x64 only; an ARM64 MSIX would be a separate matrix job — noted for later, not
attempted here).

## Phase 0 — Preparation (this branch, no Windows needed)

- [ ] Confirm `dist/` layout from the existing Windows matrix job
      (`.github/workflows/build.yml`, `artifact_name: DICOMViewerV3-Windows`)
      — one-folder with `DICOMViewerV3.exe`, DLLs/pyd, `ffmpeg/`, Qt plugins,
      resources. Document the tree in the plan's progress notes.
- [ ] Verify no `windows/` collision; create `windows/msix/` with:
      - `AppxManifest.xml` template: Identity `Name=DICOMViewerV3`,
        `Publisher=CN=Prototype` **placeholder** (real Publisher string comes
        from Partner Center and must be used verbatim at submission time),
        `ProcessorArchitecture="x64"` (the Windows artifact is x64 only) and
        4-part `Version` injected from `src/version.py` (`0.5.0` → `0.5.0.0`);
        `Properties` (DisplayName "DICOM Viewer V3", PublisherDisplayName,
        Logo); `Dependencies` TargetDeviceFamily
        `MinVersion=10.0.19041.0` (the OS floor that introduced the uap10
        attributes) **and `MaxVersionTested` (required, both fields)**;
        `Applications` uses the **uap10 form only** —
        `uap10:RuntimeBehavior="packagedClassicApp"` +
        `uap10:TrustLevel="mediumIL"`, **no `EntryPoint`**
        (`EntryPoint="windows.fullTrustApplication"` is the equivalent
        declaration; Microsoft documents specifying both as redundant and an
        error if they contradict); `rescap:Capability Name="runFullTrust"`.
      - `assets/` Store logos (44/50/150 PNG) generated with Pillow from the
        app icon `resources/icons/app-icon.png`.
      - Minimal manifest skeleton (script fills `Identity.Version`; the
        `Application Id` is the `AppUserModelId` tail used by the Phase 1
        launch check):

        ```xml
        <Package xmlns="http://schemas.microsoft.com/appx/manifest/foundation/windows10"
                 xmlns:uap="http://schemas.microsoft.com/appx/manifest/uap/windows10"
                 xmlns:uap10="http://schemas.microsoft.com/appx/manifest/uap/windows10/10"
                 xmlns:rescap="http://schemas.microsoft.com/appx/manifest/foundation/windows10/restrictedcapabilities">
          <Identity Name="DICOMViewerV3" Publisher="CN=Prototype" ProcessorArchitecture="x64" Version="0.5.0.0" />
          <Properties>
            <DisplayName>DICOM Viewer V3</DisplayName>
            <PublisherDisplayName>Prototype</PublisherDisplayName>
            <Logo>assets\StoreLogo.png</Logo>
          </Properties>
          <Dependencies>
            <TargetDeviceFamily Name="Windows.Desktop" MinVersion="10.0.19041.0" MaxVersionTested="10.0.26100.0" />
          </Dependencies>
          <Applications>
            <Application Id="DICOMViewerV3" Executable="DICOMViewerV3.exe"
                         uap10:RuntimeBehavior="packagedClassicApp"
                         uap10:TrustLevel="mediumIL">
              <uap:VisualElements DisplayName="DICOM Viewer V3" Square150x150Logo="assets\Square150x150Logo.png" Square44x44Logo="assets\Square44x44Logo.png" Description="Advanced DICOM viewer (research/education; not for diagnostic use)" />
            </Application>
          </Applications>
          <Capabilities>
            <rescap:Capability Name="runFullTrust" />
          </Capabilities>
        </Package>
        ```

        (The self-signed CI certificate's **subject must equal
        `Publisher`** — `CN=Prototype` — or `Add-AppxPackage` refuses it.
        Store re-signs later with Microsoft's certificate, so the placeholder
        `Publisher` is intentionally prototype-only. The identity used in the
        manifest, the script, and the test lives in one shared constant.)

        (No `windows.fileTypeAssociation` extension is declared: the app does
        not handle files passed via startup/activation arguments, so a file
        association would advertise behavior that does not exist. File
        associations are **deferred** until activation handling exists and is
        tested.)
- [ ] Add `scripts/build_msix_manifest.py` (stdlib + Pillow only): renders the
      manifest into `dist/DICOMViewerV3/`, copies assets, prints the final
      version — no new dependencies (Pillow is already a runtime dep).
- [ ] Add a Qt-free unit test `tests/test_msix_manifest.py` following the
      `tests/test_pyinstaller_exclude_audit.py` parsing pattern. Assert:
      4-part version injected from `src/version.py`; **exactly one** of
      `{EntryPoint}` or `{uap10:RuntimeBehavior + uap10:TrustLevel}` (not both
      — the review caught the contradiction this guards against);
      `runFullTrust` capability; `MaxVersionTested` present and `≥ MinVersion`;
      `MinVersion ≥ 10.0.19041.0`; `ProcessorArchitecture="x64"`; and
      `Publisher` equals the signing-cert subject constant shared with the
      manifest renderer.

### Phase 0 progress (2026-12-06)

- `dist/` layout confirmed from `DICOMViewerV3.spec` (PyInstaller 6.22.3, default
  `contents_directory`): `dist/DICOMViewerV3/DICOMViewerV3.exe` at the root, with
  DLLs/pyd, Qt plugins, resources, and the LGPL `ffmpeg/ffmpeg.exe` under
  `dist/DICOMViewerV3/_internal/`. The release zip packs `dist/DICOMViewerV3`.
- Added `windows/msix/AppxManifest.xml` (template), `windows/msix/assets/`
  (44/50/150 logos generated from the interim DV3 app icon `resources/icons/app-icon.png`, used app-wide until the final product name is chosen), `scripts/build_msix_manifest.py`, and
  `tests/test_msix_manifest.py`. The script stages into `--out-dir` so `dist/`
  stays byte-identical to the release zip.

## Phase 1 — CI packaging + automated boot smoke

- [x] New job `msix_prototype` in `.github/workflows/build.yml`:
      `needs: build`, `runs-on: windows-latest`, gated to run only when
      `build_msix_prototype` is true **and** `publish_to_release` is not true
      (`build_msix_prototype` is a new `workflow_dispatch` input, default
      **false** — tag pushes must not change behavior; and the upload step
      skips the `DICOMViewerV3-Windows` artifact when `publish_to_release` is
      true, so with it enabled the prototype job would have nothing to
      download). Downloads the `DICOMViewerV3-Windows` artifact.
- [x] Steps:
      1. **Stage, don't mutate**: render into a copy
         (`python scripts/build_msix_manifest.py --dist dist/DICOMViewerV3
         --out-dir build/msix/stage --version "$(python -c 'from src.version
         import __version__; print(__version__)')"`) so `dist/` stays
         byte-identical to the release zip and the Phase 2
         `InstallLocation` before/after diff remains meaningful.
      2. Locate the packaging tools — **not on PATH on the runner**:
         `Get-Command makeappx, signtool` will fail; resolve via
         `Get-ChildItem -Recurse "C:\Program Files (x86)\Windows Kits\10\bin" -Include makeappx.exe, signtool.exe`
         (or the versioned path `...\bin\10.0.26100.0\x64\`) and export the
         resolved paths as step outputs; fail with a clear message if absent.
         (Verified 2026-12-04: the Windows SDK is on the runner image —
         `Windows Software Development Kit 10.1.26100.9457`; the tools are
         simply not on PATH.)
      3. **Validate once, then pack**: run `makeappx pack /d build/msix/stage
         /p build/msix/staged-check.msix` **without** `/nv` first — full
         semantic validation is exactly what catches manifest defects like the
         `EntryPoint`/`uap10` contradiction (verified in review). Then produce
         the unsigned test leg with `/nv`
         (`/nv` = "skips semantic validation" per Microsoft docs; `/v` =
         verbose). makeappx output is "not guaranteed to be installable", so
         the WACK/install checks below still matter.
      4. `makeappx unpack /p build/msix/DICOMViewerV3.msix /d build/msix/unpacked /o`
         round-trip integrity check.
      5. **Sign, then install** (explicit order — `Add-AppxPackage` refuses an
         *unsigned* package, and makeappx does not sign): ephemeral self-signed
         cert (`New-SelfSignedCertificate -Type CodeSigning`) whose **subject
         equals the manifest `Publisher`** (`CN=Prototype`), trusted into
         `Cert:\LocalMachine\TrustedPeople` → `signtool sign /fd sha256 /td
         sha256 /tr <timestamp> ...` on the .msix (timestamp optional if the
         sandbox blocks outbound access to the TSA; fall back to untimestamped)
         → `Add-AppxPackage` (cleanup the cert in a `finally`).
      6. Boot smoke — **exercise package identity** (launching
         `InstallLocation\DICOMViewerV3.exe` directly would bypass the brokered
         identity and defeat the purpose of the prototype):
         `$pkg = Get-AppxPackage -Name "DICOMViewerV3*"` (the installed name
         carries a publisher hash, e.g. `DICOMViewerV3_<hash>`; log
         `$pkg.PackageFullName`) → launch via the AppUserModelId
         `Start-Process "shell:AppsFolder\$($pkg.PackageFamilyName)!DICOMViewerV3"`
         → **locate the launched PID**: the `DICOMViewerV3` process whose
         `StartTime` is after activation and whose path is under
         `$pkg.InstallLocation` (path/start-time match only *locates* the
         candidate — on its own it would be satisfied by a direct exe launch,
         so it is **not** the identity proof) → **identity proof: query that
         PID's package full name** via P/Invoke `GetPackageFullName`
         (`Add-Type` DllImport, `OpenProcess` with
         `PROCESS_QUERY_LIMITED_INFORMATION`, the standard two-call buffer
         pattern, `APPMODEL_ERROR_NO_PACKAGE` meaning not-packaged) and
         assert it equals `$pkg.PackageFullName` — this proves the app ran
         *under package identity*, which the prototype exists to measure
         → **startup signal that this launch produced**: the process is alive
         **and** its package full name matches (a bare process check cannot
         distinguish identity) → **functional check**: `%APPDATA%\DICOMViewerV3`
         config file exists (proves writes land outside the install dir);
         check whether it landed at the real path or a package-private
         redirect, and record which →
         **secondary**: `MainWindowTitle` matches within 15 s (slow first
         paint / splash / offscreen render can false-negative — treat a missing
         title by 15 s as *warn*, not fail) → overall cap **60 s** → **record
         only the process exit code and a fixed, redacted failure category**
         (`launch-failed` — activation/install failure; `identity-mismatch`;
         `no-startup`; `early-exit`; `config-missing`;
         `timeout-still-running` — 60 s cap hit with the process alive, exit
         code unavailable) — **do not capture or emit raw stderr** in the CI log
         or the uploaded summary (PHI-guardrail: app output is unvetted), then
         close the process. A crash or an immediate exit is the failure signal;
         note that `early-exit` alone cannot distinguish a crash from a SAC
         block on the runner — that distinction belongs to the Phase 2 local
         VM write-up.
      7. `actions/upload-artifact` → `DICOMViewerV3-msix-prototype` (the .msix
         + build log summary + the **exported public certificate**
         (`build/msix/prototype.cer`), so the VM can import the signer into
         `Trusted People` without the private key ever leaving the runner.
         (Fallback documented in Phase 2: extract the signer from the package
         itself with `Get-AuthenticodeSignature` → `$sig.SignerCertificate`.)
- [x] Windows App Certification Kit (WACK): **do not attempt on the runner.**
      WACK requires an active interactive user session and cannot run in
      Session 0 (which is where hosted-runner jobs execute) — so `appcert.exe`
      would fail regardless of whether the binary is present
      (default path `C:\Program Files (x86)\Windows Kits\10\App Certification
      Kit\appcert.exe`; presence on the runner image is unverified). **WACK runs
      in Phase 2 on the local VM**; CI keeps the `makeappx` validation leg and
      the install boot smoke as its signals. (Verified 2026-12-04: Windows SDK
      10.1.26100.9457 on the image supplies makeappx/signtool; VS MSIX Packaging
      workload and Inno Setup 6.7.1 are also present for the fallback chain.)
- [x] No changes to the tag-release path (zip/dmg/AppImage) or to
      `prepare_release`.

### Phase 1 progress (2026-12-06)

- The main-window title is sampled during the 20 s liveness wait, so the 15 s warn-only deadline is
  checked before the config wait.
- The `config-missing` check uses the `DICOMViewerV3` AppData **directory**, not a config file. `ConfigManager` creates the directory at startup but writes `dicom_viewer_config.json` only on save, so a clean first launch may have no file. The summary records `config_file_present` separately.
- Added the `msix_prototype` job and the `build_msix_prototype` dispatch input (default false) to
  `.github/workflows/build.yml`; the job needs `build`, runs only on `workflow_dispatch` with the input
  true and `publish_to_release` not true, and has `contents: read` only. Tag path and `prepare_release`
  are untouched. **Not yet run on a hosted runner**: the PowerShell steps were not executed locally
  (no `pwsh`), so the first dispatch run is the real test.
- **Non-UPX variant, as implemented:** `build.yml` never installs UPX, so PyInstaller's `upx=True` is a
  no-op unless the runner image ships it. Rather than a second full freeze, the job scans the staged PE
  files for UPX sections and records `upx_scan` in the summary (warns if any are packed). A packed
  result means Phase 2 needs a real non-UPX rebuild.
- Success-path category: a process still alive under the matching package identity at the cap is
  reported as `timeout-still-running` and treated as a pass; the config check accepts either the real
  `%APPDATA%` path or the package-private redirect and records which.
- `summary.txt` records the unsigned package SHA-256 (`unsigned_package_sha256`) and the input-`dist`
  fingerprint (`input_dist_sha256`) for the determinism comparison. Only the `.msix`, the public `.cer`, and `summary.txt` are uploaded; the key
  is created in `CurrentUser\My`, never exported, and removed in an `always()` cleanup step.

### Phase 1 result (2026-12-06, run 47681516647 at `9c71b7c`)

The first hosted run **passed**. All three platform builds and `msix_prototype` succeeded.

- `makeappx` semantic validation, pack, and unpack round trip passed. Signing with a timestamp worked.
- `Add-AppxPackage` installed `DICOMViewerV3_0.5.0.0_x64__ez4g2ty2hdwx2`.
- Launch through the AppUserModelId worked. The `GetPackageFullName` identity proof matched, and the
  process was still alive at the 60 s cap (`timeout-still-running`, the pass category).
- **Config writes are redirected when no config exists.** `config_location: package-private-redirect` and
  `config_file_present: True`. The packaged app does not share settings with the zip build in this
  clean-run case. The 2026-12-21 Phase 2 rerun found that a pre-existing zip-build config is instead
  read and written in place; see below.
- `upx_scan: 0 of 703 PE files carry UPX sections`, so no separate non-UPX rebuild is needed.
- `main_window_title: absent (warn)`. This is likely because hosted runners have no interactive
  desktop. Phase 2 checks the title locally.
- `input_dist_sha256: 87968EDB…` and `unsigned_package_sha256: 4FE66E95…` are recorded for a later
  determinism comparison.

### Phase 2 first attempt (2026-12-19, Windows 11 VM): incomplete, rerun needed

- Install, launch, window title, unchanged install directory, and uninstall passed.
- Opening files failed, so every checklist item that needs a study was skipped. The
  cause was the PyInstaller build, not MSIX; see the
  [hotfix plan](../completed/FROZEN_BUILD_MISSING_MODULES_HOTFIX_PLAN.md). Rerun with a build
  that includes that fix.
- **Config was not redirected, unlike in CI.** With a config file already present from
  the zip build, the packaged app read it (`carryover_reads_fall_through: yes`), changed
  it (`carryover_real_config_unchanged: False`), and created no private copy
  (`carryover_redirect_config_present: False`). CI had no existing file. The
  2026-12-21 rerun confirmed the same carry-over; see below.

### Phase 2 rerun (2026-12-21, Windows 11 VM): files open; two app bugs found

Artifact from `build.yml` run `50721053668` on `main` `a7dc18c` (the frozen-build
hotfix). The agent ran the steps that need no clicks; the maintainer ran the
checklist items by hand.

- Install, launch through the AppUserModelId, window title, unchanged install
  directory, uninstall, and no leftover redirect: pass.
- The app smoke ran inside the package (`Invoke-CommandInDesktopPackage`): 9
  studies opened, ROI statistics exported as CSV, TXT and XLSX.
- Opening a CT folder, the 3D view, and a cine MP4 export (bundled FFmpeg): pass.
  The MP4 looked compressed; tracked as a cine quality option in `TO_DO.md`.
- **MPR: fail, not caused by packaging.** Closing the build's progress dialog
  emitted `canceled`, so every finished build was dropped, in every build since
  2026-10-10. Fixed on `fix/mpr-build-and-frozen-resources`.
- **Toolbar and menu icons missing: frozen-build path bug**, fixed on the same
  branch, which also adds end-to-end scenarios to `build.yml`.
- **Settings are not separated.** The package read *and changed* the existing
  `%APPDATA%\DICOMViewerV3\dicom_viewer_config.json` (`recent_files`) and made no
  private copy. This matches documented MSIX behaviour, which edits files that
  existed before install in place and redirects only new ones. The Phase 3 note
  must say a Store install shares settings with an existing zip install.

### Phase 2 second rerun (2026-12-21, Windows 11 VM): pass

Artifact from `build.yml` run `50834031992` on PR #248 (`57f8860`), which fixed
MPR and the frozen resource paths. Its built-app smoke passed every scenario on
all three platforms. In the installed package, the maintainer confirmed:

- Toolbar and menu icons appear: pass.
- MPR (Create MPR View on a CT): pass.
- Custom colour LUT: pass.
- Study index: the package opened, searched and cleared the existing encrypted
  index, so the credential-store key and SQLCipher work under package identity.
  **Add Folder to Index** (then called *Index folder*) always added 0 files. That
  was an app bug present since the first release, not packaging; it is fixed in
  PR #249, which also adds a `study_index` scenario to the build smoke.
- The package again wrote to the existing `%APPDATA%` settings and
  `custom_luts.json` in place.
- Cosmetic: the taskbar icon sits on the accent-colour plate, because the
  package has no unplated 44 px assets (tracked in `TO_DO.md`).

The Phase 2 VM smoke checks are complete for the tested artifact. Phase 2 stays
open until a local WACK result is recorded. The **Add Folder to Index** fix
landed after that artifact and is covered by the built-app `study_index` smoke
rather than a second MSIX package run. Remaining MSIX work is Phase 3 (signing
and Store decisions) and the taskbar icon.

## Phase 2 — Local verification (maintainer, Windows VM)

**Runbook:** [`scripts/msix_local_smoke.ps1`](../../../scripts/msix_local_smoke.ps1) (elevated PowerShell, `-ArtifactDir <downloaded artifact folder>`)
imports the certificate, installs, launches via the AppUserModelId, records the title and the
config / private-storage / custom-LUT locations, snapshots `InstallLocation`, walks the manual
checklist (results in `msix-phase2-results-<timestamp>.txt`), and offers uninstall. It was not run locally
(no `pwsh` on the authoring machine).

**Now automated in CI** (boot-smoke step, not yet run on a hosted runner after this change):
`private_storage_location` (the `private-storage` subdirectory), `install_dir_unchanged` (category `install-dir-modified`),
`uninstall_leftover_redirect` (warn only; hard-failure categories `uninstall-failed` / `reinstall-failed`), and the same-package `reinstall` check.
The VM still confirms these interactively, plus the items CI cannot do.

- [ ] Download the artifact; import the **public** certificate
      (`prototype.cer` from the artifact, or the signer extracted via
      `Get-AuthenticodeSignature pkg.msix`) into
      `Cert:\LocalMachine\TrustedPeople`; install via `Add-AppxPackage`;
      launch from the Start menu (the same AppUserModelId target as CI, so both
      paths exercise package identity identically).
- [ ] Smoke with reviewed, de-identified fixtures only
      (`test-DICOM-data/` protected root; nothing new staged).
      Per `dev-docs/orchestration/AGENT_SMOKE.md` prelude, plus the MSIX-specific
      items:
      - [ ] App launches under package identity; window title correct.
      - [ ] Open folder / assign series to panes; navigator thumbnails.
      - [ ] MPR build from a CT series (MPR + save flow).
      - [ ] **3D view first paint** (VTK under package identity — key unknown).
      - [ ] **Cine export to MP4** (bundled `ffmpeg.exe` subprocess spawn from
            inside the package — key unknown).
      - [ ] Export PNG + DICOM SC; ROI measurement; histogram.
      - [ ] Config persists across restart; record whether the config file
            lands at the real `%APPDATA%\DICOMViewerV3` path or a
            package-private redirect.
      - [ ] **Zip-to-Store settings carry-over (recheck).** Before installing the
            package, run the zip build once and switch the theme to **light** (the
            built-in default is dark, so only light shows an import) so a
            real `%APPDATA%\DICOMViewerV3\dicom_viewer_config.json` exists. Then install and
            launch the package. The 2026-12-21 rerun showed the packaged app reads and writes
            that existing config in place (no private copy). Recheck and record whether the
            packaged app shows that setting on first launch and leaves the real file changed.
            This result decides the Phase 3 settings note: a Store install shares settings
            with an existing zip install.
            `scripts/msix_local_smoke.ps1` offers this test first (answer `y`),
            removes any installed package so the result is clean, and records
            `carryover_*` lines in the results file.
      - [ ] (CI records `private_storage_location`; VM confirms) Study index / private storage (`get_private_app_dir`) lands outside
            the install dir; record whether the path is the real `%LOCALAPPDATA%`
            location or a package-private redirect; confirm the `mpr-cache`
            subdir lands in the same place.
      - [ ] Custom LUTs (`custom_luts.json`) persist; record whether the file
            lands under the real `%APPDATA%` path or a package-private redirect.
      - [ ] (CI: `install_dir_unchanged` proves the real package install directory's file list and sizes are unchanged; virtualized writes and same-size overwrites are not detected, so VM / ProcMon covers those) No writes into the package dir (spot-check: `Get-ChildItem` on
            `InstallLocation` before/after; Process Monitor optional). The
            diagnostics log path is `get_diagnostics_log_path()`, which on
            Windows is
            `%LOCALAPPDATA%\DICOMViewerV3\private-storage\diagnostics\debug.jsonl`.
            The standard build cannot produce a diagnostic event: every
            `debug_log()` call site is gated by a `DEBUG_*` flag, and CI
            requires all of them to be `False`. Enabling diagnostics in
            Settings only applies the setting and prunes an existing log.
            So this check **cannot run with the standard build**. Record it as
            not run, and confirm only that no diagnostics file appears in the
            install dir. Testing the real write path would need a separate
            local build with a `DEBUG_*` flag enabled, which must never be
            committed.
      - [ ] Uninstall leaves no user data behind and re-install works. Recorded in CI (warn only): `uninstall_leftover_redirect`, `reinstall`; confirm on the VM.
- [ ] Run WACK locally if the CI attempt was unavailable; capture the report.
- [ ] Record expected-but-out-of-scope behavior: a self-signed sideloaded
      package may still be blocked by Smart App Control enforcement; the Store
      path is the signed/trusted one.

## Phase 3 — Verdict, docs, decision

- [ ] Replace the "UNVERIFIED: PyInstaller→MSIX" note in the research doc §3
      with the measured result (pass/fail per check). Record alongside it:
      the x64-only limitation, the 19041 OS floor, and that WACK was a
      **local** check because it cannot run on hosted runners (Session 0) —
      so a future implementer does not mistake the CI legs for a certification
      gate.
- [ ] Update `info/PREPARE_FOR_DISTRIBUTED_RELEASE.md` §3 checklist (packaging
      item + submission-readiness items) and `info/BUILDING_EXECUTABLES.md` with
      the MSIX build steps if the prototype passes.
- [ ] **Settings sharing (decided 2026-12-21: accept platform behavior).** The
      2026-12-21 rerun showed the packaged app reads and writes an existing
      `%APPDATA%\DICOMViewerV3\dicom_viewer_config.json` in place, while a clean
      install without an existing file gets package-private storage. Keep the
      platform default and do not declare `unvirtualizedResources`. A Store
      install therefore shares settings with an existing zip install;
      uninstalling the Store app does not remove that pre-existing real config.
      - [ ] Add a user-docs note (Store install section) saying the Store
            version shares settings with an existing zip install and does not
            remove those shared settings on uninstall.
      - [ ] Fallback, only if the recheck shows reads do **not** fall through
            **and** users ask for it: a one-time "import settings from the zip
            install" action. Not planned otherwise.
- [ ] Present the follow-up decision to the maintainer (not executed here):
      Store Individual account (done, 2026-12-27) + name reservation + privacy policy +
      age rating + full-trust justification → first submission.

## Risks and mitigations

| Risk | Likelihood | Mitigation |
|---|---|---|
| PyInstaller bootloader / Qt plugin paths break under package identity | Medium — the core unknown | Phase 1 CI boot smoke catches it immediately; fallback = MSIX Packaging Tool from an Inno installer (documented precedent) |
| ffmpeg subprocess spawn fails inside the package | Low-medium | Phase 2 cine-export smoke; fallback = copy ffmpeg to `%TEMP%` at runtime |
| VTK/OpenGL fails in the Parallels VM (known environment quirk, cf. AGENTS.md) | Medium | Retry narrow test escalated (per AGENTS.md); also test on native Windows if available |
| WACK cannot run on the runner (needs an interactive session; hosted jobs run in Session 0) | Certain | WACK is a Phase 2 local check by design; CI uses makeappx validation + install boot smoke |
| SAC blocks the sideloaded prototype | Expected | Document; not a prototype failure — Store distribution is the trusted path |
| 4-part version collisions on future Store updates | Certain if unmanaged | Script derives `X.Y.Z.0` from `src/version.py`; the version must rise for each Store submission (exact Store revision rule to be confirmed against Partner Center package-versioning docs at submission time) |
| UPX-packed DLLs trip WACK/AV heuristics (`DICOMViewerV3.spec` has `USE_UPX = not IS_DARWIN` → **ON for Windows builds**) | Medium — not hypothetical | Explicit measured check in Phase 1: also build a **non-UPX variant** for the MSIX prototype and record whether WACK/AV/launch behaviour differs |
| Workflow dispatch job accidentally breaking release builds | Low | Gated input defaults false; release path untouched by design |

## Success criteria

1. The **unsigned** `.msix` payload builds deterministically in CI from the
   existing Windows artifact (same `dist/` bytes → same package bytes). Signing
   is a **separate CI step and its own check** — signatures are deliberately
   not byte-deterministic (timestamps, fresh ephemeral certs), so determinism
   applies to the packed payload only. Operationally: run the job twice and
   first compare the hashes of the downloaded `DICOMViewerV3-Windows` artifact
   (the input `dist/`); compare the `/nv` test-leg package hashes only when
   the inputs match, so a rebuilt artifact with different bytes is not
   mistaken for `makeappx` nondeterminism. `makeappx pack` byte
   determinism is **UNVERIFIED** (no Microsoft doc guarantees it, and staged
   file mtimes could leak into the OPC zip), so a mismatch (with matching
   inputs) is a normalization finding (pin mtimes in the staging copy, or
   relax the criterion) rather than an automatic failure.
2. The MSIX installs on Windows 10 2004+ (19041 — the uap10 attribute floor;
   our own `MaxVersionTested` is 26100) and the app **launches inside the
   package** (CI boot smoke + local launch).
3. Core flows verified in the package: load/assign, MPR, **3D/VTK**,
   **cine export with bundled ffmpeg**, exports, restart-persistence, and
   "no writes to the install dir".
4. WACK passes, or each failure is documented with a remediation.
5. The research note's UNVERIFIED item is replaced by the measured verdict and
   the follow-up decision is presented.

## Review focus (for pre-implementation review)

Reviewers are asked to verify this plan line-by-line and answer:

1. **MSIX fact correctness** — full-trust (mediumIL) semantics, read-only install
   dir, virtualization for full-trust vs AppContainer, subprocess spawn of
   bundled exes, the uap10 `RuntimeBehavior`/`TrustLevel` attributes,
   `runFullTrust`, `makeappx /nv`, `Add-AppxPackage` with a self-signed
   certificate, AppxManifest schema details (Identity/Publisher, 4-part
   version, TargetDeviceFamily MinVersion, EntryPoint). Flag anything wrong,
   outdated, or runtime-breaking, against current Microsoft Learn pages.
2. **CI feasibility (GitHub `windows-latest`, 2026)** — is `makeappx` present
   (Windows SDK on the runner image)? `signtool`? The App Certification Kit
   (`appcert.exe`)? If absent, how to obtain (SDK setup step / choco / winget /
   self-hosted)?
3. **PyInstaller-under-package-identity risks not covered** — bootloader
   behavior, Qt/PyInstaller path resolution from the package install location,
   working directory at launch, single-instance handling, UPX-packed binaries
   under MSIX/WACK. Is the 15-second `MainWindowTitle` boot smoke a sound
   signal (false negatives: slow first paint, splash window, offscreen render)?
   What would a more robust CI smoke be?
4. **Scope/sequencing** — too big for a prototype? Missing anything critical
   (uninstall/repair test, ARM64, appinstaller update flow)? Is the
   dispatch-gated job the right CI exposure?
5. **Test strategy** — is the Qt-free `tests/test_msix_manifest.py` guard
   adequate, or does it add little? Add/remove?
6. **Write-locations claim** — verify against the actual code
   (`config_manager`, `safe_storage`, plus settings/state/log writes when
   frozen) that nothing writes into the app/package directory. Call out any
   path that would.

Deliverable: verdict **APPROVE / APPROVE-WITH-CHANGES / BLOCK**, numbered
required changes (file + change), optional improvements with rationale, and a
verified-vs-UNVERIFIED table with URLs and retrieval dates.

## Open questions

1. Publisher identity: `CN=Prototype` stays in the prototype. The Partner Center
   account exists (2026-12-27), so the real identity name, publisher, and publisher
   display name can replace the placeholders once the app name is reserved.
2. File associations (`.dcm`/`.ima`/`.dicom`): **deferred**. The manifest
   declares no association because the app does not handle files passed via
   startup/activation arguments. Revisit once that handling exists and is
   tested.
3. Should the CI self-signing cert be ephemeral (this plan) or a repo secret?
   Ephemeral keeps secrets out of the prototype; revisit if the job becomes
   permanent.
4. Does `appcert.exe` exist on `windows-latest` images in 2026? Verify during
   implementation; Phase 2 covers the fallback.

## Pre-implementation review (2026-12-04)

Two independent read-only reviews were run against this plan before any build
work: **Kilo** (`kilo/nvidia/nemotron-3.5-super-vl:free`) and
**Cline** (`cline/particle-ai/particle-1:free`), both in plan mode.

**Kilo verdict: APPROVE-WITH-CHANGES.** Applied to this plan:

- makeappx/signtool not guaranteed on PATH → explicit discovery step added
  (Phase 1 step 2).
- Explicit pack → sign → install ordering; unsigned packages cannot be
  installed (Phase 1 step 5).
- Boot smoke made robust: primary signal is process-alive >30 s, window title
  demoted to secondary, exit code captured (Phase 1 step 6).
- Phase 2 write-location spot-check extended with `mpr-cache` and
  `custom_luts.json`, plus the `DEBUG_AGENT_LOG` working-directory note.
- ARM64 marked explicitly out of scope.
- Manifest skeleton with a `.dcm/.dicom/.ima` file association added (Phase 0)
  — removed in the fourth pass; file associations are deferred (see Scope and
  Open question 2).

**Rejected (with correction):** the review claimed `makeappx /nv` means
"no verbose". Verified against Microsoft's makeappx options docs (retrieved
2026-12-04): `/nv` = "Skips semantic validation"; `/v` = verbose. The plan's
original comment was right and was sharpened with the exact doc wording.

**Cline verdict: APPROVE-WITH-CHANGES** (`particle-1:free`, plan mode). Applied:

- **Manifest-breaking defect fixed:** `EntryPoint="windows.fullTrustApplication"`
  and the `uap10` `RuntimeBehavior`/`TrustLevel` attributes were both specified —
  Microsoft documents this as redundant and an error if they contradict. The
  manifest now uses the **uap10 form only** (no `EntryPoint`).
- **OS floor corrected:** `MinVersion` raised 10.0.17763 → **10.0.19041.0**
  (the Windows 10 2004 build that introduced the uap10 attributes);
  `MaxVersionTested` is stated as required, not optional; all "1809+" claims
  updated.
- `ProcessorArchitecture="x64"` added to `Identity`; x64-only (no ARM64 Store
  reach from this artifact) is stated.
- Signing cert **subject must equal `Publisher`** (`CN=Prototype`) documented;
  Store re-signing means the placeholder is intentional and prototype-only.
- **Package identity is actually exercised:** install query uses the
  publisher-hashed package name (`Get-AppxPackage -Name "DICOMViewerV3*"`), and
  the launch goes through the **AppUserModelId**
  (`shell:AppsFolder\<PackageFamilyName>!<AppId>`) rather than running
  `InstallLocation\*.exe` directly, which would bypass brokered identity.
- Boot smoke rewritten: `%APPDATA%\DICOMViewerV3` config-file existence is the
  identity proof; missing window title by 15 s is *warn* not fail; cap 60 s.
- Tool discovery hardened (not on PATH); `makeappx` validation without `/nv`
  added as a one-time schema check on the corrected manifest.
- WACK removed from CI as a gate: it **requires an interactive session and
  cannot run in Session 0**, so it is a Phase 2 local check (recorded in the
  plan and the risk table).
- UPX treated as a live risk (`USE_UPX = not IS_DARWIN` → on for Windows):
  a non-UPX variant is now an explicit measured check, not a footnote.
- Unit test assertions hardened (no both-forms, MaxVersionTested ≥ MinVersion,
  MinVersion ≥ 19041, Publisher == cert subject).
- Staged render (`--out-dir build/msix/stage`) keeps `dist/` byte-identical to
  the release zip so the Phase 2 before/after diff stays meaningful.

**Third pass — CodeRabbit + two-reviewer follow-up (2026-12-05):** CodeRabbit
flagged overclaims in this PR; fixes landed in `b74028e`, then two read-only
reviewers (Kilo `nemotron-3.5-super-vl:free` — APPROVE; OpenCode
`tinsel-alpha-free` — CHANGES-NEEDED) verified the fixes against live vendor
docs. The second reviewer's propagation findings were applied: the goal above,
the research-note headline/table, the SmartScreen new-vs-established
distinction, and the SAC "evaluation mode" wording now match the qualified
statements everywhere else; the trademark clearance text names
`tmsearch.uspto.gov` (an earlier fix had used `trademarks.uspto.gov`, which
does not resolve); and the identity proof was restructured — the process
path/start-time match only *locates* the PID, and `GetPackageFullName` on
that PID (two-call buffer, `APPMODEL_ERROR_NO_PACKAGE` handling) is the
identity proof. Determinism is scoped to the unsigned `/nv` test-leg payload
with a two-run hash comparison and an explicit `makeappx` byte-determinism
UNVERIFIED note.

**Verified while planning (independent of the reviews):** runner image
`Windows2025-Readme` (image 20261129) — Windows SDK 10.1.26100.9457 installed
(makeappx/signtool available under the SDK bin dir), VS MSIX Packaging
workload and Inno Setup 6.7.1 present. Write-locations claim verified against
`config_manager.py` (`%APPDATA%`) / `safe_storage.py` (`%LOCALAPPDATA%`) /
`main.py` (stream logging only): no install-dir writes. `windows/` collision
checked — none.

Both reviews verified the same two facts the reviewers were pointed at
independently: write-locations (code-level) and `/nv` semantics (docs-level).

**Fourth pass — CodeRabbit (2026-12-05):** doc-consistency fixes applied here
and in the research note: AppData writes by packaged full-trust apps may be
redirected (copy-on-write) to package-private storage, so the context bullets,
the Phase 1 functional check, and the Phase 2 checklist now require recording
real path vs redirect for config, study index, and custom LUTs; the
`DEBUG_AGENT_LOG` note was replaced with the actual opt-in diagnostics path
(`get_diagnostics_log_path()` →
`%LOCALAPPDATA%\DICOMViewerV3\private-storage\diagnostics\debug.jsonl`);
the diagnostics check is marked not runnable with the standard build
(all `debug_log()` calls are behind `DEBUG_*` flags); the manifest skeleton's `windows.fileTypeAssociation` extension and the unused
`uap3` namespace were removed (the app does not handle startup/activation file
arguments) and file associations are marked deferred; the determinism criterion
now compares the input `DICOMViewerV3-Windows` artifact hashes across the two
runs before the package hashes; and the `msix_prototype` job is additionally
gated on `publish_to_release` not being true (the upload step skips that
artifact otherwise).

## Files likely touched

| File | Change |
|------|--------|
| `.github/workflows/build.yml` | New `msix_prototype` job (dispatch-gated) |
| `scripts/build_msix_manifest.py` | **New** — manifest renderer (stdlib + Pillow) |
| `windows/msix/AppxManifest.xml` | **New** — full-trust manifest template |
| `windows/msix/assets/*.png` | **New** — Store logos from existing `.ico` |
| `tests/test_msix_manifest.py` | **New** — Qt-free manifest assertions |
| `dev-docs/info/RELEASE_DISTRIBUTION_AND_STORE_RESEARCH.md` | §3 UNVERIFIED → measured result |
| `dev-docs/info/PREPARE_FOR_DISTRIBUTED_RELEASE.md` | §3 checklist updates |