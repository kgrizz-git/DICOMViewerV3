"""Shared, bundle-relative GDCM asset classification for release checks.

Both ``report_gdcm_bundle_inventory.py`` (Phase 2 native-asset inventory) and
``check_frozen_decoder.py`` (Phase 1 CI gate) use these helpers so the frozen
smoke gate and the release inventory cannot disagree about which files are GDCM
assets, GPL ``pylibjpeg-libjpeg`` remnants, or review-only ``libjpeg`` copies.

Every path handled here is relative to the supplied bundle. Nothing in this
module inspects DICOM data or prints output.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

GDCM_MARKER = "gdcm"
GDCM_PACKAGE_PARTS = frozenset({"_gdcm"})
FORBIDDEN_JPEG_PLUGIN_PARTS = frozenset({"pylibjpeg_libjpeg", "pylibjpeg-libjpeg"})


def sha256_file(path: Path) -> str:
    """Return the SHA-256 hex digest of a file."""
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def bundle_files(bundle: Path) -> list[Path]:
    """Return every file under the bundle as a sorted relative path."""
    files = [path.relative_to(bundle) for path in bundle.rglob("*") if path.is_file()]
    return sorted(files, key=Path.as_posix)


def is_gdcm_asset(relative: Path) -> bool:
    """Return whether a bundle-relative file belongs to the GDCM native assets."""
    parts = {part.lower() for part in relative.parts}
    return GDCM_MARKER in relative.name.lower() or bool(
        GDCM_PACKAGE_PARTS.intersection(parts)
    )


def is_forbidden_jpeg_artifact(relative: Path) -> bool:
    """Return whether a file is a removed GPL libjpeg plugin or libjpeg-GPL copy."""
    parts = {part.lower() for part in relative.parts}
    name = relative.name.lower()
    if FORBIDDEN_JPEG_PLUGIN_PARTS.intersection(parts):
        return True
    if "libjpeg-gpl" in name:
        return True
    return "pylibjpeg" in parts and name.startswith("libjpeg")


def is_review_only_libjpeg(relative: Path) -> bool:
    """Return whether a libjpeg copy is non-GDCM and needs component attribution only."""
    return relative.name.lower().startswith("libjpeg") and not is_gdcm_asset(relative)
