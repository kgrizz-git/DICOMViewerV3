# Contributing to Radish DICOM Viewer

This guide is for **human contributors**: workflows, hooks, CI expectations, and release hygiene. **AI agents and Cursor** should continue to follow **[`AGENTS.md`](../AGENTS.md)** for venv commands, the `src/` module map, signal-wiring rules, and product-oriented display notes.

## Development setup

- **[`DEVELOPER_SETUP.md`](DEVELOPER_SETUP.md)** — environment, hooks, troubleshooting.
- **[`tests/README.md`](../tests/README.md)** — running the test suite.
- **[`README.md`](../README.md)** — clone, install, run from source.

Activate a virtual environment before installing or running (see **`AGENTS.md`**).

## Branches and commits

- Never commit directly on `main` without **explicit maintainer authorization for that specific case**. Start ordinary work on a named feature, plan, or hotfix branch, commit and push there, and open a pull request.
- **Who may authorize:** only the repository maintainer, and only by an explicit instruction that names committing to `main`. Do not treat every person who can operate an agent session as the maintainer. Approval relayed from a third party, an issue, a PR comment, or a standing convention does not count.
- A general request to commit, push, update a PR, or finish work is **not** permission to commit on `main`, and neither is passing CI, an approving review, or a prior "merge once checks pass" pattern. Merging also requires explicit maintainer instruction for that specific merge.
- **Commit with your GitHub noreply address.** CI fails a pull request if any author, committer, or `Co-authored-by` address is a personal one. Copy your address from GitHub **Settings → Emails** (`ID+username@users.noreply.github.com`) and set it with `git config user.email "<address>"`. Changing the setting does not fix commits you already made; rewrite those before pushing again.
- `AGENTS.md` states the same standard for agents, in the same terms, so the two documents cannot drift.

## Refactor backups and Git hooks

- See **`.cursor/rules`** and project user rules. **Before major refactors only**, copy files to **`backups/`** with an ISO-like date in the name; do not proceed until the backup exists or the user has waived it. See **`scripts/git-hook-prune-backups.py`** for how **`backups/`** is pruned.
- **Local Git hooks** (details in **`DEVELOPER_SETUP.md`**): the repo-managed
  pre-commit path blocks the staged artifact gate,
  `scripts/git_hook_privacy_checks.py --staged`, and the line/complexity gate
  (`scripts/git_hook_line_complexity.py --staged`: warn @600 lines, block @750
  lines or CCN>15; grandfathered hotspots in
  `scripts/line_complexity_grandfather.json` warn only when at/below their
  recorded baseline and **block on growth**; improvements **auto-ratchet** caps
  downward and `git add` the JSON into the same commit); privacy findings report
  only path, line, and rule category. The `commit-msg` hook blocks sensitive
  metadata without echoing matched values. Pre-push runs the full-tree privacy
  and security lanes for `main`. Optional scanner wrappers remain local and are
  documented in the PHI/PII guardrails; `SKIP` is not a successful scan.
  The static privacy hook is a blocking syntactic guard, not a complete Python
  data-flow proof; fail-closed runtime output/storage boundaries are the
  authoritative protection.

## Security tooling and optional dev dependencies

- **Editing dependencies:** change the floor in a `requirements*.in` file, then run **`python scripts/compile_requirements.py`** and commit the `.in` and `.txt` files together. CI **Requirements locks match** fails if they disagree.
- **`pip install -r requirements-dev.txt`** — adds local Python tooling and scanners (detect-secrets, pip-audit, pip-licenses, basedpyright, ruff, lizard, interrogate, pytest-cov, pytest-xdist). Semgrep is not installed from it (removed in PR #167).
- **TruffleHog v3:** install separately via `powershell -ExecutionPolicy Bypass -File .\scripts\install-trufflehog-v3.ps1 -AddToUserPath` so local scans align with CI’s TruffleHog v3 action/binary line.
- **Debug flags:** do not merge with **`DEBUG_*`** set to **`True`** in `src/utils/debug_flags.py` (CI fails on that).
- **Isolated privacy tools:** create a separate environment from
  `requirements-phi-tools.txt`, then use `scripts/privacy_tool_review.py`.
  Hounddog is advisory/no-account/no-SCM; PhiScan scans staged data-like blobs;
  media and DICOM review are manual admission aids and never certify removal of
  PHI.

## Versioning and changelog

- Application version lives in **`src/version.py`** (`__version__`). Follow **[`info/SEMANTIC_VERSIONING_GUIDE.md`](info/SEMANTIC_VERSIONING_GUIDE.md)** and **[`RELEASING.md`](RELEASING.md)** when cutting releases (changelog, tags, **Current version** line in **`CHANGELOG.md`**).
- Use **`CHANGELOG.md`** for user-visible product and release history. Use **[`MAINTENANCE_LOG.md`](MAINTENANCE_LOG.md)** for developer-maintenance history such as CI, harness, static-analysis, dependency-verification, and repo-hygiene changes. Keep **[`TO_DO.md`](TO_DO.md)** limited to active backlog items; remove fully completed rows once the outcome is captured in the changelog, maintenance log, or a plan/info/bug-investigation note. Do the closeout in the same PR that finishes the work (TO_DO removal, changelog / maintenance-log entries, plan archiving) — not a follow-up.

## Pylinac pin and QA documentation

- **`requirements.in`** pins an exact **`pylinac`** (recompile the lock after a bump: see *Requirements files* in `DEVELOPER_SETUP.md`) version. When **bumping** the pin, follow **`dev-docs/plans/completed/DEPENDENCY_BUMP_VERIFICATION_PLAN.md`** (install, **`python -m pytest tests/ -v`**, optional manual ACR QA), and update **`info/PYLINAC_INTEGRATION_OVERVIEW.md`** (**Verified pylinac package version**) plus any user-facing version callouts (`README.md`, `user-docs/USER_GUIDE_QA_PYLINAC.md`, etc.).
- Default Stage‑1 runs use **`src/qa/pylinac_extent_subclasses.py`** (**`ACRCTForViewer`** / **`ACRMRILargeForViewer`**) so origin indices may be **0 … N−1** (stock pylinac is stricter); JSON **`pylinac_analysis_profile`** records **`relaxed_image_extent`**. Users may enable **Vanilla pylinac** in the ACR CT/MRI options dialogs (persisted in **`qa_pylinac_config`**) to run stock **`ACRCT`** / **`ACRMRILarge`** instead.

## Project license

The project is source-available under the MIT License with the Commons Clause; see [`LICENSE`](../LICENSE). Contributions are accepted under the same license.

## Third-party license inventory

Maintain a rolling checklist of bundled Python packages, vendored binaries (e.g. FFmpeg), and **`resources/fonts/`** in **[`info/BUNDLED_PACKAGES_AND_FONTS_LICENSES.md`](info/BUNDLED_PACKAGES_AND_FONTS_LICENSES.md)** when pins, PyInstaller `datas`, or fonts change.

**Cine export:** **`requirements.in`** pins **`imageio`** + **`imageio-ffmpeg`** (BSD wrapper; the wheel’s FFmpeg is GPL and must not be frozen). Release freezes build and bundle an LGPL CLI via **`scripts/build_lgpl_ffmpeg.py`**; see **`resources/licenses/FFMPEG_LGPL_BUNDLED_NOTICE.md`**, **`AGENTS.md`**, and **`info/BUNDLED_PACKAGES_AND_FONTS_LICENSES.md`**.

## CI and GitHub Actions

- Workflows live under **`.github/workflows/`**. First-party actions are pinned to a **full commit SHA** with the major version in a trailing comment (currently `actions/checkout@…  # v7`, `actions/upload-artifact@…  # v7`, `github/codeql-action/*@…  # v4`). Keep that form: Dependabot still proposes updates against a SHA pin, and the comment records which release the SHA is. Pin **third-party** actions the same way when reproducibility matters (e.g. `trufflesecurity/trufflehog` plus a matching `version:` for the scanner image).
- **Storage / billing:** artifact and cache usage accrues in **GB-hours**; see **`info/GITHUB_ACTIONS_STORAGE_AND_BILLING.md`**. The **Build Executables** workflow uploads **`dist/`** (and the Linux AppImage) only — **not** PyInstaller’s **`build/`** folder. **`actions-cache-prune.yml`** (weekly + manual) prunes stale Actions caches on non-protected refs while keeping the default branch, **`develop`**, and optional extra refs.
- **macOS PySide6 submodule excludes** were a `PYINSTALLER_MACOS_SLIM` opt-in that measured **0 MB saved** (same-commit A/B on macOS: 1,178,268 KB for both standard and slim `.app`); the excludes were never collected by the import graph, so the flag was retired (D1, 2026-08-22) — see the plan history in **`info/BUILDING_EXECUTABLES.md`** / **`info/PYINSTALLER_BUNDLE_SIZE_AND_BASELINES.md`**. The import-audit guard **`tests/test_pyinstaller_exclude_audit.py`** remains in force (it covers matplotlib backend, PIL/Tk, and shared exclude names against **`src/`** and **`tests/`** imports).
- **`actions/upload-artifact` v6+** and related actions may require **self-hosted runners ≥ 2.327.1** (Node 24); GitHub-hosted **`ubuntu-latest`** satisfies this.
- If **`.github/dependabot.yml`** lists **`labels:`**, those labels must exist on the repo (e.g. `dependencies`, `github-actions`) or Dependabot will warn on PRs.
- **External analysis uploads are disabled by repository policy,** except for
  the approved privacy-gated SonarQube Cloud CI scan of `src/` after protected
  pushes to `main`/`develop`.
  It uses the repository `SONAR_TOKEN` secret and root
  [`sonar-project.properties`](../sonar-project.properties). SonarQube Cloud
  Automatic Analysis must remain disabled. The job waits up to 600 seconds for
  the Cloud Quality Gate and fails if that gate is red; this is post-push
  visibility, not PR merge protection. That approved scan imports the pytest
  coverage report (`coverage.xml`, `src/` paths and line numbers only), handed
  from the `tests` job to the `sonarqube` job as an internal GitHub Actions
  artifact and read via `sonar.python.coverage.reportPaths`. Coverage is not
  sent to Codecov/Coveralls or any service other than that approved scan;
  test-source, artifact, and local-data uploads remain prohibited. To preview
  coverage on new code before a push (SonarQube computes it server-side only),
  see `scripts/new_code_coverage.py` in
  [DEVELOPER_SETUP.md](DEVELOPER_SETUP.md).
  DeepSource, Sentry, and similar repository integrations should remain
  uninstalled or disabled. Use the local SonarQube runner and local security
  tools for analysis.
- **Local SonarQube Community Build** is run manually before pushing; the
  pre-push hook blocks a ref tip that differs from the last recorded scan
  revision. The pre-commit hook advises when the scan is more than five commits
  behind `HEAD`. [`scripts/run_local_sonarqube.py`](../scripts/run_local_sonarqube.py)
  supplies the isolated [`tools/sonarqube/sonar-project.properties`](../tools/sonarqube/sonar-project.properties)
  file and writes the successful submission to ignored `.sonar-local/last-analysis.json`.
  See [DEVELOPER_SETUP.md](DEVELOPER_SETUP.md) for the server, token, coverage,
  reporter, and Docker guidance. The 14-day age and weekly image-update checks
  remain advisory; neither update check pulls or installs software.

## User documentation links

After editing files under **`user-docs/`** or the living **`dev-docs/`** (its top level and **`info/`**), or after moving a module under **`src/`**, run:

```bash
python scripts/check_user_docs_links.py
```

or:

```bash
python -m pytest tests/test_user_docs_links.py -q
```

CI runs the **`user-docs-links`** job in **`.github/workflows/ci.yml`** on **`main`** / **`develop`**. Despite the job name, the check also validates inline **`src/...py`** paths written in those docs, so a module moved between packages fails CI until the prose that names it is updated. **`dev-docs/plans/`** is excluded as historical record.

## Module layout and optional delegation

- **`AGENTS.md`** at the repo root documents the project map, verification
  commands, privacy rules, and in-app display options for tooling context.
- One agent is the default. Delegation is optional for genuinely independent
  work or one material high-risk review; there is no automatic
  planner/coder/tester/reviewer chain.
