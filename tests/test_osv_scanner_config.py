"""Keep osv-scanner.toml, the pip-audit ignores and the exceptions record in sync.

security/pip-audit-exceptions.md is the single source of truth. Every OSV
ignore needs a reason, a future ``ignoreUntil`` and a row there, and every
row must be suppressed by pip-audit or osv-scanner (or both).
"""

from __future__ import annotations

import argparse
import datetime as dt
import itertools
import re
import shlex
import tomllib
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
OSV_CONFIG = ROOT / "osv-scanner.toml"
EXCEPTIONS = ROOT / "security" / "pip-audit-exceptions.md"
CI_WORKFLOW = ROOT / ".github" / "workflows" / "ci.yml"

_ID = re.compile(r"`([A-Z]+-[0-9]{4}-[0-9]+|GHSA-[0-9a-z-]+)`")


def _ignores() -> list[dict]:
    data = tomllib.loads(OSV_CONFIG.read_text(encoding="utf-8"))
    return data.get("IgnoredVulns", [])


def _exception_rows() -> list[set[str]]:
    """Return the advisory IDs in each row of the exceptions table."""
    rows = []
    for line in EXCEPTIONS.read_text(encoding="utf-8").splitlines():
        if not line.startswith("| `"):
            continue
        ids = set(_ID.findall(line.split("|")[1]))
        if ids:
            rows.append(ids)
    return rows


def _audit_args(script: str) -> list[argparse.Namespace]:
    """Parse the options of each ``pip-audit`` command in a shell script.

    Only a command at the start of a line (optionally after ``if !``) counts,
    so comments and echoed text do not. An option not listed here raises, so a
    typo cannot drop an ignore or a requirements file unnoticed.
    """
    parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    parser.add_argument("-r", "--requirement", action="append", default=[])
    parser.add_argument("--ignore-vuln", action="append", default=[])
    parsed = []
    for line in script.replace("\\\n", " ").splitlines():
        command = re.match(r"\s*(?:if\s+!\s+)?pip-audit\s+(.*)", line)
        if command is None:
            continue
        lexer = shlex.shlex(command[1], posix=True, punctuation_chars=True)
        lexer.whitespace_split = True
        args = itertools.takewhile(lambda t: t[0] not in ";|&()<>", lexer)
        known, unknown = parser.parse_known_args(list(args))
        assert not unknown, f"unrecognised pip-audit arguments {unknown}: {line}"
        parsed.append(known)
    return parsed


def _pip_audit_commands(job: str) -> list[argparse.Namespace]:
    workflow = yaml.safe_load(CI_WORKFLOW.read_text(encoding="utf-8"))
    steps = workflow["jobs"][job]["steps"]
    return [args for step in steps for args in _audit_args(step.get("run", ""))]


def _pip_audit_ignores(job: str) -> set[str]:
    return {ident for args in _pip_audit_commands(job) for ident in args.ignore_vuln}


@pytest.mark.parametrize(
    ("script", "expected"),
    [
        ("pip-audit -r a.txt --ignore-vuln X-1", [(["a.txt"], ["X-1"])]),
        ("if ! pip-audit --requirement a.txt; then", [(["a.txt"], [])]),
        ('pip-audit --ignore-vuln="X-1" -r "a.txt"', [(["a.txt"], ["X-1"])]),
        ("pip-audit \\\n  -r a.txt --ignore-vuln X-1", [(["a.txt"], ["X-1"])]),
        ('pip-audit -r "a #1.txt" --ignore-vuln X-1', [(["a #1.txt"], ["X-1"])]),
        ("pip-audit -r a.txt;# --ignore-vuln X-1", [(["a.txt"], [])]),
        ("pip-audit -r a.txt # --ignore-vuln X-1", [(["a.txt"], [])]),
        ("pip-audit -r a.txt || echo --ignore-vuln X-1", [(["a.txt"], [])]),
        ("# pip-audit -r a.txt", []),
        ("echo pip-audit -r a.txt --ignore-vuln X-1", []),
        ('pip install "pip-audit>=2"', []),
    ],
)
def test_audit_args_reads_only_the_command(
    script: str, expected: list[tuple[list[str], list[str]]]
) -> None:
    assert [(a.requirement, a.ignore_vuln) for a in _audit_args(script)] == expected


@pytest.mark.parametrize("option", ["--ignore-vulns", "--requirements", "--ignore"])
def test_audit_args_rejects_unknown_options(option: str) -> None:
    with pytest.raises(AssertionError, match="unrecognised pip-audit arguments"):
        _audit_args(f"pip-audit -r a.txt {option} X-1")


def test_exceptions_table_is_parsed() -> None:
    assert _exception_rows(), "no exception rows found"


def test_osv_ignores_have_reason_and_future_expiry() -> None:
    ignores = _ignores()
    assert ignores, "osv-scanner.toml has no ignores; delete this check deliberately"
    today = dt.date.today()
    for entry in ignores:
        ident = entry.get("id")
        assert ident, f"ignore without id: {entry}"
        assert str(entry.get("reason", "")).strip(), f"{ident}: missing reason"
        until = entry.get("ignoreUntil")
        assert until is not None, f"{ident}: missing ignoreUntil"
        assert isinstance(until, dt.date), f"{ident}: ignoreUntil must be a TOML date"
        assert until >= today, f"{ident}: ignoreUntil {until} is in the past"


def test_osv_ignores_have_a_row_in_the_exceptions_record() -> None:
    recorded = set().union(*_exception_rows())
    for entry in _ignores():
        assert entry["id"] in recorded, (
            f"{entry['id']} has no row in security/pip-audit-exceptions.md"
        )


def test_every_exception_is_suppressed_by_a_scanner() -> None:
    suppressed = _pip_audit_ignores("pip-audit") | {e["id"] for e in _ignores()}
    for ids in _exception_rows():
        assert ids & suppressed, (
            f"exception {sorted(ids)} is in neither the ci.yml pip-audit "
            "--ignore-vuln list nor osv-scanner.toml"
        )


def test_pip_audit_ignores_are_recorded() -> None:
    recorded = set().union(*_exception_rows())
    for job in ("pip-audit", "pip-audit-phi-tools"):
        for ident in _pip_audit_ignores(job):
            assert ident in recorded, f"{ident} has no row in pip-audit-exceptions.md"


def test_phi_audit_ignores_only_what_the_app_audit_ignores() -> None:
    """The PHI environment must not collect exceptions of its own unnoticed."""
    commands = _pip_audit_commands("pip-audit-phi-tools")
    assert any("requirements-phi-tools.txt" in args.requirement for args in commands)
    assert _pip_audit_ignores("pip-audit-phi-tools") <= _pip_audit_ignores("pip-audit")
