# MSIX Packaging Prototype Plan

**Status:** Ready for review (not started)
**Priority:** P1
**TO_DO ref:** Release / Product — "Prepare for distributed release" §3 (Microsoft Store)
**Last updated:** 2026-12-04

## Goal

Empirically determine whether this repository's **PyInstaller one-folder Windows
output** (`dist/DICOMViewerV3/`) can be packaged as a **full-trust MSIX desktop
app** that installs and runs — the one remaining technical UNKNOWN in
[`info/RELEASE_DISTRIBUTION_AND_STORE_RESEARCH.md`](../../info/RELEASE_DISTRIBUTION_AND_STORE_RESEARCH.md)
§3 ("no Microsoft page blesses PyInstaller one-folder output specifically").

This matters because the Microsoft Store (MSIX) is the **only Windows channel
with no SmartScreen warning**, and Windows 11 **Smart App Control blocks
unsigned executables outright** — our current unsigned zip is an install
failure on those machines.

## Context (verified 2026-12-04; sources in the research note)

- Full-trust packaged desktop apps (`uap10:TrustLevel="mediumIL"`,
  `uap10:RuntimeBehavior="packagedClassicApp"`) are **not sandboxed**; they run
  as a normal native process with package identity and some virtualization.
- The MSIX install directory is **read-only**; writes to user-profile locations
  **pass through for full-trust** apps.
- Our config already writes to `%APPDATA%\DICOMViewerV3`
  (`src/utils/config_manager.py`), and private storage to `%LOCALAPPDATA%` /
  `~/.local/state` equivalents (`src/utils/privacy/safe_storage.py`) — so the
  read-only constraint should already be satisfied.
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
decision; Inno/NSIS installer work; file-association polish (declare, then
defer deep-testing); macOS/Store work.

## Phase 0 — Preparation (this branch, no Windows needed)

- [ ] Confirm `dist/` layout from the existing Windows matrix job
      (`.github/workflows/build.yml`, `artifact_name: DICOMViewerV3-Windows`)
      — one-folder with `DICOMViewerV3.exe`, DLLs/pyd, `ffmpeg/`, Qt plugins,
      resources. Document the tree in the plan's progress notes.
- [ ] Verify no `windows/` collision; create `windows/msix/` with:
      - `AppxManifest.xml` template: Identity `Name=DICOMViewerV3`,
        `Publisher=CN=Prototype` **placeholder** (real Publisher string comes
        from Partner Center and must be used verbatim at submission time),
        4-part `Version` injected from `src/version.py` (`0.5.0` → `0.5.0.0`);
        `Properties` (DisplayName "DICOM Viewer V3", PublisherDisplayName,
        Logo); `Dependencies` TargetDeviceFamily `MinVersion=10.0.17763.0`;
        `Applications` `EntryPoint="windows.fullTrustApplication"` +
        `uap10:RuntimeBehavior="packagedClassicApp"` +
        `uap10:TrustLevel="mediumIL"`; `rescap:Capability Name="runFullTrust"`.
      - `assets/` Store logos (44/50/150 PNG) generated with Pillow from the
        existing `resources/icons/dvv6ldvv6ldvv6ld_edit-removebg-preview.ico`.
- [ ] Add `scripts/build_msix_manifest.py` (stdlib + Pillow only): renders the
      manifest into `dist/DICOMViewerV3/`, copies assets, prints the final
      version — no new dependencies (Pillow is already a runtime dep).
- [ ] Add a Qt-free unit test `tests/test_msix_manifest.py` following the
      `tests/test_pyinstaller_exclude_audit.py` parsing pattern: 4-part
      version, full-trust flags, runFullTrust capability, placeholder
      substitution, manifest lands inside `dist/` only when invoked.

## Phase 1 — CI packaging + automated boot smoke

- [ ] New job `msix_prototype` in `.github/workflows/build.yml`:
      `needs: build`, `runs-on: windows-latest`, gated by a new
      `workflow_dispatch` input `build_msix_prototype` (default **false** — tag
      pushes must not change behavior), downloads the `DICOMViewerV3-Windows`
      artifact.
- [ ] Steps:
      1. `python scripts/build_msix_manifest.py --dist dist/DICOMViewerV3 --version "$(python -c 'from src.version import __version__; print(__version__)')"`
      2. `makeappx pack /d dist/DICOMViewerV3 /p build/msix/DICOMViewerV3.msix /nv`
         (`/nv` = skip manifest validation for the unsigned test build; Store
         re-signs on submission so our own signature is not required).
      3. `makeappx unpack /p build/msix/DICOMViewerV3.msix /d build/msix/unpacked /o`
         round-trip integrity check.
      4. Ephemeral self-signed cert (`New-SelfSignedCertificate -Type CodeSigning`)
         → `signtool sign /fd sha256 /td sha256 /tr <timestamp> ...`
         (timestamp optional if the sandbox blocks outbound 80/443 to the TSA;
         fall back to untimestamped) → `Add-AppxPackage` with the cert trusted
         in `Cert:\LocalMachine\TrustedPeople` (cleanup in a `finally`).
      5. Boot smoke (automated signal, not a full GUI test):
         `Get-AppxPackage -Name DICOMViewerV3` exists → launch the exe from the
         pkg `InstallLocation` via `Start-Process` → poll `Get-Process
         MainWindowTitle` for the window title `"DICOM Viewer V3"` (15s cap)
         → assert `%APPDATA%\DICOMViewerV3` was created (config write outside
         the install dir) → close the process. Any failure = prototype
         regression signal to capture in logs.
      6. `actions/upload-artifact` → `DICOMViewerV3-msix-prototype` (the .msix
         + build log summary).
- [ ] Windows App Certification Kit: attempt `appcert.exe` on the runner
      (`%ProgramFiles(x86%)\Windows Kits\10\App Certification Kit\appcert.exe`);
      if not installed on `windows-latest` images, mark as local-only (Phase 2)
      and record which one applies. **Verify during implementation, not
      assumed.**
- [ ] No changes to the tag-release path (zip/dmg/AppImage) or to
      `prepare_release`.

## Phase 2 — Local verification (maintainer, Windows VM)

- [ ] Download the artifact; trust the self-signed cert; install via
      `Add-AppxPackage`; launch from the Start menu.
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
      - [ ] Config persists across restart in `%APPDATA%\DICOMViewerV3`.
      - [ ] Study index / private storage lands under `%LOCALAPPDATA%`
            (`get_private_app_dir`), not the install dir.
      - [ ] No writes into the package dir (spot-check: `Get-ChildItem` on
            `InstallLocation` before/after; Process Monitor optional).
      - [ ] Uninstall leaves no user data behind and re-install works.
- [ ] Run WACK locally if the CI attempt was unavailable; capture the report.
- [ ] Record expected-but-out-of-scope behavior: a self-signed sideloaded
      package may still be blocked by Smart App Control enforcement; the Store
      path is the signed/trusted one.

## Phase 3 — Verdict, docs, decision

- [ ] Replace the "UNVERIFIED: PyInstaller→MSIX" note in the research doc §3
      with the measured result (pass/fail per check).
- [ ] Update `info/PREPARE_FOR_DISTRIBUTED_RELEASE.md` §3 checklist (packaging
      item + submission-readiness items) and `info/BUILDING_EXECUTABLES.md` with
      the MSIX build steps if the prototype passes.
- [ ] Present the follow-up decision to the maintainer (not executed here):
      Store Individual account (free) + name reservation + privacy policy +
      age rating + full-trust justification → first submission.

## Risks and mitigations

| Risk | Likelihood | Mitigation |
|---|---|---|
| PyInstaller bootloader / Qt plugin paths break under package identity | Medium — the core unknown | Phase 1 CI boot smoke catches it immediately; fallback = MSIX Packaging Tool from an Inno installer (documented precedent) |
| ffmpeg subprocess spawn fails inside the package | Low-medium | Phase 2 cine-export smoke; fallback = copy ffmpeg to `%TEMP%` at runtime |
| VTK/OpenGL fails in the Parallels VM (known environment quirk, cf. AGENTS.md) | Medium | Retry narrow test escalated (per AGENTS.md); also test on native Windows if available |
| `makeappx`/`signtool`/WACK missing on `windows-latest` | Medium | Verify in Phase 1 step 1 by running `Get-Command makeappx, signtool`; if absent, run packaging via the Windows SDK setup step or move to a self-hosted runner |
| SAC blocks the sideloaded prototype | Expected | Document; not a prototype failure — Store distribution is the trusted path |
| 4-part version collisions on future Store updates | Certain if unmanaged | Script derives `X.Y.Z.0` from `src/version.py`; revision must rise per Store submission |
| UPX-packed binaries trip WACK/AV heuristics | Low | Prototype ships as-is; `USE_UPX=False` fallback documented |
| Workflow dispatch job accidentally breaking release builds | Low | Gated input defaults false; release path untouched by design |

## Success criteria

1. `DICOMViewerV3.msix` builds deterministically in CI from the existing
   Windows artifact.
2. The MSIX installs on Windows 10 1809+ and the app **launches inside the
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

1. Publisher identity: `CN=Prototype` placeholder until a Partner Center
   account exists — confirm acceptable for the prototype (yes: Store
   re-signs and Partner Center supplies the real Publisher at submission).
2. File associations (`.dcm`/`.ima`/`.dicom`): declare the manifest extension
   now but deep-test later, or defer entirely? Recommendation: declare now,
   test in Phase 2 only if trivial.
3. Should the CI self-signing cert be ephemeral (this plan) or a repo secret?
   Ephemeral keeps secrets out of the prototype; revisit if the job becomes
   permanent.
4. Does `appcert.exe` exist on `windows-latest` images in 2026? Verify during
   implementation; Phase 2 covers the fallback.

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