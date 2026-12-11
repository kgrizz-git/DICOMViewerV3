"""Tests for the frozen decoder checker's path guard and asset classification."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any

import pytest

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
    ],
)
def test_review_only_libjpeg_shapes(relative: str, review_only: bool) -> None:
    assert _ASSETS.is_review_only_libjpeg(Path(relative)) is review_only


@pytest.mark.parametrize(
    "value",
    [
        "Contents/MacOS/DICOMViewerV3",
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
