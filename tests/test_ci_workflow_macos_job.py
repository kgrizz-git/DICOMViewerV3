"""Structural checks for the advisory macOS pytest job in ci.yml."""

from __future__ import annotations

from pathlib import Path

import yaml

_ROOT = Path(__file__).resolve().parents[1]
_WORKFLOW = yaml.safe_load(
    (_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
)


def _macos_job() -> dict:
    return _WORKFLOW["jobs"]["tests-macos"]


def _steps_by_name() -> dict[str, dict]:
    return {step.get("name"): step for step in _macos_job()["steps"]}


def _code_only(script: str) -> str:
    return "\n".join(
        line for line in script.splitlines() if not line.lstrip().startswith("#")
    )


def test_tests_macos_job_is_advisory_and_well_formed() -> None:
    job = _macos_job()
    assert job["name"] == "pytest (py3.12, macos)"
    assert job["needs"] == ["privacy-gates"]
    assert job["runs-on"] == "macos-latest"
    assert job["continue-on-error"] is True
    assert job["timeout-minutes"] == 45
    assert job["permissions"] == {"contents": "read"}


def test_tests_macos_job_uses_uv_managed_python_and_hostname_guard() -> None:
    job = _macos_job()
    steps = _steps_by_name()
    names = [step.get("name") for step in job["steps"]]
    ordered = [
        "Checkout repository",
        "Set up Python",
        "Install Python dependencies",
        "Work around macOS hostname lookup stalls",
        "Run tests",
    ]
    indices = [names.index(name) for name in ordered]
    assert indices == sorted(indices)
    checkout = steps["Checkout repository"]
    assert checkout["with"]["persist-credentials"] is False
    setup_python = steps["Set up Python"]
    assert setup_python["with"]["python-version"] == "3.12"
    install = _code_only(steps["Install Python dependencies"]["run"])
    # compile_requirements.py --install-uv reads the pin from requirements-dev.in.
    assert "python scripts/compile_requirements.py --install-uv" in install
    assert "uv python install 3.12" in install
    assert "uv venv --python 3.12 --managed-python .venv" in install
    assert (
        "uv pip install --python .venv/bin/python --require-hashes "
        "-r requirements-dev.txt"
    ) in install
    workaround = _code_only(steps["Work around macOS hostname lookup stalls"]["run"])
    assert 'sudo scutil --set HostName "$plain_hostname"' in workaround
    assert 'echo "127.0.0.1 $plain_hostname" | sudo tee -a /etc/hosts' in workaround
    assert "socket.gethostname()" in workaround
    assert 'if name.lower().endswith(".local"):' in workaround
    assert "getaddrinfo_seconds > 2 or getfqdn_seconds > 2" in workaround


def test_tests_macos_job_runs_the_suite_offscreen() -> None:
    steps = _steps_by_name()
    run_tests = steps["Run tests"]
    assert run_tests["env"] == {
        "PYTHONPATH": "src",
        "QT_QPA_PLATFORM": "offscreen",
    }
    assert run_tests["run"] == ".venv/bin/python -m pytest tests"
