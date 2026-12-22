#!/usr/bin/env python3
"""Check that a built application opens a folder, exports ROI statistics, and runs core scenarios.

Runs ``<executable> --app-smoke`` (``src/frozen_app_smoke.py``) with a temporary
profile, so real settings are never read or written. On Windows it runs twice: once
with ordinary pipes and once detached with no standard streams, which is how users
start the windowed executable.

Output is fixed messages plus counts, booleans, scenario status and module names:
no paths, DICOM values or exception text.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from scripts.check_frozen_decoder import (
    POST_KILL_REAP_SECONDS,
    _kill_process_tree,  # pyright: ignore[reportPrivateUsage]
)

REPORT_SCHEMA = "frozen-app-check/v2"
APP_SCHEMA = "frozen-app-smoke/v2"
DEFAULT_TIMEOUT_SECONDS = 300
# The 9 decoder fixtures plus the app's synthetic CT (1 study, 1 series,
# 12 slices; src/app_smoke_scenarios.py). tests/test_check_frozen_app.py
# keeps these in step with that module.
EXPECTED_COUNTS = {"studies": 10, "series": 10, "instances": 21}
REQUIRED_SCENARIOS = (
    "toolbar_icons",
    "help_pages",
    "slice_navigation",
    "window_level",
    "png_export",
    "mpr",
    "cine_mp4",
    "study_index",
)
EXPORT_FORMATS = ("TXT", "CSV", "XLSX")
SEED_CONFIG = {
    "study_index_auto_add_consent": False,
    "study_index_auto_add_on_open": False,
}
# Fixed codes, optionally followed by an exception class and a dotted module name.
_SAFE_FAILURE = re.compile(r"[A-Z_][A-Z0-9_]*(:[A-Za-z_]\w*(:[A-Za-z_][\w.]*)?)?")

FAILURE_MESSAGES = {
    "EXECUTABLE_MISSING": "The built executable was not found.",
    "INPUT_MISSING": "The synthetic input folder has no DICOM fixtures.",
    "LAUNCH_FAILED": "The application could not be started.",
    "TIMEOUT": "The application did not finish in time.",
    "REPORT_MISSING": "The application did not write a valid smoke report.",
    "EXIT_NONZERO": "The application returned a non-zero exit code.",
    "NOT_FROZEN": "The smoke did not run from a built executable.",
    "STREAMS_PRESENT": "The detached run unexpectedly had standard streams.",
    "OPEN_FAILED": "The application did not open the folder and show an image.",
    "COUNTS_MISMATCH": "The loaded study, series or instance counts were wrong.",
    "EXPORT_FAILED": "At least one ROI statistics export failed.",
    "SCENARIO_FAILED": "At least one core-feature scenario failed.",
    "APP_REPORTED_FAILURE": "The application reported an error or unexpected dialog.",
}


def _write_profile(profile: Path) -> dict[str, str]:
    """Seed a throwaway profile and return an environment that points to it."""
    for config_dir in (profile, profile / ".config"):
        target = config_dir / "DICOMViewerV3"
        target.mkdir(parents=True)
        (target / "dicom_viewer_config.json").write_text(
            json.dumps(SEED_CONFIG), encoding="utf-8"
        )
    environment = dict(os.environ)
    for name in ("APPDATA", "LOCALAPPDATA", "HOME", "USERPROFILE"):
        environment[name] = str(profile)
    for name, folder in (
        ("XDG_CONFIG_HOME", ".config"),
        ("XDG_STATE_HOME", ".state"),
        ("XDG_CACHE_HOME", ".cache"),
    ):
        environment[name] = str(profile / folder)
    environment["QT_QPA_PLATFORM"] = "offscreen"
    return environment


def _spawn(
    command: list[str], environment: dict[str, str], *, detached: bool
) -> subprocess.Popen[bytes]:
    """Start the application in its own process group."""
    if detached:
        # Redirecting to a pipe or DEVNULL would give the application a usable
        # stream and hide the failure this run exists to find.
        flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(
            subprocess, "CREATE_NEW_PROCESS_GROUP", 0
        )
        return subprocess.Popen(
            command, env=environment, creationflags=flags, close_fds=True
        )
    # Discarded, not captured: native output could contain local paths.
    if os.name == "nt":
        return subprocess.Popen(
            command,
            env=environment,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
        )
    return subprocess.Popen(
        command,
        env=environment,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )


def _read_report(path: Path) -> dict[str, object] | None:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(payload, dict) or payload.get("schema") != APP_SCHEMA:
        return None
    return payload


def _safe_details(raw: object) -> list[str]:
    """Keep fixed codes and module names; redact anything else."""
    return [
        item if isinstance(item, str) and _SAFE_FAILURE.fullmatch(item) else "REDACTED"
        for item in (raw if isinstance(raw, list) else [None])
    ]


def _mapping(raw: object) -> dict[str, object]:
    return raw if isinstance(raw, dict) else {}


def _evaluate(
    payload: dict[str, object], *, detached: bool, allow_source: bool
) -> tuple[list[str], dict[str, object]]:
    raw_counts = _mapping(payload.get("counts"))
    raw_exports = _mapping(payload.get("exports"))
    counts = {
        name: value
        for name in EXPECTED_COUNTS
        if isinstance(value := raw_counts.get(name), int)
    }
    exports = {name: raw_exports.get(name) is True for name in EXPORT_FORMATS}
    raw_scenarios = _mapping(payload.get("scenarios"))
    scenarios = {name: raw_scenarios.get(name) is True for name in REQUIRED_SCENARIOS}
    details = _safe_details(payload.get("failures"))
    checks = {
        "NOT_FROZEN": allow_source or payload.get("frozen") is True,
        "STREAMS_PRESENT": not detached or payload.get("streams_missing") is True,
        "OPEN_FAILED": payload.get("opened") is True,
        "COUNTS_MISMATCH": counts == EXPECTED_COUNTS,
        "EXPORT_FAILED": all(exports.values()),
        "SCENARIO_FAILED": all(scenarios.values()),
        "APP_REPORTED_FAILURE": not details and payload.get("passed") is True,
    }
    failures = [code for code, passed in checks.items() if not passed]
    summary = {"counts": counts, "exports": exports, "scenarios": scenarios}
    return failures, {**summary, "details": details}


def run_once(
    command: list[str],
    fixtures: Path,
    timeout: int,
    *,
    detached: bool = False,
    allow_source: bool = False,
) -> dict[str, object]:
    """Run the application once and return a sanitized result."""
    result: dict[str, object] = {"mode": "no-streams" if detached else "normal"}
    failures: list[str] = []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        work = Path(folder)
        report = work / "report.json"
        arguments = ["--app-smoke", str(fixtures), "--app-smoke-report", str(report)]
        environment = _write_profile(work / "profile")
        try:
            process = _spawn([*command, *arguments], environment, detached=detached)
        except OSError:
            return {**result, "failures": ["LAUNCH_FAILED"]}
        try:
            exit_code: int | None = process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            _kill_process_tree(process)
            try:
                process.wait(timeout=POST_KILL_REAP_SECONDS)
            except subprocess.TimeoutExpired:
                pass
            exit_code = None
            failures.append("TIMEOUT")
        result["exit_code"] = exit_code
        payload = _read_report(report)
        if payload is None:
            failures.append("REPORT_MISSING")
        else:
            found, details = _evaluate(
                payload, detached=detached, allow_source=allow_source
            )
            failures.extend(found)
            result.update(details)
        if exit_code not in (0, None):
            failures.append("EXIT_NONZERO")
    result["failures"] = failures
    return result


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--executable", required=True, type=Path)
    parser.add_argument("--fixtures", required=True, type=Path)
    parser.add_argument("--report", required=True, type=Path)
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT_SECONDS)
    args = parser.parse_args(argv)
    if args.timeout <= 0:
        parser.error("--timeout must be positive")

    executable = args.executable.resolve()
    fixtures = args.fixtures.resolve()
    failures: list[str] = []
    runs: list[dict[str, object]] = []
    if not executable.is_file():
        failures.append("EXECUTABLE_MISSING")
    if not any(fixtures.glob("*.dcm")):
        failures.append("INPUT_MISSING")
    if not failures:
        modes = (False, True) if os.name == "nt" else (False,)
        for detached in modes:
            run = run_once(
                [str(executable)], fixtures, args.timeout, detached=detached
            )
            runs.append(run)
            failures.extend(str(code) for code in run["failures"])  # pyright: ignore[reportGeneralTypeIssues]
    failures = list(dict.fromkeys(failures))
    report = {
        "schema": REPORT_SCHEMA,
        "platform": sys.platform,
        "check_passed": not failures,
        "failures": failures,
        "runs": runs,
    }
    rendered = json.dumps(report, indent=2, sort_keys=True)
    try:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(rendered + "\n", encoding="utf-8")
    except OSError:
        print("Frozen app check: FAIL")
        print("The report could not be written.")
        return 1
    print(f"Frozen app check: {'FAIL' if failures else 'PASS'}")
    for code in failures:
        print(FAILURE_MESSAGES[code])
    print(rendered)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
