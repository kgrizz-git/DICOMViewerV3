"""Qt-free tests for the release tag/version consistency check."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[1]
_SCRIPTS = _ROOT / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import check_release_version as crv


@pytest.mark.parametrize(
    ("tag", "version"),
    [
        ("v0.5.0", "0.5.0"),
        ("v1.2.3-rc1", "1.2.3-rc1"),
        ("v10.20.30-beta.2", "10.20.30-beta.2"),
    ],
)
def test_matching_tag_and_version_pass(tag: str, version: str) -> None:
    crv.check_release_version(tag, version)


@pytest.mark.parametrize(
    ("tag", "version"),
    [
        ("0.5.0", "0.5.0"),  # missing v prefix
        ("v0.5.0", "0.5.1"),
        ("v0.5.1", "0.5.0"),
        # A pre-release suffix is part of __version__; it is not stripped.
        ("v0.5.0-rc1", "0.5.0"),
        ("v0.5.0", "0.5.0-rc1"),
        ("v01.2.3", "01.2.3"),  # leading zero is outside the strict tag form
        ("v1.2", "1.2"),
        ("v1.2.3-", "1.2.3-"),
    ],
)
def test_mismatched_or_malformed_pair_fails(tag: str, version: str) -> None:
    with pytest.raises(crv.ReleaseVersionError):
        crv.check_release_version(tag, version)


def test_read_version_reads_string_assignment(tmp_path: Path) -> None:
    version_file = tmp_path / "version.py"
    version_file.write_text('__version__ = "1.2.3-rc1"\n', encoding="utf-8")
    assert crv.read_version(version_file) == "1.2.3-rc1"


def test_read_version_rejects_missing_assignment(tmp_path: Path) -> None:
    version_file = tmp_path / "version.py"
    version_file.write_text('APP_VERSION = "1.2.3"\n', encoding="utf-8")
    with pytest.raises(crv.ReleaseVersionError):
        crv.read_version(version_file)


def test_read_version_rejects_non_string_assignment(tmp_path: Path) -> None:
    version_file = tmp_path / "version.py"
    version_file.write_text("__version__ = 123\n", encoding="utf-8")
    with pytest.raises(crv.ReleaseVersionError):
        crv.read_version(version_file)


def test_repository_version_matches_its_own_prefixed_tag() -> None:
    version = crv.read_version(_ROOT / "src" / "version.py")
    crv.check_release_version(f"v{version}", version)


def _run_cli(tag: str, version_file: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            sys.executable,
            str(_SCRIPTS / "check_release_version.py"),
            "--tag",
            tag,
            "--version-file",
            str(version_file),
        ],
        capture_output=True,
        text=True,
        check=False,
    )


def test_cli_passes_for_matching_tag(tmp_path: Path) -> None:
    version_file = tmp_path / "version.py"
    version_file.write_text('__version__ = "1.2.3"\n', encoding="utf-8")
    result = _run_cli("v1.2.3", version_file)
    assert result.returncode == 0
    assert "passed" in result.stdout


def test_cli_fails_for_mismatched_tag(tmp_path: Path) -> None:
    version_file = tmp_path / "version.py"
    version_file.write_text('__version__ = "1.2.3"\n', encoding="utf-8")
    result = _run_cli("v1.2.4", version_file)
    assert result.returncode == 1
    assert "failed" in result.stderr


def test_cli_fails_for_missing_version_file(tmp_path: Path) -> None:
    result = _run_cli("v1.2.3", tmp_path / "missing.py")
    assert result.returncode == 1
    assert "cannot read the version file" in result.stderr
