# Developer setup and troubleshooting

**Last updated:** 2027-01-01

Use this page with [CONTRIBUTING.md](CONTRIBUTING.md) (hooks, CI, releases), [AGENTS.md](../AGENTS.md) (venv, module layout, agents), and [tests/README.md](../tests/README.md).

## Run from a source checkout

The root [`README.md`](../README.md) launchers (`launch.bat`, `launch.command`)
create a virtual environment when needed, install requirements, and start the
viewer. Both resolve an existing environment in order `.venv` → `venv` → `env`
→ `virtualenv`, and create `.venv` when none exist. For a manual setup:

macOS / Linux (`python3` must resolve to **Python 3.12 or newer**):

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install --upgrade pip
python3 -m pip install -r requirements.txt
python3 run.py
```

Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python run.py
```

`run.py` starts `src/main.py` with the source directory on Python's import
path; from an activated environment, `python src/main.py` (or `python3`) also
works. Python 3.12+ is required (see the wheels note below).

## Common issues

### Incomplete virtual environment (Windows launcher)

`launch.bat` and `launch.command` resolve an existing environment under the project root in order: `.venv`, `venv`, `env`, `virtualenv`. If none exist, create/setup targets `.venv`. Both install and run through the venv interpreter directly (`…/python.exe -m pip` / `…/bin/python -m pip`) instead of relying on `activate` plus bare `pip`/`python`. On Windows setups with multiple Python installs (for example pyenv), the old pattern could leave an empty env folder that looks valid but has no packages.

- **Symptom:** `launch.bat` → **Run** fails with missing `pydicom`, `PySide6`, `numpy`, or `PIL`, or the venv folder exists but `Scripts\python.exe` cannot import the app stack.
- **Fix:** Choose **Reinstall / update requirements** in the launcher menu, or delete the broken env folder and recreate it (`python -m venv .venv`, then `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`).
- **Prevention:** Always use the venv interpreter for installs (`python -m pip install -r requirements.txt` after activation, or let the launcher handle it).

### Compressed DICOM will not decode

The runtime decoder stack is defined in `requirements.in` (locked in `requirements.txt`):

| Handler | Package | Transfer syntaxes |
|---------|---------|-------------------|
| GDCM | `python-gdcm` | JPEG Baseline (`.50`), Extended (`.51`), Lossless (`.57`/`.70`) |
| pylibjpeg + openjpeg | `pylibjpeg`, `pylibjpeg-openjpeg` | JPEG 2000 (`.90`/`.91`) |
| pylibjpeg RLE | `pylibjpeg-rle` | RLE Lossless (`.5`) |
| JPEG-LS | `pyjpegls` | JPEG-LS (`.80`/`.81`) |

`pylibjpeg-libjpeg` (GPL) is **not** part of the supported runtime. Do not install it to work around decode failures.

- **Symptom:** A file loads but shows no image, or appears in the failed-files list with a transfer-syntax message.
- **Check installed handlers:** from the project venv, `PYTHONPATH=src python -c "from core.decoder_capabilities import available_decoder_backends; print(available_decoder_backends('1.2.840.10008.1.2.4.50'))"` should list `GDCM` when classic JPEG support is present (it prints `('GDCM', 'pylibjpeg', 'Pillow')` on a complete install). The `PYTHONPATH=src` prefix is required; without it the import fails with `ModuleNotFoundError: No module named 'core'`. That form is macOS/Linux; on Windows PowerShell use `$env:PYTHONPATH="src"; python -c "..."` and on `cmd.exe` `set PYTHONPATH=src && python -c "..."`.
- **Regression tests:** `python -m pytest tests/test_synthetic_decoder_fixture.py tests/core/test_decoder_capabilities.py -v`
- **Frozen-build smoke:** after PyInstaller, run the executable against the committed synthetic fixtures (see [BUILDING_EXECUTABLES.md](info/BUILDING_EXECUTABLES.md) § Decoder fixture smoke).
- **Deeper context:** [DICOM_SUPPORT_ANALYSIS.md](info/DICOM_SUPPORT_ANALYSIS.md) §3 and [PYLIBJPEG_ALTERNATIVES_AND_DICOM_DECODER_STRATEGY.md](info/PYLIBJPEG_ALTERNATIVES_AND_DICOM_DECODER_STRATEGY.md).

### "Module not found" when running the app or tests

- Install dependencies: `pip install -r requirements.txt` (from project root, venv activated).
- Run from the **project root**, or use absolute paths to `src/main.py`.
- For tests, ensure `PYTHONPATH` includes `src` (see `tests/run_tests.py`).

### Wrong working directory

- **"No such file or directory"** for `src/main.py`: `cd` to the folder that contains `requirements.txt` and `src/`.

### Python version and native wheels (Windows)

- **Python 3.12+** is required for the full `requirements.in` stack because the `numpy` floor requires it. Python 3.12 is the supported CI baseline; on Windows it also has pre-built wheels for packages such as **pyjpegls**.
- If **`pip install` fails building pyjpegls** with *Microsoft Visual C++ 14.0 or greater is required*, switch the venv to **Python 3.12** or install [Visual Studio Build Tools](https://visualstudio.microsoft.com/visual-cpp-build-tools/) with the C++ workload.

### Parallels / network home paths (Windows guests)

- A project clone on a local drive sometimes avoids venv or pip quirks seen with shared-folder paths.

## Requirements files

Each dependency set has two files. The `.in` file is the one you edit: it holds the
floors and comments. The `.txt` file is a hash-pinned lock compiled from it, and it is
what the launchers, CI, frozen builds and `pip-audit` install and scan.

| Edit | Lock | Used for |
|------|------|----------|
| `requirements.in` | `requirements.txt` | Running the app, tests |
| `requirements-dev.in` | `requirements-dev.txt` | Contributor tooling (includes the app set) |
| `requirements-build.in` | `requirements-build.txt` | PyInstaller builds |
| `requirements-docs.in` | `requirements-docs.txt` | Docs build (zensical) and the PyYAML parser for `check_action_pins.py`; compiled with `-c requirements-dev.txt` so versions match the dev lock. Keep its two floors equal to the same lines in `requirements-dev.in`. Install with `pip install --require-hashes -r requirements-docs.txt`. |

After editing a `.in` file, run `python scripts/compile_requirements.py` (add
`--upgrade` to re-resolve to the newest versions) and commit the `.in` and `.txt`
files together. It needs network access and the pinned `uv`, which
`requirements-dev.txt` installs. The lock is universal: one file is valid on Windows,
macOS and Linux for Python 3.12. Never hand-edit a `.txt` lock. CI **Requirements
locks match** (`python scripts/check_requirements_lock.py`) recompiles with the
committed pins kept. It fails on a missing or non-uv lock, a package that is not in the
resolution, a pin outside the `.in` floors, and hash or format drift. It catches an in-range bump of an app pin made only in `requirements.txt`, because the dev, build, and docs recompiles are constrained by the app lock. It does not catch
a version bumped by hand only in the dev, build, or docs lock, because that is still a valid resolution. Do not run `pip-compile` on these files; it resolves for the host platform
only and would drop the other platforms' packages.

After changing a version, run `python scripts/check_version_references.py --fix`. It
updates copies of that version in workflows, code, current-state docs, and the security
tool inventory. Two things need a person: a license row for a new app dependency, and
the inventory version of a PHI tool, which you record after running that tool. The repo
harness check fails while a copy is out of date.

A Dependabot pull request that edits these requirement files is recompiled by
[`.github/workflows/dependabot-recompile-locks.yml`](../.github/workflows/dependabot-recompile-locks.yml).
That workflow pushes the four hashed locks, and the security tool inventory when a
locked tool's version changed, with a GitHub App token, so the
push starts the normal pull request CI. The App needs Contents read and write
on this repository only, and its client ID and private key go in both the
Actions and the Dependabot secrets as `DEPENDABOT_LOCKS_APP_CLIENT_ID` and
`DEPENDABOT_LOCKS_APP_PRIVATE_KEY`. Without them the push does not start the
required checks, and the pull request must be closed and reopened. It uses the scripts
from the pull request base and installs the compiler version pinned by the base
`requirements-dev.in` (never a version selected by the pull request); it passes that
trusted pin through `--uv-version`. Because the privileged job never runs a compiler
selected by the pull request, the workflow refuses to recompile a pull request that
changes the `uv==` pin, and Dependabot ignores `uv`. To bump the compiler, edit the
`uv==` pin in `requirements-dev.in`, run
`python scripts/compile_requirements.py --install-uv`, then
`python scripts/compile_requirements.py`, and commit the `.in` and `.txt` changes
together. CI installs the pin with `python scripts/compile_requirements.py --install-uv`.
Dependabot also ignores routine PySide6 minor and major updates, because 6.12 builds need
macOS 26; the pin comment in `requirements.in` says what to check before raising it. It
can still open patch and security updates. A security update to 6.12 or later fails
`tests/test_dependabot_lock_recompile.py` until someone reviews it: check `minos`
first, as the pin comment in `requirements.in` says. Don't wait for an alert about Qt
itself: PyPI may list no vulnerability for PySide6 when Qt does, so check
[Qt's own list](https://www.qt.io/security-advisories).
[`security/qt-advisories.md`](../security/qt-advisories.md) records the last review.
The recompile workflow runs only for pull requests
that Dependabot opened from a `dependabot/pip/`
branch in this repository, and compiles with `--untrusted-inputs`, which
rejects index, URL, path, and editable lines and refuses to build source
distributions other than those in `SDIST_ONLY`. A new dependency that ships
only an sdist makes that run fail; add it to `SDIST_ONLY` after review.

## Optional contributor tooling

Security scanners and related CLI tools are **not** in `requirements.txt` or `requirements.in`. For parity with CI docs:

```bash
pip install -r requirements-dev.txt
```

Optional dependency audit tool:

```bash
python -m pip install pip-audit
```

TruffleHog v3 (Windows):

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\install-trufflehog-v3.ps1 -AddToUserPath
```

See [SECURITY_TOOLS_CLI_GUIDE.md](SECURITY_TOOLS_CLI_GUIDE.md).

Quick local run (PowerShell):

```powershell
.\scripts\scan-security.ps1 -All -Report
```

Install repo-managed security hooks (recommended, one-time per clone):

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\install-local-git-hooks.ps1
```

macOS/Linux equivalent:

```bash
bash ./scripts/setup-hooks.sh
```

This sets `core.hooksPath` to `.githooks/`, so Git runs the `pre-commit`, `commit-msg`, and `pre-push` hooks directly from the
version-controlled directory. No file copying — edits to `.githooks/` take effect
immediately without re-running the installer.

**Line-count / complexity gate:** `pre-commit` runs
`scripts/git_hook_line_complexity.py --staged` before the PHI / privacy /
Gitleaks gates (so a ratcheted grandfather JSON is scanned in the same commit)
and before ruff. Thresholds: warn above
**600** lines, block above **750** lines, and block lizard cyclomatic complexity
(**CCN**) above **15**. Paths already over threshold are listed in
`scripts/line_complexity_grandfather.json` with their measured size/CCN: staying
at or below that baseline warns only; **growing past the recorded baseline
blocks** (regression). When a staged change **improves** a grandfathered
file/function, the hook **ratchets the cap down** (or removes the entry if it
falls under the block threshold) and `git add`s the JSON into the same commit
so the ceiling cannot climb back up later. Refresh the full baseline with
`python scripts/git_hook_line_complexity.py --all --generate-grandfather`
(requires `lizard` from `requirements-dev.txt`). Use `--all` (worktree) for
visibility; `--staged` reads the Git index (correct for the hook).

### Optional direnv setup

The tracked `.envrc` loads an ignored `.env` file and activates an existing
`.venv` or `venv`. It intentionally performs no package installation or network
access. It watches the compiled `requirements.txt` and `requirements-dev.txt` locks and prints a
short reminder when the active venv has not been explicitly synchronized.

```bash
cp .env.example .env
# Edit only .env and add the local SONAR_TOKEN.
direnv allow
python scripts/sync_dev_environment.py
```

The sync command is the explicit network/install step. It installs
`requirements-dev.txt` only while the stamp does not match, then verifies
the venv before writing a content-hash stamp inside the ignored venv. The
checks audit PySide6/Shiboken RECORD files, compare all installed Qt distribution
versions against the compiled dev lock (including missing, duplicate, and unlocked
packages), and run the PySide6/matplotlib import smoke and `pip check`. The two
known semgrep conflicts are allowlisted; other recognized non-Qt conflicts warn.
Qt conflicts and unexpected `pip check` output or execution errors fail closed.
Captured pip output is not replayed. With a current stamp, explicit sync still
verifies the environment. For a drifted venv, use `pip install -r requirements-dev.txt`
unconditionally or recreate the venv if packages outside the lock remain.
After either requirements file changes, direnv reloads and reminds contributors
to run the command again. A requirements change does **not** require another
`direnv allow`; approval is required only when `.envrc` itself changes.

The `.env`, `.direnv/`, Sonar scanner work/cache directories, and local analysis
records are ignored and blocked from staging even with `git add -f`. Run
`direnv deny` to revoke approval for this checkout. Contributors without direnv
can continue exporting variables and activating the venv manually.

## Local SonarQube Community Build analysis

Before pushing, contributors run analysis against a local SonarQube Community
Build instance; the pre-push hook checks the recorded commit. Other external
analysis uploads are disabled by policy. The
approved SonarQube Cloud scan is the `sonarqube` job in
[`.github/workflows/ci.yml`](../.github/workflows/ci.yml); it uses the
repository `SONAR_TOKEN` secret and root
[`sonar-project.properties`](../sonar-project.properties) to analyze `src/`
after pushes to `main`/`develop`; SonarQube Cloud Automatic Analysis must remain
disabled. That approved scan **also imports the pytest coverage report**: the
`tests` job writes `coverage.xml` (`src/` paths and line numbers only — no PHI)
and hands it to the `sonarqube` job as an internal GitHub Actions artifact,
which the scan reads via `sonar.python.coverage.reportPaths`. PR analysis,
analysis on branches other than `main` and `develop`, and local-data uploads
remain prohibited, and coverage is never sent to Codecov/Coveralls or any
service other than the approved scan.
The local scan is intentionally **not** a Git hook: it can take time, and
`--with-coverage` runs the full pytest suite first.

1. Start the local SonarQube Community Build **server** (Docker) and confirm its
   UI is reachable at `http://localhost:9000` (or set `SONAR_HOST_URL` to another
   loopback URL such as `http://127.0.0.1:9000`). Remote hosts are rejected so
   the local analysis token cannot be sent off-machine. Use the one shared
   server already defined for this machine: Compose project `sonarqube-local`
   in `~/MyCode/MyPySkinDose/compose.sonarqube.yaml` (Postgres, loopback port,
   `unless-stopped`). Do not create a fresh empty database and do not start
   the older stopped H2 containers (`sonarqube`, `dicom-viewer-sonarqube`) in
   its place. Container, volume, backup, and the October 2026 eMudhra
   trust-store note: [`tools/sonarqube/README.md`](../tools/sonarqube/README.md).
2. In its UI, create a user or project analysis token at **User → My Account →
   Security** (skip this if you restored a volume that already has a working
   token). Do not put the token in a tracked file. Copy `.env.example` to
   ignored `.env` and populate `SONAR_TOKEN`. Both the runner and reporter load
   simple `KEY=VALUE` entries from that file automatically; an explicitly
   exported variable takes precedence. With direnv, also run `direnv allow`.
3. Activate this project’s venv and run:

   ```bash
   python scripts/run_local_sonarqube.py
   ```

   PowerShell equivalent:

   ```powershell
   python scripts/run_local_sonarqube.py
   ```

The runner uses an installed `sonar-scanner` when available; otherwise it runs
the official scanner image through Docker. It checks `/api/system/status`, submits
the analysis using [`tools/sonarqube/sonar-project.properties`](../tools/sonarqube/sonar-project.properties),
and records the last successful scanner submission in the ignored
`.sonar-local/last-analysis.json` file. Check that record without contacting the
server with:

```bash
python scripts/run_local_sonarqube.py --status
```

Every local push, including a branch pushed to open or update a pull request,
runs an advisory update check at most once every seven days. It compares a
local image named `sonarqube:community` with the matching public Docker Hub
manifest and compares an installed native `sonar-scanner` with SonarSource's
public latest-release metadata. The live server is the digest-pinned
`sonarqube:26.9.0.129388-community` image from the MyPySkinDose compose file,
so a "newer community tag" result is not an instruction to retag that file.
A newer Community Build tag also does not, by itself, remove the compromised
eMudhra roots (affected through 26.10.0.133078; see
[`tools/sonarqube/README.md`](../tools/sonarqube/README.md)). The check records
only identifiers, versions, and the check time under ignored `.sonar-local/`.
It never pulls, installs, or restarts anything, and it never sends repository
content or the SonarQube token. Run it manually with:

```bash
python scripts/check_local_sonarqube_updates.py
```

To include test coverage, use `python scripts/run_local_sonarqube.py
--with-coverage`; this deliberately runs the full suite first. When the Docker
scanner cannot reach a service published on host `localhost`, the script maps it
to `host.docker.internal`. `SONAR_DOCKER_HOST_URL` may only name that Docker host
gateway; named Docker network services are deliberately unsupported because the
local-only policy must not permit an arbitrary token destination.

After a successful analysis, report priority findings that belong to this
repository's exact component key. The reporter uses the same ignored `.env`
file automatically:

```bash
python scripts/report_local_sonarqube_issues.py --fail-on-findings \
  --expected-revision "$(git rev-parse HEAD)"
```

The reporter queries `componentKeys=dicom-viewer-v3` for three scoped tiers:

| Tier | SonarQube filter | Typical use |
|------|------------------|-------------|
| **BLOCKER** | All BLOCKER issues | Must-fix before release |
| **CRITICAL** | All CRITICAL issues (any type) | High-severity bugs, smells, and vulnerabilities |
| **MAJOR** | All MAJOR issues (any type) | Code-smell backlog triage (`TO_DO.md` tracks deferred MAJOR cleanup) |

It verifies every returned component has the `dicom-viewer-v3` prefix and
rejects a mixed-project response. `--fail-on-findings` exits **1** when any
scoped issue is present (all three tiers).

On success the reporter **archives** a timestamped JSON dump under ignored
`tmp/sonarqube-findings/` (for example
`20260903T230500Z_dicom-viewer-v3_<rev>.json`) and refreshes
`tmp/sonarqube-findings/latest.json`. Retaining findings no longer requires
`--output`; that flag is only for an optional one-off Markdown copy. Each dump
includes schema version, analysis identity, optional Git HEAD, summary counts
(by severity / type / rule), and the same safe issue fields as the Markdown
report (severity, type, rule, path, line). Neither the token nor SonarQube
issue messages are written. Use `--no-dump` to skip the archive, or
`--dump-dir tmp/<subdir>` to choose another folder still under ignored `tmp/`.
Optional `--output tmp/<report>.md` still writes a one-off Markdown copy under
`tmp/`. On PowerShell, pass the `git rev-parse HEAD` result as the
`--expected-revision` value, or omit that optional assertion when only reading
the report.

An analysis-only token can read issues while the analysis-history API returns
HTTP 403. In that case the reporter uses the matching ignored local submission
record and writes a **provisional** archive. Its `analysis.revision` stays null;
`analysis.local_submission_revision` names the submitted commit, and
`analysis.verification_source` is `local_submission_only`. The filename begins
`unverified-` before the abbreviated local revision. `--expected-revision`
compares the local submission in this case, but does not establish that the
server has processed that submission. The console also says `PROVISIONAL`.
Other API failures, missing or unrelated local records, and revision mismatches
still prevent a dump.

For a release or remediation branch, pair the reporter with a fresh analysis of
the same revision (JSON archive is written automatically):

```bash
python scripts/run_local_sonarqube.py --with-coverage
python scripts/report_local_sonarqube_issues.py \
  --expected-revision "$(git rev-parse HEAD)"
```

The pre-commit hook gives a nonblocking reminder when `HEAD` is more than five
commits past the last local scan (or the scan record is missing). The pre-push
hook blocks every proposed ref update whose tip commit does not exactly match
the last scanned revision; deleting a remote ref requires no scan. A push of
multiple refs at different commits requires separate scans and pushes. This
strict gate requires a working local SonarQube service and `SONAR_TOKEN` in the
ignored `.env` for contributors who push. Commit your
changes, run `python scripts/run_local_sonarqube.py --with-coverage`, review
new issues with the reporter above, then push. If another commit is made after
the scan, rerun it. These hook checks read the ignored local scan record and
Git history without contacting SonarQube. The older 14-day age/five-commit
status check remains advisory in pre-push, and is available manually:

```bash
python scripts/run_local_sonarqube.py --check-freshness-days 14
```

### Approximating coverage on new code locally

SonarQube computes **coverage on new code** on the server: it intersects the
uploaded per-line coverage with the lines a git diff marks as new for the
project's New Code period (`previous_version` on SonarQube Cloud). Neither the
scanner nor SonarLint reports that number locally, and the Cloud value only
appears after a `main`/`develop` push. To sanity-check a branch first, generate
a coverage report and run the advisory approximation:

```bash
PYTHONPATH=src pytest tests --cov=src --cov-report=xml:coverage.xml
python scripts/new_code_coverage.py --base main
```

It reports the ratio of covered to coverable `src/` lines that changed versus
the base ref, lists the uncovered new lines, and accepts `--fail-under PCT` for
scripted checks. It reads only `coverage.xml` and git history — it never
contacts SonarQube. The base ref is a stand-in for the New Code period, so the
number approximates, but does not replace, the server's `new_coverage`.

The root [`sonar-project.properties`](../sonar-project.properties) is reserved
for the approved GitHub Actions `main`/`develop` Cloud scan. Do not point the
local runner at it, add another Cloud workflow, or enable Automatic Analysis.
The separate local settings file is passed only by this runner.

**Privacy / logging gate:** the hook scripts themselves invoke **`scripts/git_hook_privacy_checks.py`** on every invocation ([`.githooks/pre-commit`](../.githooks/pre-commit) with `--staged`, [`.githooks/pre-push`](../.githooks/pre-push) with `--all --critical`), before the branch-gated security gate. `scripts/git-hook-security-gate.py` is a separate, later step: it runs `scripts/run_security_scan.py` and only on `main` (`should_scan_pre_commit` / `should_scan_pre_push`), so it does not run on feature branches. It reads the **staged** index for **`src/*.py`**: forbids real **`traceback.print_exc(`** calls (matches inside **`tokenize`** **STRING**/**COMMENT** tokens—e.g. docstrings—are skipped); on **git-added** lines only, applies heuristics for patient tag names in logs, path-like literals in **`logger.*`** calls, raw-exception patterns in **`QMessageBox`**-style calls, and **`logger.*`** with non-literal messages without **`sanitize_message`** / **`sanitize_exception`**. Set **`DICOMVIEWER_PRIVACY_HOOK=warn`** to print findings without blocking. From repo root: `.venv\Scripts\python.exe scripts\git_hook_privacy_checks.py`.

**Static typing gate:** the `pre-push` hook runs `scripts/check_basedpyright_errors.py`, matching the GitHub **Pyright** workflow: **0 basedpyright errors** are required across `src/` and `scripts/`, while the existing warning baseline is reported but does not block pushes.

**Full test suite / coverage:** not run on `pre-push` (too slow for every push).
CI’s `pytest` job runs the full suite with `--cov-fail-under=80` and uploads
`coverage.xml` for the approved Sonar path. Locally, when you want the same
check: `PYTHONPATH=src python -m pytest tests --cov=src --cov-fail-under=80`. Pre-commit
still runs the fast agent smoke harness.

**Parallel execution:** `pytest.ini` sets `-n auto` (pytest-xdist), so local
runs match CI and sharding-order bugs surface before a PR rather than after.
The full suite is ~40s on an 18-core host, ~3m30s on CI’s 4 cores, and ~8m40s
serial. For quick single-test iteration, `-n 0` disables parallelism and runs
in-process: `PYTHONPATH=src python -m pytest -n 0 tests/path/test_x.py`.
Tests must not assume execution order or a shared process — in particular,
never construct a `QCoreApplication` in a test; depend on the session `qapp`
fixture, or every later widget test in that worker will abort. See
[`plans/completed/TEST_SUITE_PARALLELIZATION_PLAN.md`](plans/completed/TEST_SUITE_PARALLELIZATION_PLAN.md).

**Gitleaks:** `pre-commit` scans the **staged index**. `pre-push` and CI privacy
gate both run **full reachable history** via `scripts/check_gitleaks_history.py`
(~1s on this repo). Narrowed push-only scanning remains available with
`--from-pre-push-stdin` / `--since-main` for ad-hoc use. CI also runs TruffleHog
range/tree scans.

The `pre-commit` hook also prunes **`backups/`** when the current branch is
**`main`** or **`WIP`**. **Intent age** is **not** plain filesystem mtime for
**tracked** files (checkouts refresh mtime). **Tracked:** a file is removed if
**more than 10 commits** have occurred since the **latest commit that touched
that path**, **or** if **more than 10 commits** landed on the branch in the last
**3** days **and** that touch’s committer time is **strictly older than 3 days**
(quiet branches use the commit-depth rule only). **Untracked:** newest embedded
**`YYYYMMDD`** and **mtime** (the **older** of the two) must be **strictly older
than 3 days**. See `scripts/git-hook-prune-backups.py` (`--days`, `--max-commits`,
optional `--velocity-commits`). **Shallow clones** may skew Git counts and times.
The hook then runs **`git add -u -- backups`** so tracked deletions are staged
for the same commit. Other branches are unchanged. Failures are non-fatal.
Preview: `python scripts/git-hook-prune-backups.py --days 3 --max-commits 10 --dry-run`
(repo root, venv on).
