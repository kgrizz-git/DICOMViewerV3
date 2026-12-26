"""Keep osv-scanner.toml, the pip-audit ignores and the exceptions record in sync.

security/pip-audit-exceptions.md is the single source of truth. Every OSV
ignore needs a reason, a future ``ignoreUntil`` and a row there, and every
row must be suppressed by pip-audit or osv-scanner (or both).
"""

from __future__ import annotations

import datetime as dt
import re
import tomllib
from pathlib import Path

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


def _run_scripts(job: str) -> list[str]:
    """Return each step's shell script with its comments removed."""
    workflow = yaml.safe_load(CI_WORKFLOW.read_text(encoding="utf-8"))
    return [
        re.sub(r"(?m)(^|\s)#.*$", r"\1", step.get("run", ""))
        for step in workflow["jobs"][job]["steps"]
    ]


def _pip_audit_ignores(job: str) -> set[str]:
    found: set[str] = set()
    for script in _run_scripts(job):
        found |= set(re.findall(r"--ignore-vuln(?:\s+|=)([^\s;]+)", script))
    return found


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
    # Anchored to the start of a line, so a comment or an echo does not count.
    audit = re.compile(
        r"(?m)^\s*(?:if\s+!\s+)?pip-audit --requirement requirements-phi-tools\.txt(?=[\s;]|$)"
    )
    assert any(audit.search(script) for script in _run_scripts("pip-audit-phi-tools"))
    assert _pip_audit_ignores("pip-audit-phi-tools") <= _pip_audit_ignores("pip-audit")
