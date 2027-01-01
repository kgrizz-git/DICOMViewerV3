"""Tests for the --python pass-through in the attribution generator."""

from __future__ import annotations

import importlib.metadata as metadata
import importlib.util
import re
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


# These runtime wheels cover legacy, undeclared dist-info LICENSE files and
# a modern declared license in dist-info/licenses. No license text is vendored
# in the test; the independently installed wheel is the source of truth.
_LICENSE_WITNESSES = ("defusedxml", "py-linq", "six", "pydicom")


def _normalized_name(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _installed_license(distribution: metadata.Distribution) -> str:
    """Read the witness's actual installed LICENSE, independently of pip-licenses."""
    candidates = [
        path
        for path in distribution.files or ()
        if path.name.upper() in {"LICENSE", "LICENSE.TXT", "LICENSE.MD"}
        and any(part.endswith(".dist-info") for part in path.parts)
        and ".." not in path.parts
    ]
    assert len(candidates) == 1, (
        f"Review license witness layout for {distribution.metadata['Name']}"
    )
    text = distribution.locate_file(candidates[0]).read_text(encoding="utf-8")
    assert len(text.strip()) > 100, "Witness must contain a full license text"
    return " ".join(text.split())


def test_real_attribution_preserves_installed_license_texts(tmp_path: Path) -> None:
    """Exercise the installed tool and release CLI, not a mocked subprocess.

    Run against actual hash-locked runtime packages in the dev environment
    (CI installs requirements-dev.txt). Restrict the report to four witnesses
    to avoid coupling this test to unrelated tools or known incomplete metadata.
    """
    witnesses = [metadata.distribution(name) for name in _LICENSE_WITNESSES]
    names = {_normalized_name(dist.metadata["Name"]) for dist in witnesses}
    ignore = sorted(
        {
            dist.metadata["Name"]
            for dist in metadata.distributions()
            if _normalized_name(dist.metadata["Name"]) not in names
        }
    )
    output = tmp_path / "THIRD_PARTY_LICENSES.md"
    assert (
        _MODULE.main(
            [
                "--python",
                sys.executable,
                "--release",
                "--with-texts",
                "--ignore",
                *ignore,
                "--output",
                str(output),
            ]
        )
        == 0
    )

    report = output.read_text(encoding="utf-8")
    _, marker, sections = report.partition("\n## Full license texts\n")
    assert marker, "Release attribution report omits the full-text section"

    # Locate the actual package/version sections without assuming their order or
    # the tool's chosen license classification. Check the complete text rather
    # than a non-UNKNOWN label or a short substring shared by many licenses.
    starts: list[tuple[int, metadata.Distribution]] = []
    for dist in witnesses:
        header = f"\n{dist.metadata['Name']}\n{dist.version}\n"
        start = sections.find(header)
        if start < 0:
            pytest.fail(
                f"License section missing for {dist.metadata['Name']}", pytrace=False
            )
        starts.append((start, dist))
    starts.sort(key=lambda item: item[0])

    incomplete: list[str] = []
    for index, (start, dist) in enumerate(starts):
        end = starts[index + 1][0] if index + 1 < len(starts) else len(sections)
        expected = _installed_license(dist)
        actual = " ".join(sections[start:end].split())
        if expected not in actual:
            incomplete.append(dist.metadata["Name"])
    if incomplete:
        pytest.fail(
            "Full installed license text missing or truncated for "
            + ", ".join(sorted(incomplete)),
            pytrace=False,
        )

    # Do not print full report or any matched path on failure.
    if _MODULE.find_paths({"report": report}):
        pytest.fail("Attribution report contains a host-specific path", pytrace=False)
