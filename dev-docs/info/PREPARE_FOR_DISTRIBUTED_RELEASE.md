# Prepare for distributed release — rename + Mac App Store

**Last updated:** 2027-01-01
**Status:** Draft — planning doc; no code changes yet.

This note captures the process for the distribution-readiness tracks that are
not yet covered by [`RELEASING.md`](../RELEASING.md) or
[`COMMERCIAL_RELEASE_READINESS.md`](../COMMERCIAL_RELEASE_READINESS.md):

1. **Renaming the repo/app** (or spinning off a hard fork).
2. **Shipping via the Mac App Store.**
3. **Shipping via the Microsoft Store** (the warning-free Windows channel).

Channel facts and the code-signing comparison were verified against current
vendor documentation on 2026-12-04 — see
[`RELEASE_DISTRIBUTION_AND_STORE_RESEARCH.md`](RELEASE_DISTRIBUTION_AND_STORE_RESEARCH.md).

## 1. Rename / hard fork process

The name was decided on 2027-01-01: **Radish DICOM Viewer**, or **Radish** for short. It replaces
"DICOM Viewer V3". Earlier candidates and their screening are in
[`FUTURE_WORK_DETAIL_NOTES.md`](../FUTURE_WORK_DETAIL_NOTES.md#product-naming-exploration).

### What keeps the old name, and why

| Where | Value | Why it stays |
|---|---|---|
| Settings folder | `DICOMViewerV3` under `%APPDATA%` or `~/.config` | A new folder would start everyone with default settings |
| Private storage (study index, diagnostics) | `DICOMViewerV3` under local app data | The existing study index would not be found |
| Saved study index passphrase | `DICOMViewerV3` in the system credential store | The existing index could not be opened without it |
| macOS bundle identifier | `com.dicomviewer.v3` | macOS ties Keychain access and privacy permissions to it |
| Generated series and study UIDs | `DICOMViewerV3` in the seed | The same file would get a different UID |
| Developer environment variables, `dicom_viewer_config.json`, `DICOMViewerApp` | unchanged | Internal names that no user sees |
| Changelog history, completed plans, assessments, and other dated records | unchanged | They describe the app as it was then |
| Repository addresses | `kgrizz-git/DICOMViewerV3` | They change with the repository itself, see below |

Moving the settings and the study index to folders with the new name needs a migration that copies them
once and keeps the originals. Do that before changing any of the values above.

### Concrete rename checklist

- [x] Pick the final product name.
- [ ] Trademark check (🧑‍⚖️).
- [x] App name constant (`APP_NAME` in `src/version.py`), window title, and About dialog.
- [x] Build names (`RadishDICOMViewer.spec`, `build.yml`, `create_appimage.sh`, MSIX prototype, build guides).
- [x] `README.md`, `LICENSE`, `ARCHITECTURE.md`, `AGENTS.md`, `CHANGELOG.md`, `user-docs/`, and living `dev-docs/`.
- [x] App icon and logo files (`resources/icons/app-icon.*`, `branding/`).
- [ ] Rename the GitHub repository. GitHub redirects the old web and git addresses, as long as no new
      repository takes the old name.
- [ ] In the same change, update `GITHUB_BLOB_BASE` in `src/utils/doc_urls.py`, the About link,
      `mkdocs.yml`, the README badges, the issue template, and the links in `user-docs/` and `dev-docs/`.
      Find them with `git grep 'kgrizz-git/DICOMViewerV3'`.
- [ ] Check SonarQube Cloud after the rename. `sonar.projectKey` (`kgrizz-git_DICOMViewerV3`) is a separate
      setting, and changing it has to happen in SonarQube Cloud and `sonar-project.properties` together.
- [ ] Update each local clone with `git remote set-url origin <new address>`.
- [ ] Run a full release build on the three systems before the next release.

For a **hard fork** instead: create the new repository, copy or squash the history, re-point remotes, update
the license and copyright, re-run the full test suite, and regenerate `THIRD_PARTY_LICENSES.md`.

## 2. Mac App Store distribution

Current signing doc (`info/CODE_SIGNING_AND_NOTARIZATION.md`) targets
**Developer ID** distribution **outside** the App Store. App Store distribution
requires a different path:

- Use **"Mac App Distribution"** certificate (not Developer ID).
- Enable **App Sandbox** entitlements; audit all file/network/process access.
- PySide6/Qt and VTK must be compatible with sandbox; verify file dialogs,
  export paths, subprocesses (e.g. ffmpeg) work under sandbox.
- Remove/replace any non-sandbox-safe code (shell-outs, unrestricted FS).
- Bundle `THIRD_PARTY_LICENSES.md`; satisfy App Store review guidelines.
- Prepare App Store Connect listing, screenshots, privacy policy, age rating.
- Test on clean macOS via TestFlight before submission.

### Concrete App Store checklist

- [x] Enroll in Apple Developer Program (done 2026-12-04 — Account Holder can now
      create the "Mac App Distribution" certificate).
- [ ] Create "Mac App Distribution" certificate + provisioning profile.
- [ ] Add App Sandbox entitlements to the `.app` bundle; define file-access
      exceptions (user-selected files via open/save panels).
- [ ] Audit subprocess usage (ffmpeg/imageio) for sandbox compatibility; replace
      with in-process or app-group alternatives if needed.
- [ ] Verify VTK render window and Qt file dialogs under sandbox.
- [ ] Add App Store Connect app record, metadata, screenshots, privacy policy URL.
- [ ] Set age rating (medical/health context → likely 12+ or higher).
- [ ] TestFlight internal/external testing on clean macOS.
- [ ] Submit for review; respond to review feedback.
- [ ] Keep Developer ID build as the direct-download channel (parallel).

### App Store feasibility findings (2026-12-04)

Verified against Apple docs; details in
[`RELEASE_DISTRIBUTION_AND_STORE_RESEARCH.md`](RELEASE_DISTRIBUTION_AND_STORE_RESEARCH.md) §5.

- Sandbox is mandatory (guideline 2.4.5(i)); a sandboxed app **can** launch its
  bundled `ffmpeg` helper if the helper inherits the sandbox (test the
  `process-exec` denial failure mode).
- **`com.apple.security.cs.disable-library-validation` does not help sandboxed
  App Store builds** — sandboxed apps ignore it and every dependency must be
  signed with the same Team ID. For a PyInstaller bundle full of unsigned Python
  extensions this is the main technical risk.
- LGPL/GPL `ffmpeg` in a sandboxed Store app is an open **legal** question on top
  of the technical one (readiness item #2 already tracks FFmpeg compliance).
- Updates must flow through the Store (in-app update prompts are a rejection
  reason, 2.4.5(vii)).

## 3. Microsoft Store — the warning-free Windows channel

**Why this track exists:** on Windows 11, Smart App Control *blocks* unsigned
executables it cannot predict to be safe (no "Run anyway" option), and a signed
non-Store binary **from a new publisher/certificate** still shows a SmartScreen
warning until reputation accrues.
**Store MSIX packages are re-signed by Microsoft after certification and never
trigger SmartScreen download warnings**; a Store-listed MSI/EXE installer is
also warning-free at install time but requires our own CA certificate, a silent
install, and self-hosting. The Store is therefore the warning-free Windows
channel (2026-12-04 MS docs) — MSIX is the lower-effort of its two forms.

- **Account:** free Individual developer account via
  `storedeveloper.microsoft.com` (new onboarding since 2025-09: no $19 fee,
  government-ID + selfie verification, personal Microsoft account; ~200
  markets). **Status: account obtained, confirmed 2026-12-27.** Note: Individual → Company conversion is not supported; start
  Individual only if that is the long-term publisher identity.
- **Packaging:** full-trust packaged desktop app
  (`uap10:TrustLevel="mediumIL"`) built from the existing PyInstaller output
  (`AppxManifest.xml` + `makeappx pack`; validate with the Windows App
  Certification Kit). MSIX install dir is read-only — our config already writes
  to `%APPDATA%\DICOMViewerV3`, so this is compatible; see research note §3 for
  the full compatibility table (ffmpeg subprocess, VTK, debug-log cwd).
- **Submission extras:** privacy policy URL (always required for Win32),
  written justification for full trust, IARC age rating, screenshots/logo,
  name reservation.
- **Commerce:** optional — own commerce platform keeps 100% for non-game apps;
  Microsoft takes 15% only when using its commerce.
- **Also possible:** list an MSI/EXE installer in the Store (Store does not
  re-sign it — still needs a CA cert; silent install required). Not useful while
  we have no installer; MSIX is the route.

### Concrete Microsoft Store checklist

- [x] Create free Individual Store developer account (maintainer confirmed 2026-12-27).
- [x] Reserve the app name in Partner Center: Radish DICOM Viewer (2027-01-01). Microsoft
      removes a reservation that is not used within three months.
- [x] Copy the package identity name, publisher, and publisher display name that
      Partner Center assigns into `STORE_IDENTITY` in `scripts/build_msix_manifest.py`, with
      the reserved name as `display_name`. Every value must match exactly.
- [ ] Release a final version of 1.0.0 or later. The Store does not accept a package
      version whose first number is 0, and `--store` refuses pre-release versions
      ([package requirements](https://learn.microsoft.com/en-us/windows/apps/publish/publish-your-app/msix/app-package-requirements)).
- [ ] Run `build.yml` with `build_store_msix` checked, and download
      `RadishDICOMViewer-msix-store-upload`. It is unsigned on purpose: Microsoft signs it.
- [ ] Produce a full-trust MSIX from `dist/RadishDICOMViewer/` (manifest + makeappx)
      and verify with the Windows App Certification Kit locally.
      **Plan:** [MSIX packaging prototype](../plans/supporting/MSIX_PACKAGING_PROTOTYPE_PLAN.md)
- [ ] Prepare Store listing metadata + privacy policy + age rating. Pricing, properties,
      age rating, and listing text are saved in Partner Center (2027-01-01). Screenshots of
      at least 1366 x 768 that show the new name are still needed.
- [ ] Submit, respond to certification feedback, keep the GitHub Releases zip/
      dmg as the parallel direct-download channel.

## 4. Stale-doc updates

- `CODE_SIGNING_AND_NOTARIZATION.md`: clarify App Store is a separate track
  (this doc) and that Developer ID remains the default for direct distribution.
  (Updated 2026-12-04: enrollment recorded, notarytool credentials + CI
  automation sections added.)
- `BUILDING_EXECUTABLES.md` Step 4: Windows section refreshed 2026-12-04 with
  Smart App Control behavior, current cert prices/regions, and the Store
  zero-warning path.
- `COMMERCIAL_RELEASE_READINESS.md`: Mac App Store distribution is already a
  Tier 1 optional item (not currently planned). Rename stays tracked as item #11.
- `RELEASING.md`: no App Store steps today; link to this doc when App Store
  becomes a release channel.

## References

- `dev-docs/COMMERCIAL_RELEASE_READINESS.md`
- `dev-docs/RELEASING.md`
- `dev-docs/info/CODE_SIGNING_AND_NOTARIZATION.md`
- `dev-docs/info/BUILDING_EXECUTABLES.md`
- `dev-docs/info/RELEASE_DISTRIBUTION_AND_STORE_RESEARCH.md` (2026-12-04 research)
- `dev-docs/FUTURE_WORK_DETAIL_NOTES.md` (product naming exploration)
