"""Tests for the --python pass-through in the attribution generator."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[1]
_SCRIPT = _ROOT / "scripts" / "generate_third_party_licenses.py"
_SPEC = importlib.util.spec_from_file_location("generate_third_party_licenses", _SCRIPT)
assert _SPEC and _SPEC.loader
_MODULE = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MODULE)


def _capture(monkeypatch) -> list[list[str]]:
    calls: list[list[str]] = []

    def fake(_python: str, extra: list[str]) -> str:
        calls.append(list(extra))
        return "| Name | License |\n"

    monkeypatch.setattr(_MODULE, "run_pip_licenses", fake)
    return calls


def test_python_option_is_forwarded_to_pip_licenses(
    tmp_path: Path, monkeypatch
) -> None:
    target = tmp_path / "clean-python"
    target.write_text("", encoding="utf-8")
    calls = _capture(monkeypatch)
    out = tmp_path / "THIRD_PARTY_LICENSES.md"

    assert (
        _MODULE.main(
            [
                "--python",
                str(target),
                "--release",
                "--ignore",
                "pip",
                "--output",
                str(out),
            ]
        )
        == 0
    )

    assert calls
    for extra in calls:
        assert extra[extra.index("--python") + 1] == str(target)
    assert out.is_file()


def test_default_inspects_running_interpreter(tmp_path: Path, monkeypatch) -> None:
    calls = _capture(monkeypatch)
    out = tmp_path / "THIRD_PARTY_LICENSES.md"

    assert _MODULE.main(["--output", str(out)]) == 0

    assert calls
    assert all("--python" not in extra for extra in calls)
    assert sys.executable


def test_missing_python_option_fails(tmp_path: Path, monkeypatch) -> None:
    _capture(monkeypatch)
    with pytest.raises(SystemExit):
        _MODULE.main(
            ["--python", str(tmp_path / "missing"), "--output", str(tmp_path / "x.md")]
        )


def test_license_file_flags_follow_the_installed_version(monkeypatch) -> None:
    monkeypatch.setattr(_MODULE.metadata, "version", lambda _name: "6.0.2")
    assert _MODULE._license_files_args() == [
        "--with-license-files",
        "--no-license-path",
    ]
    monkeypatch.setattr(_MODULE.metadata, "version", lambda _name: "5.5.5")
    assert _MODULE._license_files_args() == [
        "--with-license-file",
        "--no-license-path",
    ]


def test_with_texts_uses_the_modern_license_flag(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(_MODULE.metadata, "version", lambda _name: "6.0.2")
    calls = _capture(monkeypatch)
    out = tmp_path / "THIRD_PARTY_LICENSES.md"

    assert _MODULE.main(["--with-texts", "--output", str(out)]) == 0

    assert any("--with-license-files" in extra for extra in calls)
    assert all("--with-license-file" not in extra for extra in calls)


def _fail_with(stderr: str):
    def fake(*_args, **_kwargs):
        raise _MODULE.subprocess.CalledProcessError(1, ["piplicenses"], stderr=stderr)

    return fake


def test_failed_tool_run_reports_a_path_free_diagnostic(monkeypatch, capsys) -> None:
    monkeypatch.setattr(
        _MODULE.subprocess, "run", _fail_with("Traceback\nKeyError: 'license_file'\n")
    )
    with pytest.raises(SystemExit):
        _MODULE.run_pip_licenses("python", [])
    assert "KeyError: 'license_file'" in capsys.readouterr().err


def test_failed_tool_run_withholds_host_paths(monkeypatch, capsys) -> None:
    monkeypatch.setattr(
        _MODULE.subprocess,
        "run",
        _fail_with("Traceback\nFileNotFoundError: /home/runner/work/x\n"),
    )
    with pytest.raises(SystemExit):
        _MODULE.run_pip_licenses("python", [])
    captured = capsys.readouterr()
    assert "detail withheld" in captured.err
    assert "/home/runner" not in captured.err


def test_failed_tool_run_without_output_still_reports(monkeypatch, capsys) -> None:
    monkeypatch.setattr(_MODULE.subprocess, "run", _fail_with(""))
    with pytest.raises(SystemExit):
        _MODULE.run_pip_licenses("python", [])
    assert "no diagnostic output" in capsys.readouterr().err
