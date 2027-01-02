"""Contract tests for local-only privacy tool wrappers."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from scripts.privacy_tools import common, dicom, hounddog, media, phiscan
from scripts.privacy_tools.common import CommandResult, ToolStatus


def _write_report_from_command(command: list[str], payload: object) -> None:
    flag = "--output" if command[0] == "dicom-tool" else "--report-path"
    report_path = Path(command[command.index(flag) + 1])
    report_path.write_text(json.dumps(payload), encoding="utf-8")
    report_path.chmod(0o600)


def test_missing_tool_is_skip(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(dicom, "resolve_executable", lambda _name: None)

    result = dicom.run_dicom_review(tmp_path / "fixture.dcm")

    assert result.status is ToolStatus.SKIP
    assert result.reason == "tool-missing"


@pytest.mark.parametrize(
    ("payload", "returncode", "expected"),
    [
        ({"tag_findings": [], "pixel_findings": []}, 0, ToolStatus.CLEAN),
        (
            {"tag_findings": [{"value": "MATCHED-CANARY"}], "pixel_findings": [{}]},
            1,
            ToolStatus.FINDINGS,
        ),
    ],
)
def test_dicom_clean_and_findings_are_redacted(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    payload: object,
    returncode: int,
    expected: ToolStatus,
) -> None:
    monkeypatch.setattr(dicom, "resolve_executable", lambda _name: "dicom-tool")

    def fake_run(command: list[str], **_kwargs: object) -> CommandResult:
        _write_report_from_command(command, payload)
        return CommandResult(returncode, "MATCHED-CANARY", "MATCHED-CANARY")

    monkeypatch.setattr(dicom, "run_command", fake_run)
    result = dicom.run_dicom_review(tmp_path / "fixture.dcm")

    assert result.status is expected
    assert "MATCHED-CANARY" not in result.summary()
    assert "MATCHED-CANARY" not in repr(result)


def test_malformed_report_is_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(dicom, "resolve_executable", lambda _name: "dicom-tool")

    def fake_run(command: list[str], **_kwargs: object) -> CommandResult:
        report_path = Path(command[command.index("--output") + 1])
        report_path.write_text("not-json MATCHED-CANARY", encoding="utf-8")
        report_path.chmod(0o600)
        return CommandResult(0, "", "")

    monkeypatch.setattr(dicom, "run_command", fake_run)

    result = dicom.run_dicom_review(tmp_path / "fixture.dcm")

    assert result.status is ToolStatus.ERROR
    assert result.reason == "report-invalid"
    assert "MATCHED-CANARY" not in result.summary()


def test_timeout_is_error_without_output(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(dicom, "resolve_executable", lambda _name: "dicom-tool")
    monkeypatch.setattr(
        dicom,
        "run_command",
        lambda *_args, **_kwargs: CommandResult(
            124, "MATCHED-CANARY", "", timed_out=True
        ),
    )

    result = dicom.run_dicom_review(tmp_path / "fixture.dcm")

    assert result.status is ToolStatus.ERROR
    assert result.reason == "timeout"
    assert "MATCHED-CANARY" not in result.summary()


@pytest.mark.skipif(os.name == "nt", reason="POSIX permission bits")
def test_private_report_rejects_group_permissions(tmp_path: Path) -> None:
    report = tmp_path / "report.json"
    report.write_text("{}", encoding="utf-8")
    report.chmod(0o640)

    with pytest.raises(PermissionError, match="report_not_private"):
        common.load_private_json(report)


def test_protected_workspace_cleans_up_on_error() -> None:
    workspace: Path | None = None
    with (
        pytest.raises(RuntimeError),
        common.protected_workspace("dvv-cleanup-test-") as created,
    ):
        workspace = created
        (created / "raw.txt").write_text("MATCHED-CANARY", encoding="utf-8")
        raise RuntimeError

    assert workspace is not None
    assert not workspace.exists()


KNOWN = f"v1:{'a' * 64}"
OTHER = f"v1:{'b' * 64}"


def _flow(fingerprint: object) -> dict[str, object]:
    return {
        "fingerprint": fingerprint,
        "severity": "info",
        "scope": "MATCHED-CANARY",
        "data_sink_id": "logs",
        "code_segment": {
            "rel_file_path": "core/a.py", "line_start": 7, "content": "MATCHED-CANARY"
        },
        "data_elements": [{"data_element_id": "username", "traces": ["MATCHED-CANARY"]}],
    }


def _run_hounddog(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    flows: list[object],
    *,
    installed: str = "5.5.0",
    version_exit: int = 0,
    update_baseline: bool = False,
    exit_code: int = 0,
    format_version: object = 1,
) -> tuple[common.PrivacyToolResult, list[tuple[list[str], dict[str, str]]]]:
    config = tmp_path / "config.json"
    config.write_text(
        json.dumps(
            {
                "data_elements": ["medical-record-number"],
                "data_sinks": ["logs"],
            }
        ),
        encoding="utf-8",
    )
    baseline = tmp_path / "baseline.json"
    baseline.write_text(json.dumps({"fingerprints": [KNOWN]}), encoding="utf-8")
    monkeypatch.setenv("HOUNDDOG_API_KEY", "synthetic")
    monkeypatch.setattr(hounddog, "resolve_executable", lambda _name: "hounddog-tool")
    observed: list[tuple[list[str], dict[str, str]]] = []

    def fake_run(
        command: list[str], *, environment: dict[str, str], **_kwargs: object
    ) -> CommandResult:
        observed.append((command, environment))
        if "--version" in command:
            return CommandResult(version_exit, installed, "")
        report = Path(command[command.index("--output-path") + 1])
        report.write_text(
            json.dumps({"format_version": format_version, "dataflows": flows}),
            encoding="utf-8",
        )
        report.chmod(0o600)
        return CommandResult(exit_code, "MATCHED-CANARY", "")

    monkeypatch.setattr(hounddog, "run_command", fake_run)
    result = hounddog.run_hounddog(
        tmp_path,
        config_path=config,
        baseline_path=baseline,
        required_version="5.5.0",
        update_baseline=update_baseline,
    )
    return result, observed


def test_hounddog_enforces_local_no_git_and_redacts(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    result, observed = _run_hounddog(monkeypatch, tmp_path, [_flow(OTHER)])

    assert result.status is ToolStatus.FINDINGS
    command = observed[-1][0]
    for flag in (
        "--local", "--no-error-reports", "--no-git",
        "--include-data-element", "--include-data-sink",
    ):
        assert flag in command
    assert "MATCHED-CANARY" not in result.summary()
    for _command, environment in observed:
        assert "HOUNDDOG_API_KEY" not in environment
        assert environment["HOUNDDOG_DISABLE_AUTOUPDATE"] == "1"
        data_dir = Path(environment["HOUNDDOG_CLI_DATA_DIR"])
        assert data_dir.parent.name.startswith("dvv-hounddog-")
        assert not data_dir.parent.exists()


@pytest.mark.parametrize(
    "installed,version_exit",
    [
        ("3.3.0", 0),
        ("5.5.1", 0),
        ("5.5.0-beta.1", 0),
        ("error: cannot load 5.5.0", 0),
        ("5.5.0", 1),
        ("", 0),
    ],
)
def test_hounddog_version_mismatch_stops_with_instruction(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    installed: str,
    version_exit: int,
) -> None:
    result, observed = _run_hounddog(monkeypatch, tmp_path, [], installed=installed, version_exit=version_exit)

    assert result.status is ToolStatus.ERROR
    assert result.reason == "version-mismatch"
    assert len(observed) == 1  # only --version ran
    message = capsys.readouterr().err
    assert "needs 5.5.0" in message
    assert f"{hounddog.RELEASES_URL}/5.5.0" in message


def test_hounddog_reports_only_flows_missing_from_the_baseline(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    result, _ = _run_hounddog(monkeypatch, tmp_path, [_flow(KNOWN)])
    assert result.status is ToolStatus.CLEAN
    assert result.categories == {"baseline": 1}
    assert capsys.readouterr().out == ""

    flows = [_flow(KNOWN), _flow(OTHER), _flow(None), "malformed"]
    result, _ = _run_hounddog(monkeypatch, tmp_path, flows)
    assert result.status is ToolStatus.FINDINGS
    assert result.finding_count == 3
    assert result.categories == {"new": 3, "baseline": 1}
    output = capsys.readouterr().out
    assert "new flow src/core/a.py:7 username -> logs" in output
    assert "MATCHED-CANARY" not in output


def test_hounddog_baseline_changes_only_on_request(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    baseline = tmp_path / "baseline.json"
    _run_hounddog(monkeypatch, tmp_path, [_flow(OTHER)])
    assert json.loads(baseline.read_text(encoding="utf-8"))["fingerprints"] == [KNOWN]

    result, _ = _run_hounddog(
        monkeypatch, tmp_path, [_flow(OTHER), _flow(None)], update_baseline=True
    )
    assert result.reason == "fingerprint-missing"
    assert json.loads(baseline.read_text(encoding="utf-8"))["fingerprints"] == [KNOWN]

    result, _ = _run_hounddog(
        monkeypatch, tmp_path, [_flow(OTHER)], update_baseline=True
    )
    assert result.reason == "baseline-updated"
    assert json.loads(baseline.read_text(encoding="utf-8")) == {
        "hounddog_version": "5.5.0",
        "fingerprints": [OTHER],
    }


def test_hounddog_missing_baseline_is_an_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    config = tmp_path / "config.json"
    config.write_text('{"data_elements": [], "data_sinks": []}', encoding="utf-8")
    monkeypatch.setattr(hounddog, "resolve_executable", lambda _name: "hounddog-tool")
    result = hounddog.run_hounddog(
        tmp_path,
        config_path=config,
        baseline_path=tmp_path / "missing.json",
        required_version="5.5.0",
    )
    assert result.status is ToolStatus.ERROR
    assert result.reason == "config-invalid"


def test_hooks_do_not_run_hounddog() -> None:
    hooks = Path(__file__).resolve().parent.parent / ".githooks"
    for hook in hooks.iterdir():
        assert "hounddog" not in hook.read_text(encoding="utf-8").lower()


def test_hounddog_tool_failure_is_an_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    result, _ = _run_hounddog(monkeypatch, tmp_path, [], exit_code=1)
    assert result.status is ToolStatus.ERROR
    assert result.reason == "tool-error"


@pytest.mark.parametrize("format_version", [2, True, 1.0, "1", None])
def test_hounddog_unknown_report_format_is_an_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, format_version: object
) -> None:
    result, _ = _run_hounddog(
        monkeypatch, tmp_path, [], format_version=format_version
    )
    assert result.status is ToolStatus.ERROR
    assert result.reason == "report-invalid"


def test_phiscan_uses_staged_materialization_and_private_config(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(phiscan, "resolve_executable", lambda _name: "phi-tool")

    def fake_stage(_root: Path, target: Path) -> int:
        item = target / "item-0000.json"
        item.write_text("MATCHED-CANARY", encoding="utf-8")
        item.chmod(0o600)
        return 1

    def fake_run(command: list[str], **_kwargs: object) -> CommandResult:
        report = Path(command[command.index("--report-path") + 1])
        report.write_text(
            json.dumps(
                {"findings": [{"entity_type": "MRN", "value": "MATCHED-CANARY"}]}
            ),
            encoding="utf-8",
        )
        report.chmod(0o600)
        assert "--quiet" in command
        assert "--no-cache" in command
        return CommandResult(1, "MATCHED-CANARY", "")

    monkeypatch.setattr(phiscan, "staged_data_blobs", fake_stage)
    monkeypatch.setattr(phiscan, "run_command", fake_run)

    result = phiscan.run_phiscan(tmp_path)

    assert result.status is ToolStatus.FINDINGS
    assert result.scanned_count == 1
    assert "MATCHED-CANARY" not in result.summary()


def test_media_metadata_and_ocr_output_are_counted_not_recorded(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(media, "resolve_executable", lambda name: name)

    def fake_run(command: list[str], **_kwargs: object) -> CommandResult:
        if command[0] == "exiftool":
            return CommandResult(0, '[{"Artist":"MATCHED-CANARY"}]', "")
        return CommandResult(
            0, "header\n1\t1\t1\t1\t1\t1\t1\t1\t90\tMATCHED-CANARY", ""
        )

    monkeypatch.setattr(media, "run_command", fake_run)
    result = media.run_media_review(tmp_path / "image.png")

    assert result.status is ToolStatus.FINDINGS
    assert result.categories["embedded-metadata"] == 1
    assert result.categories["ocr-text"] == 1
    assert "MATCHED-CANARY" not in result.summary()


def test_media_review_resolves_relative_path_before_protected_cwd(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    selected = tmp_path / "selected.bin"
    selected.write_bytes(b"synthetic")
    observed: list[Path] = []
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(media, "resolve_executable", lambda name: name)

    def fake_run(command: list[str], **_kwargs: object) -> CommandResult:
        path_index = 2 if command[0] == "exiftool" else 1
        observed.append(Path(command[path_index]))
        output = '[{}]' if command[0] == "exiftool" else "header\n"
        return CommandResult(0, output, "")

    monkeypatch.setattr(media, "run_command", fake_run)
    media.run_media_review(Path("selected.bin"))

    assert observed == [selected, selected]


def test_dicom_review_resolves_relative_path_before_protected_cwd(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    selected = tmp_path / "selected.dcm"
    selected.write_bytes(b"synthetic")
    observed: list[Path] = []
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(dicom, "resolve_executable", lambda _name: "dicom-tool")

    def fake_run(command: list[str], **_kwargs: object) -> CommandResult:
        observed.append(Path(command[1]))
        report = Path(command[command.index("--output") + 1])
        report.write_text(
            json.dumps({"tag_findings": [], "pixel_findings": []}),
            encoding="utf-8",
        )
        report.chmod(0o600)
        return CommandResult(0, "", "")

    monkeypatch.setattr(dicom, "run_command", fake_run)
    dicom.run_dicom_review(Path("selected.dcm"))

    assert observed == [selected]
