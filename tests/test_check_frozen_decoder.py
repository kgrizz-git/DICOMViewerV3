"""Tests for the frozen decoder contract checker."""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from core.decoder_fixture_contract import DECODER_FIXTURE_EXPECTATIONS

_ROOT = Path(__file__).resolve().parents[1]
_SCRIPT = _ROOT / "scripts" / "check_frozen_decoder.py"
_SPEC = importlib.util.spec_from_file_location("check_frozen_decoder", _SCRIPT)
assert _SPEC and _SPEC.loader
_MODULE = importlib.util.module_from_spec(_SPEC)
sys.modules.setdefault("check_frozen_decoder", _MODULE)
_SPEC.loader.exec_module(_MODULE)

_CLASSIC_JPEG_UIDS = _MODULE.CLASSIC_JPEG_TRANSFER_SYNTAX_UIDS


def _make_bundle(tmp_path: Path) -> Path:
    bundle = tmp_path / "bundle"
    gdcm_dir = bundle / "Contents" / "Frameworks"
    gdcm_dir.mkdir(parents=True)
    (gdcm_dir / "libgdcmMSFF.3.2.6.dylib").write_bytes(b"gdcm")
    return bundle


def _make_fixtures(tmp_path: Path) -> Path:
    fixtures = tmp_path / "fixtures"
    fixtures.mkdir()
    for name, _uid in _MODULE.EXPECTED_FIXTURES:
        (fixtures / name).write_bytes(b"fixture")
    return fixtures


def _valid_payload() -> dict[str, object]:
    fixtures = [
        {
            "fixture": name,
            "transfer_syntax_uid": uid,
            "shape": [4, 4],
            "dtype": "uint16",
            "hash_matches": True,
            "diagnostic_matches": True,
            "child_exit_matches": True,
        }
        for name, uid in _MODULE.EXPECTED_FIXTURES
    ]
    backends: dict[str, list[list[str]]] = {}
    for _name, uid in _MODULE.EXPECTED_FIXTURES:
        backends.setdefault(uid, [["GDCM", "3.2.6"]])
    backends["1.2.840.10008.1.2.1"] = []
    backends["1.2.840.10008.1.2.4.80"] = [["JPEG-LS", "1.5.1"]]
    backends["1.2.840.10008.1.2.4.90"] = [["pylibjpeg", "2.0.0"]]
    backends["1.2.840.10008.1.2.5"] = [["RLE", "1.0.0"]]
    return {
        "passed": True,
        "fixture_count": len(_MODULE.EXPECTED_FIXTURES),
        "fixtures": fixtures,
        "decoder_backends": backends,
    }


def _run_checker(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    *,
    payload: dict[str, object] | None = None,
    stdout: bytes | None = None,
    stderr: bytes = b"",
    returncode: int = 0,
    timeout: bool = False,
    launch_failed: bool = False,
    bundle: Path | None = None,
    fixtures: Path | None = None,
    executable: Path | None = None,
    create_executable: bool = True,
    report_file: Path | None = None,
) -> tuple[int, dict[str, object] | None]:
    bundle = bundle if bundle is not None else _make_bundle(tmp_path)
    fixtures = fixtures if fixtures is not None else _make_fixtures(tmp_path)
    executable = executable if executable is not None else bundle / "DICOMViewerV3"
    if create_executable:
        executable.parent.mkdir(parents=True, exist_ok=True)
        executable.write_bytes(b"exe")

    if timeout:

        def fake_run(*_args, **_kwargs):
            raise _MODULE.subprocess.TimeoutExpired(cmd="redacted", timeout=1)

    elif launch_failed:

        def fake_run(*_args, **_kwargs):
            raise OSError

    else:
        body = (
            stdout
            if stdout is not None
            else json.dumps(payload or _valid_payload()).encode()
        )

        def fake_run(*_args, **_kwargs):
            return subprocess.CompletedProcess(
                args=[], returncode=returncode, stdout=body, stderr=stderr
            )

    monkeypatch.setattr(_MODULE.subprocess, "run", fake_run)
    report_file = report_file if report_file is not None else tmp_path / "report.json"
    exit_code = _MODULE.main(
        [
            "--executable",
            str(executable),
            "--fixtures",
            str(fixtures),
            "--bundle",
            str(bundle),
            "--report",
            str(report_file),
        ]
    )
    report = (
        json.loads(report_file.read_text(encoding="utf-8"))
        if report_file.is_file()
        else None
    )
    return exit_code, report


def test_valid_report_passes_and_writes_path_free_evidence(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    exit_code, report = _run_checker(monkeypatch, tmp_path)

    assert exit_code == 0
    assert report is not None
    assert report["check_passed"] is True
    assert report["failures"] == []
    assert report["executable_relative_path"] == "DICOMViewerV3"
    smoke = report["smoke"]
    assert smoke["gdcm_version"] == "3.2.6"
    assert smoke["fixture_count"] == len(_MODULE.EXPECTED_FIXTURES)
    inventory = report["inventory"]
    assert inventory["gdcm_asset_count"] == 1
    asset = inventory["gdcm_assets"][0]
    assert asset["path"] == "Contents/Frameworks/libgdcmMSFF.3.2.6.dylib"
    assert len(asset["sha256"]) == 64
    assert asset["size_bytes"] == 4
    assert _MODULE._is_path_free(report)
    serialized = json.dumps(report)
    assert str(tmp_path) not in serialized
    assert str(tmp_path.parent) not in serialized


def test_wrong_gdcm_version_fails(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    payload = _valid_payload()
    payload["decoder_backends"][_CLASSIC_JPEG_UIDS[0]] = [["GDCM", "3.2.5"]]

    exit_code, report = _run_checker(monkeypatch, tmp_path, payload=payload)

    assert exit_code == 1
    assert report is not None
    assert report["check_passed"] is False
    assert "GDCM_VERSION_MISMATCH" in report["failures"]
    assert report["smoke"]["gdcm_version"] is None


def test_missing_gdcm_backend_for_classic_jpeg_fails(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    payload = _valid_payload()
    payload["decoder_backends"][_CLASSIC_JPEG_UIDS[1]] = [["Pillow", "13.0.0"]]

    exit_code, report = _run_checker(monkeypatch, tmp_path, payload=payload)

    assert exit_code == 1
    assert report is not None
    assert "GDCM_BACKEND_MISSING" in report["failures"]


def test_hash_mismatch_fails(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    payload = _valid_payload()
    payload["fixtures"][0]["hash_matches"] = False

    exit_code, report = _run_checker(monkeypatch, tmp_path, payload=payload)

    assert exit_code == 1
    assert report is not None
    assert "FIXTURE_HASH_MISMATCH" in report["failures"]


@pytest.mark.parametrize(
    ("field", "code"),
    [
        ("diagnostic_matches", "FIXTURE_DIAGNOSTIC_MISMATCH"),
        ("child_exit_matches", "FIXTURE_CHILD_EXIT_MISMATCH"),
        ("transfer_syntax_uid", "FIXTURE_SYNTAX_MISMATCH"),
    ],
)
def test_failed_fixture_flags_fail(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, field: str, code: str
) -> None:
    payload = _valid_payload()
    payload["fixtures"][3][field] = False if field != "transfer_syntax_uid" else "1.2.3"

    exit_code, report = _run_checker(monkeypatch, tmp_path, payload=payload)

    assert exit_code == 1
    assert report is not None
    assert code in report["failures"]


@pytest.mark.parametrize(
    "stderr",
    [b"unexpected native output\n", b"Unsupported JPEG data precision 12\n"],
)
def test_unexpected_top_level_stderr_fails(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, stderr: bytes
) -> None:
    # The 12-bit diagnostic is allowed only for the isolated .51 child process,
    # which the report covers through diagnostic_matches.
    exit_code, report = _run_checker(monkeypatch, tmp_path, stderr=stderr)

    assert exit_code == 1
    assert report is not None
    assert "SMOKE_STDERR_UNEXPECTED" in report["failures"]
    assert report["smoke"]["stderr_empty"] is False


@pytest.mark.parametrize(
    ("stdout", "code"),
    [
        (b"not json\n", "SMOKE_STDOUT_INVALID"),
        (b'{"passed": true}\n', "FIXTURE_SET_MISMATCH"),
    ],
)
def test_invalid_stdout_fails(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, stdout: bytes, code: str
) -> None:
    exit_code, report = _run_checker(monkeypatch, tmp_path, stdout=stdout)

    assert exit_code == 1
    assert report is not None
    assert code in report["failures"]


def test_nonzero_exit_fails(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    exit_code, report = _run_checker(monkeypatch, tmp_path, returncode=1)

    assert exit_code == 1
    assert report is not None
    assert "SMOKE_EXIT_NONZERO" in report["failures"]


def test_timeout_fails(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    exit_code, report = _run_checker(monkeypatch, tmp_path, timeout=True)

    assert exit_code == 1
    assert report is not None
    assert report["failures"] == ["SMOKE_TIMEOUT"]


def test_forbidden_libjpeg_plugin_fails(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    bundle = _make_bundle(tmp_path)
    plugin = bundle / "pylibjpeg_libjpeg" / "plugins" / "libjpeg.so"
    plugin.parent.mkdir(parents=True)
    plugin.write_bytes(b"gpl")

    exit_code, report = _run_checker(monkeypatch, tmp_path, bundle=bundle)

    assert exit_code == 1
    assert report is not None
    assert "FORBIDDEN_JPEG_PLUGIN_PRESENT" in report["failures"]
    assert report["inventory"]["forbidden_jpeg_plugin_paths"] == [
        "pylibjpeg_libjpeg/plugins/libjpeg.so"
    ]


def test_pillow_libjpeg_is_review_only_not_failure(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    bundle = _make_bundle(tmp_path)
    pillow = bundle / "PIL" / ".dylibs" / "libjpeg.62.4.0.dylib"
    pillow.parent.mkdir(parents=True)
    pillow.write_bytes(b"pillow")

    exit_code, report = _run_checker(monkeypatch, tmp_path, bundle=bundle)

    assert exit_code == 0
    assert report is not None
    assert report["inventory"]["other_libjpeg_paths_requiring_component_review"] == [
        "PIL/.dylibs/libjpeg.62.4.0.dylib"
    ]


def test_missing_gdcm_assets_fails(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "README.txt").write_bytes(b"no native libraries")

    exit_code, report = _run_checker(monkeypatch, tmp_path, bundle=bundle)

    assert exit_code == 1
    assert report is not None
    assert "GDCM_ASSETS_MISSING" in report["failures"]


def test_missing_fixture_input_skips_smoke_and_fails(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    fixtures = tmp_path / "fixtures"
    fixtures.mkdir()
    calls = 0

    def fake_run(*_args, **_kwargs):
        nonlocal calls
        calls += 1
        return subprocess.CompletedProcess(
            args=[], returncode=0, stdout=b"{}", stderr=b""
        )

    monkeypatch.setattr(_MODULE.subprocess, "run", fake_run)
    bundle = _make_bundle(tmp_path)
    executable = bundle / "DICOMViewerV3"
    executable.write_bytes(b"exe")
    report_file = tmp_path / "report.json"
    exit_code = _MODULE.main(
        [
            "--executable",
            str(executable),
            "--fixtures",
            str(fixtures),
            "--bundle",
            str(bundle),
            "--report",
            str(report_file),
        ]
    )

    assert exit_code == 1
    assert calls == 0
    report = json.loads(report_file.read_text(encoding="utf-8"))
    assert report["failures"] == ["FIXTURE_INPUT_MISSING"]


def test_missing_executable_fails(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    exit_code, report = _run_checker(monkeypatch, tmp_path, create_executable=False)

    assert exit_code == 1
    assert report is not None
    assert report["failures"] == ["EXECUTABLE_MISSING"]
    assert report["smoke"]["child_exit_code"] is None


def test_executable_outside_bundle_fails(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    exit_code, report = _run_checker(
        monkeypatch, tmp_path, executable=tmp_path / "external-DICOMViewerV3"
    )

    assert exit_code == 1
    assert report is not None
    assert report["failures"] == ["EXECUTABLE_OUTSIDE_BUNDLE"]
    assert report["executable_relative_path"] is None


def test_missing_bundle_fails(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    exit_code, report = _run_checker(
        monkeypatch,
        tmp_path,
        bundle=tmp_path / "missing-bundle",
        executable=tmp_path / "external-DICOMViewerV3",
    )

    assert exit_code == 1
    assert report is not None
    assert "BUNDLE_MISSING" in report["failures"]
    assert report["inventory"]["gdcm_asset_count"] == 0


def test_smoke_launch_oserror_fails(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    exit_code, report = _run_checker(monkeypatch, tmp_path, launch_failed=True)

    assert exit_code == 1
    assert report is not None
    assert report["failures"] == ["SMOKE_LAUNCH_FAILED"]


def test_unwritable_report_path_fails(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    blocker = tmp_path / "blocked"
    blocker.write_bytes(b"not a directory")

    exit_code, report = _run_checker(
        monkeypatch, tmp_path, report_file=blocker / "report.json"
    )

    assert exit_code == 1
    assert report is None


@pytest.mark.parametrize(
    "name",
    [
        "/Users/example/secret.dcm",
        "synthetic prefix /home/example/secret.dcm",
        "synthetic prefix C:\\Users\\example\\secret.dcm",
        "synthetic prefix C:/Users/example/secret.dcm",
        "synthetic prefix \\\\server\\share\\secret.dcm",
    ],
)
def test_absolute_path_in_report_is_not_written(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, name: str
) -> None:
    payload = _valid_payload()
    payload["fixtures"][0]["fixture"] = name

    exit_code, report = _run_checker(monkeypatch, tmp_path, payload=payload)

    assert exit_code == 1
    assert report is None
    assert not (tmp_path / "report.json").exists()


@pytest.mark.parametrize(
    "value",
    [
        "Contents/MacOS/DICOMViewerV3",
        "_internal/gdcm/libgdcmMSFF.dylib",
        "./relative/path",
        "../relative/path",
        "1.2.840.10008.1.2.4.51",
        "frozen-decoder-check/v1",
    ],
)
def test_path_guard_allows_relative_values(value: str) -> None:
    assert _MODULE._is_path_free({"value": value}) is True


def test_path_guard_detects_embedded_absolute_tokens() -> None:
    assert _MODULE._is_path_free({"value": "prefix:/Users/example/x"}) is False
    assert _MODULE._is_path_free({"value": "C:\\Users\\example"}) is False
    assert _MODULE._is_path_free({"value": "\\\\server\\share"}) is False


def test_root_guard_detects_embedded_local_root(tmp_path: Path) -> None:
    root = tmp_path / "bundle"

    assert _MODULE._contains_local_root({"value": str(root)}, (root,)) is True
    assert _MODULE._contains_local_root({"value": "Contents/bundle"}, (root,)) is False
    assert _MODULE._contains_local_root({"value": root.as_posix()}, (root,)) is True


def test_constants_match_release_contract() -> None:
    expected = tuple(
        (item.filename, item.transfer_syntax_uid)
        for item in DECODER_FIXTURE_EXPECTATIONS
    )

    assert expected == _MODULE.EXPECTED_FIXTURES
    assert _MODULE.EXPECTED_GDCM_VERSION == "3.2.6"
    assert _MODULE.CLASSIC_JPEG_TRANSFER_SYNTAX_UIDS == (
        "1.2.840.10008.1.2.4.50",
        "1.2.840.10008.1.2.4.51",
        "1.2.840.10008.1.2.4.57",
        "1.2.840.10008.1.2.4.70",
    )


@pytest.mark.skipif(os.name == "nt", reason="POSIX executable shim")
def test_real_child_process_invocation(tmp_path: Path) -> None:
    bundle = _make_bundle(tmp_path)
    fixtures = _make_fixtures(tmp_path)
    payload_file = bundle / "payload.json"
    payload_file.write_text(json.dumps(_valid_payload()), encoding="utf-8")
    executable = bundle / "DICOMViewerV3"
    executable.write_text(
        '#!/bin/sh\ncat "$(dirname "$0")/payload.json"\n', encoding="utf-8"
    )
    executable.chmod(0o755)
    report_file = tmp_path / "report.json"

    exit_code = _MODULE.main(
        [
            "--executable",
            str(executable),
            "--fixtures",
            str(fixtures),
            "--bundle",
            str(bundle),
            "--report",
            str(report_file),
        ]
    )

    assert exit_code == 0
    report = json.loads(report_file.read_text(encoding="utf-8"))
    assert report["check_passed"] is True
    assert report["smoke"]["fixture_count"] == len(_MODULE.EXPECTED_FIXTURES)
