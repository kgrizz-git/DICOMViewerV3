#!/usr/bin/env python3
"""Fail when a packaged macOS binary needs a newer macOS than the app supports.

Every Mach-O file records the oldest macOS it was built for (``minos``). Wheel
names don't show it reliably: PySide6 6.12 wheels are tagged for macOS 14, but
their modules are built for macOS 26. This script reads the value from the files
themselves, so it also sees what a version-number check can't, such as a library
compiled on the build machine.

Usage::

    python scripts/check_macos_minimum.py DIRECTORY [DIRECTORY ...]

``ci.yml`` runs it on the locked app packages as a macOS runner installs them,
and ``build.yml`` runs it on the finished app. A directory with no Mach-O file is
an error, so a wrong path cannot pass. The value is what the file was built for;
only launching the app on that macOS proves that it works there.

The script uses only the standard library and reads headers, never whole files.
"""

from __future__ import annotations

import argparse
import os
import struct
import sys
from collections import defaultdict
from collections.abc import Iterator
from pathlib import Path
from typing import BinaryIO

Version = tuple[int, int, int]

# The oldest macOS the app supports. Raising it drops older Macs: change it only
# on purpose, with the release checklist's minimum and a CHANGELOG entry.
# ``build_lgpl_ffmpeg.MACOS_DEPLOYMENT_TARGET`` must match (a test checks it).
OLDEST_SUPPORTED_MACOS: Version = (15, 0, 0)

_MACHO_64 = 0xFEEDFACF
_FAT_ENTRY = {0xCAFEBABE: struct.Struct(">5I"), 0xCAFEBABF: struct.Struct(">2I2Q2I")}
_MAX_SLICES = 16  # Java class files share the fat magic; their next field is larger.
_MAX_COMMAND_BYTES = 1 << 20
_LC_VERSION_MIN_MACOSX = 0x24
_LC_BUILD_VERSION = 0x32
_PLATFORM_MACOS = 1
_EXAMPLES_PER_GROUP = 3

_ADVICE = """
STOP: shipping this probably drops support for older Macs.

The files above are built for a newer macOS than {limit}, so on older Macs the
app may not open, or a feature may not work.

If an update brought them in, it may still be worth taking, for example for a
security fix. Choose on purpose:
  - Keep older Macs: stay on the earlier version of that package. For a library
    this project compiles, set MACOSX_DEPLOYMENT_TARGET.
  - Take the update: raise OLDEST_SUPPORTED_MACOS in
    scripts/check_macos_minimum.py, update the comment beside that package's pin,
    and tell users in CHANGELOG.md.
"""


def format_version(version: Version) -> str:
    """Return ``version`` as ``MAJOR.MINOR``, plus ``.PATCH`` when it is nonzero."""
    text = f"{version[0]}.{version[1]}"
    if version[2]:
        text += f".{version[2]}"
    return text


def _slice_minimum(handle: BinaryIO, offset: int) -> Version | None:
    """Return the macOS minimum of the 64-bit Mach-O image at ``offset``."""
    handle.seek(offset)
    header = handle.read(32)
    if len(header) < 32 or struct.unpack_from("<I", header)[0] != _MACHO_64:
        return None
    count, size = struct.unpack_from("<2I", header, 16)
    commands = handle.read(min(size, _MAX_COMMAND_BYTES))
    position = 0
    for _ in range(count):
        if position + 16 > len(commands):
            break
        command, length, first, second = struct.unpack_from("<4I", commands, position)
        if command == _LC_BUILD_VERSION and first == _PLATFORM_MACOS:
            return second >> 16, (second >> 8) & 0xFF, second & 0xFF
        if command == _LC_VERSION_MIN_MACOSX:
            return first >> 16, (first >> 8) & 0xFF, first & 0xFF
        if length < 8:
            break
        position += length
    return None


def _slice_offsets(handle: BinaryIO) -> list[int]:
    """Return where each architecture starts; empty when it isn't a Mach-O file."""
    start = handle.read(8)
    if len(start) < 8:
        return []
    if struct.unpack("<I", start[:4])[0] == _MACHO_64:
        return [0]
    magic, count = struct.unpack(">2I", start)
    entry = _FAT_ENTRY.get(magic)
    if entry is None or count > _MAX_SLICES:
        return []
    table = handle.read(entry.size * count)
    if len(table) < entry.size * count:
        return []
    return [fields[2] for fields in entry.iter_unpack(table)]


def macos_minimum(path: Path) -> Version | None:
    """Return the newest macOS minimum among a file's architectures.

    The patch component counts: a binary built for 15.0.1 needs macOS 15.0.1,
    not 15.0. ``None`` means that the file is not a 64-bit Mach-O file or records
    no macOS minimum (object files inside static libraries, for example).
    """
    with path.open("rb") as handle:
        found = [_slice_minimum(handle, offset) for offset in _slice_offsets(handle)]
    return max((version for version in found if version is not None), default=None)


def iter_files(root: Path) -> Iterator[Path]:
    """Yield regular files under ``root``, skipping symlinks (framework aliases)."""
    for folder, _, names in os.walk(root):
        for name in sorted(names):
            path = Path(folder) / name
            if path.is_file() and not path.is_symlink():
                yield path


def scan(root: Path) -> dict[Path, Version]:
    """Return each Mach-O file under ``root`` (relative path) with its minimum."""
    minimums: dict[Path, Version] = {}
    for path in iter_files(root):
        version = macos_minimum(path)
        if version is not None:
            minimums[path.relative_to(root)] = version
    return minimums


def report(minimums: dict[Path, Version], limit: Version) -> list[str]:
    """Return one line per folder and version that is above ``limit``."""
    groups: dict[tuple[str, Version], list[str]] = defaultdict(list)
    for path, version in minimums.items():
        if version > limit:
            groups[path.parent.as_posix(), version].append(path.name)
    lines: list[str] = []
    for (folder, version), names in sorted(groups.items()):
        shown = ", ".join(names[:_EXAMPLES_PER_GROUP])
        more = len(names) - _EXAMPLES_PER_GROUP
        suffix = f", and {more} more" if more > 0 else ""
        lines.append(
            f"  needs macOS {format_version(version)}: {folder}/ ({shown}{suffix})"
        )
    return lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    parser.add_argument("directories", nargs="+", type=Path, metavar="DIRECTORY")
    args = parser.parse_args(argv)
    limit = OLDEST_SUPPORTED_MACOS
    too_new: list[str] = []
    for root in args.directories:
        minimums = scan(root)
        if not minimums:
            print(f"Error: no macOS binaries found under {root}", file=sys.stderr)
            return 1
        print(
            f"{root}: {len(minimums)} macOS binaries; the newest minimum is "
            f"macOS {format_version(max(minimums.values()))}"
        )
        too_new += report(minimums, limit)
    if too_new:
        print("\n".join(too_new), file=sys.stderr)
        print(_ADVICE.format(limit=format_version(limit)), file=sys.stderr)
        return 1
    print(f"OK: nothing needs a newer macOS than {format_version(limit)}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
