#!/usr/bin/env python3
"""Leave VTK's built-in "Arial" font out of the packaged app.

VTK's text library contains three font families. The one it calls Arial is URW
Gothic L, which VTK's source marks with the Aladdin license. That license bars
charging for copies, so the app must not ship it. VTK's 3D code links the
library, so the library has to stay.

``RadishDICOMViewer.spec`` calls :func:`blank_font_in_binaries`, which copies the
library into the build folder, overwrites the four font files inside the copy
with zeros, and packages the copy. The installed VTK is never changed, and a
Mac build signs the changed copy.

The viewer draws no text with VTK. With the font gone, VTK text in its default
font (Arial) logs an error and shows nothing, so use Qt for labels.

Check a finished build from the repository root::

    python scripts/blank_vtk_font.py --check dist
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

LIBRARY_NAME = "vtkrenderingfreetype"
FONT_NAME = b"URWGothicL"
#: Regular, bold, italic, and bold italic.
FONT_FILE_COUNT = 4
_FONT_START = b"%!PS-AdobeFont-1.0: " + FONT_NAME

Entry = tuple[str, str, str]


class VtkFontError(ValueError):
    """Raised when the font can't be found or removed as expected."""


def _pfb_end(data: bytes, start: int) -> int:
    """Return the end offset of the PFB font file that begins at ``start``.

    A PFB file is a run of segments. Each has the byte 0x80, a type (1 text,
    2 binary, 3 end of file), and for types 1 and 2 a little-endian length.
    """
    position = start
    while True:
        if position < 0 or data[position : position + 1] != b"\x80":
            raise VtkFontError(
                "VTK's Arial font isn't stored the way this script expects"
            )
        kind = data[position + 1 : position + 2]
        if kind == b"\x03":
            return position + 2
        if kind not in (b"\x01", b"\x02"):
            raise VtkFontError(
                "VTK's Arial font isn't stored the way this script expects"
            )
        length = int.from_bytes(data[position + 2 : position + 6], "little")
        position += 6 + length


def blank_font(data: bytes) -> tuple[bytes, int]:
    """Return ``data`` with each URW Gothic L font file zeroed, and how many there were."""
    result = bytearray(data)
    count = 0
    found = data.find(_FONT_START)
    while found != -1:
        start = found - 6  # The first segment's header.
        end = _pfb_end(data, start)
        result[start:end] = bytes(end - start)
        count += 1
        found = data.find(_FONT_START, end)
    if FONT_NAME in result:
        raise VtkFontError("Part of VTK's Arial font is left after blanking")
    return bytes(result), count


def blank_font_in_binaries(binaries: Sequence[Entry], work_dir: Path) -> list[Entry]:
    """Return PyInstaller ``binaries`` with the VTK text library replaced by a blanked copy.

    Raises:
        VtkFontError: If the four font files aren't all found exactly once. A VTK
            update may have moved or changed them, so check it before shipping.
    """
    result: list[Entry] = []
    blanked: dict[str, str] = {}
    count = 0
    for name, source, kind in binaries:
        if kind != "SYMLINK" and LIBRARY_NAME in Path(source).name.lower():
            if source not in blanked:
                data, found = blank_font(Path(source).read_bytes())
                if found:
                    copy = work_dir / Path(source).name
                    work_dir.mkdir(parents=True, exist_ok=True)
                    copy.write_bytes(data)
                    copy.chmod(0o755)
                    blanked[source] = str(copy)
                    count += found
            source = blanked.get(source, source)
        result.append((name, source, kind))
    if count != FONT_FILE_COUNT:
        raise VtkFontError(
            f"Expected {FONT_FILE_COUNT} files of VTK's Arial font, found {count}. "
            "Check scripts/blank_vtk_font.py against this VTK version"
        )
    return result


def check_build(folder: Path) -> None:
    """Fail unless ``folder`` has VTK's text library and no file with the font."""
    has_library = False
    for path in sorted(folder.rglob("*")):
        if not path.is_file() or path.is_symlink():
            continue
        has_library = has_library or LIBRARY_NAME in path.name.lower()
        if FONT_NAME in path.read_bytes():
            raise VtkFontError(f"{path.name} still contains VTK's Arial font")
    if not has_library:
        raise VtkFontError("VTK's text library wasn't found, so nothing was checked")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check a build for VTK's Arial font.")
    parser.add_argument("--check", type=Path, required=True, metavar="FOLDER")
    args = parser.parse_args(argv)
    try:
        check_build(args.check)
    except VtkFontError as failure:
        print(f"Error: {failure}", file=sys.stderr)
        return 1
    print("VTK's Arial font is not in the build")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
