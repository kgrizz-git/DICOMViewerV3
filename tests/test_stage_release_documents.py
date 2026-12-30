"""Qt-free tests for staging release archive documents."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[1]
_SCRIPTS = _ROOT / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import stage_release_documents as srd


def _make_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    (repo / "dev-docs" / "info").mkdir(parents=True)
    (repo / "CHANGELOG.md").write_text("# Changelog\n", encoding="utf-8")
    (repo / "dev-docs" / "info" / "BUNDLED_PACKAGES_AND_FONTS_LICENSES.md").write_text(
        "# Bundled licenses\n", encoding="utf-8"
    )
    (repo / "LICENSE").write_text("License\n", encoding="utf-8")
    return repo


def test_stages_changelog_tracked_notice_and_license(tmp_path: Path) -> None:
    repo = _make_repo(tmp_path)
    dest = tmp_path / "stage"
    staged = srd.stage_release_documents(dest, repo)
    assert staged.copied == (
        "CHANGELOG.md",
        "BUNDLED_PACKAGES_AND_FONTS_LICENSES.md",
        "LICENSE",
    )
    assert (dest / "CHANGELOG.md").is_file()
    assert (dest / "BUNDLED_PACKAGES_AND_FONTS_LICENSES.md").is_file()
    assert (dest / "LICENSE").read_text(encoding="utf-8") == "License\n"


def test_prefers_generated_third_party_licenses(tmp_path: Path) -> None:
    repo = _make_repo(tmp_path)
    (repo / "THIRD_PARTY_LICENSES.md").write_text("# Generated\n", encoding="utf-8")
    dest = tmp_path / "stage"
    staged = srd.stage_release_documents(dest, repo)
    assert staged.copied == ("CHANGELOG.md", "THIRD_PARTY_LICENSES.md", "LICENSE")
    assert not (dest / "BUNDLED_PACKAGES_AND_FONTS_LICENSES.md").exists()


def test_requires_changelog(tmp_path: Path) -> None:
    repo = _make_repo(tmp_path)
    (repo / "CHANGELOG.md").unlink()
    with pytest.raises(srd.ReleaseDocumentError):
        srd.stage_release_documents(tmp_path / "stage", repo)


def test_requires_a_third_party_notice(tmp_path: Path) -> None:
    repo = _make_repo(tmp_path)
    (repo / "dev-docs" / "info" / "BUNDLED_PACKAGES_AND_FONTS_LICENSES.md").unlink()
    with pytest.raises(srd.ReleaseDocumentError):
        srd.stage_release_documents(tmp_path / "stage", repo)


def test_requires_the_project_license(tmp_path: Path) -> None:
    repo = _make_repo(tmp_path)
    (repo / "LICENSE").unlink()
    dest = tmp_path / "stage"
    with pytest.raises(srd.ReleaseDocumentError, match="LICENSE is missing"):
        srd.stage_release_documents(dest, repo)
    assert not dest.exists()


def test_cli_stages_documents(tmp_path: Path) -> None:
    repo = _make_repo(tmp_path)
    dest = tmp_path / "stage"
    result = subprocess.run(
        [
            sys.executable,
            str(_SCRIPTS / "stage_release_documents.py"),
            "--dest",
            str(dest),
            "--repo-root",
            str(repo),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0
    assert "Staged release documents" in result.stdout
    assert (dest / "CHANGELOG.md").is_file()


@pytest.mark.parametrize("name", ["LICENSE.txt", "LICENSE.md"])
def test_copies_alternate_license_names(tmp_path: Path, name: str) -> None:
    repo = _make_repo(tmp_path)
    (repo / "LICENSE").unlink()
    (repo / name).write_text("License\n", encoding="utf-8")
    dest = tmp_path / "stage"
    staged = srd.stage_release_documents(dest, repo)
    assert staged.copied[-1] == name
    assert (dest / name).is_file()
