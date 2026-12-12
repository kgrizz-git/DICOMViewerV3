#!/usr/bin/env python3
"""Verify the frozen decoder smoke contract and inventory GDCM native assets.

This is the CI gate for Phase 1 of
``dev-docs/plans/supporting/GDCM_DECODER_PRODUCTIONIZATION_PLAN.md``. It runs
``<frozen executable> --decoder-fixture-smoke <fixtures>`` as a child process,
enforces the fixed release contract, inventories bundle-relative GDCM native
assets, and writes a path-free JSON evidence report.

The smoke runner decodes each fixture in its own child process and captures that
child's stderr. The only allowlisted native diagnostic (``Unsupported JPEG data
precision 12\\n`` for the 12-bit JPEG Extended fixture) is therefore asserted per
fixture by ``diagnostic_matches`` in the JSON report. The top-level smoke process
must keep stderr completely empty; accepting that line at the top level would
loosen the isolation the contract relies on.

Printed output is limited to fixed failure messages. The JSON report contains
bundle-relative asset paths only: no absolute paths, DICOM identity, pixels, or
raw native exceptions.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import signal
import subprocess
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from scripts.gdcm_bundle_assets import (
    bundle_files,
    is_forbidden_jpeg_artifact,
    is_gdcm_asset,
    is_review_only_libjpeg,
    sha256_file,
)

REPORT_SCHEMA = "frozen-decoder-check/v1"
SMOKE_FLAG = "--decoder-fixture-smoke"
GDCM_HANDLER_NAME = "GDCM"
EXPECTED_GDCM_VERSION = "3.2.6"
DEFAULT_TIMEOUT_SECONDS = 900
# Upper bound on reaping the smoke after the kill. A descendant that left the
# process group (for example by starting its own session) can keep the captured
# pipes open; without a bound, communicate() would hang the release gate.
POST_KILL_REAP_SECONDS = 30

# Runtime classic-JPEG syntaxes that must be decoded by python-gdcm 3.2.6.
CLASSIC_JPEG_TRANSFER_SYNTAX_UIDS = (
    "1.2.840.10008.1.2.4.50",
    "1.2.840.10008.1.2.4.51",
    "1.2.840.10008.1.2.4.57",
    "1.2.840.10008.1.2.4.70",
)


@dataclass(frozen=True)
class ExpectedFixture:
    """One reviewed synthetic fixture from the release contract."""

    filename: str
    transfer_syntax_uid: str
    pixel_sha256: str
    allowed_stderr: bytes = b""


# Mirrors src/core/decoder_fixture_contract.py, including the approved pixel
# hashes and the exact `.51` stderr allowance. tests/test_check_frozen_decoder.py
# fails if any field drifts from the reviewed release contract.
EXPECTED_FIXTURES: tuple[ExpectedFixture, ...] = (
    ExpectedFixture(
        "synthetic_rgb_no_color_markers_jpeg_baseline.dcm",
        "1.2.840.10008.1.2.4.50",
        "9d2130c830f7b173b355f25270a9eacbac1f5045acebd757a7f9264a1ef03c28",
    ),
    ExpectedFixture(
        "synthetic_monochrome_uncompressed_12_bit.dcm",
        "1.2.840.10008.1.2.1",
        "05c899747e8b1cbb4eeef12f342374b56424ed3932572f79d928a89e2f25f68e",
    ),
    ExpectedFixture(
        "synthetic_monochrome_uncompressed_16_bit.dcm",
        "1.2.840.10008.1.2.1",
        "f5ca7eb45ebf49f510773f1fb5a4edb8978a7116a4116d0bebe0d4f5e79d0332",
    ),
    ExpectedFixture(
        "synthetic_monochrome_jpeg_extended_12_bit.dcm",
        "1.2.840.10008.1.2.4.51",
        "8cb01fc3dac525da7d1868dfb1b8aaf8524f75dbf226712c579eb0f226a1b6dc",
        b"Unsupported JPEG data precision 12\n",
    ),
    ExpectedFixture(
        "synthetic_monochrome_jpeg_lossless_p14.dcm",
        "1.2.840.10008.1.2.4.57",
        "05c899747e8b1cbb4eeef12f342374b56424ed3932572f79d928a89e2f25f68e",
    ),
    ExpectedFixture(
        "synthetic_monochrome_jpeg_lossless_sv1.dcm",
        "1.2.840.10008.1.2.4.70",
        "05c899747e8b1cbb4eeef12f342374b56424ed3932572f79d928a89e2f25f68e",
    ),
    ExpectedFixture(
        "synthetic_monochrome_jpegls_lossless.dcm",
        "1.2.840.10008.1.2.4.80",
        "05c899747e8b1cbb4eeef12f342374b56424ed3932572f79d928a89e2f25f68e",
    ),
    ExpectedFixture(
        "synthetic_monochrome_jpeg2000_lossless_16_bit.dcm",
        "1.2.840.10008.1.2.4.90",
        "f5ca7eb45ebf49f510773f1fb5a4edb8978a7116a4116d0bebe0d4f5e79d0332",
    ),
    ExpectedFixture(
        "synthetic_monochrome_rle_lossless.dcm",
        "1.2.840.10008.1.2.5",
        "05c899747e8b1cbb4eeef12f342374b56424ed3932572f79d928a89e2f25f68e",
    ),
)

# The removed GPL libjpeg plugin classification lives in
# scripts/gdcm_bundle_assets.py, shared with
# scripts/report_gdcm_bundle_inventory.py.

# Absolute-path tokens are detected anywhere in a report string value. Relative
# bundle paths (``_internal/gdcm/libgdcm.so``), transfer-syntax UIDs, and the
# report schema string (``frozen-decoder-check/v1``) must not match.
_ABSOLUTE_PATH_TOKENS = (
    re.compile(r"(?<![\w.~/-])/(?=[\w.-])"),  # POSIX /x
    re.compile(r"(?<![\w.~:/-])//[^/\s]+"),  # forward-slash UNC //server
    re.compile(r"(?<![A-Za-z0-9])[A-Za-z]:[\\/]"),  # Windows C:\ or C:/
    re.compile(r"\\\\"),  # backslash UNC \\server
    re.compile(r"(?<![\w.~:/-])\\(?=[\w.-])"),  # rooted \Users
)

FAILURE_MESSAGES = {
    "BUNDLE_MISSING": "The frozen bundle directory was not found.",
    "EXECUTABLE_MISSING": "The frozen executable was not found.",
    "EXECUTABLE_OUTSIDE_BUNDLE": "The frozen executable is not inside the bundle directory.",
    "FIXTURE_INPUT_MISSING": "The reviewed synthetic fixture directory is incomplete.",
    "FIXTURE_SET_MISMATCH": "The smoke report fixtures do not match the nine reviewed fixtures.",
    "FIXTURE_HASH_MISMATCH": "A fixture did not decode to its approved pixel hash.",
    "FIXTURE_DIAGNOSTIC_MISMATCH": "A fixture produced unexpected native stderr output.",
    "FIXTURE_CHILD_EXIT_MISMATCH": "A fixture child process returned a non-zero exit code.",
    "FIXTURE_SYNTAX_MISMATCH": "A fixture was reported with an unexpected transfer-syntax UID.",
    "FORBIDDEN_JPEG_PLUGIN_PRESENT": "A pylibjpeg-libjpeg or libjpeg-GPL artifact is present in the bundle.",
    "GDCM_ASSETS_MISSING": "No GDCM native assets were found in the bundle.",
    "GDCM_BACKEND_MISSING": "GDCM 3.2.6 was not reported for every classic-JPEG fixture.",
    "GDCM_VERSION_MISMATCH": "The smoke report contains a GDCM version other than 3.2.6.",
    "INVENTORY_READ_FAILED": "A bundle asset could not be read for the inventory.",
    "REPORT_WRITE_FAILED": "The JSON evidence report could not be written.",
    "SMOKE_EXIT_NONZERO": "The frozen smoke process returned a non-zero exit code.",
    "SMOKE_LAUNCH_FAILED": "The frozen smoke process could not be started.",
    "SMOKE_NOT_PASSED": "The frozen smoke report did not report success.",
    "SMOKE_STDERR_UNEXPECTED": "The frozen smoke process wrote unexpected stderr output.",
    "SMOKE_STDOUT_INVALID": "The frozen smoke process did not print one JSON report object.",
    "SMOKE_TIMEOUT": "The frozen smoke process timed out.",
}


@dataclass(frozen=True)
class SmokeProcess:
    """Outcome of invoking the frozen executable once."""

    timed_out: bool
    launch_failed: bool
    exit_code: int | None
    stdout: bytes
    stderr: bytes


def _spawn_smoke(executable: Path, fixtures: Path) -> subprocess.Popen[bytes]:
    """Start the frozen smoke in its own process group so timeouts can kill grandchildren."""
    command = [str(executable), SMOKE_FLAG, str(fixtures)]
    if os.name == "nt":
        return subprocess.Popen(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
        )
    return subprocess.Popen(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
    )


def _kill_process_tree(process: subprocess.Popen[bytes]) -> None:
    """Kill the smoke child and any grandchildren; fall back to the direct child."""
    try:
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(process.pid)],
                capture_output=True,
                check=False,
            )
        else:
            os.killpg(  # pyright: ignore[reportAttributeAccessIssue]
                os.getpgid(process.pid),  # pyright: ignore[reportAttributeAccessIssue]
                signal.SIGKILL,  # pyright: ignore[reportAttributeAccessIssue]
            )
    except OSError:
        process.kill()


def _reap_after_kill(process: subprocess.Popen[bytes]) -> None:
    """Reap a killed smoke without blocking on a descendant that holds the pipes."""
    try:
        process.communicate(timeout=POST_KILL_REAP_SECONDS)
        return
    except subprocess.TimeoutExpired:
        pass
    process.kill()
    for stream in (process.stdout, process.stderr):
        if stream is not None:
            stream.close()
    try:
        process.wait(timeout=POST_KILL_REAP_SECONDS)
    except subprocess.TimeoutExpired:
        pass


def _run_smoke(executable: Path, fixtures: Path, timeout: int) -> SmokeProcess:
    try:
        process = _spawn_smoke(executable, fixtures)
    except OSError:
        return SmokeProcess(False, True, None, b"", b"")
    try:
        stdout, stderr = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        _kill_process_tree(process)
        _reap_after_kill(process)
        return SmokeProcess(True, False, None, b"", b"")
    return SmokeProcess(False, False, process.returncode, stdout, stderr)


def _empty_smoke_section() -> dict[str, object]:
    return {
        "child_exit_code": None,
        "stderr_empty": False,
        "stdout_json_valid": False,
        "fixture_count": 0,
        "fixtures": [],
        "decoder_backends": {},
        "gdcm_version": None,
    }


def _sanitize_fixture(entry: dict[str, object]) -> dict[str, object]:
    shape = entry.get("shape")
    shapes: list[int] | None = (
        [value for value in shape if isinstance(value, int)]
        if isinstance(shape, list)
        else None
    )
    return {
        "fixture": entry.get("fixture")
        if isinstance(entry.get("fixture"), str)
        else None,
        "transfer_syntax_uid": (
            entry.get("transfer_syntax_uid")
            if isinstance(entry.get("transfer_syntax_uid"), str)
            else None
        ),
        "shape": shapes,
        "dtype": entry.get("dtype") if isinstance(entry.get("dtype"), str) else None,
        "hash_matches": entry.get("hash_matches") is True,
        "diagnostic_matches": entry.get("diagnostic_matches") is True,
        "child_exit_matches": entry.get("child_exit_matches") is True,
    }


def _sanitize_backends(raw: object) -> dict[str, list[list[str]]]:
    if not isinstance(raw, dict):
        return {}
    backends: dict[str, list[list[str]]] = {}
    for uid, entries in raw.items():
        if not isinstance(uid, str) or not isinstance(entries, list):
            continue
        pairs: list[list[str]] = []
        for entry in entries:
            if (
                isinstance(entry, (list, tuple))
                and len(entry) == 2
                and isinstance(entry[0], str)
                and isinstance(entry[1], str)
            ):
                pairs.append([entry[0], entry[1]])
        backends[uid] = pairs
    return backends


def _fixture_failures(entries: list[dict[str, object]]) -> list[str]:
    by_name = {
        entry["fixture"]: entry
        for entry in entries
        if isinstance(entry.get("fixture"), str)
    }
    hash_ok = diagnostic_ok = child_ok = syntax_ok = True
    for expected in EXPECTED_FIXTURES:
        entry = by_name.get(expected.filename)
        if entry is None:
            hash_ok = diagnostic_ok = child_ok = syntax_ok = False
            continue
        hash_ok = hash_ok and entry["hash_matches"] is True
        diagnostic_ok = diagnostic_ok and entry["diagnostic_matches"] is True
        child_ok = child_ok and entry["child_exit_matches"] is True
        syntax_ok = (
            syntax_ok and entry["transfer_syntax_uid"] == expected.transfer_syntax_uid
        )
    failures: list[str] = []
    if not hash_ok:
        failures.append("FIXTURE_HASH_MISMATCH")
    if not diagnostic_ok:
        failures.append("FIXTURE_DIAGNOSTIC_MISMATCH")
    if not child_ok:
        failures.append("FIXTURE_CHILD_EXIT_MISMATCH")
    if not syntax_ok:
        failures.append("FIXTURE_SYNTAX_MISMATCH")
    return failures


def _gdcm_failures(
    backends: dict[str, list[list[str]]],
) -> tuple[list[str], str | None]:
    versions = {
        pair[1]
        for pairs in backends.values()
        for pair in pairs
        if pair[0] == GDCM_HANDLER_NAME
    }
    classic_ok = all(
        [GDCM_HANDLER_NAME, EXPECTED_GDCM_VERSION] in backends.get(uid, [])
        for uid in CLASSIC_JPEG_TRANSFER_SYNTAX_UIDS
    )
    failures: list[str] = []
    if not classic_ok or EXPECTED_GDCM_VERSION not in versions:
        failures.append("GDCM_BACKEND_MISSING")
    if versions - {EXPECTED_GDCM_VERSION}:
        failures.append("GDCM_VERSION_MISMATCH")
    confirmed = classic_ok and versions == {EXPECTED_GDCM_VERSION}
    return failures, (EXPECTED_GDCM_VERSION if confirmed else None)


def _parse_smoke_payload(stdout: bytes) -> dict[str, object] | None:
    try:
        payload = json.loads(stdout.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None
    return payload if isinstance(payload, dict) else None


def _sanitized_fixtures(
    payload: dict[str, object],
) -> tuple[list[dict[str, object]], int]:
    raw_fixtures = payload.get("fixtures")
    entries = (
        [_sanitize_fixture(entry) for entry in raw_fixtures if isinstance(entry, dict)]
        if isinstance(raw_fixtures, list)
        else []
    )
    reported_count = payload.get("fixture_count")
    count = reported_count if isinstance(reported_count, int) else len(entries)
    return entries, count


def _fixture_set_mismatch(entries: list[dict[str, object]], count: int) -> bool:
    if count != len(EXPECTED_FIXTURES):
        return True
    reported_names: list[str] = []
    for entry in entries:
        name = entry.get("fixture")
        if isinstance(name, str):
            reported_names.append(name)
    expected_names = sorted(expected.filename for expected in EXPECTED_FIXTURES)
    return sorted(reported_names) != expected_names


def _evaluate_smoke(process: SmokeProcess) -> tuple[list[str], dict[str, object]]:
    section = _empty_smoke_section()
    section["child_exit_code"] = process.exit_code
    section["stderr_empty"] = process.stderr == b""
    if process.timed_out:
        return ["SMOKE_TIMEOUT"], section
    if process.launch_failed:
        return ["SMOKE_LAUNCH_FAILED"], section

    failures: list[str] = []
    if not section["stderr_empty"]:
        failures.append("SMOKE_STDERR_UNEXPECTED")
    if process.exit_code != 0:
        failures.append("SMOKE_EXIT_NONZERO")

    payload = _parse_smoke_payload(process.stdout)
    if payload is None:
        failures.append("SMOKE_STDOUT_INVALID")
        return failures, section

    section["stdout_json_valid"] = True
    entries, count = _sanitized_fixtures(payload)
    section["fixtures"] = entries
    section["fixture_count"] = count
    if _fixture_set_mismatch(entries, count):
        failures.append("FIXTURE_SET_MISMATCH")
    if payload.get("passed") is not True:
        failures.append("SMOKE_NOT_PASSED")
    failures.extend(_fixture_failures(entries))

    backends = _sanitize_backends(payload.get("decoder_backends"))
    section["decoder_backends"] = backends
    gdcm_failures, gdcm_version = _gdcm_failures(backends)
    section["gdcm_version"] = gdcm_version
    failures.extend(gdcm_failures)
    return failures, section


def _empty_inventory_section() -> dict[str, object]:
    return {
        "gdcm_asset_count": 0,
        "gdcm_assets": [],
        "forbidden_jpeg_plugin_paths": [],
        "other_libjpeg_paths_requiring_component_review": [],
    }


def _build_inventory(bundle: Path) -> tuple[dict[str, object], list[str]]:
    assets: list[dict[str, object]] = []
    forbidden: list[str] = []
    review: list[str] = []
    failures: list[str] = []
    try:
        files = bundle_files(bundle)
    except OSError:
        return _empty_inventory_section(), ["INVENTORY_READ_FAILED"]
    for relative in files:
        if is_forbidden_jpeg_artifact(relative):
            forbidden.append(relative.as_posix())
            continue
        if is_gdcm_asset(relative):
            try:
                digest = sha256_file(bundle / relative)
                size = (bundle / relative).stat().st_size
            except OSError:
                failures.append("INVENTORY_READ_FAILED")
                continue
            assets.append(
                {"path": relative.as_posix(), "sha256": digest, "size_bytes": size}
            )
        elif is_review_only_libjpeg(relative):
            review.append(relative.as_posix())

    if not assets:
        failures.append("GDCM_ASSETS_MISSING")
    if forbidden:
        failures.append("FORBIDDEN_JPEG_PLUGIN_PRESENT")
    section = _empty_inventory_section()
    section["gdcm_asset_count"] = len(assets)
    section["gdcm_assets"] = assets
    section["forbidden_jpeg_plugin_paths"] = sorted(forbidden)
    section["other_libjpeg_paths_requiring_component_review"] = sorted(review)
    return section, failures


def _is_path_free(value: object) -> bool:
    """Return whether no string in the report contains an absolute-path token."""
    if isinstance(value, str):
        return not any(token.search(value) for token in _ABSOLUTE_PATH_TOKENS)
    if isinstance(value, dict):
        return all(
            _is_path_free(key) and _is_path_free(item) for key, item in value.items()
        )
    if isinstance(value, (list, tuple)):
        return all(_is_path_free(item) for item in value)
    return True


def _contains_local_root(report: dict[str, object], roots: Sequence[Path]) -> bool:
    """Return whether the serialized report embeds any resolved input root."""
    serialized = json.dumps(report, sort_keys=True)
    variants: set[str] = set()
    for root in roots:
        for text_form in (str(root), root.as_posix()):
            variants.add(text_form)
            # Windows roots are backslash-escaped inside the JSON string.
            variants.add(json.dumps(text_form)[1:-1])
    return any(variant and variant in serialized for variant in variants)


def _write_report(report_file: Path, report: dict[str, object]) -> bool:
    try:
        report_file.parent.mkdir(parents=True, exist_ok=True)
        report_file.write_text(
            json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
    except OSError:
        return False
    return True


def _fixtures_complete(fixtures: Path) -> bool:
    return fixtures.is_dir() and all(
        (fixtures / expected.filename).is_file() for expected in EXPECTED_FIXTURES
    )


def _input_failures(
    executable: Path, fixtures: Path, bundle: Path
) -> tuple[str | None, list[str]]:
    executable_relative: str | None = None
    failures: list[str] = []
    try:
        executable_relative = executable.relative_to(bundle).as_posix()
    except ValueError:
        failures.append("EXECUTABLE_OUTSIDE_BUNDLE")
    if not executable.is_file():
        failures.append("EXECUTABLE_MISSING")
    if not bundle.is_dir():
        failures.append("BUNDLE_MISSING")
    if not _fixtures_complete(fixtures):
        failures.append("FIXTURE_INPUT_MISSING")
    return executable_relative, failures


def _report_leaks(report: dict[str, object], roots: Sequence[Path]) -> bool:
    return not _is_path_free(report) or _contains_local_root(report, roots)


def _emit_result(
    report: dict[str, object],
    failures: Sequence[str],
    report_file: Path,
    roots: Sequence[Path],
) -> int:
    if _report_leaks(report, roots):
        print("Frozen decoder check: FAIL")
        print("The evidence report failed the path-free guard; no report was written.")
        return 1
    if not _write_report(report_file, report):
        print("Frozen decoder check: FAIL")
        print(FAILURE_MESSAGES["REPORT_WRITE_FAILED"])
        return 1

    passed = not failures
    print(f"Frozen decoder check: {'PASS' if passed else 'FAIL'}")
    for code in failures:
        print(FAILURE_MESSAGES.get(code, "Unrecognized failure code."))
    return 0 if passed else 1


def _run_check(argv: Sequence[str] | None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--executable", required=True, type=Path)
    parser.add_argument("--fixtures", required=True, type=Path)
    parser.add_argument("--bundle", required=True, type=Path)
    parser.add_argument("--report", required=True, type=Path)
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT_SECONDS)
    args = parser.parse_args(argv)
    if args.timeout <= 0:
        parser.error("--timeout must be positive")

    executable = args.executable.resolve()
    fixtures = args.fixtures.resolve()
    bundle = args.bundle.resolve()
    executable_relative, failures = _input_failures(executable, fixtures, bundle)

    smoke_section = _empty_smoke_section()
    if not {"EXECUTABLE_MISSING", "FIXTURE_INPUT_MISSING"}.intersection(failures):
        smoke_failures, smoke_section = _evaluate_smoke(
            _run_smoke(executable, fixtures, args.timeout)
        )
        failures.extend(smoke_failures)

    inventory_section = _empty_inventory_section()
    if "BUNDLE_MISSING" not in failures:
        inventory_section, inventory_failures = _build_inventory(bundle)
        failures.extend(inventory_failures)

    failures = list(dict.fromkeys(failures))
    report: dict[str, object] = {
        "schema": REPORT_SCHEMA,
        "platform": sys.platform,
        "check_passed": not failures,
        "executable_relative_path": executable_relative,
        "failures": failures,
        "smoke": smoke_section,
        "inventory": inventory_section,
    }
    return _emit_result(report, failures, args.report, (executable, fixtures, bundle))


def main(argv: Sequence[str] | None = None) -> int:
    try:
        return _run_check(argv)
    except OSError:
        # Fixed message only: a traceback would echo local paths and native state.
        print("Frozen decoder check: FAIL")
        print("The frozen decoder check could not read its inputs.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
