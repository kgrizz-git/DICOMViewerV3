"""Tests for the checker that keeps repeated version numbers in step."""

from __future__ import annotations

import importlib.util
import json
from itertools import pairwise
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parent.parent
_SCRIPT = _ROOT / "scripts" / "check_version_references.py"
_spec = importlib.util.spec_from_file_location("check_version_references", _SCRIPT)
assert _spec and _spec.loader
cvr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cvr)


_LICENSE_TABLE = f"""{cvr.LICENSE_SECTION}
| **numpy** | BSD |
| **pydicom** | MIT |

## Vendored

| **VTK DLLs** (via **vtk**) | see **vtk** |
"""


def _write(root: Path, name: str, text: str) -> Path:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    _write(tmp_path, "requirements.in", "numpy>=2.5.5\npydicom>=2.4.5,<3\n")
    _write(tmp_path, "requirements.txt", "numpy==2.5.6 \\\n    --hash=sha256:aa\n")
    _write(tmp_path, "requirements-dev.txt", "ruff==0.17.6 \\\n    --hash=sha256:bb\n")
    tools = [
        {"id": "gitleaks", "tested_version": "8.30.1"},
        {"id": "ruff", "tested_version": "0.17.6 (dev)"},
        {"id": "semgrep", "tested_version": "1.178.0"},
    ]
    _write(tmp_path, cvr.INVENTORY, json.dumps({"tools": tools}, indent=2))
    _write(tmp_path, cvr.LICENSES, _LICENSE_TABLE)
    return tmp_path


def test_repository_is_in_step() -> None:
    assert cvr.find_problems(_ROOT) == []


@pytest.mark.parametrize(
    "text",
    [
        "numpy==2.5.6",
        "numpy==2.5.6.post1",
        "numpy==2.5.7rc1",
        "numpy==2.5.6.0",
        "numpy>=2.5.5",
        "semgrep==1.178.0",
        "wait for pydicom>=3",
        "numpy==2.5.*",
        "unknown-package==1.0",
        "my-numpy==1.0",
        "if numpy >= 2: pass",
        "Checked 2026-06-14 with numpy==1.0",
    ],
)
def test_current_newer_and_unknown_references_pass(repo: Path, text: str) -> None:
    _write(repo, "README.md", text)
    assert cvr.find_problems(repo) == []


@pytest.mark.parametrize(
    ("text", "fixed"),
    [
        ("`numpy==2.5.4`.", "`numpy==2.5.6`."),
        ("numpy==2.5.6rc1", "numpy==2.5.6"),
        ("NumPy>=2.5.1,<3", "NumPy>=2.5.5,<3"),
        ("NumPy >= 2.3.0", "NumPy >= 2.5.5"),
        ("a ruff==0.9 b semgrep==1.99.0", "a ruff==0.17.6 b semgrep==1.178.0"),
    ],
)
def test_stale_references_are_reported_and_fixed(repo: Path, text: str, fixed: str) -> None:
    path = _write(repo, "README.md", f"first line\n{text}\n")
    problems = cvr.find_problems(repo)
    assert problems and all(p.startswith("README.md:2: ") for p in problems)

    cvr.check_references(repo, fix=True)

    assert path.read_bytes() == f"first line\n{fixed}\n".encode()
    assert cvr.find_problems(repo) == []


def test_versions_are_ordered_by_stage() -> None:
    versions = ["1.0.dev3", "1.0a1", "1.0b1", "1.0rc1", "1.0rc2", "1.0", "1.0.post1", "1.1"]
    keys = [cvr._order(version) for version in versions]
    assert all(older < newer for older, newer in pairwise(keys))


def test_dated_records_are_not_scanned(repo: Path) -> None:
    _write(repo, "dev-docs/MAINTENANCE_LOG.md", "numpy==1.0")
    assert cvr.find_problems(repo) == []


def test_inventory_version_is_reported_and_fixed(repo: Path) -> None:
    path = repo / cvr.INVENTORY
    before = path.read_text(encoding="utf-8")
    path.write_text(before.replace("0.17.6 (dev)", "0.17.3 (dev)"), encoding="utf-8")
    assert cvr.find_problems(repo) == [
        f"{cvr.INVENTORY}: ruff records 0.17.3 (dev), lock has 0.17.6"
    ]

    cvr.check_inventory(repo, fix=True)

    assert path.read_text(encoding="utf-8") == before


def test_phi_tool_version_is_never_auto_recorded(repo: Path) -> None:
    _write(repo, cvr.PHI_REQUIREMENTS, "phi-scan==0.8.0\n")
    tools = [{"id": "phi-scan", "tested_version": "0.7.0"}]
    path = _write(repo, cvr.INVENTORY, json.dumps({"tools": tools}, indent=2))
    before = path.read_text(encoding="utf-8")

    problems = cvr.check_inventory(repo, fix=True)

    assert len(problems) == 1 and "run the tool before recording it" in problems[0]
    assert path.read_text(encoding="utf-8") == before


def test_fix_inventory_needs_only_requirements_and_inventory(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The Dependabot workflow runs this without the license table or any other file."""
    (repo / cvr.LICENSES).unlink()
    readme = _write(repo, "README.md", "numpy==1.0")
    path = repo / cvr.INVENTORY
    current = path.read_text(encoding="utf-8")
    path.write_text(current.replace("0.17.6", "0.17.3"), encoding="utf-8")
    monkeypatch.setattr("sys.argv", ["check", "--root", str(repo), "--fix-inventory"])

    assert cvr.main() == 0

    assert path.read_text(encoding="utf-8") == current
    assert readme.read_text(encoding="utf-8") == "numpy==1.0"
    assert capsys.readouterr().out == ""


def test_missing_license_row_is_reported(repo: Path) -> None:
    _write(repo, "requirements.in", "numpy>=2.5.5\npydicom>=2.4.5,<3\nvtk>=9.7.2\n")
    assert cvr.find_problems(repo) == [f"{cvr.LICENSES}: no row for vtk"]
