# Commercial Release Readiness — Master Gate

**Status:** Active — the single "can we sell this yet?" checklist
**Last updated:** 2026-12-28
**Owner:** product/release

> **Purpose.** One place to see everything that must be true **before charging money** for
> DICOM Viewer V3. This is a **gate and index**, not a how-to: each item links to the plan
> that owns the detail. Do not duplicate detail here — update the owning plan, then check the
> box here when its blocker is cleared.
>
> **How to read it:** **Tier 0 = hard blockers** (cannot legally/technically sell until done).
> **Tier 1 = required for a credible launch.** **Tier 2 = recommended / fast-follow.**
>
> **Not legal/business advice.** Items marked 🧑‍⚖️ need qualified counsel — see
> [License & compliance plan, "Open questions requiring counsel"](plans/supporting/LICENSE_AND_COMPLIANCE_PLAN.md#open-questions-requiring-counsel).

---

## Gate dashboard

| # | Blocker | Tier | Owner plan | Status |
|---|---------|------|-----------|--------|
| 1 | Replace GPL `pylibjpeg-libjpeg` + verify decode | 0 | [GDCM release validation plan](plans/supporting/GDCM_DECODER_PRODUCTIONIZATION_PLAN.md) | 🟡 `python-gdcm==3.2.6` now replaces the GPL requirement and policy exception; DCMTK+dcm4che confirm `.50` color and valid `.51` output. Exact successful `.51` native diagnostic is allowlisted with a subprocess/hash test. Pending: clean frozen builds/corpus smokes on all targets and final GDCM asset-notice review |
| 2 | Verify/replace FFmpeg (`imageio-ffmpeg`) license | 0 | [Compliance §0b](plans/supporting/LICENSE_AND_COMPLIANCE_PLAN.md#0b-ffmpeg-via-imageio-ffmpeg--likely-lgpl-only-but-verify-verify-before-treating-as-blocker) | 🟡 LGPL frozen builds passed the audit on Windows, macOS, and Linux (run 39093453422, 2026-10-18). Signing and a launched `_MEIPASS` check remain |
| 3 | Replace Liberation Sans font with OFL/Apache font | 0 | [Compliance §3b](plans/supporting/LICENSE_AND_COMPLIANCE_PLAN.md#3b-per-component-checklist-post-phase-0) | ❌ Not started |
| 4 | Choose project license + add `LICENSE` | 0 | [Compliance §1](plans/supporting/LICENSE_AND_COMPLIANCE_PLAN.md#1b-project-license-file) | ✅ Done 2026-12-28: MIT with the Commons Clause |
| 5 | Qt/PySide6 LGPL compliance (or Qt commercial) | 0 | [Compliance §2](plans/supporting/LICENSE_AND_COMPLIANCE_PLAN.md#phase-2--qt--pyside6-lgpl-compliance-for-commercial-distribution) | ❌ Not started |
| 6 | EULA + non-diagnostic intended-use statement | 0 | [Compliance §4a/§4b](plans/supporting/LICENSE_AND_COMPLIANCE_PLAN.md#4a-eula-end-user-license-agreement) | 🟡 Intended-use decided (2026-06-13) |
| 7 | Decide & document business/tier model | 0 | [Tiers §7 Phase A](plans/supporting/PRODUCT_TIERS_AND_LICENSING_ENFORCEMENT_PLAN.md#7-phased-rollout-future-work--unchecked) | 🟡 Leaning freemium |
| 8 | License-enforcement build (entitlements + signed file) | 0¹ | [Tiers §3–§4](plans/supporting/PRODUCT_TIERS_AND_LICENSING_ENFORCEMENT_PLAN.md#3-enforcement-architecture-single-build--entitlements) | ❌ Not started |
| 9 | Sales & delivery channel (payment + key delivery) | 0 | [Tiers §4d/§8](plans/supporting/PRODUCT_TIERS_AND_LICENSING_ENFORCEMENT_PLAN.md#4d-optional-later-online-activation--3rd-party-licensing) | ❌ Not started |
| 10 | Code signing (Win Authenticode + macOS notarization) | 0² | [Code signing guide](info/CODE_SIGNING_AND_NOTARIZATION.md) | 🟡 macOS: enrolled 2026-12-04; Developer ID certificate installed; repository secrets configured 2026-12-18; `build.yml` signs, notarizes, and staples the app and DMG and release builds fail closed without the secrets — verified in rehearsal run 50448618484 and published as first signed beta `v0.5.0-beta.2` (run 50512953655, 2026-12-19; published DMG stapled/accepted; GUI launch smoke passed in the rehearsal). Cache-cold offline first launch remains a tracked manual smoke. Windows signer pending — the Microsoft Store (MSIX, or a listed MSI/EXE installer) is the warning-free channel; Individual developer account obtained (2026-12-27), nothing submitted yet, see [distribution research](info/RELEASE_DISTRIBUTION_AND_STORE_RESEARCH.md) |
| 11 | Finalize product name + string consistency | 1 | [§ Naming](#naming) | ❌ Not started — `Adel` (+ subtitle "advanced DICOM viewer") is the current candidate; screened 2026-12-04 (category-clear; EU healthcare + US class-9/42 cautions; compound domain recommended); formal trademark clearance outstanding |
| 12 | Versioned release pipeline → signed installers | 1 | [Versioned release plan](plans/supporting/VERSIONED_RELEASE_PLAN.md) | 🟡 Release job builds/publishes all 3 platforms on tag push; macOS signing/notarization implemented 2026-12-16, secrets configured 2026-12-18, verified in rehearsal run 50448618484 and published as the first signed beta `v0.5.0-beta.2` (run 50512953655, 2026-12-19); Windows signing pending; Microsoft Store identified as the warning-free Windows channel (MSIX, or a listed MSI/EXE installer — 2026-12-04); Individual developer account obtained (2026-12-27) |
| 13 | `THIRD_PARTY_LICENSES.md` generated & bundled | 1 | [Compliance §3a/§5](plans/supporting/LICENSE_AND_COMPLIANCE_PLAN.md#3a-generate-sbom) | 🟡 Generator exists |
| 14 | Privacy policy | 1 | [Compliance §4c](plans/supporting/LICENSE_AND_COMPLIANCE_PLAN.md#4c-privacy-policy) | ✅ Done (PR #269): [`user-docs/PRIVACY.md`](../user-docs/PRIVACY.md) states that no study or usage data is sent to the developer and covers local stores, retention, exports, network use, and user controls; linked from README, user guide, startup disclaimer, and Help → About. Link smoke passed on the notarized macOS build; Windows and Linux were built but not clicked through ([`MAINTENANCE_LOG.md`](MAINTENANCE_LOG.md)) |
| 15 | About dialog: version/tier/licenses/intended-use | 1 | [Tiers §3b](plans/supporting/PRODUCT_TIERS_AND_LICENSING_ENFORCEMENT_PLAN.md#3b-ui-affordances-no-dead-ends) | ❌ Not started |
| 16 | `pip-audit` clean or dispositioned | 1 | [Compliance §3c](plans/supporting/LICENSE_AND_COMPLIANCE_PLAN.md#3c-pip-audit-for-cves) | ❌ Not started |
| 17 | Cross-platform release QA pass | 1 | [Versioned release plan](plans/supporting/VERSIONED_RELEASE_PLAN.md) | ❌ Not started |

¹ Tier 0 only if you ship paid tiers from day one (you intend to). ²
Effectively required: unsigned installers trigger SmartScreen/Gatekeeper warnings that kill
trust in a paid product.

---

## Tier 0 — Hard blockers (must be done to sell)

### Licensing of dependencies (legal blockers)
- [ ] **Replace `pylibjpeg-libjpeg` (GPL-3.0)** and **verify the replacement decodes your real data.**
      This is *the* gating item — a closed-source paid binary cannot bundle GPL. **`python-gdcm`
      is selected; Pillow-only was rejected for lost classic JPEG coverage. Its final native-asset
      notice review remains part of the release gate.**
      → **executable plan: [GDCM release validation](plans/supporting/GDCM_DECODER_PRODUCTIONIZATION_PLAN.md)**
      (golden-reference + hash-diff + independent decoder comparison to catch silent pixel
      corruption); options analysis:
      [`PYLIBJPEG_ALTERNATIVES_AND_DICOM_DECODER_STRATEGY.md`](info/PYLIBJPEG_ALTERNATIVES_AND_DICOM_DECODER_STRATEGY.md);
      legal gate: [Compliance §0a](plans/supporting/LICENSE_AND_COMPLIANCE_PLAN.md#0a-pylibjpeg-libjpeg-replacement--gdcm-productionization-blocking).
      **Verification is part of the blocker**: test decode on CT, MR, CR, DX, XA, US; log any
      transfer syntax that fails; assert the single documented successful `.51` native diagnostic
      in an isolated subprocess and clear every other native diagnostic; run full test suite +
      manual smoke after removal.
- [ ] **Replace `imageio-ffmpeg`** — the wheel binary is a **GPL build** (`--enable-gpl`, libx264, libx265) and is stripped from the frozen app. Build Executables run 39093453422 (2026-10-18) built an LGPL FFmpeg on Windows, macOS, and Ubuntu and the frozen audit passed. Signing and a launched `_MEIPASS` check remain. Do NOT use opencv-python (also bundles GPLv3 FFmpeg).
      → [Compliance §0b](plans/supporting/LICENSE_AND_COMPLIANCE_PLAN.md#0b-ffmpeg-via-imageio-ffmpeg--likely-lgpl-only-but-verify-verify-before-treating-as-blocker).
- [ ] **Replace Liberation Sans** (GPL-2.0 + ambiguous embedding exception) with an SIL OFL /
      Apache font (Noto Sans, Source Sans 3, Inter, or Roboto).
      → [Compliance §3b](plans/supporting/LICENSE_AND_COMPLIANCE_PLAN.md#3b-per-component-checklist-post-phase-0).
- [ ] **Confirm no other GPL/AGPL** in the release venv (the commit-time gate already enforces
      this; re-run in the *release* venv after the swaps). → [Compliance §3](plans/supporting/LICENSE_AND_COMPLIANCE_PLAN.md#phase-3--dependency-compliance-audit).

### Your product's license & legal artifacts
- [x] **Choose the project license** and add a `LICENSE` file. Done 2026-12-28: MIT with the Commons Clause.
      → [Compliance §1](plans/supporting/LICENSE_AND_COMPLIANCE_PLAN.md#1b-project-license-file).
- [ ] **Qt/PySide6 LGPL compliance**: ship Qt notices + a relink path (dynamic link), or buy a
      Qt commercial license. → [Compliance §2](plans/supporting/LICENSE_AND_COMPLIANCE_PLAN.md#phase-2--qt--pyside6-lgpl-compliance-for-commercial-distribution).
- [ ] **EULA** presented and accepted at install. 🧑‍⚖️ → [Compliance §4a](plans/supporting/LICENSE_AND_COMPLIANCE_PLAN.md#4a-eula-end-user-license-agreement).
- [x] **Intended-use claim decided (2026-06-13): not for diagnostic use** (research/education/
      workflow). Placed in the README, user guide, release notes template, About dialog, and
      startup disclaimer (2026-12-27). Still must be **placed** in EULA and all marketing.
      → [Compliance §4b](plans/supporting/LICENSE_AND_COMPLIANCE_PLAN.md#4b-medical-use-disclaimer-critical).

### Monetization mechanics
- [ ] **Document the business/tier model** in `dev-docs/info/COMMERCIAL_LICENSE_MODEL.md`
      (free basic / full trial / paid full; feature split). → [Tiers §2 + Phase A](plans/supporting/PRODUCT_TIERS_AND_LICENSING_ENFORCEMENT_PLAN.md#2-tier-feature-split-proposed--needs-your-sign-off).
- [ ] **Build license enforcement** — entitlement layer + offline signed-license verification +
      trial flow. → [Tiers §3–§4 + Phases C–E](plans/supporting/PRODUCT_TIERS_AND_LICENSING_ENFORCEMENT_PLAN.md#3-enforcement-architecture-single-build--entitlements).
- [ ] **Sales & delivery channel** — how customers pay and receive a key. Strongly consider a
      Merchant-of-Record (Paddle / Lemon Squeezy) to offload global sales tax/VAT. 🧑‍⚖️
      → [Tiers §4d/§8](plans/supporting/PRODUCT_TIERS_AND_LICENSING_ENFORCEMENT_PLAN.md#4d-optional-later-online-activation--3rd-party-licensing).

### Distribution trust
- [ ] **Code signing** — Windows Authenticode certificate + macOS Developer ID notarization.
      Unsigned paid software gets SmartScreen/Gatekeeper blocks; Windows 11 Smart App Control *blocks*
      unsigned binaries it cannot predict to be safe (no "Run anyway" option). macOS: Developer ID cert
      installed and repository secrets configured (2026-12-18); `build.yml` signs the app,
      notarizes and staples the app and the DMG, and validates the app inside the mounted DMG.
      Verified in rehearsal run 50448618484 (2026-12-19: app and DMG notarized/stapled, inner app
      validated from the mounted image, downloaded artifact `stapler`/`spctl` accepted, GUI launch
      smoke passed) and published as the first signed beta `v0.5.0-beta.2` (run 50512953655,
      2026-12-19; published DMG verified stapled/Gatekeeper-accepted). Developer ID +
      notarization + stapling gives a Gatekeeper-accepted direct download.
      Windows: the **Microsoft Store** is the warning-free channel, via either **MSIX** (Microsoft
      re-signs, free hosting/CDN, no cert needed) or a **listed MSI/EXE installer** (publisher must
      Authenticode-sign with a Trusted-Root-Program CA cert, installer must install silently, you host
      the file). The Individual Store developer account exists (2026-12-27); name reservation, privacy
      policy, and the first submission remain. Outside the Store, direct-download signing via Azure Artifact Signing (~$9.99/mo,
      individuals US/CA only) or an OV cert builds reputation over time instead. → [Code signing & notarization guide](info/CODE_SIGNING_AND_NOTARIZATION.md),
      [distribution research](info/RELEASE_DISTRIBUTION_AND_STORE_RESEARCH.md) (2026-12-04).

### Correctness blockers (user-flagged, must fix before release)
- [x] **Deep anonymize must not clobber `SOPClassUID`** (or other standard/class UIDs). **FIXED 2026-06-14** — standard UIDs preserved, instance UIDs still remapped (with tests). → [bug investigation](bug-investigations/deep-anonymize-clobbers-sopclassuid.md).
- [x] **Validate nuclear TomographicContrast All-NaN** — **DONE 2026-06-14**: not a metric-corrupting bug; pylinac drops empty/fully-eroded frames before the reported metric (demo doesn't reproduce). Optional defensive NaN guard tracked as P2. → [PYLINAC_FLEXIBILITY_AND_WORKAROUNDS §7b](info/PYLINAC_FLEXIBILITY_AND_WORKAROUNDS.md).

---

## Tier 1 — Required for a credible launch

<a id="naming"></a>
- [ ] **Finalize the product name**, then do a string-consistency pass (window title, About box,
      installer, docs, metadata currently mix "DICOM Viewer V3" / "DICOMViewerV3").
      → naming exploration in [`FUTURE_WORK_DETAIL_NOTES.md`](FUTURE_WORK_DETAIL_NOTES.md#product-naming-exploration);
      consistency item B8 in [`TO_DO.md`](TO_DO.md). *Check trademark availability for the chosen name.* 🧑‍⚖️
      Detailed rename/hard-fork checklist: [`PREPARE_FOR_DISTRIBUTED_RELEASE.md`](info/PREPARE_FOR_DISTRIBUTED_RELEASE.md) §1.
- [ ] **Versioned release pipeline** producing **signed** installers (not raw exes) for Windows
      and macOS (Linux optional). → [Versioned release plan](plans/supporting/VERSIONED_RELEASE_PLAN.md),
      [`BUILDING_EXECUTABLES.md`](info/BUILDING_EXECUTABLES.md).
      Signing-option comparison (self-signed / CA OV vs EV / Azure Artifact Signing /
      SignPath OSS) and the onefile-vs-onefolder distribution decision (2026-09: stay
      one-folder + zip) are documented in
      [`BUILDING_EXECUTABLES.md`](info/BUILDING_EXECUTABLES.md) Step 4 (Windows) and Step 5.
- [ ] **Mac App Store distribution** (optional channel) — separate from Developer ID
      direct distribution; requires App Sandbox, "Mac App Distribution" cert, sandbox
      audit of Qt/VTK/subprocesses, App Store Connect listing. **Not currently
      planned.** → [`Prepare for distributed release`](info/PREPARE_FOR_DISTRIBUTED_RELEASE.md) §2.
- [ ] **Generate & bundle `THIRD_PARTY_LICENSES.md`** in the release artifact (generator exists;
      run in release venv after dependency swaps). → [Compliance §3a/§5](plans/supporting/LICENSE_AND_COMPLIANCE_PLAN.md#3a-generate-sbom).
- [x] **Privacy policy** stating no study or usage data is sent to the developer and documenting local storage, network use, and user controls; link from About. → [Compliance §4c](plans/supporting/LICENSE_AND_COMPLIANCE_PLAN.md#4c-privacy-policy). [`user-docs/PRIVACY.md`](../user-docs/PRIVACY.md) added in PR #269 and linked from README, user guide, startup disclaimer, and Help → About. Link smoke passed on the notarized macOS build (Windows and Linux were built but not clicked through; see [`MAINTENANCE_LOG.md`](MAINTENANCE_LOG.md)); post the policy on the product website when one exists.
- [ ] **About dialog**: product name, version, tier + license status, "Open-source licenses"
      button, intended-use statement, copyright. → [Tiers §3b](plans/supporting/PRODUCT_TIERS_AND_LICENSING_ENFORCEMENT_PLAN.md#3b-ui-affordances-no-dead-ends).
- [ ] **`pip-audit`** clean or each CVE dispositioned. → [Compliance §3c](plans/supporting/LICENSE_AND_COMPLIANCE_PLAN.md#3c-pip-audit-for-cves).
- [ ] **Release QA pass** on each target OS (open folder, view, export, MPR, 3D, fusion, pylinac,
      tag/ROI export, trial→paid unlock). → [Versioned release plan](plans/supporting/VERSIONED_RELEASE_PLAN.md); harness: [`HARNESS.md`](HARNESS.md).
- [ ] **Per-release procedure** followed (version bump, changelog, tag). → [`RELEASING.md`](RELEASING.md).

---

## Tier 2 — Recommended / fast-follow

- [ ] **Copyright registration** of the source (cheap; strengthens enforcement). → [Compliance §1c](plans/supporting/LICENSE_AND_COMPLIANCE_PLAN.md#1c-copyright-registration-optional-but-recommended-for-commercial-sale).
- [ ] **Product website / landing page** with purchase, pricing, and the non-diagnostic disclaimer.
- [ ] **Auto-update** mechanism (or a clear "new version available" check).
- [ ] **Support channel** (email/portal) + a user technical guide. → [`TO_DO.md` Release/Product](TO_DO.md).
- [ ] **Telemetry decision** — default off; if ever added, it changes the privacy policy.
- [ ] **Contributor IP / CLA** if anyone else has contributed code. 🧑‍⚖️
- [ ] **Launch announcement** (LinkedIn, communities).

---

## Recommended sequencing

The dependency that gates everything is the **GPL decoder swap** — start there because it can
silently break image loading for some modalities, and nothing ships until it's resolved.

1. **Now (unblock + decide):**
   - Decoder replacement spike (#1) + verify on real CT/MR/CR/DX/XA/US data.
   - Pick the **product name** (#11) and the **business/tier model** (#7) — both feed many later items.
   - Pick the **project license** (#4).
2. **Next (build the commercial spine):**
   - License-enforcement layer + signed-license + trial (#8).
   - Sales/delivery channel + EULA + privacy policy (#9, #6, #14).
   - Font + FFmpeg + Qt compliance cleanup (#2, #3, #5); regenerate SBOM (#13).
3. **Then (make it shippable):**
   - Code signing (#10) → signed-installer release pipeline (#12).
   - About dialog (#15), `pip-audit` (#16), cross-platform QA (#17).
4. **Launch**, then Tier 2 fast-follow.

---

## Owning-plan index

| Workstream | Plan |
|------------|------|
| Dependency & project licensing, EULA, SaMD, privacy | [`LICENSE_AND_COMPLIANCE_PLAN.md`](plans/supporting/LICENSE_AND_COMPLIANCE_PLAN.md) |
| Tiers, entitlements, license enforcement, sales channel | [`PRODUCT_TIERS_AND_LICENSING_ENFORCEMENT_PLAN.md`](plans/supporting/PRODUCT_TIERS_AND_LICENSING_ENFORCEMENT_PLAN.md) |
| Versioned executables & release pipeline | [`VERSIONED_RELEASE_PLAN.md`](plans/supporting/VERSIONED_RELEASE_PLAN.md) |
| Per-release version/changelog/tag procedure | [`RELEASING.md`](RELEASING.md) |
| Decoder replacement engineering detail | [`PYLIBJPEG_ALTERNATIVES_AND_DICOM_DECODER_STRATEGY.md`](info/PYLIBJPEG_ALTERNATIVES_AND_DICOM_DECODER_STRATEGY.md) |
| FFmpeg (`imageio-ffmpeg`) replacement | [`FFMPEG_REPLACEMENT_PLAN.md`](plans/supporting/FFMPEG_REPLACEMENT_PLAN.md) |
| Code signing / notarization | [`CODE_SIGNING_AND_NOTARIZATION.md`](info/CODE_SIGNING_AND_NOTARIZATION.md) |
| Building executables | [`BUILDING_EXECUTABLES.md`](info/BUILDING_EXECUTABLES.md) |
| Rename / hard fork + Mac App Store distribution | [`PREPARE_FOR_DISTRIBUTED_RELEASE.md`](info/PREPARE_FOR_DISTRIBUTED_RELEASE.md) |
| Dependency license policy & gate | [`DEPENDENCY_LICENSE_POLICY.md`](info/DEPENDENCY_LICENSE_POLICY.md) |
