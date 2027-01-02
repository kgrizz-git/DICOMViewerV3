# Developer documentation index

**Last updated:** 2026-12-07

This folder is for **contributors, maintainers, and release engineering**. End-user guides live under **`user-docs/`** (start at [`USER_GUIDE.md`](../user-docs/USER_GUIDE.md)); repository orientation for everyone is in the root **[`README.md`](../README.md)**.

For docs that already have a `**Last updated:**` line, update the date when an edit changes policy, workflow, user-facing behavior, or canonical guidance. Do not bump dates for typo-only edits. Completed plans, one-off investigations, changelogs, and dated maintenance-log entries usually do not need separate date churn.

## Setup and workflow

| Document | Purpose |
|----------|---------|
| [`DEVELOPER_SETUP.md`](DEVELOPER_SETUP.md) | Environment setup, hooks, troubleshooting installs; links local SonarQube persistence at [`../tools/sonarqube/README.md`](../tools/sonarqube/README.md) |
| [`CONTRIBUTING.md`](CONTRIBUTING.md) | Human contributor playbook: hooks, CI, releases, pylinac bumps, licenses |
| [`CODE_DOCUMENTATION.md`](CODE_DOCUMENTATION.md) | Where major UI modules, dialogs, and bundled help files live |
| [`../AGENTS.md`](../AGENTS.md) | AI agents: venv, privacy rules, run/test commands (short table of contents) |
| [`../ARCHITECTURE.md`](../ARCHITECTURE.md) | Domains, dependency rules, where to change code |
| [`SOURCE_LAYOUT.md`](SOURCE_LAYOUT.md) | Full `src/` tree, controllers, signal wiring |
| [`HARNESS.md`](HARNESS.md) | Agent harness layers, scripts, CI, smoke workflow |
| [`../src/utils/debug_flags.py`](../src/utils/debug_flags.py) | Central `DEBUG_*` toggles for console diagnostics (default off; CI enforces off before merge) |

## Releases and versioning

| Document | Purpose |
|----------|---------|
| [`RELEASING.md`](RELEASING.md) | Version bump, changelog, tags, in-app doc URL notes |
| [`RELEASE_CHECKLIST.md`](RELEASE_CHECKLIST.md) | Per-release gate list; links to `RELEASING.md` for commands |
| [`RELEASE_NOTES_TEMPLATE.md`](RELEASE_NOTES_TEMPLATE.md) | GitHub Release body template (highlights, changes, install, license) |
| [`info/SEMANTIC_VERSIONING_GUIDE.md`](info/SEMANTIC_VERSIONING_GUIDE.md) | SemVer rules for this project |
| [`info/BUILDING_EXECUTABLES.md`](info/BUILDING_EXECUTABLES.md) | Frozen builds, PyInstaller, artifacts |
| [`info/RELEASE_DISTRIBUTION_AND_STORE_RESEARCH.md`](info/RELEASE_DISTRIBUTION_AND_STORE_RESEARCH.md) | Distribution/signing research (2026-12-04): SmartScreen/Smart App Control, Store MSIX, macOS notarization |

## Security and compliance

| Document | Purpose |
|----------|---------|
| [`SECURITY_HARDENING_GUIDE.md`](SECURITY_HARDENING_GUIDE.md) | Security posture and hardening |
| [`SECURITY_TOOLS_CLI_GUIDE.md`](SECURITY_TOOLS_CLI_GUIDE.md) | Local scanners (semgrep, TruffleHog, etc.) |
| [`PHI_PII_REPOSITORY_GUARDRAILS.md`](PHI_PII_REPOSITORY_GUARDRAILS.md) | Blocking PHI/PII, artifact, output, and local-tool policy |
| [`plans/supporting/DEIDENTIFICATION_COMPLIANCE_REASSESSMENT_PLAN.md`](plans/supporting/DEIDENTIFICATION_COMPLIANCE_REASSESSMENT_PLAN.md) | Living DICOM de-identification requirements, evidence, claim audit, and remediation plan |
| [`../security/security-tool-inventory.json`](../security/security-tool-inventory.json) | Canonical security/privacy tool, model, control, version, network, and enforcement inventory |
| [`REPOSITORY_RECREATION_PRIVACY_RUNBOOK.md`](REPOSITORY_RECREATION_PRIVACY_RUNBOOK.md) | Prepared clean-history private-repository replacement procedure |
| [`info/BUNDLED_PACKAGES_AND_FONTS_LICENSES.md`](info/BUNDLED_PACKAGES_AND_FONTS_LICENSES.md) | Dependency and font license inventory |
| [`info/PYLIBJPEG_ALTERNATIVES_AND_DICOM_DECODER_STRATEGY.md`](info/PYLIBJPEG_ALTERNATIVES_AND_DICOM_DECODER_STRATEGY.md) | Selected `python-gdcm` decoder strategy and transfer-syntax coverage |

## Plans and tracking

| Location | Purpose |
|----------|---------|
| [`plans/`](plans/) | Active, supporting, and archived implementation plans |
| [`plans/DOCUMENTATION_WORKFLOW_AND_FRESHNESS_PLAN.md`](plans/DOCUMENTATION_WORKFLOW_AND_FRESHNESS_PLAN.md) | Documentation freshness workflow, assessment cadence, and platform-evaluation gate |
| [`plans/completed/USER_DOCS_PLATFORM_AND_SYNC_HARNESS_PLAN.md`](plans/completed/USER_DOCS_PLATFORM_AND_SYNC_HARNESS_PLAN.md) | User-docs publisher path: Material layout PoC (not for adopt), Zensical preferred pilot, docs-impact harness, self-contain links, platform decision |
| [`plans/completed/OSV_DEPENDENCY_TRIAGE_AND_LOCKS_PLAN.md`](plans/completed/OSV_DEPENDENCY_TRIAGE_AND_LOCKS_PLAN.md) | OSV triage: hashed universal uv locks, Pillow 13 and the PHI-lane exception, advisory osv-scanner job |
| [`plans/supporting/`](plans/supporting/) | Ongoing dependency/reference plans that still support open backlog work |
| [`plans/completed/`](plans/completed/) | Completed implementation plan records; move finished plans here when closing their backlog items |
| [`TO_DO.md`](TO_DO.md) | Active product and engineering backlog |
| [`MAINTENANCE_LOG.md`](MAINTENANCE_LOG.md) | Developer-maintenance history: CI, harness, static analysis, dependency verification, repo hygiene |
| [`implementation-plans.md`](plans/completed/implementation-plans.md) | Plan index / rollup (if maintained) |

## Reference and research (`info/`)

Deep dives on pylinac, DICOM behavior, GitHub Actions billing, fusion, SR, etc.: see **[`info/`](info/)** and follow filenames by topic.

| Topic | Doc |
|-------|-----|
| GSPS, KO, Secondary Capture (read/export/app status) | [`info/DICOM_GSPS_KO_SECONDARY_CAPTURE.md`](info/DICOM_GSPS_KO_SECONDARY_CAPTURE.md) |
| Cine export quality: file size and noise by setting | [`info/CINE_EXPORT_QUALITY_MEASUREMENTS.md`](info/CINE_EXPORT_QUALITY_MEASUREMENTS.md) |
| KO/PR objects and embedded overlays | [`info/KO_PR_OVERLAYS_EXPLANATION.md`](info/KO_PR_OVERLAYS_EXPLANATION.md) |
| Competitive feature gaps (vs RadiAnt, Horos, OHIF, etc.) | [`COMPETITIVE_FEATURE_BACKLOG.md`](COMPETITIVE_FEATURE_BACKLOG.md) (backlog) · [`info/DICOM_VIEWER_COMPETITIVE_FEATURE_GAP_ANALYSIS.md`](info/DICOM_VIEWER_COMPETITIVE_FEATURE_GAP_ANALYSIS.md) (analysis) |
| Optional local PII/PHI models, scanners, and Presidio integration | [`info/LOCAL_PHI_PII_DETECTION_MODEL_OPTIONS.md`](info/LOCAL_PHI_PII_DETECTION_MODEL_OPTIONS.md) |
| ACR phantom QA metrics vs pylinac gaps (CT/MRI, SNR, deferred resolution) | [`info/ACR_PHANTOM_QA_METRICS_AND_PYLINAC_GAPS.md`](info/ACR_PHANTOM_QA_METRICS_AND_PYLINAC_GAPS.md) |

## Assessments and templates

| Location | Purpose |
|----------|---------|
| [`doc-assessments/`](doc-assessments/) | Timestamped documentation assessments |
| [`DOCUMENTATION_INVENTORY.md`](DOCUMENTATION_INVENTORY.md) | Current canonical documentation surfaces, mirrors, update triggers, and review evidence |
| [`DOCUMENTATION_TRIAGE.md`](DOCUMENTATION_TRIAGE.md) | Current documentation-gap decisions and bounded follow-ups |
| [`ux-assessments/`](ux-assessments/) | UX assessments and design investigations (e.g. [tag-tree visual hierarchy investigation](ux-assessments/tag-tree-visual-hierarchy-investigation-2026-08-16.md); hub: [TAG_TREE_VISUAL_HIERARCHY_PLAN.md](plans/supporting/TAG_TREE_VISUAL_HIERARCHY_PLAN.md)) |
| [`templates-generalized/`](templates-generalized/) | Reusable templates (assessments, plans) |
| [`refactor-assessments/`](refactor-assessments/) | Refactor-focused assessments |

## Quality checks (documentation)

| Script / workflow | Purpose |
|-------------------|---------|
| [`../scripts/check_user_docs_links.py`](../scripts/check_user_docs_links.py) | Validates relative links in `user-docs/*.md` and `dev-docs/README.md` |
| [`../scripts/check_doc_feature_coverage.py`](../scripts/check_doc_feature_coverage.py) | Report-only: maps `QAction` labels to `user-docs/` mentions and lists candidate gaps for [`DOCUMENTATION_TRIAGE.md`](DOCUMENTATION_TRIAGE.md) |
| [`../scripts/check_docs_impact.py`](../scripts/check_docs_impact.py) | Advisory: UI/help-sensitive diffs without `user-docs/` / help / `CHANGELOG.md` or a `docs-impact: not needed — <reason>` waiver (CI non-blocking; optional `--strict`) |
| [`../scripts/check_documentation_freshness.py`](../scripts/check_documentation_freshness.py) | Advisory: inventory/triage consistency and assessment age |
| [`../scripts/check_repo_harness.py`](../scripts/check_repo_harness.py) | Harness files, slim `AGENTS.md`, `TO_DO.md` freshness, plan paths, harness doc links |
| [`../scripts/check_architecture_boundaries.py`](../scripts/check_architecture_boundaries.py) | AST import-boundary guard against new high-risk layer violations (`architecture_boundary_baseline.txt` tracks current legacy edges) |
| [`../scripts/agent_smoke_harness.py`](../scripts/agent_smoke_harness.py) | Imports, version, committed DICOM fixture; optional `--qt-smoke` |
| [`.github/workflows/ci.yml`](../.github/workflows/ci.yml) | CI: user-docs links + Zensical strict build, harness docs, architecture boundaries, and agent smoke on `main` / `develop` |
| `mkdocs serve` / `mkdocs build` (reference); `zensical serve` / `zensical build --strict` (dev deps) | Phase A Material layout pilot only — **not for adoption** (EOL ~2026-11); Zensical adopted (Phase C2; published/bundled site gated on slice 2a). See [`plans/completed/USER_DOCS_PLATFORM_AND_SYNC_HARNESS_PLAN.md`](plans/completed/USER_DOCS_PLATFORM_AND_SYNC_HARNESS_PLAN.md); `site/` gitignored |

## Agent smoke verification

| Document | Purpose |
|----------|---------|
| [`orchestration/AGENT_SMOKE.md`](orchestration/AGENT_SMOKE.md) | Manual UI smoke checklist for agents |
