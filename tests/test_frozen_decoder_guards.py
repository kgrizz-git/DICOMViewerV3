"""Tests for the frozen decoder checker's path guard and asset classification."""

from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path
from typing import Any

import pytest

from core.decoder_fixture_contract import DECODER_FIXTURE_EXPECTATIONS

_ROOT = Path(__file__).resolve().parents[1]


def _load(name: str, filename: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, _ROOT / "scripts" / filename)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules.setdefault(name, module)
    spec.loader.exec_module(module)
    return module


_CHECKER = _load("check_frozen_decoder", "check_frozen_decoder.py")
_ASSETS = _load("gdcm_bundle_assets", "gdcm_bundle_assets.py")


@pytest.mark.parametrize(
    ("relative", "forbidden"),
    [
        ("pylibjpeg_libjpeg/plugins/libjpeg.dylib", True),
        ("pylibjpeg_libjpeg-2.4.0.dist-info/METADATA", True),
        ("pylibjpeg_libjpeg.libs/libjpeg-9e5c.dylib", True),
        ("pylibjpeg-libjpeg-2.4.0.dist-info/METADATA", True),
        ("pylibjpeg/libjpeg-9e5c.dylib", True),
        ("_libjpeg.cpython-312-darwin.so", True),
        ("_internal/_libjpeg.pyd", True),
        ("_internal/_libjpeg.py", False),
        ("_internal/pylibjpeg/libjpeg.py", False),
        ("Contents/Frameworks/PIL/.dylibs/libjpeg.62.4.0.dylib", False),
    ],
)
def test_forbidden_artifact_shapes(relative: str, forbidden: bool) -> None:
    assert _ASSETS.is_forbidden_jpeg_artifact(Path(relative)) is forbidden


@pytest.mark.parametrize(
    ("relative", "review_only"),
    [
        ("Contents/Frameworks/PIL/.dylibs/libjpeg.62.4.0.dylib", True),
        ("Contents/Frameworks/libjpeg.so.62", True),
        ("pylibjpeg_libjpeg.libs/libjpeg-9e5c.dylib", True),
        ("_internal/pylibjpeg/libjpeg.py", False),
        ("_libjpeg.cpython-312-darwin.so", False),
    ],
)
def test_review_only_libjpeg_shapes(relative: str, review_only: bool) -> None:
    assert _ASSETS.is_review_only_libjpeg(Path(relative)) is review_only


@pytest.mark.parametrize(
    "value",
    [
        "Contents/MacOS/RadishDICOMViewer",
        "_internal/gdcm/libgdcmMSFF.dylib",
        "_internal/pylibjpeg/libjpeg.py",
        "./relative/path",
        "../relative/path",
        "1.2.840.10008.1.2.4.51",
        "frozen-decoder-check/v1",
    ],
)
def test_path_guard_allows_relative_values(value: str) -> None:
    assert _CHECKER._is_path_free({"value": value}) is True


def test_path_guard_detects_embedded_absolute_tokens() -> None:
    assert _CHECKER._is_path_free({"value": "prefix:/Users/example/x"}) is False
    assert _CHECKER._is_path_free({"value": "C:\\Users\\example"}) is False
    assert _CHECKER._is_path_free({"value": "\\\\server\\share"}) is False
    assert _CHECKER._is_path_free({"value": "\\Users\\example"}) is False
    assert _CHECKER._is_path_free({"value": "prefix //server/share"}) is False


def test_root_guard_detects_embedded_local_root(tmp_path: Path) -> None:
    root = tmp_path / "bundle"

    assert _CHECKER._contains_local_root({"value": str(root)}, (root,)) is True
    assert _CHECKER._contains_local_root({"value": "Contents/bundle"}, (root,)) is False
    assert _CHECKER._contains_local_root({"value": root.as_posix()}, (root,)) is True


def test_top_level_oserror_guard_prints_fixed_message(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def fail(*_args: object) -> int:
        raise OSError

    monkeypatch.setattr(_CHECKER, "_run_check", fail)

    exit_code = _CHECKER.main(
        ["--executable", "x", "--fixtures", "y", "--bundle", "z", "--report", "r"]
    )

    captured = capsys.readouterr()
    assert exit_code == 1
    assert captured.out == (
        "Frozen decoder check: FAIL\n"
        "The frozen decoder check could not read its inputs.\n"
    )


def test_constants_match_release_contract() -> None:
    expected = tuple(
        _CHECKER.ExpectedFixture(
            item.filename,
            item.transfer_syntax_uid,
            item.pixel_sha256,
            item.allowed_stderr,
        )
        for item in DECODER_FIXTURE_EXPECTATIONS
    )

    assert expected == _CHECKER.EXPECTED_FIXTURES
    assert _CHECKER.EXPECTED_GDCM_VERSION == "3.2.6"
    assert _CHECKER.CLASSIC_JPEG_TRANSFER_SYNTAX_UIDS == (
        "1.2.840.10008.1.2.4.50",
        "1.2.840.10008.1.2.4.51",
        "1.2.840.10008.1.2.4.57",
        "1.2.840.10008.1.2.4.70",
    )
    extended = next(
        item
        for item in _CHECKER.EXPECTED_FIXTURES
        if item.filename == "synthetic_monochrome_jpeg_extended_12_bit.dcm"
    )
    assert extended.allowed_stderr == b"Unsupported JPEG data precision 12\n"


def test_expected_gdcm_version_matches_requirements() -> None:
    requirements = (_ROOT / "requirements.in").read_text(encoding="utf-8")
    match = re.search(r"^python-gdcm==(\S+)", requirements, re.MULTILINE)

    assert match is not None
    assert match.group(1) == _CHECKER.EXPECTED_GDCM_VERSION
