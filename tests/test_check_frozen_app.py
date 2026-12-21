"""Tests for the built-application smoke and its checker."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from scripts import check_frozen_app as checker

_FIXTURES = _ROOT / "tests" / "fixtures" / "dicom_decoder"
_PASSING: dict[str, Any] = {
    "schema": checker.APP_SCHEMA,
    "passed": True,
    "frozen": True,
    "streams_missing": True,
    "opened": True,
    "counts": dict(checker.EXPECTED_COUNTS),
    "exports": dict.fromkeys(checker.EXPORT_FORMATS, True),
    "scenarios": dict.fromkeys(checker.REQUIRED_SCENARIOS, True),
    "failures": [],
}


def _evaluate(**changes: Any) -> tuple[list[str], dict[str, object]]:
    return checker._evaluate({**_PASSING, **changes}, detached=True, allow_source=False)


def test_application_opens_folder_and_exports_from_source() -> None:
    result = checker.run_once(
        [sys.executable, str(_ROOT / "src" / "main.py")],
        _FIXTURES,
        180,
        allow_source=True,
    )
    assert result["failures"] == [], result


def test_passing_report_has_no_failures() -> None:
    assert _evaluate()[0] == []


@pytest.mark.parametrize(
    ("changes", "code"),
    [
        ({"frozen": False}, "NOT_FROZEN"),
        ({"streams_missing": False}, "STREAMS_PRESENT"),
        ({"opened": False}, "OPEN_FAILED"),
        ({"counts": {"studies": 1}}, "COUNTS_MISMATCH"),
        ({"exports": {"TXT": True, "CSV": True}}, "EXPORT_FAILED"),
        ({"passed": False}, "APP_REPORTED_FAILURE"),
        ({"failures": ["UNEXPECTED_DIALOG"]}, "APP_REPORTED_FAILURE"),
    ],
)
def test_bad_reports_fail_with_fixed_codes(changes: dict[str, Any], code: str) -> None:
    assert _evaluate(**changes)[0] == [code]
    assert code in checker.FAILURE_MESSAGES


def test_details_keep_module_names_and_redact_everything_else() -> None:
    module = "EXCEPTION:ModuleNotFoundError:core.loading_pipeline_async"
    details = _evaluate(
        failures=[module, "CINE_MP4_TIMEOUT", "/Users/private/file.dcm", 3]
    )[1]["details"]
    assert details == [module, "CINE_MP4_TIMEOUT", "REDACTED", "REDACTED"]


class _Process:
    def __init__(self, exit_code: int | None) -> None:
        self._exit_code = exit_code

    def wait(self, timeout: float) -> int:
        if self._exit_code is None:
            raise subprocess.TimeoutExpired("app", timeout)
        return self._exit_code


def _fake_spawn(
    monkeypatch: pytest.MonkeyPatch, process: _Process, payload: object | None
) -> list[dict[str, str]]:
    environments: list[dict[str, str]] = []

    def spawn(
        command: list[str], environment: dict[str, str], *, detached: bool
    ) -> _Process:
        environments.append(environment)
        profile = Path(environment["APPDATA"])
        seeded = profile / "DICOMViewerV3" / "dicom_viewer_config.json"
        assert json.loads(seeded.read_text(encoding="utf-8")) == checker.SEED_CONFIG
        if payload is not None:
            Path(command[-1]).write_text(json.dumps(payload), encoding="utf-8")
        return process

    monkeypatch.setattr(checker, "_spawn", spawn)
    return environments


def test_run_uses_a_throwaway_profile(monkeypatch: pytest.MonkeyPatch) -> None:
    environments = _fake_spawn(monkeypatch, _Process(0), _PASSING)
    assert checker.run_once(["app"], _FIXTURES, 1)["failures"] == []
    profile = environments[0]["HOME"]
    for name in ("APPDATA", "LOCALAPPDATA", "XDG_STATE_HOME", "XDG_CONFIG_HOME"):
        assert environments[0][name].startswith(profile)
    assert not Path(profile).exists()


def test_timeout_kills_the_process_tree(monkeypatch: pytest.MonkeyPatch) -> None:
    process = _Process(None)
    killed: list[object] = []
    _fake_spawn(monkeypatch, process, None)
    monkeypatch.setattr(checker, "_kill_process_tree", killed.append)
    result = checker.run_once(["app"], _FIXTURES, 1)
    assert killed == [process]
    assert result["failures"] == ["TIMEOUT", "REPORT_MISSING"]


def test_crash_without_report_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    _fake_spawn(monkeypatch, _Process(3), None)
    result = checker.run_once(["app"], _FIXTURES, 1)
    assert result["failures"] == ["REPORT_MISSING", "EXIT_NONZERO"]


def test_launch_failure_is_reported(tmp_path: Path) -> None:
    result = checker.run_once([str(tmp_path / "missing")], _FIXTURES, 1)
    assert result["failures"] == ["LAUNCH_FAILED"]


def test_missing_executable_fails_with_a_report(tmp_path: Path) -> None:
    report = tmp_path / "report.json"
    arguments = ["--executable", str(tmp_path / "missing"), "--fixtures", str(_FIXTURES)]
    assert checker.main([*arguments, "--report", str(report)]) == 1
    assert json.loads(report.read_text(encoding="utf-8"))["failures"] == [
        "EXECUTABLE_MISSING"
    ]


def test_failed_or_missing_scenario_fails_the_check() -> None:
    failed = dict.fromkeys(checker.REQUIRED_SCENARIOS, True) | {"mpr": False}
    assert "SCENARIO_FAILED" in _evaluate(scenarios=failed)[0]
    assert "SCENARIO_FAILED" in _evaluate(scenarios={})[0]
    assert _evaluate()[0] == []


def test_checker_expectations_match_the_app_smoke() -> None:
    from pydicom import dcmread

    from app_smoke_scenarios import SCENARIOS, SYNTHETIC_CT_SLICES

    fixtures = list(_FIXTURES.glob("*.dcm"))
    studies = set()
    series = set()
    for path in fixtures:
        dataset = dcmread(path, stop_before_pixels=True)
        studies.add(str(dataset.StudyInstanceUID))
        series.add((str(dataset.StudyInstanceUID), str(dataset.SeriesInstanceUID)))
    actual_counts = {
        "studies": len(studies) + 1,
        "series": len(series) + 1,
        "instances": len(fixtures) + SYNTHETIC_CT_SLICES,
    }
    assert actual_counts == checker.EXPECTED_COUNTS
    assert tuple(SCENARIOS) == checker.REQUIRED_SCENARIOS


def test_checker_app_schema_matches_frozen_smoke() -> None:
    from frozen_app_smoke import REPORT_SCHEMA

    assert checker.APP_SCHEMA == REPORT_SCHEMA
