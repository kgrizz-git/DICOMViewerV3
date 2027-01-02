"""The product name has one source, and names that hold user data stay put."""

from __future__ import annotations

import ast
from pathlib import Path

from core.study_index import keyring_storage
from utils.deep_anonymizer import IMPLEMENTATION_VERSION_NAME
from utils.privacy.safe_storage import get_private_app_dir
from version import APP_NAME

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_product_name() -> None:
    assert APP_NAME == "Radish DICOM Viewer"


def test_implementation_version_name_fits_dicom_limit() -> None:
    """DICOM VR SH allows at most 16 characters."""
    assert 0 < len(IMPLEMENTATION_VERSION_NAME) <= 16


def test_saved_user_data_keeps_its_location() -> None:
    """Renaming these would hide existing settings, study indexes, and passphrases."""
    assert keyring_storage._KEYRING_SERVICE == "DICOMViewerV3"
    assert (
        get_private_app_dir("study-index", create=False).parent.name == "DICOMViewerV3"
    )
    config_source = (REPO_ROOT / "src/utils/config_manager.py").read_text(
        encoding="utf-8"
    )
    assert '"DICOMViewerV3"' in config_source


def test_source_does_not_show_the_old_name() -> None:
    """No string in the app may show the name used before the rename."""
    offenders = [
        f"{path.relative_to(REPO_ROOT)}:{node.lineno}"
        for path in sorted((REPO_ROOT / "src").rglob("*.py"))
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and "DICOM Viewer V3" in node.value
    ]
    assert offenders == []
