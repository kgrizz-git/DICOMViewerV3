# Agent harness

**Last updated:** 2027-01-01
**Reference:** [OpenAI — Harness engineering](https://openai.com/index/harness-engineering/) (environment design, progressive disclosure, mechanical checks).

This project uses a **human-led, agent-assisted** workflow—not a fully agent-generated codebase. The harness below makes repository knowledge legible and verifiable for Cursor/Codex-style agents.

---

## Layer 1 — Table of contents (`AGENTS.md`)

[`AGENTS.md`](../AGENTS.md) stays short (~100 lines): venv, run/test, orchestration, links. **Do not** paste the full `src/` tree into `AGENTS.md`; use [`ARCHITECTURE.md`](../ARCHITECTURE.md) and [`SOURCE_LAYOUT.md`](SOURCE_LAYOUT.md).

---

## Layer 2 — Architecture map

| File | Role |
|------|------|
| [`ARCHITECTURE.md`](../ARCHITECTURE.md) | Domains, dependency rules, “where to change what” |
| [`SOURCE_LAYOUT.md`](SOURCE_LAYOUT.md) | Compact controller/bootstrap/signal-wiring index; on-demand file-level navigation in [`info/SOURCE_LAYOUT_MODULE_TREE.md`](info/SOURCE_LAYOUT_MODULE_TREE.md) |
| [`DESIGN.md`](../DESIGN.md) | UI tokens and interaction spec |
| [`dev-docs/README.md`](README.md) | Index of developer documentation |
| [`dev-docs/plans/`](plans/) | Active, supporting, and completed implementation plans |
| [`dev-docs/TO_DO.md`](TO_DO.md) | Active product/engineering backlog |
| [`dev-docs/MAINTENANCE_LOG.md`](MAINTENANCE_LOG.md) | Developer-maintenance history for CI, harness, repo hygiene, and similar work |

### Change routing and focused verification

Use [`ARCHITECTURE.md`](../ARCHITECTURE.md#where-to-change-what) to identify
the owning code first, then run the smallest relevant verification slice from
the canonical commands in [`tests/README.md`](../tests/README.md#focused-test-selection)
before the full suite. The table below is a navigation aid, not a replacement
for full regression after cross-cutting changes.

| Change area | Start with | Focused verification |
|---|---|---|
| Main-window actions, shortcuts, or signal wiring | `src/main.py`, `src/main_app_*.py`, `src/gui/main_window_menu_builder.py` | `tests/test_main_signal_wiring.py`, `tests/test_main_signals_view.py`, then the relevant manual smoke step |
| Loading, parsing, or decoder behavior | `FileOperationsHandler`, loading pipeline, `dicom_loader.py`, `dicom_pixel_array.py` | `tests/test_dicom_loader.py`, `tests/test_dicom_parser.py`; run decoder fixture smoke after decoder or frozen-build changes |
| Navigator, overlays, or keyboard handling | `src/gui/series_navigator_*`, `overlay_config`, `KeyboardEventHandler` | `tests/test_series_navigator_tooltips.py`, `tests/test_keyboard_overlay_shortcuts.py`; smoke Space on normal and MPR panes |
| MPR, geometry, or export | `src/gui/mpr_controller.py`, `mpr_*` modules | `tests/test_mpr_core.py`, `tests/test_mpr_geometry.py`, `tests/test_mpr_overlay_and_rescale.py`, plus MPR manual smoke when UI-visible |
| Privacy display, storage, or output | `privacy_controller.py`, `src/utils/privacy/` | targeted `tests/test_privacy_*.py`, `tests/test_main_privacy_lifecycle.py`, and the required privacy hook lane |
| Study index, SR/RDSR, or QA/pylinac | `src/core/study_index/`, `rdsr_dose_sr.py`, `src/qa/` | corresponding `tests/test_study_index_*.py`, `tests/test_rdsr_*.py`, or `tests/test_pylinac_*.py`; use optional deep smoke when behavior is UI-visible |

### Search and indexing hygiene

- Use **ripgrep** (`rg`) for scoped repository search. It is a developer/agent
  workstation tool, not an application dependency; install it through platform
  package management (for example, `brew install ripgrep`), never this
  project's Python environment. If it is unavailable, use `find` plus the
  platform's available text-search tool.
- `.cursorindexingignore` excludes local data, runtime state, generated Python
  bytecode, local Codex state, and other non-source artifacts from Cursor
  indexing. Keep it aligned with `.cursorignore` when adding a new local-only
  root. These exclusions do not change application behavior or replace the
  repository's privacy gates.
- Add nested `AGENTS.md` guidance only where a subtree has durable rules that
  differ from the root guidance. Keep it narrowly scoped to invariants,
  entry points, and verification; do not duplicate the root architecture map.

### Agent-tool trial protocol

Before adopting an MCP server or output-compression hook, review its source,
license, telemetry, and external data-handling behavior. Do not let a trial
process clinical DICOM, real study data, unredacted logs, or other
identity-bearing local artifacts: use wholly synthetic, non-clinical
representative tasks until that review is complete and an explicit policy
decision expands the scope. Establish a no-tool baseline, then enable one tool
at a time. Record task completion, focused-test result, elapsed time, and any
lost traceback or source detail. Retain a tool only when it preserves
correctness and makes this repository's workflow materially better. Keep a
raw-output path for every output filter.

---

## Layer 3 — Mechanical checks (CI + local)

| Script | What it validates |
|--------|-------------------|
| [`scripts/check_user_docs_links.py`](../scripts/check_user_docs_links.py) | Relative links **and** inline code paths in `user-docs/`, the living `dev-docs/` (top level and `info/`), the **active** plan tree (`plans/*.md` plus `plans/supporting/`, recursively, so `supporting/research/` is covered), `README.md`, `ARCHITECTURE.md` and `AGENTS.md` — plus every nested `src/**/AGENTS.md`, which are live agent instructions and therefore **blocking** rather than advisory, because the root `AGENTS.md` tells agents to run named scripts and paths. Under `user-docs/`, relative links that resolve outside that tree fail (Phase C0 escape guard), and absolute GitHub blob links must share `GITHUB_BLOB_BASE` from `src/utils/doc_urls.py`. Inline paths are checked in two classes with different exemptions: **plan-exempt** — `src/...py`, `scripts/...py`, `tests/...py`, and plans *only*. A plan legitimately proposes a module, gate script or test file it has not written; `TO_DO.md` and `FUTURE_WORK_DETAIL_NOTES.md` were briefly exempted too and then narrowed back, because those two files hold 17 such references of which 13 are descriptive claims that would have rotted unmonitored. Proposals there are written as plain prose rather than inline code, per this checker's own contract. Note `pyproject.toml` is deliberately outside the closed set, since two plans propose creating it; and **not** plan-exempt — a closed set of well-known files (`.github/workflows/*.yml`, `requirements*.txt`, `pytest.ini`, `ruff.toml`, `.coveragerc`, `.githooks/*`) that no plan ever proposes, which is why a stale workflow name in an active plan blocks. Historical material is excluded as accurate history and surfaced by `--include-completed-plans` as advisory: `plans/completed/`, the dated files in `HISTORICAL_RECORD_FILES` (`CHANGELOG.md`, `MAINTENANCE_LOG.md`, `SECURITY_IMPLEMENTATION_SUMMARY.md`) and the generated-assessment directories in `SNAPSHOT_SUBDIRS` (`safety-scans/`, `security-assessments/`, `doc-assessments/`, `refactor-assessments/`, `templates-generalized/`, `bug-investigations/`, `investigations/`, `ux-assessments/`, `assessments/`, `code-assessments/`, `testing-assessments/`, `orchestration/`). Two real-repo guard tests enforce the boundary: one asserts no `dev-docs/` subdirectory holding Markdown is unaccounted for, the other that no `src/**/AGENTS.md` escapes the scan set — a fixture cannot catch a directory that exists only in the repo, which is how seven unscanned directories and three unscanned instruction files survived review. Those snapshot directories are scanned *and* advisory on purpose — outside the scanned set a reviewer cannot tell "checked and clean" from "never looked at" — and the advisory pass is wired into CI as a `continue-on-error` step, so that figure is reported on every run rather than only when someone remembers the flag. Two known blind spots, both from the same cause — the check reads inline code (backticks), so a path written as a bare filename in a comment or fenced block is invisible to it. `templates-generalized/` carries its example paths as `# .github/workflows/...` header comments, and those are deliberately left alone because they are filenames an example would be *saved as* in a hypothetical new project. `QUICK_REFERENCE_SECURITY.md` listed this repo's own workflows the same way and was rot; corrected to name `ci.yml` / `privacy-gates.yml` and the jobs within them |
| [`scripts/check_repo_harness.py`](../scripts/check_repo_harness.py) | Harness files present, `AGENTS.md` not bloated, `TO_DO.md` freshness, plan paths in `TO_DO.md`, links in harness docs, required **user-docs** topic guides linked from `USER_GUIDE.md` hub |
| [`scripts/check_version_references.py`](../scripts/check_version_references.py) | `package==X` / `>=X` text in workflows, code, and current-state docs is not older than the requirements files; locked tools match the security tool inventory; every direct app dependency has a bundled-license row. `--fix` rewrites version numbers. Runs inside `check_repo_harness.py` |
| [`scripts/check_architecture_boundaries.py`](../scripts/check_architecture_boundaries.py) | AST import-boundary checks for the highest-risk edges in `ARCHITECTURE.md`; existing legacy edges are listed in [`architecture_boundary_baseline.txt`](architecture_boundary_baseline.txt) |
| [`scripts/agent_smoke_harness.py`](../scripts/agent_smoke_harness.py) | Python path, core imports, committed DICOM fixture read; optional Qt headless smoke |
| [`scripts/check_doc_feature_coverage.py`](../scripts/check_doc_feature_coverage.py) | Report-only: maps `QAction` labels in `src/` to mentions in `user-docs/` and lists candidate documentation gaps (heuristic; exit 0 unless `--fail-under RATIO`) |
| [`scripts/check_docs_impact.py`](../scripts/check_docs_impact.py) | Advisory: when UI/help-sensitive paths change, warn unless the same diff updates `user-docs/` / `resources/help/` / `CHANGELOG.md` or the PR body declares `docs-impact: not needed — <reason>` (optional `--strict`; CI step is non-blocking and may also print feature-coverage on UI diffs) |
| [`scripts/check_documentation_freshness.py`](../scripts/check_documentation_freshness.py) | Advisory: inventory/triage consistency and assessment age (CI warning-only; optional `--strict`) |

**Local user-docs site (Zensical adopted, C2):** after
`pip install -r requirements-dev.txt`, `mkdocs serve` / `mkdocs build` (Material
reference / safety net only — rejected for adoption, EOL ~2026-11-05) and
`zensical serve` / `zensical build --strict` (adopted publisher) both build the
shared `mkdocs.yml` (`docs_dir: user-docs`). CI blocks on the strict build.
Shipping a published/bundled site still waits on audit slice 2a.
Generated `site/` is gitignored. See
[`plans/completed/USER_DOCS_PLATFORM_AND_SYNC_HARNESS_PLAN.md`](plans/completed/USER_DOCS_PLATFORM_AND_SYNC_HARNESS_PLAN.md).

**CI:** [`.github/workflows/ci.yml`](../.github/workflows/ci.yml).

### Code scanning (SARIF uploads)

The `semgrep`, `codeql`, and `grype` jobs in `ci.yml` each upload SARIF to the
GitHub Security tab, and **all three uploads are blocking**. The semgrep and
grype uploads previously carried `continue-on-error: true`, which existed only
while the repository was private and Code Scanning could not accept SARIF;
restored 2026-09-30 after the repository became public.

A failing upload means the Security tab has stopped receiving results for that
scanner — a silent loss of coverage that reads exactly like "no findings." Fix
the upload; do not re-add `continue-on-error` to make a red build go away. CodeQL
never had the flag.

**Semgrep findings now fail the job.** The scan runs with `--error`, so a finding
exits `1` and the required **Semgrep Security Audit** check goes red. That check
previously proved only that the scan *ran*: `semgrep scan` exits `0` with
findings unless `--error` is passed, and it was not — so a green check meant
nothing about the code. Measured 2026-09-30 against `main` with CI's exact four
rulesets: **0 findings**, so this is a no-op today and turns red only on a real
regression. The "Comment on PR with results" step now carries `always()` so the
comment still posts when the scan step fails — otherwise a failing scan would
skip the one place the finding gets explained.

Note the scan and the upload are still separate concerns. The step also fails on
a *broken* scan (no SARIF written, or exit `2` for a fatal error) regardless of
`--error`. Grype stays non-blocking by design (`fail-build: false`,
`severity-cutoff: high`).

**Both CodeQL and Semgrep are in the `KGRuleset1` `code_scanning` rule**, so
their alerts gate the merge independently of any exit code:

```json
"code_scanning_tools": [
  {"tool": "CodeQL",      "alerts_threshold": "errors", "security_alerts_threshold": "high_or_higher"},
  {"tool": "Semgrep OSS", "alerts_threshold": "errors", "security_alerts_threshold": "high_or_higher"}
]
```

**`alerts_threshold` is set deliberately and must not be dropped.** Measured
2026-10-01 against Semgrep's own SARIF for these four rulesets: **0 of 729 rules
carry `security-severity`**, while all 729 carry a `CWE-NNN: …` tag and a bare
`security` tag. GitHub derives code-scanning *alert severity* from
`security-severity`, which Semgrep OSS does not emit, so `alerts_threshold` is
the knob that covers its 233 error-level rules (double-free, XXE, SQLi, weak RNG,
dockerfile-user, and so on). `security_alerts_threshold: "high_or_higher"` is
retained to mirror CodeQL and to start working if Semgrep ever emits
`security-severity`.

**`alerts_threshold` is the only entry that can plausibly match a Semgrep alert
today.** Per [GitHub's SARIF support documentation](https://docs.github.com/en/code-security/reference/code-scanning/sarif-files/sarif-support-for-code-scanning), a result is treated
as a *security* result only when its rule **includes** a `properties.security-severity`
value — "if you include a value for this field, results for the rule are treated
as security results." Semgrep OSS emits **none**, so its alerts are not security
alerts, and `security_alerts_threshold` has nothing to compare against. The
`security` and `CWE-NNN: …` tags Semgrep *does* emit do not change this: the
documented trigger is the `security-severity` value, not a tag.

So the second entry is **forward cover** for a future Semgrep that emits
`security-severity` — not a spare that makes `alerts_threshold` redundant — and
it is set to `high_or_higher` rather than `errors`, so the two are not
interchangeable even if it did match. Dropping `alerts_threshold` on the theory
that the other entry covers the same ground would therefore remove all Semgrep
enforcement: the same silent-no-op shape this section exists to prevent.

`KGRuleset1` targets the default branch, so this gating applies to PRs into
`main`. The scans themselves also run on `develop`, but alerts uploaded from a
`develop` PR are not gated by this ruleset.

**Fork PRs.** The semgrep job gates its SARIF upload *and* its PR comment on
`github.event.pull_request.head.repo.full_name ==
github.repository`. A fork PR gets a read-only
`GITHUB_TOKEN`, so `security-events: write` and `issues.createComment` both 403 —
and with the uploads now blocking, an unguarded fork PR would turn the required
**Semgrep Security Audit** check red on an outside contribution.

**The two scans do not behave alike on a fork PR, and the difference matters.**
The Semgrep scan runs and still **gates**: its step carries `--error` with no
`continue-on-error`, so findings exit non-zero and turn the required **Semgrep
Security Audit** check red exactly as on a branch PR. Grype's scan, by contrast, is
non-blocking *by design* (`fail-build: false`, `severity-cutoff: high`), so with its
upload skipped a Grype finding genuinely does leave that check green. An earlier
version of this paragraph generalised the Semgrep behaviour to both jobs, which was
wrong; a second version then over-corrected and claimed no scanner's check stays
green on a fork. Neither is right. What a fork PR loses, for both, is the SARIF
upload (no Security-tab entry); the semgrep job also loses its PR comment.

The same fork-guard pattern covers the **Grype** job's SARIF upload.
**CodeQL** has no explicit guard because the CodeQL action checks the
token's own permissions and skips its own upload when it cannot write, so a fork
PR does not fail there. None of the three is uniquely gated: in all three cases
the *analysis* runs on a fork PR and only the reporting step is skipped.

**The fork guard must be scoped to `pull_request` events.** A bare
`github.event.pull_request.head.repo.full_name == github.repository` looks like
it only excludes forks, but `github.event.pull_request` is **null** on `push` and
`schedule`, so the comparison evaluates false and the upload is skipped on every
push to `main` — silently starving the Security tab, which is the exact failure
the blocking change exists to prevent. The two upload steps therefore read:

```yaml
if: always() && <artifact check> && (github.event_name != 'pull_request' || github.event.pull_request.head.repo.full_name == github.repository)
```

The PR-comment step is already gated on `github.event_name ==
'pull_request'` first, so the bare comparison short-circuits and needs no
disjunction there. If you add a step that touches a PR-scoped permission, copy
the disjunction form.

### Dependency vulnerability audits

Three separate jobs, because they have different reliability:

| Job | Scope | Blocks? |
|-----|-------|---------|
| `pip-audit (app dependencies)` | `requirements.txt`, `requirements-dev.txt`, `requirements-build.txt`, `requirements-docs.txt` (the compiled locks) | Fails the job. Add it to the required-check ruleset to make it block merges |
| `pip-audit (PHI tooling, advisory)` | `requirements-phi-tools.txt` | Never. `continue-on-error: true` |
| `osv-scanner (locked dependencies)` | The same four compiled locks, against the OSV database | Never yet. `continue-on-error: true`; promote to required by 2026-11-30 (`TO_DO.md`) |

The PHI-tooling audit is advisory because it resolves an isolated developer-only
environment that installs a dependency from a GitHub URL, so it can fail without
any vulnerability existing — a dependency resolution conflict, or that
third-party repository being unreachable. Both previously reported under a single
check named "pip-audit (dependency CVEs)", so a resolution conflict looked
like a CVE.

**Suppressions.** `--ignore-vuln` entries on the application audit each need a
reason and an unblock condition, recorded next to the flag in `ci.yml`, and are
reviewed on the date noted there. Audited 2026-09-07: four of the five entries
matched nothing in the current dependency set and were removed. Two remain:
`PYSEC-2026-2266`, a false positive on pydicom 2.4.5 (which carries the backported
fix), and `CVE-2026-137940` (Pillow `ImageMath`, no fixed release yet).

`security/pip-audit-exceptions.md` is the single source of truth for suppressions.
The `osv-scanner (locked dependencies)` job reads `osv-scanner.toml`, whose
`[[IgnoredVulns]]` entries each need `id`, `ignoreUntil` and `reason`. The entries
are `PYSEC-2026-2266` and `GHSA-rr9w-vmjp-9cg9`, and OSV also filters their aliases
(`CVE-2026-32711`, `GHSA-v856-2rf8-9f28`, `CVE-2026-137940`). `tests/test_osv_scanner_config.py`
fails when an entry lacks a reason or a future date, when an ID has no row in
the exceptions record, or when an app-lane row is in neither the `ci.yml`
`pip-audit` flags nor `osv-scanner.toml`. Never add a broad ignore.

The OSV job runs a release binary pinned by version and SHA-256 in `ci.yml`
(not the Docker action, whose image tag is mutable, nor the reusable workflow,
which needs `security-events: write`). It uploads nothing and has
`contents: read` only. It reports every package in the locks, including
`colorama`, `pywin32-ctypes`, `pefile` and `macholib`, so it covers the
platform-only pins that the Linux `pip-audit` run misses. Against the committed
locks it showed none of the phantom `pip 9.0.3` findings seen on a freeze file.

### Known-vulnerable GitHub Actions

Every action in `.github/workflows/` is pinned by commit SHA, and Dependabot
raises alerts only for actions referenced by semver tag, so a vulnerable pinned
action would otherwise never be reported. The **Known-vulnerable actions
(zizmor)** job (`vulnerable-actions` in `ci.yml`) runs zizmor's
`known-vulnerable-actions` audit, which resolves each SHA to its release tag
and checks it against GitHub's advisory database. Only that audit fails the
job; zizmor's other findings are out of scope. A zizmor tool error (any exit
code other than 0 or 10-14) also fails the job, so a broken audit cannot pass
as clean; so does an empty `GH_TOKEN`, since zizmor would otherwise silently
skip its online audits. It runs on every push, PR and the weekly schedule, and is **not** a
required check: an advisory published against an unchanged tree can turn it
red.

### Action commit pins

The zizmor job does not fail when a pin is not a commit. **Action pins exist**
(`action-pins` in `ci.yml`) reads every remote ``uses:`` under
``.github/workflows/``, including workflows that do not run on pull requests,
and requires a 40-character commit that is the action repository's default
branch tip or an ancestor of it. The job parses the workflow as YAML, so a
``uses`` value in a flow mapping, a folded scalar, an alias, or a quoted
escape is still checked, and text inside a ``run`` script is not. A value
that is not ``owner/repo@ref`` fails. A missing workflow directory or an
unreadable workflow fails the check. A version comment on the line where the
value ends must name a tag that still contains that commit when the
comment is only that tag (``# v4.2.2``) or the tag is in parentheses
(``(v8.3.0)``). Other words, such as ``Node v20``, are not tags, and a
full-line comment is not a ``uses:``. A release tag may move forward without
failing the pin. Local ``./`` actions are ignored. An empty token or any GitHub API
error fails the job. It is not a required check until it is added to
KGRuleset1.

### Requirements locks

`requirements.in`, `requirements-dev.in`, `requirements-build.in` and
`requirements-docs.in` hold the hand-edited floors. `requirements.txt`,
`requirements-dev.txt`, `requirements-build.txt` and `requirements-docs.txt` are hash-pinned locks compiled from them by
`python scripts/compile_requirements.py` (`--upgrade` re-resolves to the newest
versions). The compiler is `uv pip compile --universal --python-version 3.12`
at the exact `uv==` pin in `requirements-dev.in` (`scripts/compile_requirements.py`
reads it into `UV_VERSION`; CI installs the same pin with
`python scripts/compile_requirements.py --install-uv`), so one lock serves win32,
darwin and linux. `pip-compile` was rejected because it resolves for the host only, so a
Linux lock drops the Windows and macOS only packages (for example `colorama`,
`pywin32-ctypes`, `pefile`, `macholib`). Dev and build are compiled with
`-c requirements.txt` so all agree on the application versions. The docs lock
(zensical + PyYAML, installed with `pip install --require-hashes -r
requirements-docs.txt` by the docs jobs, the action-pins job and the launchers)
is also compiled with `-c requirements-dev.txt`, so it cannot drift from the dev lock.

**Requirements locks match** (`requirements-lock` in `ci.yml`) runs
`scripts/check_requirements_lock.py`. It recompiles in a scratch folder under
`tmp/`, seeded with the committed locks so existing pins are kept, and fails if
any lock differs, is missing, or lost its uv header. It needs PyPI and fails
closed. It is not a required check until it is added to KGRuleset1.

**macOS minimum version** (`macos-minimum` in `ci.yml`) installs
`requirements.txt` on a macOS runner and runs `scripts/check_macos_minimum.py`,
which reads the macOS minimum (`minos`) from every installed Mach-O file and
fails above macOS 15.0. Wheel tags and version numbers don't show this reliably.
`build.yml` runs the same script on the finished app before signing, which also
covers FFmpeg, Python, and PyInstaller's own files. The limit is
`OLDEST_SUPPORTED_MACOS` in the script. It is not a required check until it is
added to KGRuleset1.

One gap: `pip-audit` evaluates environment markers for the Linux runner, so pins
that only apply elsewhere (`colorama`, `pywin32-ctypes`, `pefile`, `macholib`)
are not audited by that job. The advisory `osv-scanner` job reads the lock files
directly and covers them.

### Launcher self-test

**Launcher (Windows cmd)** (`launcher-windows` in `ci.yml`) runs `launch.bat`
under `cmd.exe` on `windows-latest`. Setting `DICOMVIEWER_LAUNCHER_SELFTEST` to
`system` or `venv` makes the launcher run one Python 3.12 gate and exit, skipping
the menu and `pause`. The job covers a real 3.12, a 3.11 stub, no Python on PATH,
a 3.12 venv and a 3.11 venv, and a `--require-hashes` install of
`requirements-docs.txt`. It is advisory (`continue-on-error: true`) until it
passes on `main` and is promoted (`TO_DO.md`).

### Git hooks (the blocking local layer)

The table above is not the whole picture. The version-controlled hooks in
[`.githooks/`](../.githooks) are installed by
[`scripts/setup-hooks.sh`](../scripts/setup-hooks.sh) and run considerably more,
mostly blocking. Know what they run before wondering why a commit was rejected.

| Hook | Runs, in order |
|------|----------------|
| `pre-commit` | `git-hook-prune-backups.py`, `git_hook_line_complexity.py --staged`, `check_no_phi_artifacts.py`, `git_hook_privacy_checks.py --staged`, `check_gitleaks_staged.py`, `run_conditional_privacy_reviews.py`, `check_repo_harness.py`, `check_architecture_boundaries.py`, `agent_smoke_harness.py`, `ruff`, `check_dependency_licenses.py`, `check_local_sonarqube_hook.py --pre-commit` (advisory after five commits), `git-hook-security-gate.py` |
| `commit-msg` | `git_hook_commit_message_privacy.py` |
| `pre-push` | `git_hook_pre_push_privacy.py`, `check_local_sonarqube_hook.py --pre-push` (blocking exact ref-tip revision), `check_no_phi_artifacts.py`, `git_hook_privacy_checks.py --all --critical`, `check_gitleaks_history.py`, `check_basedpyright_errors.py`, `ruff`, `lizard` (advisory), `git-hook-security-gate.py`, `privacy_tool_review.py`, `run_local_sonarqube.py --check-freshness-days` (advisory age/cadence), `check_local_sonarqube_updates.py` (advisory) |

`git-hook-security-gate.py` runs `run_security_scan.py` and is **branch-gated to
`main`**, so it is silent on feature branches. The full pytest suite is **not** run
on pre-push; CI owns the suite and the 80% coverage gate (`ci.yml`, `--cov-fail-under=80`).

**Pytest:** `tests/test_user_docs_links.py`, `tests/test_repo_harness.py`, `tests/test_architecture_boundaries.py`, `tests/test_agent_smoke_harness.py`, `tests/test_doc_feature_coverage.py`, `tests/test_check_docs_impact.py`.

**Doc garden:** `python scripts/check_repo_harness.py --doc-garden` prints a non-blocking report for stale harness dates, open TO_DO count, and duplicate `[Unreleased]` changelog headings. Treat it as a triage aid, not a merge gate.

**Feature → doc coverage:** `python scripts/check_doc_feature_coverage.py` lists menu/`QAction` labels not yet mentioned anywhere under `user-docs/` — a heuristic worklist for the documentation audit (some labels are trivial or documented under different wording). Add `--show-covered` to see what is matched, or `--fail-under 0.5` to gate in CI.

**Docs-impact (UI diffs):** `python scripts/check_docs_impact.py` (default:
`origin/<default>...HEAD` via `origin/HEAD`, with `main`/`develop` fallbacks)
warns when docs-risk paths lack a same-diff docs update or waiver. Locally
without a PR body, pass `--pr-body-file` containing
`docs-impact: not needed — <reason with at least two words>`, or leave the
warning (exit 0). Use `--strict` only after reviewing false positives. CI runs
it advisory under the user-docs-links job via
`check_docs_impact.py --resolve-ci-range`: PRs use `pull_request.base.sha...HEAD`;
pushes use `github.event.before...HEAD` (all-zero before → empty-tree root
comparison; unavailable before tries fetch then falls back to
`origin/<default_branch>...HEAD` or errors); `schedule` / `workflow_dispatch`
use `origin/<default_branch>...HEAD`. Name-only diffs include deletions
(`ACMRD`) so removed GUI/help paths still surface. `--with-feature-coverage`
runs on UI risk paths.

**Tracking split / plan archive:** keep [`TO_DO.md`](TO_DO.md) limited to active and near-term backlog items. Remove fully completed rows after the outcome is captured in the right durable place: [`../CHANGELOG.md`](../CHANGELOG.md) for user-visible release changes, [`MAINTENANCE_LOG.md`](MAINTENANCE_LOG.md) for CI / harness / static-analysis / dependency-verification / repo-maintenance history, and `plans/completed/`, `plans/supporting/`, `info/`, or `bug-investigations/` for detailed implementation or investigation records. Move finished implementation plans to `plans/completed/`; leave plans in `plans/supporting/` only when they remain active as dependencies, reference material, or future-scope support for open backlog work. Do the closeout in the same PR that finishes the work (TO_DO removal, changelog / maintenance-log entries, plan archiving) — not a follow-up.

**Doc dates:** keep `**Last updated:**` dates on living guidance documents when the edit changes policy, workflow, user-facing behavior, or canonical instructions. Do not bump dates for typo-only edits. Completed plans, one-off investigations, changelogs, and dated maintenance-log entries do not need separate date churn unless they already use a living-document date.

---

## Debugging (console traces)

All optional diagnostic **`print`** paths are gated by **`DEBUG_*`** constants in **[`src/utils/debug_flags.py`](../src/utils/debug_flags.py)** (not environment variables). Open that file first when investigating layout, loading, W/L, fusion, MPR, 3D volume, pylinac, or navigation issues — each flag lists the modules it affects.

- Set the relevant flag to **`True`** locally, reproduce, then set back to **`False`** before commit.
- CI workflow **debug-flags-check** (see [`.github/workflows/privacy-gates.yml`](../.github/workflows/privacy-gates.yml)) rejects any `DEBUG_*: bool = True` in that file.
- Human policy: [`CONTRIBUTING.md`](CONTRIBUTING.md) (debug flags section).

Agents: also listed in [`AGENTS.md`](../AGENTS.md) repository map and conventions.

---

## Layer 4 — Agent runtime smoke

For UI or integration validation after changes:

1. Activate venv: `.\.venv\Scripts\Activate.ps1` (Windows) or `source .venv/bin/activate`.
2. Run automated smoke: `python scripts/agent_smoke_harness.py --write-report`
3. Optional Qt import smoke: `python scripts/agent_smoke_harness.py --qt-smoke`
4. Launch app: `python src/main.py` or `launch.bat` → option 1.
5. Manual checklist: [`orchestration/AGENT_SMOKE.md`](orchestration/AGENT_SMOKE.md)
6. Full regression: `python -m pytest tests/ -v` (~40s on a many-core host;
   `pytest.ini` sets `-n auto`, so this parallelizes automatically. Add `-n 0`
   to force a serial run, which takes ~8m40s).

**Decoder fixture smoke** (after decoder or PyInstaller changes):

```bash
python src/main.py --decoder-fixture-smoke tests/fixtures/dicom_decoder
```

Frozen executables use the same flag. The runner decodes nine reviewed synthetic fixtures, checks pixel hashes, and (for the 12-bit JPEG Extended fixture) asserts the exact allowlisted GDCM native diagnostic on stderr. Output is JSON with handler versions only — no file paths or PHI. See also `scripts/report_gdcm_bundle_inventory.py` for release SBOM evidence.

CI automates the frozen check for each platform build: `scripts/check_frozen_decoder.py` runs the frozen executable, enforces GDCM 3.2.6 plus the nine hash/diagnostic results, records a bundle-relative GDCM native-asset inventory, rejects a `pylibjpeg-libjpeg` artifact, and writes the path-free JSON evidence report.

Agents with browser MCP can drive the running app per project UX skills; logs and version come from `src/version.py` and test output.

---

## Layer 5 — Focused verification

Default to one agent and the verification commands above. For a materially
high-risk change, one focused independent review may be useful, but no
project-local planner/coder/tester/orchestrator role chain is required or
maintained.

Skill: [`.claude/skills/agent-smoke-harness/SKILL.md`](../.claude/skills/agent-smoke-harness/SKILL.md).

---

## Maintaining the harness

When you add a major domain or change bootstrap/signal rules:

1. Update [`ARCHITECTURE.md`](../ARCHITECTURE.md) (domains / where-to-change).
2. Update [`SOURCE_LAYOUT.md`](SOURCE_LAYOUT.md) if files or wiring moved.
3. Bump **Last updated** on edited harness docs when the edit changes policy, workflow, user-facing behavior, or canonical guidance; skip date churn for typo-only edits.
4. Run `python scripts/check_repo_harness.py` and `python scripts/check_architecture_boundaries.py`; fix new failures before merge.
5. When a baseline violation is intentionally refactored away, run `python scripts/check_architecture_boundaries.py --refresh-baseline` and review the removed line.
6. **When you archive a plan** (`git mv` into `plans/completed/`), add one `../`
   to every relative link in it. Moving the file down a level breaks all of them
   at once, and `check_user_docs_links.py` deliberately excludes
   `dev-docs/plans/` as historical record, so nothing else will flag it. The
   coverage-boost archive in PR #170 broke ten links this way. Quick check:
   ```bash
   python - <<'EOF'
   import re, pathlib
   f = pathlib.Path("dev-docs/plans/completed/<PLAN>.md")
   for m in re.finditer(r"\]\((\.\.?/[^)#\s]+)", f.read_text()):
       if not (f.parent / m.group(1)).resolve().exists():
           print("broken:", m.group(1))
   EOF
   ```

Future improvements (not required today): autonomous doc-gardening bot, per-worktree launch script with observability hooks.
