# Security Tools CLI Guide

**Local Security Scanning in Development**

This guide shows how to run security scanners locally. Most Python tools use the project venv; Semgrep uses an isolated uv tool environment. GitHub Actions installs Semgrep in its own job.

The canonical machine-readable inventory is
[`security/security-tool-inventory.json`](../security/security-tool-inventory.json).
It records every intentionally used security/privacy/analysis tool and model,
its tested version, installation scope, network policy, enforcement mode, and
entrypoints. After adding or upgrading a tool, update the inventory and run:

```bash
python scripts/check_security_tool_inventory.py
```

---

## Installation

These tools are **not** in the main `requirements.txt` (that file is for running the app and tests).

### Step 1: Install Python-based dev scanners

```bash
pip install -r requirements-dev.txt
```

This installs `requirements.txt` plus **detect-secrets** and the other development tools. Install Semgrep separately so its pinned transitive dependencies do not enter the application dependency audit:

```bash
uv tool install 'semgrep==1.178.0'
```

For a one-off scan without a persistent tool installation, use `uvx --from 'semgrep==<version>' semgrep`, with the version from the command above, in place of `semgrep` in the examples below. This explicit form also avoids an older `semgrep` executable left in an activated venv. The repository scan wrapper uses the same pinned version through `uvx` and requires it on `PATH`.

PhiScan and Microsoft Presidio run in a separate environment because Presidio's
NumPy constraint conflicts with the application's NumPy requirement; see
[`requirements-phi-tools.txt`](../requirements-phi-tools.txt).

Install dependency CVE scanner (`pip-audit`) in the same venv:

```bash
python -m pip install pip-audit
```

### Step 2: Install TruffleHog v3 binary (recommended; aligns with CI)

From project root:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\install-trufflehog-v3.ps1 -AddToUserPath
```

Optional version pin:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\install-trufflehog-v3.ps1 -Version v3.94.0 -AddToUserPath
```

### Step 3: Verify versions

```bash
uvx semgrep --version  # needs Step 1; otherwise uvx fetches the latest release
trufflehog --version
detect-secrets --version
```

Example versions (your venv may differ slightly):

```
semgrep         1.178.x  (Python SAST scanner; isolated uv environment)
trufflehog      3.94.x   (Secrets scanner; official TruffleHog binary line)
detect-secrets  1.5.x    (Secrets detector)
```

**Activation (PowerShell) for Python tools:**

```powershell
.\.venv\Scripts\Activate.ps1
```

---

## Tool Overview

| Tool | Purpose | Speed | Detection | Use Case |
|------|---------|-------|-----------|----------|
| **semgrep** | Security rules SAST | Fast | Logic bugs, unsafe patterns | Pre-commit scanning |
| **truffleHog** | Credential/secret scanning | Medium | Potential secret patterns, offline | Find possible credentials without provider verification |
| **detect-secrets** | Secret patterns | Fast | Low-confidence patterns | Find potential secrets |

---

## 1. Semgrep (Rule-Based SAST)

Disable metrics/telemetry for every invocation. The tracked wrapper and CI job
also pass the explicit `--metrics=off` flag:

```bash
export SEMGREP_SEND_METRICS=off
```

### Basic Usage

**Scan the entire src/ directory:**
```bash
semgrep --config=p/security-audit src/
```

**Scan with multiple rulesets (security + OWASP):**
```bash
semgrep --config=p/security-audit --config=p/owasp-top-ten src/
```

**Scan a single file:**
```bash
semgrep --config=p/security-audit src/core/dicom_loader.py
```

**Output formats:**

```bash
# JSON (for CI/CD and parsing)
semgrep --config=p/security-audit --json src/ > /tmp/semgrep-results.json

# SARIF (GitHub Security tab format)
semgrep --config=p/security-audit --sarif src/ > /tmp/semgrep-results.sarif

# GitHub format (for PR comments)
semgrep --config=p/security-audit --github-json src/ > /tmp/semgrep-github.json
```

### What It Detects

Semgrep with `p/security-audit` ruleset finds:
- SQL injection vulnerabilities
- Command injection (`subprocess.run` misuse)
- Insecure deserialization (`pickle`, `yaml.load`)
- Weak cryptography
- Hardcoded credentials
- Debug code left in production
- Path traversal vulnerabilities
- Unsafe object deserialization

### Example: Find all subprocess calls

```bash
semgrep --config=p/owasp-top-ten --include="*.py" --pattern="subprocess.*" src/
```

### Python-Specific Rules

```bash
# Python security audit
semgrep --config=p/python src/

# Python with OWASP Top 10
semgrep --config=p/python --config=p/owasp-top-ten src/
```

---

## 2. TruffleHog v3 (Advanced Secrets Scanning)

TruffleHog v3 finds possible credentials by scanning git history and files.
Always use `--no-verification`: suspected credentials must never be submitted
to provider APIs to determine whether they are valid.

### Basic Usage

**Scan filesystem (current directory):**
```bash
trufflehog filesystem . --fail --no-update --no-verification
```

**Scan a specific file:**
```bash
trufflehog filesystem src/utils/config_manager.py --no-update --no-verification
```

**Scan git history (current repo):**
```bash
trufflehog git file://. --no-update --no-verification
```

### Output Options

```bash
# JSON output
trufflehog filesystem . --json --no-update --no-verification

# Human-readable table
trufflehog filesystem . --debug --no-update --no-verification
```

### What It Detects

- AWS credentials (AKIA... patterns)
- Private keys (RSA, Ed25519, etc.)
- API keys and tokens (GitHub, Slack, etc.)
- Database connection strings
- OAuth tokens
- Potential secrets without contacting the associated service

### Common Filters

```bash
# Exclude directories
trufflehog filesystem . --fail \
  --exclude-paths=".git" \
  --exclude-paths="venv" \
  --exclude-paths="build"

# Only specific entropers (entropy-based detection)
trufflehog filesystem . --detectors=Slack,GitHub,AWS
```

---

## 3. Detect-Secrets (Pattern-Based Secrets)

Detect-secrets finds potential secrets using regex patterns. Lower confidence than truffleHog but faster.

### Basic Usage

**Scan the entire project:**
```bash
detect-secrets scan src/ --baseline .secrets.baseline
```

**Scan a single file:**
```bash
detect-secrets scan src/utils/config_manager.py
```

**Initialize a baseline (for CI/CD):**
```bash
# Create baseline - ignore known false positives
detect-secrets scan --all-files --force-use-all-plugins 2>/dev/null > .secrets.baseline

# Audit baseline (mark as valid if false positive)
detect-secrets audit .secrets.baseline
```

### Verify Against Baseline

```bash
# Fail if new secrets found (relative to baseline)
detect-secrets scan --baseline .secrets.baseline src/ && echo "✓ No new secrets"
```

### What It Detects

- AWS keys, private keys
- BasicAuth credentials
- JWT tokens
- Crypto keys
- Slack tokens
- Asymmetric keys
- PEM formatted secrets
- Artifactory credentials

### Output Formats

```bash
# JSON (default)
detect-secrets scan src/ --json

# Pretty print
detect-secrets scan src/ --only-json
```

---

## Quick Start Workflow

### Before Each Commit

```bash
# 1. Activate venv
.\.venv\Scripts\Activate.ps1

# 2. Run semgrep (fast)
semgrep --config=p/security-audit src/ || echo "⚠ Review semgrep findings"

# 3. Check for secrets (fast)
detect-secrets scan src/ && echo "✓ No secrets detected"

# 4. If you want thorough verification:
trufflehog filesystem . --fail --no-update --no-verification && echo "✓ No potential secrets"
```

### Combine All Checks (One Command)

```powershell
# Wrapper script (recommended)
.\scripts\scan-security.ps1 -All -Report
```

Equivalent direct Python command:

```powershell
.\.venv\Scripts\python.exe .\scripts\run_security_scan.py --all --report
```

Fast check matching the **pre-commit** hook (staged files only; run from repo root with a staged index):

```powershell
.\.venv\Scripts\python.exe .\scripts\run_security_scan.py --pre-commit --report
```

Privacy/output checks on staged covered files (default is `--staged`):

```powershell
.\.venv\Scripts\python.exe .\scripts\git_hook_privacy_checks.py --staged
.\.venv\Scripts\python.exe .\scripts\git_hook_privacy_checks.py --all
.\.venv\Scripts\python.exe .\scripts\git_hook_privacy_checks.py --all --critical
```

Staged mode blocks all newly added categories. Full `--all` reports legacy
print/debug migration debt; `--all --critical` is the blocking pre-push/CI
lane for raw exception, traceback, dialog, logger, stream, and parser failures.

The privacy hook deliberately performs local syntactic checks. It is not a
sound Python alias, scope, interprocedural, or data-flow analyzer. Runtime
fail-closed validation/redaction at the final output and protected-storage
boundaries is authoritative. Use Semgrep or local-only Hounddog as advisory
second opinions for indirect flows; do not treat a clean static result as a
proof that runtime values contain no PHI/PII.

Set **`DICOMVIEWER_PRIVACY_HOOK=warn`** to print violations without failing the hook (useful when tuning new code against heuristics).

Isolated local privacy review tools:

```powershell
.\.phi-tools\Scripts\python.exe .\scripts\privacy_tool_review.py hounddog
.\.phi-tools\Scripts\python.exe .\scripts\privacy_tool_review.py phiscan
.\.phi-tools\Scripts\python.exe .\scripts\privacy_tool_review.py media PATH
.\.phi-tools\Scripts\python.exe .\scripts\privacy_tool_review.py dicom PATH
```

macOS/Linux setup (network is allowed for this installation phase only):

```bash
python3 -m venv .phi-tools
.phi-tools/bin/python -m pip install -r requirements-phi-tools.txt
brew install tesseract exiftool  # macOS; use the OS package manager elsewhere
EASYOCR_MODULE_PATH="$PWD/.phi-tools/easyocr" \
  .phi-tools/bin/python -c 'import easyocr; easyocr.Reader(["en"], gpu=False)'
```

The pinned spaCy model is installed by `requirements-phi-tools.txt`. EasyOCR
weights are kept below the ignored/protected `.phi-tools/` root. The DICOM
wrapper refuses to start if those weights are absent, preventing an ordinary
scan from silently becoming a model-download operation.

The wrapper emits only counts/categories and exits `0` clean, `1` findings,
`2` error, or `3` skip. Hounddog must remain local, `--no-git`, no-account, and
advisory. Media/DICOM results require human review before repository admission.

Hounddog is a standalone executable on `PATH`, not a Python package. The wrapper
runs only the version in `security/security-tool-inventory.json` (`tested_version`).
With any other version it scans nothing, reports `reason=version-mismatch`, and
says which release to install; it never installs one. Download the asset for your
platform from the [release page](https://github.com/hounddogai/hounddog/releases),
compare it with `SHA256SUMS`, and put it on `PATH` as `hounddog`. The wrapper
passes `--local` and `--no-error-reports`, turns off self-updates, and keeps
Hounddog's results database in the temporary workspace so it is deleted too.

Hounddog is optional and no hook runs it. Run it before a release, and after
changing logging, exports, redaction, or how patient fields are handled.

It reports only flows that are not in `security/hounddog-baseline.json`, each as
`file:line data-type -> destination`, without code or values. Read the code at
each new flow. Fix it if it is a leak. If it is harmless, record the current
flows as reviewed and commit the file:

```bash
python scripts/privacy_tool_review.py hounddog --update-baseline
```

The baseline holds one fingerprint per flow, so moving code does not change it,
but a new log line does, even in the same function. The first baseline has 51
flows. All carry the local username from the redactor in
`src/utils/privacy/redaction.py`, which reads it in order to remove it. New log
lines that use the redactor can appear as new flows for the same reason.

### Enforce scans for `main` via Git hooks

Keep `.githooks/` **tracked in git** (do not gitignore it) so everyone gets the same hook logic.

Install local hooks from this repo:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\install-local-git-hooks.ps1
```

macOS/Linux install:

```bash
bash ./scripts/setup-hooks.sh
```

Behavior:

- `pre-commit` (**all branches**): runs **`scripts/git_hook_privacy_checks.py`** first over its staged covered paths. It blocks directly recognizable unsafe output, raw exception/traceback use, sensitive fields, structural-event schema misuse/fabrication, and parse failures. The check is intentionally syntactic; indirect alias/data-flow review is advisory. Set **`DICOMVIEWER_PRIVACY_HOOK=warn`** to log issues without blocking while tuning a rule.
- `pre-commit` (**all branches**): the artifact gate also prevents force-added
  content in protected local-data roots and rejects removal of the exact
  privacy-critical `.gitignore` rules. After the blocking artifact, privacy,
  and secret gates pass, `run_conditional_privacy_reviews.py` invokes only the
  advisory tools warranted by exact staged blobs (restricted PhiScan data,
  raster OCR/metadata/Presidio, or DICOM review). Optional-tool `FINDINGS`,
  `ERROR`, and `SKIP` states are visible but do not override or weaken the
  blocking admission policy.
- `commit-msg` (**all branches**): runs **`scripts/git_hook_commit_message_privacy.py`** and blocks machine-specific paths, local account/hostname terms, RFC1918/ULA addresses, internal PACS/DICOM endpoints, and patient/study identifiers. Its output reports only rule categories and line numbers, never the matched text.
- `pre-commit` (branch **`main`**): after the privacy script, runs a **light** security check — debug flags plus **detect-secrets** on **staged** files only (`scripts/run_security_scan.py --pre-commit`). Skips Semgrep, TruffleHog, and pip-audit for speed. To run the **full** suite on every commit instead, set environment variable **`DICOMVIEWER_PRECOMMIT_FULL_SECURITY_SCAN=1`** (e.g. in your shell profile) before committing. **`run_security_scan.py`** exits with a **non-zero** status when any configured check fails (so the hook can block).
- `pre-commit`: prunes `backups/` on **`main`** / **`WIP`** — **`scripts/git-hook-prune-backups.py --days 3 --max-commits 10`**: **tracked** files are removed if **more than 10 commits** since the last commit that touched the path **or** (when **more than 10** commits landed in the last **3** days) the touch is **strictly older than 3 days**; **untracked** files use embedded **`YYYYMMDD`** and **mtime** (the **older** of the two), removed when **strictly older than 3 days**. Then **`git add -u -- backups`** stages tracked removals (other branches: no prune). Shallow clones may skew Git counts; prune / staging errors are **non-fatal**.
- `pre-commit`: advises when the local SonarQube scan is more than five commits
  behind `HEAD` (or the record is missing or cannot be compared).
- `pre-push`: validates proposed refs and commit emails. Every author, committer,
  and `Co-authored-by` address must be a GitHub noreply address or an exact
  entry in `BOT_EMAILS` (`scripts/git_hook_pre_push_privacy.py`). The hook checks
  the commits being pushed; CI ("Detect Secrets") checks the full history of each
  pull request head and of `main`. The hook then blocks ref tips that do not match
  the last local SonarQube scan revision, before the longer PHI, privacy,
  Gitleaks, basedpyright, and complexity gates. If the proposed
  update targets `refs/heads/main`, it then runs the full offline/local scanner
  suite (`run_security_scan.py --all`). Only after those gates pass, it checks
  the ignored local SonarQube timestamp and prints an additional non-blocking
  age/cadence reminder. Scan the final commit before pushing; see
  [DEVELOPER_SETUP.md](DEVELOPER_SETUP.md).

---

## Integration with Git Hooks

You can run security scans as part of pre-commit hooks. Example:

**`.git/hooks/pre-commit` enhancement (optional):**

```bash
#!/bin/bash
# ... existing debug flags check ...

echo "Running security scans..."

# Semgrep
semgrep --config=p/python src/ --quiet || {
    echo "❌ Semgrep found security issues"
    exit 1
}

# Detect-secrets
detect-secrets scan src/ --baseline .secrets.baseline || {
    echo "❌ Potential secrets detected"
    exit 1
}

echo "✓ Security checks passed"
exit 0
```

---

## Interpreting Results

### Semgrep Findings

**High severity findings that should block commit:**
- SQL Injection
- Command Injection
- Hardcoded credentials
- Insecure deserialization

**Medium findings to review:**
- Use of print() for debugging
- Weak cryptography
- Path traversal risks

**Low findings (informational):**
- Debug code patterns
- Code quality suggestions

### TruffleHog Findings

**Verified secrets = MUST FIX:**
- Output shows "Verified: YES"
- Rotate the credential immediately
- Update `.gitignore`

**Unverified findings:**
- May be false positives
- Review manually before rotating

### Detect-Secrets Findings

**Common false positives:**
- Base64-encoded data
- Test fixtures
- Mock API keys

**Handle:**
```bash
# Mark as false positive
detect-secrets audit .secrets.baseline
# Select findings to mark as ok
# Press 'y' to mark as OK, 'n' to reject
```

---

## Troubleshooting

### Semgrep not found

```bash
# The scanner runs outside the project venv. Install it as in Step 1, then:
uvx semgrep --version
uvx semgrep --metrics=off --config=p/security-audit src/
```

### TruffleHog takes too long

```bash
# Scan only current working tree (not history)
trufflehog filesystem . --no-git-history --fail

# Exclude large directories
trufflehog filesystem . --exclude-paths="build" --exclude-paths="dist"
```

### Detect-secrets baseline issues

```bash
# Recreate baseline
rm .secrets.baseline
detect-secrets scan --all-files --force-use-all-plugins > .secrets.baseline 2>/dev/null
```

---

## GitHub Actions Integration

The same tools run automatically in CI:

- **Semgrep:** `.github/workflows/ci.yml` (the `semgrep` job)
- **Secrets detection:** `.github/workflows/privacy-gates.yml` (uses TruffleHog + detect-secrets)

**Local vs CI:**
- Local: Run before committing (fast feedback)
- CI: Runs on every push/PR (final verification)

---

## Dependabot Alert Export (Local)

After installing/authenticating GitHub CLI, you can export Dependabot alerts to local files:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\export-dependabot-alerts.ps1
```

Optional parameters:

```powershell
# Explicit repository and state
powershell -ExecutionPolicy Bypass -File .\scripts\export-dependabot-alerts.ps1 `
  -Repo "kgrizz-git/DICOMViewerV3" `
  -State open `
  -OutputJson "dev-docs/security/dependabot-open.json" `
  -OutputCsv "dev-docs/security/dependabot-open.csv"
```

Notes:
- Requires `gh auth login` first.
- Uses GitHub REST endpoint `/repos/{owner}/{repo}/dependabot/alerts` with `gh api --paginate` (this API does not accept `?page=` pagination).
- Exports normalized CSV columns for easier triage/spreadsheet use.
- Output filenames matching `dev-docs/security/dependabot-*.json` / `dependabot-*.csv` are listed in `.gitignore` so snapshots stay local. If you ever committed them before adding ignore rules, stop tracking them once (files stay on disk), e.g. PowerShell: `Get-ChildItem dev-docs/security/dependabot-*.json, dev-docs/security/dependabot-*.csv | ForEach-Object { git rm --cached -- $_.FullName }`.

---

## Recommended Pre-Commit Checklist

Before `git commit`:

- [ ] `semgrep --config=p/security-audit src/ --quiet` (no output = passed)
- [ ] `detect-secrets scan src/` (no findings = passed)
- [ ] Debug flags all False in `src/utils/debug_flags.py`
- [ ] No patient PII in log output
- [ ] tests pass: `python -m pytest tests/ -v`

---

## Weekly Full Scan

Run this weekly to catch issues before they reach CI:

```bash
$tools = @{
    "Semgrep (security-audit)" = "semgrep --config=p/security-audit --config=p/owasp-top-ten --json src/"
    "Semgrep (secrets)" = "semgrep --config=p/secrets --json src/"
    "Detect-secrets" = "detect-secrets scan src/ --baseline .secrets.baseline --json"
    "TruffleHog (offline)" = "trufflehog filesystem . --no-update --no-verification --json"
}

foreach ($tool in $tools.GetEnumerator()) {
    Write-Host "`n=== $($tool.Name) ===" -ForegroundColor Cyan
    Invoke-Expression $tool.Value | Out-Null
    echo "✓ Completed"
}
```

---

## Reference: Rulesets

**Available Semgrep rulesets:**

- `p/security-audit` - General security audit
- `p/owasp-top-ten` - OWASP Top 10 vulnerabilities
- `p/python` - Python-specific security issues
- `p/secrets` - Hardcoded secrets patterns
- `p/cwe-top-25` - CWE Top 25 issues

**Combine multiple:**
```bash
semgrep \
  --config=p/security-audit \
  --config=p/owasp-top-ten \
  --config=p/python \
  --config=p/secrets \
  src/
```

---

## Performance Tips

**Fastest (dev machine):**
```bash
semgrep --config=p/python src/ --quiet  # ~5 sec
```

**Thorough (pre-push):**
```bash
semgrep --config=p/security-audit --config=p/owasp-top-ten src/  # ~10 sec
```

**Full (before release):**
```bash
semgrep --config=p/security-audit --config=p/secrets --config=p/python --config=p/owasp-top-ten src/
detect-secrets scan src/ --baseline .secrets.baseline
trufflehog filesystem . --no-update --no-verification
```

---

**Document Version:** 1.0  
**Created:** 2026-03-22  
**Last Updated:** 2027-01-02
