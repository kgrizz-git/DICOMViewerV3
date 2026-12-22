"""Guards the pypdf security floor in requirements.in, locks, and the PHI gate."""

from __future__ import annotations

import re
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
_MIN = (7, 2, 0)


def _version(text: str) -> tuple[int, ...]:
    return tuple(int(p) for p in text.split("."))


def test_requirements_in_pypdf_floor_is_at_least_7_2() -> None:
    lines = (_ROOT / "requirements.in").read_text(encoding="utf-8").splitlines()
    floors = [
        m.group(1)
        for line in lines
        if (m := re.match(r"^pypdf\s*>=\s*([0-9][0-9.]*)", line, re.IGNORECASE))
    ]
    assert len(floors) == 1, "requirements.in must declare exactly one pypdf >= floor"
    assert _version(floors[0]) >= _MIN


def test_requirements_locks_pin_pypdf_at_or_above_floor() -> None:
    for name in ("requirements.txt", "requirements-dev.txt"):
        text = (_ROOT / name).read_text(encoding="utf-8")
        match = re.search(r"^pypdf==([0-9][0-9.]*)", text, re.IGNORECASE | re.MULTILINE)
        assert match, f"{name} must pin pypdf"
        assert _version(match.group(1)) >= _MIN


def test_privacy_gate_installs_pypdf_at_or_above_floor() -> None:
    text = (_ROOT / ".github" / "workflows" / "privacy-gates.yml").read_text(
        encoding="utf-8"
    )
    match = re.search(r'"pypdf>=([0-9][0-9.]*),<8"', text)
    assert match, "privacy-gates.yml must pin the PHI artifact-scan pypdf floor"
    assert _version(match.group(1)) >= _MIN
