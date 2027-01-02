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


def _flow(*origins: tuple[str, str]) -> dict[str, object]:
    return {
        "content": "MATCHED-CANARY",
        "data_elements": [
            {
                "data_element_id": element,
                "traces": [{"code_segment": {"rel_file_path": path}}],
            }
            for element, path in origins
        ],
    }


REVIEWED = ("username", "utils/redactor.py")


def _run_hounddog(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    flows: list[object],
    *,
    installed: str = "5.5.0",
    exit_code: int = 0,
    format_version: int = 1,
) -> tuple[common.PrivacyToolResult, list[tuple[list[str], dict[str, str]]]]:
    config = tmp_path / "config.json"
    config.write_text(
        json.dumps(
            {
                "data_elements": ["medical-record-number"],
                "data_sinks": ["logs"],
                "reviewed_sources": [
                    {"data_element": REVIEWED[0], "path": REVIEWED[1], "reason": "test"}
                ],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("HOUNDDOG_API_KEY", "synthetic")
    monkeypatch.setattr(hounddog, "resolve_executable", lambda _name: "hounddog-tool")
    observed: list[tuple[list[str], dict[str, str]]] = []

    def fake_run(
        command: list[str], *, environment: dict[str, str], **_kwargs: object
    ) -> CommandResult:
        observed.append((command, environment))
        if "--version" in command:
            return CommandResult(0, installed, "")
        report = Path(command[command.index("--output-path") + 1])
        report.write_text(
            json.dumps({"format_version": format_version, "dataflows": flows}),
            encoding="utf-8",
        )
        report.chmod(0o600)
        return CommandResult(exit_code, "MATCHED-CANARY", "")

    monkeypatch.setattr(hounddog, "run_command", fake_run)
    result = hounddog.run_hounddog(
        tmp_path, config_path=config, required_version="5.5.0"
    )
    return result, observed


def test_hounddog_enforces_local_no_git_and_redacts(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    result, observed = _run_hounddog(monkeypatch, tmp_path, [_flow()])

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


@pytest.mark.parametrize("installed", ["3.3.0", "5.5.1", "not a version"])
def test_hounddog_version_mismatch_stops_with_instruction(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    installed: str,
) -> None:
    result, observed = _run_hounddog(monkeypatch, tmp_path, [], installed=installed)

    assert result.status is ToolStatus.ERROR
    assert result.reason == "version-mismatch"
    assert len(observed) == 1  # only --version ran
    message = capsys.readouterr().err
    assert "needs 5.5.0" in message
    assert f"{hounddog.RELEASES_URL}/5.5.0" in message


def test_hounddog_separates_only_fully_reviewed_flows(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    reviewed = _flow(REVIEWED)
    unreviewed = [
        _flow(REVIEWED, ("medical-record-number", "core/other.py")),
        _flow(("username", "core/other.py")),
        _flow(("medical-record-number", REVIEWED[1])),
        _flow(),
        {"data_elements": [{"data_element_id": "username", "traces": []}]},
        "malformed",
    ]

    result, _ = _run_hounddog(monkeypatch, tmp_path, [reviewed])
    assert result.status is ToolStatus.CLEAN
    assert result.categories == {"reviewed": 1}

    result, _ = _run_hounddog(monkeypatch, tmp_path, [reviewed, *unreviewed])
    assert result.status is ToolStatus.FINDINGS
    assert result.finding_count == len(unreviewed)
    assert result.categories == {"dataflow": len(unreviewed), "reviewed": 1}


@pytest.mark.parametrize(
    "options,reason",
    [({"exit_code": 1}, "tool-error"), ({"format_version": 2}, "report-invalid")],
)
def test_hounddog_failures_are_errors(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, options: dict[str, int], reason: str
) -> None:
    result, _ = _run_hounddog(
        monkeypatch,
        tmp_path,
        [],
        exit_code=options.get("exit_code", 0),
        format_version=options.get("format_version", 1),
    )
    assert result.status is ToolStatus.ERROR
    assert result.reason == reason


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
