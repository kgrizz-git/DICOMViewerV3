"""Tests for the frozen decoder contract checker."""

from __future__ import annotations

import importlib.util
import json
import os
import sys
from pathlib import Path
from typing import Any

import pytest

_ROOT = Path(__file__).resolve().parents[1]
_SCRIPT = _ROOT / "scripts" / "check_frozen_decoder.py"
_SPEC = importlib.util.spec_from_file_location("check_frozen_decoder", _SCRIPT)
assert _SPEC and _SPEC.loader
_MODULE = importlib.util.module_from_spec(_SPEC)
sys.modules.setdefault("check_frozen_decoder", _MODULE)
_SPEC.loader.exec_module(_MODULE)

_CLASSIC_JPEG_UIDS = _MODULE.CLASSIC_JPEG_TRANSFER_SYNTAX_UIDS


class _FakeProcess:
    """Stand-in for subprocess.Popen in checker tests."""

    def __init__(self, stdout: bytes, stderr: bytes, returncode: int) -> None:
        self._stdout = stdout
        self._stderr = stderr
        self.returncode = returncode
        self.pid = 2**31 - 1

    def communicate(self, timeout: float | None = None) -> tuple[bytes, bytes]:
        _ = timeout
        return self._stdout, self._stderr

    def kill(self) -> None:
        self.returncode = -9


class _TimeoutProcess(_FakeProcess):
    """First communicate() timed out; the bounded post-kill communicate() reaps."""

    def __init__(self) -> None:
        super().__init__(b"", b"", -9)
        self.timeouts = 0

    def communicate(self, timeout: float | None = None) -> tuple[bytes, bytes]:
        if timeout is not None and self.timeouts == 0:
            self.timeouts += 1
            raise _MODULE.subprocess.TimeoutExpired(cmd="redacted", timeout=timeout)
        return b"", b""


class _StuckReapProcess(_FakeProcess):
    """Every communicate() and wait() times out; only a bounded reap can return."""

    def __init__(self) -> None:
        super().__init__(b"", b"", -9)
        self.timeouts: list[float] = []
        self.wait_timeouts: list[float] = []
        self.killed = False
        self.stdout = None
        self.stderr = None

    def communicate(self, timeout: float | None = None) -> tuple[bytes, bytes]:
        if timeout is None:
            raise AssertionError("post-kill communicate() must be bounded")
        self.timeouts.append(timeout)
        raise _MODULE.subprocess.TimeoutExpired(cmd="redacted", timeout=timeout)

    def kill(self) -> None:
        self.killed = True
        self.returncode = -9

    def wait(self, timeout: float | None = None) -> int:
        if timeout is None:
            return -9
        self.wait_timeouts.append(timeout)
        raise _MODULE.subprocess.TimeoutExpired(cmd="redacted", timeout=timeout)


_SKIP_PERMISSION_TESTS = os.name == "nt" or getattr(os, "geteuid", lambda: -1)() == 0


def _make_bundle(tmp_path: Path) -> Path:
    bundle = tmp_path / "bundle"
    gdcm_dir = bundle / "Contents" / "Frameworks"
    gdcm_dir.mkdir(parents=True)
    (gdcm_dir / "libgdcmMSFF.3.2.6.dylib").write_bytes(b"gdcm")
    return bundle


def _make_fixtures(tmp_path: Path) -> Path:
    fixtures = tmp_path / "fixtures"
    fixtures.mkdir()
    for expected in _MODULE.EXPECTED_FIXTURES:
        (fixtures / expected.filename).write_bytes(b"fixture")
    return fixtures


def _valid_payload() -> dict[str, Any]:
    fixtures = [
        {
            "fixture": expected.filename,
            "transfer_syntax_uid": expected.transfer_syntax_uid,
            "shape": [4, 4],
            "dtype": "uint16",
            "hash_matches": True,
            "diagnostic_matches": True,
            "child_exit_matches": True,
        }
        for expected in _MODULE.EXPECTED_FIXTURES
    ]
    backends: dict[str, list[list[str]]] = {}
    for expected in _MODULE.EXPECTED_FIXTURES:
        backends.setdefault(expected.transfer_syntax_uid, [["GDCM", "3.2.6"]])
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
    payload: dict[str, Any] | None = None,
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
) -> tuple[int, dict[str, Any] | None]:
    bundle = bundle if bundle is not None else _make_bundle(tmp_path)
    fixtures = fixtures if fixtures is not None else _make_fixtures(tmp_path)
    executable = executable if executable is not None else bundle / "RadishDICOMViewer"
    if create_executable:
        executable.parent.mkdir(parents=True, exist_ok=True)
        executable.write_bytes(b"exe")

    if timeout:
        process: _FakeProcess | None = _TimeoutProcess()
        monkeypatch.setattr(_MODULE, "_kill_process_tree", lambda _proc: None)
    elif launch_failed:

        def fake_spawn(*_args: object) -> _FakeProcess:
            raise OSError

        monkeypatch.setattr(_MODULE, "_spawn_smoke", fake_spawn)
        process = None
    else:
        body = (
            stdout
            if stdout is not None
            else json.dumps(payload or _valid_payload()).encode()
        )
        process = _FakeProcess(body, stderr, returncode)

    if process is not None:
        monkeypatch.setattr(_MODULE, "_spawn_smoke", lambda *_args: process)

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
    report: dict[str, Any] | None = (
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
    assert report["executable_relative_path"] == "RadishDICOMViewer"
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


def test_wrong_gdcm_version_on_non_classic_uid_fails(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    payload = _valid_payload()
    payload["decoder_backends"]["1.2.840.10008.1.2.4.90"] = [["GDCM", "3.2.5"]]

    exit_code, report = _run_checker(monkeypatch, tmp_path, payload=payload)

    assert exit_code == 1
    assert report is not None
    assert report["failures"] == ["GDCM_VERSION_MISMATCH"]
    assert report["smoke"]["gdcm_version"] is None


def test_smoke_not_passed_fails(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    payload = _valid_payload()
    payload["passed"] = False

    exit_code, report = _run_checker(monkeypatch, tmp_path, payload=payload)

    assert exit_code == 1
    assert report is not None
    assert report["failures"] == ["SMOKE_NOT_PASSED"]


def test_extra_named_fixture_with_matching_count_fails(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    payload = _valid_payload()
    payload["fixtures"][-1]["fixture"] = "synthetic_extra_unreviewed.dcm"
    assert payload["fixture_count"] == len(payload["fixtures"])

    exit_code, report = _run_checker(monkeypatch, tmp_path, payload=payload)

    assert exit_code == 1
    assert report is not None
    assert "FIXTURE_SET_MISMATCH" in report["failures"]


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


def test_metadata_and_libs_forbidden_shapes_fail_bundle(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    bundle = _make_bundle(tmp_path)
    for relative in (
        "pylibjpeg_libjpeg-2.4.0.dist-info/METADATA",
        "pylibjpeg_libjpeg.libs/libjpeg-9e5c.dylib",
    ):
        path = bundle / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"gpl")

    exit_code, report = _run_checker(monkeypatch, tmp_path, bundle=bundle)

    assert exit_code == 1
    assert report is not None
    forbidden = report["inventory"]["forbidden_jpeg_plugin_paths"]
    assert "pylibjpeg_libjpeg-2.4.0.dist-info/METADATA" in forbidden
    assert "pylibjpeg_libjpeg.libs/libjpeg-9e5c.dylib" in forbidden
    assert (
        "pylibjpeg_libjpeg.libs/libjpeg-9e5c.dylib"
        not in report["inventory"]["other_libjpeg_paths_requiring_component_review"]
    )


def test_benign_pylibjpeg_python_module_does_not_fail(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    bundle = _make_bundle(tmp_path)
    module = bundle / "_internal" / "pylibjpeg" / "libjpeg.py"
    module.parent.mkdir(parents=True)
    module.write_bytes(b"# benign plugin module")

    exit_code, report = _run_checker(monkeypatch, tmp_path, bundle=bundle)

    assert exit_code == 0
    assert report is not None
    assert report["inventory"]["forbidden_jpeg_plugin_paths"] == []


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

    def fake_spawn(*_args: object) -> _FakeProcess:
        nonlocal calls
        calls += 1
        return _FakeProcess(b"{}", b"", 0)

    monkeypatch.setattr(_MODULE, "_spawn_smoke", fake_spawn)
    bundle = _make_bundle(tmp_path)
    executable = bundle / "RadishDICOMViewer"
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
        monkeypatch, tmp_path, executable=tmp_path / "external-RadishDICOMViewer"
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
        executable=tmp_path / "external-RadishDICOMViewer",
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


def test_inventory_read_failure_is_sanitized(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    bundle = _make_bundle(tmp_path)
    fixtures = _make_fixtures(tmp_path)
    executable = bundle / "RadishDICOMViewer"
    executable.write_bytes(b"exe")
    monkeypatch.setattr(
        _MODULE,
        "_spawn_smoke",
        lambda *_args: _FakeProcess(json.dumps(_valid_payload()).encode(), b"", 0),
    )

    def unreadable(*_args: object) -> list[Path]:
        raise OSError

    monkeypatch.setattr(_MODULE, "bundle_files", unreadable)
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
    report = json.loads(report_file.read_text(encoding="utf-8"))
    assert report["failures"] == ["INVENTORY_READ_FAILED"]
    assert report["inventory"]["gdcm_asset_count"] == 0


@pytest.mark.skipif(
    _SKIP_PERMISSION_TESTS, reason="requires POSIX permissions as non-root"
)
def test_denied_subtree_reports_inventory_read_failed(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    bundle = _make_bundle(tmp_path)
    fixtures = _make_fixtures(tmp_path)
    denied = bundle / "denied"
    denied.mkdir()
    (denied / "libgdcm_hidden.dylib").write_bytes(b"hidden")
    denied.chmod(0o000)
    try:
        exit_code, report = _run_checker(
            monkeypatch, tmp_path, bundle=bundle, fixtures=fixtures
        )
    finally:
        denied.chmod(0o700)

    assert exit_code == 1
    assert report is not None
    assert report["failures"] == ["INVENTORY_READ_FAILED"]

    # Control: the same tree is readable again once the permission is restored.
    exit_code, report = _run_checker(
        monkeypatch, tmp_path, bundle=bundle, fixtures=fixtures
    )
    assert exit_code == 0
    assert report is not None
    assert report["inventory"]["gdcm_asset_count"] >= 2


def test_timeout_kills_process_tree(monkeypatch: pytest.MonkeyPatch) -> None:
    process = _TimeoutProcess()
    killed: list[object] = []
    monkeypatch.setattr(_MODULE, "_spawn_smoke", lambda *_args: process)
    monkeypatch.setattr(_MODULE, "_kill_process_tree", lambda proc: killed.append(proc))

    outcome = _MODULE._run_smoke(Path("exe"), Path("fixtures"), 1)

    assert outcome.timed_out is True
    assert outcome.exit_code is None
    assert killed == [process]
    assert process.timeouts == 1


def test_spawn_uses_new_process_group(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, Any] = {}

    def fake_popen(*_args: object, **kwargs: Any) -> _FakeProcess:
        captured.update(kwargs)
        return _FakeProcess(b"", b"", 0)

    monkeypatch.setattr(_MODULE.subprocess, "Popen", fake_popen)

    _MODULE._spawn_smoke(Path("exe"), Path("fixtures"))

    if "creationflags" in captured:
        assert captured["creationflags"] == getattr(
            _MODULE.subprocess, "CREATE_NEW_PROCESS_GROUP", 0
        )
    else:
        assert captured["start_new_session"] is True


def test_post_kill_reap_is_bounded(monkeypatch: pytest.MonkeyPatch) -> None:
    process = _StuckReapProcess()
    killed: list[object] = []
    monkeypatch.setattr(_MODULE, "_spawn_smoke", lambda *_args: process)
    monkeypatch.setattr(_MODULE, "_kill_process_tree", lambda proc: killed.append(proc))

    outcome = _MODULE._run_smoke(Path("exe"), Path("fixtures"), 1)

    assert outcome.timed_out is True
    assert outcome.exit_code is None
    assert killed == [process]
    assert process.timeouts == [1, _MODULE.POST_KILL_REAP_SECONDS]
    assert process.wait_timeouts == [_MODULE.POST_KILL_REAP_SECONDS]
    assert process.killed is True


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


@pytest.mark.skipif(os.name == "nt", reason="POSIX executable shim")
def test_real_child_process_invocation(tmp_path: Path) -> None:
    bundle = _make_bundle(tmp_path)
    fixtures = _make_fixtures(tmp_path)
    payload_file = bundle / "payload.json"
    payload_file.write_text(json.dumps(_valid_payload()), encoding="utf-8")
    executable = bundle / "RadishDICOMViewer"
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
