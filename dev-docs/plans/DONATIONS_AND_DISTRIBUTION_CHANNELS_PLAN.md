# Donations and distribution channels plan

**Created:** 2026-12-27
**Last updated:** 2026-12-27
**Status:** Not started. The phases below need the decisions at the end.
**Priority:** P2
**TO_DO ref:** Release / Product — donations

> This is not legal or tax advice. The store rules were read on 2026-12-27 and are
> recorded in the [distribution research note §7](../info/RELEASE_DISTRIBUTION_AND_STORE_RESEARCH.md#7-donations-account-type-and-medical-app-rules-2026-12-27).
> Read the current rules again before each submission.

## Goal

Let people who like the app support it. The first target is modest: cover the Apple
Developer Program fee of $99 per year. The app stays free and donors get no extra
features, unless a store needs a supporter item (Phase 2).

This is an alternative to the paid tiers in
[Product tiers and licensing](supporting/PRODUCT_TIERS_AND_LICENSING_ENFORCEMENT_PLAN.md).
It needs no licence keys or feature limits. That plan stays on file until the maintainer
chooses between them.

## Does each channel need its own build?

There is one codebase. Only the Mac App Store needs a separately built app.

| Channel | Build | Donation route |
|---|---|---|
| GitHub: Windows zip, macOS DMG, Linux AppImage | Current builds | Browser link to a donation page |
| Microsoft Store | The same Windows build, packaged as MSIX | None at first, then a store-approved route |
| Mac App Store | A separate build: App Sandbox, different certificate, StoreKit | Apple in-app purchase tip |

The app reads its channel at runtime: `direct`, `microsoft-store`, or `mac-app-store`.
Packaging writes the value to a small file in the bundle. A missing or unknown value hides
the donation item in a packaged app, so a mistake cannot put a forbidden link in a store
build. Source runs count as `direct`.

## Phase 0 — Prerequisites

- [ ] Choose the project licence and add `LICENSE`. The repository is public but has no
      licence today, so users have no written permission to use or share the code.
      See [compliance plan §1b](supporting/LICENSE_AND_COMPLIANCE_PLAN.md#1b-project-license-file).
- [ ] Set up the donation services. The maintainer already has a PayPal donation link and is
      requested GitHub Sponsors approval on 2026-12-27, which is pending with GitHub. Offering
      both covers people without a GitHub account. GitHub charges no fee on sponsorships from personal accounts and up to 6% from
      organizations. It supports one-time and monthly amounts, and needs two-factor sign-in,
      a payout account, a tax form, and a review that can take a few days.
      See [GitHub's setup guide](https://docs.github.com/en/sponsors/receiving-sponsorships-through-github-sponsors/setting-up-github-sponsors-for-your-personal-account).
- [ ] Check what the PayPal page shows to donors. It may show the account holder's legal name
      or email address. Decide whether that is acceptable before publishing the link.
- [ ] Confirm that GitHub Sponsors accepts this project under the chosen licence. Nothing
      found on 2026-12-27 says a licence that bans selling disqualifies the maintainer:
      - The [Sponsors terms](https://docs.github.com/en/site-policy/github-terms/github-sponsors-additional-terms)
        and [setup docs](https://docs.github.com/en/sponsors/getting-started-with-github-sponsors/about-github-sponsors)
        name no required licence and do not define "open source".
      - They do say that "anyone who contributes to an open source project" is eligible. MIT
        with the Commons Clause and PolyForm Noncommercial are not open source by the usual
        (OSI) definition, so GitHub could object.
      - GitHub may refuse any application. Only GitHub Support can give a firm answer.
      - Describe the project as "source-available", not "open source", under such a licence.
- [ ] Check how the income is taxed. Donations to an individual developer are usually
      taxable income, and they are not tax-deductible for the donor.

## Phase 1 — GitHub and direct downloads (start here)

This phase needs no store approval, and it uses the Apple membership we already pay for.

- [ ] Add `.github/FUNDING.yml` so the repository shows a **Sponsor** button. One file can list
      both services. PayPal has no key of its own, so it goes under `custom` as a full quoted
      URL. Add the `github` line only after GitHub approves the account.

      ```yaml
      github: kgrizz-git
      custom: ["https://<PayPal donation link>"]
      ```

- [ ] Add a short "Support development" section to `README.md` and the release notes template.
- [ ] Add the channel value and a small module that reads it, with tests for each channel
      and for a missing or unknown value.
- [ ] Add **Help → Support Development…** in `direct` builds. It opens the donation page in
      the browser only when clicked. No pop-ups, reminders, or tracking.
      - This includes the signed and notarized macOS DMG from GitHub. Apple's in-app purchase
        rules apply to App Store apps, not to apps signed with a Developer ID and downloaded
        directly.
      - The same link may also appear in the About box.
- [ ] Extend the packaged-app smoke to check the channel value in each build.

## Phase 2 — Microsoft Store

- [ ] Submit the first version with no donation item, so it cannot delay certification.
- [ ] Ask Microsoft in writing whether a menu item that opens a GitHub Sponsors or Ko-fi
      page meets policy 10.8.2. The policy asks for the Microsoft payment request API or a
      "secure third-party purchase API" and does not mention plain links.
- [ ] If yes, enable the link in this channel. If the approved route uses a secure
      third-party purchase API, note it in Partner Center during submission. Policy 10.8.2
      requires this.
- [ ] If no or unclear, consider a small "Supporter" add-on through the Store purchase API.
      The policy requires that API when the donor receives something digital, such as a
      supporter badge in the About box. First prove that the Store API can be called from
      the packaged Python app.

## Phase 3 — Mac App Store (only if it is worth it)

- [ ] First decide whether to use this channel at all. The signed and notarized DMG already
      opens without a Gatekeeper block. The work is large for these reasons:
      - The App Sandbox is required. Opening folders, recent files, and the study index must
        all work with limited file access.
      - Every bundled library (Python, Qt, VTK, ffmpeg, and others) must be signed under one
        team ID and pass review.
      - Tips need StoreKit, which has no ready-made route from Python.
      - It is a second build to test and submit for every release.

      See [Prepare for distributed release §2](../info/PREPARE_FOR_DISTRIBUTED_RELEASE.md#2-mac-app-store-distribution).
- [ ] If yes, offer tips through in-app purchase. External payment links are clearly allowed
      only in the United States storefront.
- [ ] Prove that StoreKit can be called from the packaged Python app before promising this.
- [ ] Plan for a review question about guideline 5.1.1(ix), which says apps that provide
      healthcare services should come from a legal entity, not an individual.

## Where to share the app

Share only after a working public release exists, with the license and donation links in
place. This is a list of candidates. Read each community's current rules before posting.

| Place | Why | Notes |
|---|---|---|
| LinkedIn | Reaches colleagues directly | Already planned |
| [pydicom Discussions](https://github.com/pydicom/pydicom/discussions/1279) | The app is built on pydicom | Its welcome post invites "Show and Tell" posts |
| pylinac's GitHub community | The app runs pylinac QA | Check where the project wants such posts |
| Medical-physics mailing lists and AAPM forums | The best match for the QA features | Check the rules on software announcements |
| r/MedicalPhysics, r/Radiology | Active user communities | Rules not confirmed. Ask the moderators first, because some medical subreddits ban self-promotion |
| [Show HN](https://news.ycombinator.com/showhn.html) | Developer audience | People must be able to try the app |
| [AlternativeTo](https://alternativeto.net/category/sport-and-health/dicom-viewer), [SourceForge](https://sourceforge.net/software/dicom-viewers), [Medevel](https://medevel.com/free-dicom-viewers-for-windows/) | People search these for free DICOM viewers | Check how each accepts new listings |

Ground rules:

- Say that you are the developer.
- Repeat the intended-use statement: not for diagnostic use, and not cleared by the FDA.
- Say "source-available", not "open source", if the license bans selling.
- Use only synthetic or approved public images in screenshots, never patient data.
- Lead with what the app does. Mention donations at most once.

## What it takes to cover the fee

These figures ignore income tax. The 15% row assumes Apple's Small Business Program rate;
confirm it before relying on it.

| Route | Kept from $5 | $5 gifts to reach $99 |
|---|---|---|
| No platform fee, before card fees | $5.00 | 20 |
| 15% store commission | $4.25 | 24 |

## Decisions needed

1. Donations only, or keep the paid tiers as a later option?
2. The exact PayPal link to publish. The plan is to offer PayPal and GitHub Sponsors together.
3. Is the Mac App Store worth the extra build?
4. Which project licence? The maintainer's preference on 2026-12-27 is to require credit and
   forbid selling. Candidates: MIT with the Commons Clause (forbids selling, allows use at
   work) or PolyForm Noncommercial 1.0.0 (also forbids most commercial use).

## Out of scope

Paid features, licence keys, subscriptions, advertising, and any telemetry about donations.
