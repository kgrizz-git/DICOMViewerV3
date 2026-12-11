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
import os
from pathlib import Path

GDCM_MARKER = "gdcm"
GDCM_PACKAGE_PARTS = frozenset({"_gdcm"})
# Prefix match also catches wheel metadata and vendored-library containers:
# ``pylibjpeg_libjpeg-*.dist-info/...`` and
# ``pylibjpeg_libjpeg.libs/libjpeg-*.dylib``.
FORBIDDEN_JPEG_PLUGIN_PREFIXES = ("pylibjpeg_libjpeg", "pylibjpeg-libjpeg")
NATIVE_EXTENSIONS = (".so", ".dylib", ".dll", ".pyd")


def sha256_file(path: Path) -> str:
    """Return the SHA-256 hex digest of a file."""
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _raise_walk_error(error: OSError) -> None:
    """Propagate directory-read errors instead of silently skipping a subtree."""
    raise error


def bundle_files(bundle: Path) -> list[Path]:
    """Return every file under the bundle as a sorted relative path."""
    files: list[Path] = []
    for root, _directories, names in os.walk(bundle, onerror=_raise_walk_error):
        root_path = Path(root)
        for name in names:
            path = root_path / name
            if path.is_file():
                files.append(path.relative_to(bundle))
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
    if any(part.startswith(FORBIDDEN_JPEG_PLUGIN_PREFIXES) for part in parts):
        return True
    if "libjpeg-gpl" in name:
        return True
    # PyInstaller can relocate a native extension module out of the plugin
    # package; ``_libjpeg*.so``/``.pyd`` still identifies the removed plugin.
    if name.startswith("_libjpeg") and any(
        extension in name for extension in NATIVE_EXTENSIONS
    ):
        return True
    # A libjpeg shared library under pylibjpeg is the removed plugin's payload;
    # a benign Python module (``pylibjpeg/libjpeg.py``) is not a native artifact.
    return (
        "pylibjpeg" in parts
        and name.startswith("libjpeg")
        and any(extension in name for extension in NATIVE_EXTENSIONS)
    )


def is_review_only_libjpeg(relative: Path) -> bool:
    """Return whether a native libjpeg copy is non-GDCM and needs attribution only."""
    name = relative.name.lower()
    return (
        name.startswith("libjpeg")
        and not is_gdcm_asset(relative)
        and any(extension in name for extension in NATIVE_EXTENSIONS)
    )
