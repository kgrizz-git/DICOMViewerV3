# Prepare for distributed release — rename + Mac App Store

**Last updated:** 2026-12-27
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

The product name is currently inconsistent ("DICOM Viewer V3" / "DICOMViewerV3"
/ repo `DICOMViewerV3`). Naming is a Tier 1 commercial item (see
`COMMERCIAL_RELEASE_READINESS.md` §Naming).

**Current candidate (2026-12-04): `Adel` — "advanced DICOM viewer"** (homage
name; shortlist + subtitle options and conflict screening live in
[`FUTURE_WORK_DETAIL_NOTES.md`](../FUTURE_WORK_DETAIL_NOTES.md#product-naming-exploration)).
Before renaming:

- Decide final name; check trademark availability (🧑‍⚖️ counsel).
- Update all string surfaces: window title, About dialog, installer metadata,
  README, docs, `src/version.py`-adjacent constants, `USER_DOCS_GITHUB_PREFIX`
  in `src/utils/doc_urls.py`, bundle identifiers.
- Update repository name + default branch references, CI workflow names, and
  any hardcoded repo URLs in docs.
- For a **hard fork**: create new repo, copy history or squash, re-point
  remotes, update license/copyright, re-run full test suite, regenerate
  `THIRD_PARTY_LICENSES.md`.
- Add a migration note in CHANGELOG.md and a redirect in README for old name.

### Concrete rename checklist

- [ ] Pick final product name + trademark check (🧑‍⚖️).
- [ ] `src/version.py` app name constants (if any) and `USER_DOCS_GITHUB_PREFIX`.
- [ ] Window title / About dialog strings (`src/gui/`, `src/core/`).
- [ ] Installer metadata (`.spec`, CI `build.yml`, `BUILDING_EXECUTABLES.md`).
- [ ] `README.md`, `ARCHITECTURE.md`, `AGENTS.md`, `CHANGELOG.md`.
- [ ] Repo name + default branch refs in docs/CI.
- [ ] Bundle identifiers (macOS `CFBundleIdentifier`, Windows app name).
- [ ] Run full test suite + link checker after rename.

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
- [ ] Reserve the app name in Partner Center (needs the rename decision from §1 first).
- [ ] Copy the package identity name, publisher, and publisher display name that
      Partner Center assigns into the MSIX manifest, replacing the prototype values.
- [ ] Produce a full-trust MSIX from `dist/DICOMViewerV3/` (manifest + makeappx)
      and verify with the Windows App Certification Kit locally.
      **Plan:** [MSIX packaging prototype](../plans/supporting/MSIX_PACKAGING_PROTOTYPE_PLAN.md)
- [ ] Prepare Store listing metadata + privacy policy + age rating.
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
