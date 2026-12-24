"""Structural checks for the grype job in ci.yml.

Pins that the grype job has no PR comment step and no
`pull-requests: write` permission, while its scan, SARIF validation, and
SARIF upload to GitHub Security remain. The semgrep PR comment step is
unchanged.
"""

from __future__ import annotations

from pathlib import Path

import yaml

_ROOT = Path(__file__).resolve().parents[1]
_CI = _ROOT / ".github" / "workflows" / "ci.yml"
_CI_TEXT = _CI.read_text(encoding="utf-8")
_WORKFLOW = yaml.safe_load(_CI_TEXT)


def _grype_job() -> dict:
    return _WORKFLOW["jobs"]["grype"]


def _step_names(job: dict) -> list[str]:
    return [step.get("name") for step in job["steps"]]


def test_grype_job_permissions_omit_pull_requests() -> None:
    assert _grype_job()["permissions"] == {
        "actions": "read",
        "contents": "read",
        "security-events": "write",
    }


def test_grype_job_keeps_scan_validate_and_upload_steps() -> None:
    assert _step_names(_grype_job()) == [
        "Checkout repository",
        "Run Grype scan",
        "Validate Grype SARIF for upload",
        "Upload Grype SARIF to GitHub Security",
    ]


def test_ci_yml_has_no_grype_pr_comment_artifacts() -> None:
    for needle in (
        "Comment on PR with CVE results",
        "CVE-UNKNOWN",
        "Dependency Vulnerability Scan",
    ):
        assert needle not in _CI_TEXT


def test_semgrep_pr_comment_step_is_kept() -> None:
    assert "Comment on PR with results" in _step_names(_WORKFLOW["jobs"]["semgrep"])


def test_grype_scan_and_upload_details() -> None:
    steps = {step.get("name"): step for step in _grype_job()["steps"]}
    scan = steps["Run Grype scan"]
    assert scan["with"]["fail-build"] is False
    assert scan["with"]["severity-cutoff"] == "high"
    upload = steps["Upload Grype SARIF to GitHub Security"]
    assert upload["with"]["sarif_file"] == "grype-upload.sarif"
    assert upload["with"]["category"] == "grype"


def test_grype_upload_is_blocking_and_runs_outside_pull_requests() -> None:
    """The upload is now the job's only findings channel, so pin its guard.

    Without the event-name disjunction the upload is skipped on every push to
    main; with `continue-on-error` a failed upload would look like "no findings".
    """
    steps = {step.get("name"): step for step in _grype_job()["steps"]}
    upload = steps["Upload Grype SARIF to GitHub Security"]
    assert upload["if"] == (
        "always() && steps.grype_sarif.outputs.upload == 'true' && "
        "(github.event_name != 'pull_request' || "
        "github.event.pull_request.head.repo.full_name == github.repository)"
    )
    assert "continue-on-error" not in upload
