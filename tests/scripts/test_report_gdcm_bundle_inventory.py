"""Tests for the frozen GDCM asset inventory helper."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
_SCRIPT = _ROOT / "scripts" / "report_gdcm_bundle_inventory.py"
_SPEC = importlib.util.spec_from_file_location("report_gdcm_bundle_inventory", _SCRIPT)
assert _SPEC and _SPEC.loader
_MODULE = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MODULE)

_CHECKER_SPEC = importlib.util.spec_from_file_location(
    "check_frozen_decoder_overlap", _ROOT / "scripts" / "check_frozen_decoder.py"
)
assert _CHECKER_SPEC and _CHECKER_SPEC.loader
_CHECKER = importlib.util.module_from_spec(_CHECKER_SPEC)
sys.modules.setdefault("check_frozen_decoder_overlap", _CHECKER)
_CHECKER_SPEC.loader.exec_module(_CHECKER)


def test_build_inventory_uses_relative_paths_and_distinguishes_plugin_names(
    tmp_path: Path,
) -> None:
    gdcm = tmp_path / "Contents" / "Frameworks" / "libgdcmMSFF.3.2.dylib"
    gdcm.parent.mkdir(parents=True)
    gdcm.write_bytes(b"gdcm")
    gdcm_data = tmp_path / "Contents" / "Resources" / "_gdcm" / "Part3.xml"
    gdcm_data.parent.mkdir(parents=True)
    gdcm_data.write_bytes(b"<part3/>")
    pillow = tmp_path / "Contents" / "Frameworks" / "PIL" / "libjpeg.62.dylib"
    pillow.parent.mkdir(parents=True)
    pillow.write_bytes(b"pillow")
    old_plugin = (
        tmp_path / "Contents" / "Resources" / "pylibjpeg_libjpeg" / "plugin.dylib"
    )
    old_plugin.parent.mkdir(parents=True)
    old_plugin.write_bytes(b"old")

    inventory = _MODULE.build_inventory(tmp_path)

    assert inventory["gdcm_assets"] == [
        {
            "path": "Contents/Frameworks/libgdcmMSFF.3.2.dylib",
            "sha256": "ff5b0a73f432ff58559e545d46d7e2e7a9a7b79e6aa7af9951a03e5a08d24407",
        },
        {
            "path": "Contents/Resources/_gdcm/Part3.xml",
            "sha256": "fda6cd0ad1d2b07a030aa7316c5295c84c524470c60ef058c88c09c79570ddc8",
        },
    ]
    assert inventory["pylibjpeg_libjpeg_paths"] == [
        "Contents/Resources/pylibjpeg_libjpeg/plugin.dylib"
    ]
    assert inventory["other_libjpeg_paths_requiring_component_review"] == [
        "Contents/Frameworks/PIL/libjpeg.62.dylib"
    ]


def test_forbidden_artifacts_are_excluded_from_review_only_list(tmp_path: Path) -> None:
    for relative in (
        "pylibjpeg_libjpeg-2.4.0.dist-info/METADATA",
        "pylibjpeg_libjpeg.libs/libjpeg-9e5c.dylib",
    ):
        path = tmp_path / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"gpl")
    pillow = tmp_path / "PIL" / "libjpeg.62.4.0.dylib"
    pillow.parent.mkdir(parents=True)
    pillow.write_bytes(b"pillow")
    benign = tmp_path / "_internal" / "pylibjpeg" / "libjpeg.py"
    benign.parent.mkdir(parents=True)
    benign.write_bytes(b"# module")

    inventory = _MODULE.build_inventory(tmp_path)

    assert inventory["pylibjpeg_libjpeg_paths"] == [
        "pylibjpeg_libjpeg-2.4.0.dist-info/METADATA",
        "pylibjpeg_libjpeg.libs/libjpeg-9e5c.dylib",
    ]
    assert inventory["other_libjpeg_paths_requiring_component_review"] == [
        "PIL/libjpeg.62.4.0.dylib"
    ]


def test_checker_and_report_inventories_agree(tmp_path: Path) -> None:
    for relative in (
        "Contents/Frameworks/libgdcmMSFF.3.2.6.dylib",
        "pylibjpeg_libjpeg.libs/libgdcm_overlap.so",
        "pylibjpeg_libjpeg.libs/libjpeg-9e5c.dylib",
        "PIL/.dylibs/libjpeg.62.4.0.dylib",
    ):
        path = tmp_path / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(relative.encode())

    report_inventory = _MODULE.build_inventory(tmp_path)
    checker_inventory, failures = _CHECKER._build_inventory(tmp_path)

    assert failures == ["FORBIDDEN_JPEG_PLUGIN_PRESENT"]
    assert checker_inventory["gdcm_asset_count"] == 1
    assert [asset["path"] for asset in checker_inventory["gdcm_assets"]] == [
        asset["path"] for asset in report_inventory["gdcm_assets"]
    ]
    assert (
        checker_inventory["forbidden_jpeg_plugin_paths"]
        == report_inventory["pylibjpeg_libjpeg_paths"]
    )
    assert (
        checker_inventory["other_libjpeg_paths_requiring_component_review"]
        == report_inventory["other_libjpeg_paths_requiring_component_review"]
    )
