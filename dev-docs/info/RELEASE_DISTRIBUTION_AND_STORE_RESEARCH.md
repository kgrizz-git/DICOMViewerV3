# Release distribution & trust research — Windows and macOS stores, code signing

**Last updated:** 2026-12-27
**Status:** Research note — feeds [RELEASING.md](../RELEASING.md),
[PREPARE_FOR_DISTRIBUTED_RELEASE.md](PREPARE_FOR_DISTRIBUTED_RELEASE.md),
[BUILDING_EXECUTABLES.md](BUILDING_EXECUTABLES.md) Step 4, and
[COMMERCIAL_RELEASE_READINESS.md](../COMMERCIAL_RELEASE_READINESS.md) items #10/#12.

All claims below were verified against current vendor documentation on
**2026-12-04** (Microsoft Learn and Apple Developer pages, with each page's own
publication date noted). A second independent check was run the same day by a
research subagent; its conclusions matched. Items that could not be verified are
marked **UNVERIFIED**.

---

## 1. Headline answers

**macOS — Developer ID + notarization clears Gatekeeper for direct downloads.**
For distribution outside the App Store, signing with a Developer ID Application
certificate, enabling the Hardened Runtime, notarizing, and stapling the ticket
yields an app that Gatekeeper **accepts** (`spctl --assess` returns
"accepted"); in practice this is what removes the "cannot be opened because the
developer cannot be verified" block dialog on first launch. The exact
no-prompt UX is widely observed but not quoted verbatim by Apple's docs — treat
the precise wording as practical/lore, and the Gatekeeper-accepted part as
documented. This path is now actionable: the maintainer **enrolled in the Apple
Developer Program on 2026-12-04**; remaining task is creating the Developer ID
Application certificate (Account Holder only).

**Windows — the Microsoft Store is the warning-free channel.** For a **new
publisher**, every non-Store path (signed or unsigned) shows "Windows protected
your PC" (SmartScreen) on first download until *reputation* accrues over time;
a publisher whose signing certificate already has established reputation can
have signed releases that show no warning at all. Windows 11 **Smart App
Control blocks unsigned executables it cannot predict to be safe** — with no
"Run anyway" option (apps Microsoft predicts safe, or apps signed by a
Trusted-Root-Program CA, still run; machines still in SAC *evaluation* mode are
not enforced against). Microsoft Store **MSIX packages are re-signed by
Microsoft after certification** and "never subject to SmartScreen download
warnings"
([SmartScreen reputation for Windows app developers](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/smartscreen-reputation),
updated 2026-05-04). The re-signing applies to MSIX packages only: a
Store-listed MSI/EXE installer is **not** re-signed by the Store and still
needs the publisher's own certificate from a CA in the Trusted Root Program
(see the MSI/EXE row in the channel table below). Store distribution does
**not** confer reputation to
binaries distributed outside the Store (UNVERIFIED as a transfer mechanism;
docs simply don't claim it — assume no).

**There is no proactive reputation shortcut.** Microsoft states there is no
mechanism to manually submit a file for consumer SmartScreen reputation review;
reputation "builds organically through download volume." The WDSI
file-submission portal is for malware/false-positive analysis only. No
certificate type — OV or EV — grants an instant bypass since the 2024 Trusted
Root Program change ([Code signing options for Windows app developers](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/code-signing-options),
page dated 2026-10-29, updated 2026-11-10).

---

## 2. Windows — every distribution channel compared

| Option | Cost (2026) | User sees, first run | Smart App Control | Notes |
|---|---|---|---|---|
| **Microsoft Store, MSIX** | **$0** account (Individual, new onboarding at storedeveloper.microsoft.com; ID selfie verification). 15% fee only if using Microsoft's commerce platform for paid apps | **No SmartScreen warning**; UAC possible on install | Passes (Microsoft-signed) | Microsoft **re-signs the package**; free hosting/CDN; auto-updates. Recommended path |
| **Microsoft Store, MSI/EXE listing** | $0 account; still need a CA cert | No SmartScreen prompts during Store install (UAC possible) | Passes | Store does **not** re-sign MSI/EXE — installer + all PE files must be Authenticode-signed by a Trusted Root Program CA; silent install required; you host the file ([App package requirements](https://learn.microsoft.com/en-us/windows/apps/publish/publish-your-app/msi/app-package-requirements), 2026-08-24) |
| **OV certificate** | ~$150–300/yr (DigiCert, Sectigo, GlobalSign); key on HSM/USB token (CA/B Forum rule since June 2023) | Warning until reputation accrues; verified publisher name shown | Passes via Trusted Root signature | Worldwide availability; the fallback if outside Azure Artifact Signing regions |
| **EV certificate** | ~$400+/yr | Same warning as OV | Same as OV | **No longer justified for SmartScreen** — EV's instant-reputation behavior was removed (behavior change logged in 2024 on MS's feature-status page; the SmartScreen reputation page no longer names the year) |
| **Azure Artifact Signing** (formerly Trusted Signing) | ~$9.99/mo Basic (5k signatures) / $99.99/mo Premium (100k); no pro-rata | Warning until reputation accrues | Passes | Individuals: **USA and Canada only**; orgs: USA/Canada/EU/UK. OIDC + `azure/artifact-signing-action`, no PFX secret. Paid Azure subscription required |
| **SignPath Foundation** (free OSS) | Free | Warning until reputation accrues | Passes | OSI-approved license, public repo, manual approval per release. Reputation accrues to *SignPath's* publisher identity, not ours |
| **Self-signed** | Free | Same as unsigned | **Blocked when SAC is enforcing and cannot predict it safe** (not enforced in evaluation mode) | Dev/testing only |
| **Unsigned zip (current state)** | Free | "Windows protected your PC" → More info → Run anyway | **Blocked when SAC is enforcing and cannot predict it safe** (no bypass) | Enterprise policy can block entirely |

**Smart App Control (2026):** on a clean Windows 11 install SAC typically runs
in evaluation mode, then enforcement. In enforcement it blocks any executable
that is neither predicted-safe by Microsoft's cloud intelligence nor **signed
with a certificate from a CA in the Microsoft Trusted Root Program** — including
locally built binaries. There is no per-app exception list; the only remedy is
signing (or the user turning SAC off). Store-installed apps pass
([Smart App Control FAQ](https://support.microsoft.com/en-us/windows/security/threat-malware-protection/smart-app-control-frequently-asked-questions),
updated 2026-11-30).

**Consequence for our current artifact:** our unsigned one-folder zip is
dismissible on SmartScreen-only systems, but on Windows 11 machines where Smart
App Control is enforcing **and cannot predict the app safe**, it is a hard
install failure. (Machines still in SAC evaluation mode, or the predicted-safe
cases, are unaffected.) This is the strongest argument for either (a) Store
publication (MSIX, or a listed MSI/EXE installer) or (b) a trusted-CA signature
on every PE in `dist/`.

---

## 3. MSIX packaging feasibility for this app (full-trust desktop app)

A PyInstaller one-folder output can be packaged as a **full-trust packaged
desktop app** (`uap10:TrustLevel="mediumIL"`, `uap10:RuntimeBehavior="packagedClassicApp"`).
Full-trust packages are **not sandboxed** — they run as a normal native process
with a virtualized view of some resources
([Understanding how packaged desktop apps run on Windows](https://learn.microsoft.com/en-us/windows/msix/desktop/desktop-to-uwp-behind-the-scenes)).
Public precedents exist for PyInstaller → MSIX (e.g. 82phil's PyInstaller→makeappx
walkthrough, 2025-04; PruneLab's PyInstaller→Inno Setup→MSIX Packaging Tool
pipeline, 2026-04) — but **UNVERIFIED: no Microsoft page explicitly blesses
PyInstaller one-folder output specifically**.

| Concern | MSIX behavior | Impact / required action for us |
|---|---|---|
| Write to install directory | Package dir is read-only | Our config goes to `%APPDATA%\DICOMViewerV3` (`src/utils/config_manager.py`) — the write works, but it may land in package-private storage (see the next row) |
| Writes to user profile locations | AppData writes by packaged full-trust apps can be redirected (copy-on-write) to a per-package private location; files outside the package stay readable and modifiable | Study index / private storage paths under `%LOCALAPPDATA%`/`~/.local/state`/`~/Library/Application Support` (`src/utils/privacy/safe_storage.py`) — writes work but may land in package-private storage. That would keep config and the study index separate per install type (MSIX vs direct download), so the two installs would not share state and uninstall removes the package-private copy. The final storage behavior is a decision for the prototype to measure |
| Bundled `ffmpeg.exe` subprocess (cine export) | Subprocess spawn allowed under full trust | Include in package; no change needed |
| `%TEMP%` usage | Works | No change |
| VTK / OpenGL | Works under full trust | No special entitlement |
| Debug logs | Same AppData redirect question as the user-profile writes row | Diagnostics are opt-in (`src/utils/debug_log.py`, enabled from a persisted user setting) and write to `get_diagnostics_log_path()` — on Windows `%LOCALAPPDATA%\DICOMViewerV3\private-storage\diagnostics\debug.jsonl`, under the same private-storage root as the study index, not the install dir; measure where the file lands under MSIX |
| File associations (DICOM) | Declarable in the manifest | Deferred: the app does not yet handle files passed via activation arguments |
| Updates | Store auto-update, or `.appinstaller` sideloading | Store auto-update preferred |
| Store submission extras | Privacy policy URL is **always required** for Win32/Desktop Bridge apps; full-trust use needs a written justification; age-rating (IARC) questionnaire; screenshots; name reservation | Needs a privacy policy (already a Tier 1 readiness item) |

**Pipeline sketch (when the time comes):** `build.yml` Windows job already
produces `dist/RadishDICOMViewer/`; add (1) an `AppxManifest.xml` with our identity +
`mediumIL` full trust (file associations deferred until the app handles
activation arguments), (2) `makeappx pack` for CI builds
(`/nv` to skip manifest validation for the test package), (3) local
verification: sign the test MSIX with a trusted self-signed certificate whose
subject equals the manifest `Publisher`, install it, then run the
**Windows App Certification Kit** before Partner Center upload, (4) Partner
Center submission (age rating, privacy policy URL,
full-trust justification, screenshots). Microsoft re-signs MSIX packages on
Store submission, so our own signature is not needed on the submitted package.

---

## 4. macOS — notarization requirements (2026, confirmed)

- **Tooling:** `xcrun notarytool submit` — the **altool upload path has been
  rejected since 2023-11-01**; TN3147 confirms notarytool is the replacement.
  Credentials: a stored **keychain profile** (`notarytool store-credentials`,
  Apple's recommended approach over plaintext passwords) **or** an App Store
  Connect API key (`.p8` + key id + issuer).
- **Requirements** (all from Apple's [notarizing macOS software doc](https://developer.apple.com/documentation/security/notarizing-macos-software-before-distribution)):
  valid Developer ID signature on every executable; **Hardened Runtime**
  (`--options runtime`); **secure timestamp** (`--timestamp`); no
  `get-task-allow=true`; macOS 10.9+ SDK; well-formed ASCII XML entitlements;
  sign nested code inside-out (Apple's current guidance prefers this over
  `--deep`).
- **Entitlements a PySide6/VTK/Python bundle typically needs:** `allow-jit`,
  `allow-unsigned-executable-memory`, `disable-library-validation`
  (`com.apple.security.cs.*`) — Apple warns to use the narrowest set. PyInstaller
  one-folder bundles commonly trip library-validation on unsigned
  `.so`/`.dylib` content.
- **Turnaround:** usually minutes (Apple: most jobs finish within ~5 min; 98%
  within 15 min; ~75 notarizations/day advised).
- **Stapling:** `.app`, DMG and PKG can be stapled; **ZIP cannot** — sign the
  contents, then zip after stapling (or notarize the ZIP and rely on the online
  ticket). Already-downloaded pre-notarization copies benefit once the ticket
  exists, as long as they're online.
- **Practical CI shape:** macOS runner, certificate imported from a base64 repo
  secret into a temporary keychain, `codesign` inside-out, `dmg` creation,
  notarytool with a stored profile/API key, `stapler staple` the `.app`/DMG, then
  publish. Our spec already keeps **UPX off on macOS** and lists FFmpeg as a
  `BINARY` entry to keep the bundle signable.

## 5. macOS App Store (optional second channel)

Technically possible but a real project, not a checkbox
([PREPARE_FOR_DISTRIBUTED_RELEASE.md](PREPARE_FOR_DISTRIBUTED_RELEASE.md) §2).

- **App Sandbox is mandatory** (guideline 2.4.5(i)); every Mach-O including
  helpers must be sandboxed. A sandboxed app **can** launch its own bundled
  helpers (e.g. ffmpeg) that inherit the sandbox, with user-selected files passed
  via security-scoped bookmarks; `process-exec` denials are the classic failure
  mode to test.
- **`com.apple.security.cs.disable-library-validation` is not a usable escape
  hatch for sandboxed App Store builds** — sandboxed apps ignore it and all
  dependencies must be signed with the same Team ID (library validation stays
  on). This is the main technical risk for a PyInstaller bundle full of unsigned
  Python extensions.
- **LGPL/GPL FFmpeg raises a legal question on top of the technical one** —
  already tracked as Tier 0 readiness item #2.
- **Updates must ship through the Store**; in-app update prompts are a rejection
  reason (2.4.5(vii)).
- Submission needs App Store Connect metadata, age rating (medical context →
  expect 12+ or higher), the privacy "nutrition label", and tax/banking setup for
  sales outside the US/EU.
- **No public precedent found** for a VTK/PySide6/PyInstaller + ffmpeg app on the
  Mac App Store (UNVERIFIED — treat acceptance risk as unknown until we test).

---

## 6. Recommended path (dated decision inputs)

**Now (free distribution):**

- macOS: Developer ID sign + notarize + staple the `.dmg` — the only
  certificate purchase we still need is the **$99/yr Apple Developer Program
  membership, already paid (2026-12-04)**.
- Windows: either publish via **Microsoft Store** (free Individual account,
  obtained by 2026-12-27;
  MSIX needs no certificate since Microsoft re-signs; a listed MSI/EXE
  installer is also warning-free at install time but needs our own CA cert),
  or continue the unsigned GitHub Releases zip **with explicit user
  instructions** and accept SAC blocks on hardened Windows 11 machines. Signing direct downloads (Azure Artifact
  Signing ~$120/yr) is the middle option; it lets Smart App Control allow
  binaries it cannot predict safe, and it shortens the SmartScreen warning
  window as reputation accrues.

**If/when paid:** Store as the primary channel (own commerce platform keeps 100%
for non-game apps; Microsoft takes 15% only if using their commerce), Azure
Artifact Signing for the direct-download build, Apple Developer Program renewed.

**Sequencing note:** the Store route requires the Tier 0 legal items (project
`LICENSE`, Qt/LGPL notices, EULA/privacy policy) to exist first, so the gate order
in COMMERCIAL_RELEASE_READINESS.md holds: license/compliance → signing/Store.

---

## 7. Donations, account type, and medical-app rules (2026-12-27)

These notes come from Microsoft Store Policies 7.20 (effective 2026-10-22) and the Apple
App Review Guidelines, both read on 2026-12-27. They are not legal advice. The plan that
uses them is [Donations and distribution channels](../plans/DONATIONS_AND_DISTRIBUTION_CHANNELS_PLAN.md).

**Donations**

- **Microsoft 10.8.2:** voluntary donations must use "the Microsoft payment request API or a
  secure third-party purchase API". If the donor receives digital goods or services, the
  Store in-product purchase API is required. **UNVERIFIED:** whether a plain link to a
  donation page is acceptable. Ask Microsoft.
- **Apple 3.1.1:** apps may use in-app purchase to let customers tip the developer.
  3.1.1(a) bans links to other purchase methods, except in the United States storefront or
  with a specific entitlement. 3.2.1(vii) allows gifts between individuals without in-app
  purchase, but it does not say whether a tip to the developer counts.
- **Direct downloads:** neither store's rules apply to the GitHub builds or a website.

**Account type**

- **Microsoft 10.14:** Company accounts "must be used for organizations, businesses, and any
  person acting in relation to their trade or profession". Individual accounts are usually
  right for a single developer working alone. A free hobby app appears to fit. Check again
  before charging, or if the app becomes part of the maintainer's trade.
- **Apple 5.1.1(ix):** apps that provide services in highly regulated fields, including
  healthcare, should be submitted by a legal entity and not an individual. It is unclear
  whether a local viewer counts. The wording was confirmed through secondary sources, so
  check the live page before submitting.
- No LLC is needed to publish a free app. A company mainly adds liability protection, which
  matters more if the app is sold.

**Medical claims**

- A disclaimer helps, but regulators look at the intended use shown by all claims: listing,
  website, README, and the app. They must agree. Being free does not change this.
- **Microsoft 10.2** requires all legally required and industry-standard disclaimers.
- **Apple 1.4.1** gives medical apps extra scrutiny, asks for clearance documents where they
  exist, and says apps should remind users to check with a doctor before making medical
  decisions.

---

## Sources (retrieved 2026-12-04 unless noted)

| Topic | Page | Page date |
|---|---|---|
| SmartScreen behavior, Store exception, EV removal | learn.microsoft.com/windows/apps/package-and-deploy/smartscreen-reputation | 2026-05-04 (FAQ upd. 2026-08-17) |
| Signing options comparison, AZ pricing/regions, Store re-signing | learn.microsoft.com/windows/apps/package-and-deploy/code-signing-options | 2026-10-29 / upd. 2026-11-10 |
| Feature status: EV instant-reputation removed 2024 | learn.microsoft.com/windows/apps/package-and-deploy/distribution-feature-status | 2026-08-24 |
| Win32 Store distribution: MSIX vs MSI/EXE listing | learn.microsoft.com/windows/apps/distribute-through-store/how-to-distribute-your-win32-app-through-microsoft-store | 2026-07-11 |
| MSI/EXE Store submission requirements | learn.microsoft.com/windows/apps/publish/publish-your-app/msi/app-package-requirements | 2026-08-24 |
| Store readiness checklist (privacy policy, age rating) | learn.microsoft.com/windows/apps/publish/store-readiness-checklist | 2026-11-10 |
| Free developer accounts, ID verification | learn.microsoft.com/windows/apps/publish/partner-center/open-a-developer-account | 2026-10-29 |
| Store policies 7.20 (donations, account type, disclaimers), retrieved 2026-12-27 | learn.microsoft.com/windows/apps/publish/store-policies | 2026-09-15 |
| App Review Guidelines (tips, external links, medical apps), retrieved 2026-12-27 | developer.apple.com/app-store/review/guidelines | current |
| Free individual registration announcement | learn.microsoft.com/windows/apps/publish/whats-new-individual-developer | 2026-04-18 |
| Store fee waiver blog | blogs.windows.com/windowsdeveloper/2025/09/10/free-developer-registration-for-individual-developers-on-microsoft-store/ | 2025-09-10 |
| Smart App Control behavior / no bypass | support.microsoft.com Smart App Control FAQ | upd. 2026-11-30 |
| ISG / reputation for enterprise App Control | learn.microsoft.com/windows/security/application-security/application-control/app-control-for-business/design/use-appcontrol-with-intelligent-security-graph | 2026-08-21 |
| MSIX containerization, trust levels, virtualization scope | learn.microsoft.com/windows/msix/msix-containerization-overview | current |
| Packaged desktop apps behind the scenes | learn.microsoft.com/windows/msix/desktop/desktop-to-uwp-behind-the-scenes | 2026-09-30 |
| PyInstaller → MSIX precedent | 82phil.github.io/python/2025/04/24/msix_pyinstaller.html | 2025-04-24 |
| PyInstaller → Inno → MSIX → Store precedent | prunelab.net/blog/python-to-msix-packaging | 2026-04-27 |
| makeappx / AppxManifest CI pattern | github.com/MrSpideyNihal/make-my-package (Python/windows/python-to-msix.md) | current |
| Notarization requirements, Developer ID, hardened runtime | developer.apple.com/documentation/security/notarizing-mac-os-software-before-distribution | current |
| Developer ID overview (Account Holder creates certs) | developer.apple.com/developer-id | current |
| Notarytool credentials/CI automation explainer | coremacs.com/en/news/notarization-with-notarytool | 2026-11-11 |
| notarytool field guide + stapling limits | obelisk.club/blog/mac-developer-id-notarization | 2026-11-01 |