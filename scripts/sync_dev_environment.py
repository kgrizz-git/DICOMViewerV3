#!/usr/bin/env python3
"""Explicitly sync the project dev venv, or check its requirements stamp.

Direnv calls ``--check`` only. That mode is local, fast, and network-free.
Running without ``--check`` is an explicit request to install
``requirements-dev.txt`` and record the exact tracked requirements hash.

Before the script reports success (exit 0) or writes the sync stamp, it
verifies the venv: a RECORD-vs-disk audit of the ``pyside6*``/``shiboken6*``
dist-info RECORD files, exact Qt distribution versions against the dev lock, an import smoke (``PySide6`` plus the matplotlib
QtAgg backend canvas import), and ``pip check`` (PySide6-related conflicts
fail; the two known semgrep/click and semgrep/tomli mismatches are
allowlisted; other recognized non-PySide6 conflicts warn, and unexpected
check failures stop sync). ``--check`` remains a
local, fast, network-free stamp-only check.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import re
import subprocess
import sys
from importlib import metadata
from pathlib import Path, PurePosixPath

try:
    from scripts.privacy_console import print_redacted
except ModuleNotFoundError:
    from privacy_console import print_redacted

# The compiled, hash-pinned locks: they are what actually gets installed. The
# .in floors need no separate entry, because any floor change must be
# recompiled into these files (CI "Requirements locks match" enforces that).
REQUIREMENT_FILES = ("requirements.txt", "requirements-dev.txt")
STAMP_NAME = ".requirements-dev.sha256"

# dist-info directory name prefixes whose RECORD files are audited.
RECORD_DIST_INFO_PREFIXES = ("pyside6", "shiboken6")
_REQUIRED_QT_PACKAGES = {"pyside6", "pyside6-addons", "pyside6-essentials", "shiboken6"}
_LOCK_PIN = re.compile(r"^([a-zA-Z0-9_.-]+)==([a-zA-Z0-9.!+_-]+)(?:\s|;|$)")
_PACKAGE = r"[a-zA-Z0-9_.-]+"
_VERSION = r"[a-zA-Z0-9.!+_-]+"
_PIP_MISSING = re.compile(
    rf"{_PACKAGE} {_VERSION} requires {_PACKAGE}, which is not installed\."
)
_PIP_CONFLICT = re.compile(
    rf"{_PACKAGE} {_VERSION} has requirement .+, but you have {_PACKAGE} {_VERSION}\."
)
_PIP_CHECK_FAILED = "pip check could not verify dependencies (unexpected output or exit status)"
_QT_CONFLICT = "PySide6/Shiboken dependency conflict (details withheld)"
_OTHER_CONFLICT = "non-Qt dependency conflict (details withheld; run pip check locally)"
# Match the Qt packages as whole tokens: a conflict line naming e.g.
# ``notpyside6helper`` is not a PySide6 package. Hyphens, underscores, ``=`` and
# spaces after the name still count as token ends, so canonical names match.
_QT_TOKEN = re.compile(r"(?<![a-z0-9])(?:pyside6|shiboken6)(?![a-z0-9])")

# Executed in a subprocess with the project interpreter.
IMPORT_SMOKE_CODE = (
    "import PySide6\n"
    "assert PySide6.__file__ is not None\n"
    "from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg\n"
)

# The two known pre-existing pip check mismatches; they are allowlisted and
# never fail the guard.
ALLOWED_PIP_CHECK_FINDINGS = (
    re.compile(r"semgrep \d+\.\d+\.\d+ has requirement click~=8\.4\.2, but you have click 8\.5\.0\."),
    re.compile(r"semgrep \d+\.\d+\.\d+ has requirement tomli~=2\.4\.0, but you have tomli 2\.5\.0\."),
)


def requirements_digest(repo_root: Path) -> str:
    """Hash the names and exact bytes of the dev environment inputs."""
    digest = hashlib.sha256()
    for relative in REQUIREMENT_FILES:
        path = repo_root / relative
        digest.update(relative.encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def project_venv(repo_root: Path, prefix: Path | None = None) -> Path | None:
    """Return the active project venv, rejecting global or unrelated Python."""
    active = (prefix or Path(sys.prefix)).resolve()
    for name in (".venv", "venv"):
        candidate = (repo_root / name).resolve()
        if active == candidate:
            return candidate
    return None


def stamp_matches(venv: Path, expected: str) -> bool:
    """Return whether the successful-sync stamp matches current requirements."""
    try:
        return (venv / STAMP_NAME).read_text(encoding="ascii").strip() == expected
    except OSError:
        return False


def write_stamp(venv: Path, digest: str) -> None:
    """Atomically record a successful explicit dependency sync."""
    temporary = venv / f"{STAMP_NAME}.tmp"
    temporary.write_text(f"{digest}\n", encoding="ascii")
    temporary.replace(venv / STAMP_NAME)


def find_site_packages(venv: Path) -> Path | None:
    """Locate the venv's site-packages directory, if present."""
    lib = venv / "lib"
    if lib.is_dir():
        for candidate in sorted(lib.glob("python*/site-packages")):
            return candidate
    lib_dir = venv / "Lib"
    if lib_dir.is_dir():
        for candidate in sorted(lib_dir.glob("site-packages")):
            return candidate
    return None


def record_paths(record: Path) -> list[str]:
    """Return the file paths listed in a RECORD file."""
    paths: list[str] = []
    with record.open(encoding="utf-8", newline="") as handle:
        for row in csv.reader(handle):
            if row and row[0]:
                paths.append(row[0])
    return paths


def record_path_is_auditable(path: str) -> bool:
    """Return whether a RECORD path refers to a file inside site-packages."""
    pure = PurePosixPath(path)
    if pure.is_absolute():
        return False
    return not any(part == ".." for part in pure.parts)


def missing_record_files(site_packages: Path, record: Path) -> list[str]:
    """Return the RECORD paths that are listed but missing on disk."""
    missing: list[str] = []
    for path in record_paths(record):
        if not record_path_is_auditable(path):
            continue
        if not (site_packages / path).exists():
            missing.append(path)
    return missing


def record_audit_problems(site_packages: Path) -> list[str]:
    """Return path-free problems from the pyside6*/shiboken6* RECORD audit."""
    problems: list[str] = []
    for dist_info in sorted(site_packages.glob("*.dist-info")):
        if not dist_info.name.lower().startswith(RECORD_DIST_INFO_PREFIXES):
            continue
        record = dist_info / "RECORD"
        if not record.is_file():
            problems.append(f"{dist_info.name}: RECORD file is missing")
            continue
        try:
            missing = missing_record_files(site_packages, record)
        except (OSError, UnicodeError):
            problems.append(f"{dist_info.name}: RECORD could not be read")
            continue
        if missing:
            problems.append(f"{dist_info.name}: RECORD lists {len(missing)} missing file(s)")
    return problems


def canonical_name(name: str) -> str:
    """Normalize distribution names as pip does."""
    return re.sub(r"[-_.]+", "-", name).lower()


def locked_qt_versions(lock: Path) -> dict[str, str]:
    """Read exact Qt pins from the compiled development lock, never hardcode versions."""
    pins: dict[str, str] = {}
    for line in lock.read_text(encoding="utf-8").splitlines():
        match = _LOCK_PIN.match(line)
        if match is None:
            continue
        name = canonical_name(match[1])
        if not name.startswith(RECORD_DIST_INFO_PREFIXES):
            continue
        if name in pins:
            raise ValueError("duplicate Qt pin")
        pins[name] = match[2]
    if not pins.keys() >= _REQUIRED_QT_PACKAGES:
        raise ValueError("missing Qt pins")
    return pins


def installed_qt_versions(site_packages: Path) -> dict[str, list[str]]:
    """Read local Qt metadata, including duplicate and unexpected distributions."""
    versions: dict[str, list[str]] = {}
    for dist_info in sorted(site_packages.glob("*.dist-info")):
        directory_name = canonical_name(dist_info.name.partition("-")[0])
        if not directory_name.startswith(RECORD_DIST_INFO_PREFIXES):
            continue
        distribution = metadata.PathDistribution(dist_info)
        name = distribution.metadata.get("Name")
        version = distribution.metadata.get("Version")
        if not name or canonical_name(name) != directory_name or not version:
            raise ValueError("invalid Qt distribution metadata")
        versions.setdefault(directory_name, []).append(version)
    return versions


def qt_version_problems(site_packages: Path, lock: Path) -> list[str]:
    """Fail for missing, duplicated, unlocked or wrong-version Qt distributions."""
    try:
        expected = locked_qt_versions(lock)
        installed = installed_qt_versions(site_packages)
    except (OSError, UnicodeError, ValueError):
        return ["could not verify Qt distributions against the dev lock"]
    problems: list[str] = []
    for name, version in sorted(expected.items()):
        actual = installed.get(name, [])
        if not actual:
            problems.append(f"{name}: locked Qt distribution is missing")
        elif len(actual) != 1:
            problems.append(f"{name}: multiple installed Qt distributions")
        elif actual[0] != version:
            problems.append(f"{name}: installed version differs from the dev lock ({version})")
    if installed.keys() - expected.keys():
        problems.append("unexpected PySide6/Shiboken distribution outside the dev lock")
    return problems


def run_import_smoke(interpreter: str) -> None:
    """Run the import smoke in a subprocess; raise on failure."""
    result = subprocess.run(
        [interpreter, "-c", IMPORT_SMOKE_CODE],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError("import smoke failed")


def pip_check_findings(interpreter: str) -> tuple[list[str], list[str]]:
    """Return failures and warnings; only recognized dependency conflicts may warn."""
    result = subprocess.run(
        [interpreter, "-m", "pip", "--disable-pip-version-check", "--no-cache-dir", "check"],
        capture_output=True,
        text=True,
    )
    lines = [line.strip() for line in (result.stdout or "").splitlines() if line.strip()]
    if result.stderr and result.stderr.strip():
        return [_PIP_CHECK_FAILED], []
    if result.returncode == 0:
        return ([], []) if lines == ["No broken requirements found."] else ([_PIP_CHECK_FAILED], [])
    if result.returncode != 1 or not lines:
        return [_PIP_CHECK_FAILED], []

    return classify_pip_conflicts(lines)


def classify_pip_conflicts(lines: list[str]) -> tuple[list[str], list[str]]:
    """Classify nonzero pip check output without replaying captured text."""
    fatal: list[str] = []
    others: list[str] = []
    for line in lines:
        if any(pattern.fullmatch(line) for pattern in ALLOWED_PIP_CHECK_FINDINGS):
            continue
        if not (_PIP_MISSING.fullmatch(line) or _PIP_CONFLICT.fullmatch(line)):
            fatal.append(_PIP_CHECK_FAILED)
        elif _QT_TOKEN.search(line.lower()):
            fatal.append(_QT_CONFLICT)
        else:
            others.append(_OTHER_CONFLICT)
    # Never replay captured stdout/stderr: pip can include local paths, URLs,
    # and metadata from installed distributions even in dependency diagnostics.
    return fatal, others


def verify_venv(venv: Path, interpreter: str | None = None) -> tuple[list[str], list[str]]:
    """Verify the venv; return (failure messages, warning messages)."""
    problems: list[str] = []
    warnings: list[str] = []
    site_packages = find_site_packages(venv)
    if site_packages is None:
        problems.append("venv has no site-packages directory")
    else:
        problems.extend(record_audit_problems(site_packages))
        problems.extend(qt_version_problems(site_packages, venv.parent / "requirements-dev.txt"))
    if interpreter is None:
        interpreter = sys.executable
    try:
        run_import_smoke(interpreter)
    except (RuntimeError, OSError):
        problems.append(
            "import smoke failed: PySide6 or matplotlib.backends.backend_qtagg import failed"
        )
    try:
        fatal, others = pip_check_findings(interpreter)
    except (OSError, UnicodeError):
        fatal, others = ["pip check could not run"], []
    for line in fatal:
        problems.append(f"pip check: {line}")
    warnings.extend(others)
    return problems, warnings


def print_verification_warnings(warnings: list[str]) -> None:
    for warning in warnings:
        print(f"Radish DICOM Viewer dependency check warning: {warning}", file=sys.stderr)


def print_verification_failure(problems: list[str]) -> None:
    for problem in problems:
        print(f"Radish DICOM Viewer dependency check failed: {problem}", file=sys.stderr)


def install_and_sync(repo_root: Path, venv: Path, digest: str) -> int:
    """Install the dev requirements, verify the venv, then write the stamp."""
    print("Synchronizing the project development environment...")
    result = subprocess.run(
        [sys.executable, "-m", "pip", "install", "-r", "requirements-dev.txt"],
        cwd=repo_root,
    )
    if result.returncode != 0:
        print("Dependency installation failed; the sync stamp was not updated.", file=sys.stderr)
        return result.returncode or 1
    problems, warnings = verify_venv(venv)
    print_verification_warnings(warnings)
    if problems:
        print_verification_failure(problems)
        return 1
    try:
        write_stamp(venv, digest)
    except OSError as exc:
        print_redacted(f"Dependencies installed but the sync stamp failed: {exc}", file=sys.stderr)
        return 1
    print("Development dependencies are synchronized.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="Only check the local requirements stamp; never install or use the network.",
    )
    args = parser.parse_args()
    repo_root = Path(__file__).resolve().parent.parent
    venv = project_venv(repo_root)
    if venv is None:
        print("Radish DICOM Viewer dependency check: activate this repository's .venv or venv.", file=sys.stderr)
        return 1
    try:
        digest = requirements_digest(repo_root)
    except OSError as exc:
        print_redacted(f"Radish DICOM Viewer dependency check failed: {exc}", file=sys.stderr)
        return 1
    if stamp_matches(venv, digest):
        if args.check:
            return 0
        problems, warnings = verify_venv(venv)
        print_verification_warnings(warnings)
        if problems:
            print_verification_failure(problems)
            return 1
        return 0
    if args.check:
        print(
            "Radish DICOM Viewer dependencies changed or are not recorded. "
            "Run: python scripts/sync_dev_environment.py",
            file=sys.stderr,
        )
        return 1
    return install_and_sync(repo_root, venv, digest)


if __name__ == "__main__":
    raise SystemExit(main())
