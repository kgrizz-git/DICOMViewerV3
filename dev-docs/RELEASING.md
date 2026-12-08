# Release checklist (semantic versioning)

**Last updated:** 2026-12-07

Use this checklist when cutting a new release so version, changelog, and Git tags stay in sync. The app version is defined in **`src/version.py`** (`__version__`); **`CHANGELOG.md`** repeats it in the **Current version** line at the top for readability—keep those two in sync whenever you bump the version.

For the per-release gate list, use [RELEASE_CHECKLIST.md](RELEASE_CHECKLIST.md). For the GitHub release body, start from [RELEASE_NOTES_TEMPLATE.md](RELEASE_NOTES_TEMPLATE.md). This file remains the command and policy reference; those two are the tick list and the user-facing text.

## When to bump version

- **PATCH** (x.y.**Z**): Bug fixes only, no new features, no breaking changes.
- **MINOR** (x.**Y**.z): New features or improvements, backward compatible.
- **MAJOR** (**X**.y.z): Breaking changes or removed functionality.

See [dev-docs/info/SEMANTIC_VERSIONING_GUIDE.md](info/SEMANTIC_VERSIONING_GUIDE.md) for full rules and examples.

## Release steps

1. **Decide the next version** (e.g. `3.0.1`, `3.1.0`, `4.0.0`) using the SemVer guide.

2. **Update the single source of truth**
   - Edit `src/version.py` and set `__version__ = "X.Y.Z"` to the new version.

3. **Update CHANGELOG.md**
   - Update the **Current version** line at the top (next to the intro) so it matches `src/version.py`.
   - Move items from the `[Unreleased]` section into a new `[X.Y.Z] - YYYY-MM-DD` section.
   - Keep an empty `[Unreleased]` section at the top for the next release.
   - Update the compare links at the bottom (add the new tag link and point Unreleased to the new tag).

4. **Commit**
   - Commit with a message like: `Release vX.Y.Z` or `Bump version to X.Y.Z`.

5. **Tag the release**
   - Create an annotated tag with the **v** prefix (e.g. `v3.0.1`):
     ```bash
     git tag -a vX.Y.Z -m "Release vX.Y.Z"
     ```
   - The tag must be exactly `v` plus `__version__`, including any pre-release
     suffix: version `1.2.3-rc1` requires tag `v1.2.3-rc1` (the suffix is not
     stripped). CI enforces this in `prepare_release` with
     `scripts/check_release_version.py` before any platform build starts.

6. **Push branch and tags**
   - Scan the release commit and review its findings before pushing. The
     pre-push hook requires the last local SonarQube scan revision to match
     the branch and tag target commit exactly:
     ```bash
     python scripts/run_local_sonarqube.py --with-coverage
     python scripts/report_local_sonarqube_issues.py --fail-on-findings \
       --expected-revision "$(git rev-parse HEAD)"
     ```
   - Push your branch, then push the tag:
     ```bash
     git push origin <branch>
     git push origin vX.Y.Z
     ```

7. **GitHub Actions**
    - Pushing a version tag (`v*`) triggers [.github/workflows/build.yml](../.github/workflows/build.yml), which builds executables for Windows, macOS, and Linux and creates a GitHub Release with the built artifacts.

8. **Rotate release assets (repository storage hygiene)**
    - Release assets persist forever and count against **repository** storage. Keep the **latest three releases** with assets; for each older release, delete its assets (keeps the release entry, notes, and tag; frees repo storage). There is **no `--delist` flag** on `gh release edit`; delete assets via the REST endpoint:
      ```bash
      OWNER_REPO=$(gh repo view --json nameWithOwner -q .nameWithOwner)
      (
        set -euo pipefail
        ASSET_IDS=$(gh api "repos/$OWNER_REPO/releases/tags/<tag>" --jq '.assets[].id')
        while IFS= read -r asset_id; do
          [ -n "$asset_id" ] || continue
          gh api -X DELETE "repos/$OWNER_REPO/releases/assets/$asset_id"
        done <<< "${ASSET_IDS}"
      )
      ```
    - To fully retire a release instead: `gh release delete <tag> --cleanup-tag --yes` (removes assets, release, and git tag together; unblocks tag name reuse). See [BUILDING_EXECUTABLES.md](info/BUILDING_EXECUTABLES.md) for the full rotation practice.

## Release archive contents

`scripts/stage_release_documents.py` stages the documents that ship beside the
frozen app; the PyInstaller output itself is not modified. Each Windows zip,
macOS DMG, and Linux AppImage contains `CHANGELOG.md`, plus:

- `THIRD_PARTY_LICENSES.md` when it has been generated for the release
  (the file is gitignored), otherwise the tracked
  [`BUNDLED_PACKAGES_AND_FONTS_LICENSES.md`](info/BUNDLED_PACKAGES_AND_FONTS_LICENSES.md)
  inventory.
- `LICENSE` when the repository has one. It does not exist yet; the decision is
  tracked in the [License & Library Compliance Plan](plans/supporting/LICENSE_AND_COMPLIANCE_PLAN.md),
  so current archives omit it and the release checklist keeps that blocker
  visible.

## Quick reference

| What              | Where to update      |
|-------------------|----------------------|
| Version number    | `src/version.py` (and **Current version** at top of `CHANGELOG.md`) |
| Release notes     | `CHANGELOG.md`       |
| Git tag           | `vX.Y.Z` (must match `__version__`) |

Never change the contents of a version after it has been released or the tag pushed. If you need to fix something, release a new version (e.g. patch) instead.

## In-app user documentation URLs

**Help → Documentation** and the links inside **Help → Quick Start Guide** are built from **`USER_DOCS_GITHUB_PREFIX`** in [`src/utils/doc_urls.py`](../src/utils/doc_urls.py). That constant must end at the `user-docs` path segment (no trailing filename).

| Scenario | Suggested prefix |
|----------|------------------|
| **Living docs** (default open-source flow) | `.../blob/main/user-docs` so Help always tracks the latest Markdown on `main`. |
| **Release-matched docs** for a frozen binary | Point at the **same tag** as the executable (e.g. `.../blob/v0.2.10/user-docs`) so menu text cannot describe features absent from that build. Revert or branch the constant when cutting releases if you ship custom builds. |
| **Forks / alternate hosting** | Set the prefix to your repo, branch, or published docs root; keep paths under `user-docs/` consistent so `user_doc_url("…")` still resolves. |

When **keyboard shortcuts**, **menus**, or **Help HTML** (`resources/help/quick_start_guide.html`) change in a user-visible way, update **`user-docs/USER_GUIDE.md`** (and related topic files) in the **same** change set when possible so the GitHub hub and Quick Start stay aligned.

## Documentation maintenance cadence

Before tagging each **minor** or **major** release—or before merging a large
UI or Help change—create a new timestamped assessment under `doc-assessments/`,
work through the relevant checklist, and link that assessment from the release
(or feature) PR. Confirm the relevant rows in
[`DOCUMENTATION_INVENTORY.md`](DOCUMENTATION_INVENTORY.md) and
[`DOCUMENTATION_TRIAGE.md`](DOCUMENTATION_TRIAGE.md) are current. If a triggered
assessment cannot be completed before tag or merge, record an explicit, dated
waiver with its reason and bounded follow-up in the PR and the next assessment.

**Documentation references:** CI runs the `user-docs-links` job in [`.github/workflows/ci.yml`](../.github/workflows/ci.yml) (`python scripts/check_user_docs_links.py`). Despite the job name it covers `user-docs/`, the living `dev-docs/` (top level and `info/`), `README.md`, `ARCHITECTURE.md`, and `AGENTS.md`, and it checks both relative Markdown links and inline `src/...py` code paths. `dev-docs/plans/` is excluded as historical. Locally: `python scripts/check_user_docs_links.py` or `python -m pytest tests/test_user_docs_links.py -q`.
