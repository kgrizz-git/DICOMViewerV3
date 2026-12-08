#!/usr/bin/env python3
"""Verify that a release tag matches the application version.

The release workflow runs this only for tag pushes and manual publish runs, so
ordinary branch builds are unaffected. The comparison is exact, including any
pre-release suffix: ``src/version.py`` must contain ``__version__ = "1.2.3"``
for tag ``v1.2.3``, and ``__version__ = "1.2.3-rc1"`` for tag ``v1.2.3-rc1``.
The suffix is deliberately not stripped, because the plan's consistency rule
compares the tag to ``v`` plus ``__version__`` verbatim and the app's version
source is the single value that ships in the bundle.

Usage (from the repository root)::

    python scripts/check_release_version.py --tag v1.2.3

Exit code: 0 when the tag and version match, 1 otherwise.
"""

from __future__ import annotations

import argparse
import ast
import re
import sys
from collections.abc import Sequence
from pathlib import Path

# Same strict form as the manual-publish validation in .github/workflows/build.yml.
_SEMVER_BODY = (
    r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)"
    r"(-[0-9A-Za-z-][0-9A-Za-z-]*(\.[0-9A-Za-z-][0-9A-Za-z-]*)*)?"
)
_TAG_PATTERN = re.compile(rf"^v{_SEMVER_BODY}$")
_VERSION_PATTERN = re.compile(rf"^{_SEMVER_BODY}$")


class ReleaseVersionError(ValueError):
    """Raised when the tag or version cannot satisfy the release check."""


def read_version(version_file: Path) -> str:
    """Return the string assigned to ``__version__`` in a Python source file."""

    source = version_file.read_text(encoding="utf-8")
    module = ast.parse(source, filename=version_file.name)
    for node in module.body:
        if not isinstance(node, ast.Assign) or len(node.targets) != 1:
            continue
        target = node.targets[0]
        if isinstance(target, ast.Name) and target.id == "__version__":
            value = node.value
            if isinstance(value, ast.Constant) and isinstance(value.value, str):
                return value.value
            raise ReleaseVersionError("__version__ must be a string literal")
    raise ReleaseVersionError("version file has no __version__ assignment")


def check_release_version(tag: str, version: str) -> None:
    """Raise ``ReleaseVersionError`` unless ``tag`` is ``v`` plus ``version``."""

    if not _TAG_PATTERN.fullmatch(tag):
        raise ReleaseVersionError("release tag must match vX.Y.Z or vX.Y.Z-pre")
    if not _VERSION_PATTERN.fullmatch(version):
        raise ReleaseVersionError("__version__ must match X.Y.Z or X.Y.Z-pre")
    if tag.removeprefix("v") != version:
        raise ReleaseVersionError(
            f"release tag {tag} does not equal __version__ {version}"
        )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Check a release tag against src/version.py."
    )
    parser.add_argument("--tag", required=True, help="Tag to check, e.g. v1.2.3")
    parser.add_argument(
        "--version-file",
        type=Path,
        default=Path("src/version.py"),
        help="Path to the version module (default: src/version.py)",
    )
    args = parser.parse_args(argv)

    try:
        version = read_version(args.version_file)
        check_release_version(args.tag, version)
    except ReleaseVersionError as failure:
        print(f"Release version check failed: {failure}", file=sys.stderr)
        return 1
    except (OSError, SyntaxError):
        print("Release version check failed: cannot read the version file.", file=sys.stderr)
        return 1

    print("Release version check passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
