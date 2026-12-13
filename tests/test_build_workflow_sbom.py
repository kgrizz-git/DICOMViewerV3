"""Structural checks for the release SBOM evidence steps in build.yml."""

from __future__ import annotations

import re
from pathlib import Path

import yaml

_ROOT = Path(__file__).resolve().parents[1]
_WORKFLOW = yaml.safe_load((_ROOT / ".github" / "workflows" / "build.yml").read_text())

_EVIDENCE_STEPS = [
    "Prepare release evidence environment",
    "Record locked python-gdcm wheel",
    "Generate CycloneDX SBOM for the release environment",
    "Generate pip-licenses attribution for the release environment",
    "Generate Syft SBOM for the frozen bundle",
    "Scan the bundle SBOM with pinned Grype (report-only)",
    "Summarize Grype results (report-only)",
    "Verify release evidence is path-free",
    "Upload release SBOM evidence",
]


def _steps() -> list[dict]:
    return _WORKFLOW["jobs"]["build"]["steps"]


def _by_name(name: str) -> dict:
    return next(step for step in _steps() if step.get("name") == name)


def test_evidence_steps_follow_the_decoder_check_in_order() -> None:
    names = [step.get("name") for step in _steps()]
    decoder = names.index("Verify frozen decoder contract and GDCM inventory")
    indices = [names.index(name) for name in _EVIDENCE_STEPS]
    assert indices == sorted(indices)
    assert min(indices) > decoder
    assert names.index("Download AppImageTool") > max(indices)


def test_every_evidence_step_has_a_timeout() -> None:
    for name in _EVIDENCE_STEPS:
        step = _by_name(name)
        assert isinstance(step.get("timeout-minutes"), int), name
        assert step.get("shell") in (None, "bash"), name


def test_grype_is_report_only_and_never_breaks_the_run() -> None:
    scan = _by_name("Scan the bundle SBOM with pinned Grype (report-only)")
    assert scan["continue-on-error"] is True
    script = scan["run"]
    assert "--skip-missing" in script
    assert "GRYPE_STATUS" in script
    assert "GITHUB_ENV" in script
    assert 'GRYPE_DB_CACHE_DIR="$RUNNER_TEMP/grype-db"' in script
    assert '--rewrite-prefix "$GRYPE_DB_CACHE_DIR=<grype-db>"' in script
    summary = _by_name("Summarize Grype results (report-only)")
    assert summary["if"] == "always()"
    assert "${GRYPE_STATUS:-unknown}" in summary["run"]
    assert "${EVIDENCE_OS:-unknown}" in summary["run"]
    assert "--bundle-sbom" in summary["run"]
    assert "--classified-out" in summary["run"]
    assert "--classified-markdown" in summary["run"]
    assert "--platform" in summary["run"]


def test_artifact_and_release_attachments() -> None:
    upload = _by_name("Upload release SBOM evidence")
    # Success-only: an unsafe artifact must never be uploaded.
    assert "if" not in upload
    assert upload["with"]["name"] == "release-sbom-${{ matrix.os }}"
    assert upload["with"]["retention-days"] == 7
    assert upload["with"]["path"] == "${{ runner.temp }}/release-evidence/"

    for name in (
        "Create Release (Windows, tag push or manual publish)",
        "Create Release (macOS DMG, tag push or manual publish)",
        "Create Release (Linux AppImage, tag push or manual publish)",
    ):
        files = _by_name(name)["with"]["files"]
        assert "*.cdx.json" in files, name
        assert "python-gdcm-wheel-*.json" in files, name
        assert "THIRD_PARTY_LICENSES-*.md" in files, name
        assert "grype" not in files, name
        assert "classified" not in files, name


def test_pinned_actions_versions_and_windows_paths() -> None:
    pin = re.compile(r"^[\w.-]+/[\w.-]+(?:/[\w.-]+)?@[0-9a-f]{40}$")
    for step in _steps():
        uses = step.get("uses")
        if uses:
            assert pin.match(uses), uses

    syft = _by_name("Install pinned Syft")
    assert syft["with"]["syft-version"] == "v1.57.2"
    grype = _by_name("Install pinned Grype")
    assert grype["with"]["grype-version"] == "v0.122.1"
    assert "cache-db" not in grype["with"]

    workflow_text = (_ROOT / ".github" / "workflows" / "build.yml").read_text()
    assert (
        "anchore/sbom-action/download-syft@dfcb83b97731532d72be422cbc51ee64adb6fd56 # v0.24.4"
        in workflow_text
    )
    assert (
        "anchore/scan-action/download-grype@11983a512817154c80a9db660c1a184be7513ed6 # v7.4.3"
        in workflow_text
    )
    assert "to_mixed" in workflow_text
    assert "cygpath -m" in workflow_text
    assert "to_posix" not in workflow_text


def test_evidence_steps_avoid_annotations() -> None:
    for name in _EVIDENCE_STEPS:
        script = _by_name(name).get("run", "")
        assert "::warning::" not in script, name
        assert "::notice::" not in script, name


def test_optional_profile_variables_are_guarded_under_set_u() -> None:
    """Linux/macOS runners lack USERPROFILE/LOCALAPPDATA/APPDATA; `set -u` must not abort."""
    text = (
        Path(__file__).resolve().parents[1] / ".github" / "workflows" / "build.yml"
    ).read_text(encoding="utf-8")
    for name in ("USERPROFILE", "LOCALAPPDATA", "APPDATA", "XDG_CACHE_HOME"):
        assert not re.search(r'"\$' + name + r'"', text), name
