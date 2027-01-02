#!/usr/bin/env python3
"""Stage the documents that ship beside the frozen app in release archives.

The archive jobs call this after the PyInstaller build and before packaging, so
the app's frozen layout under ``dist/RadishDICOMViewer`` is never modified. Each
Windows zip, macOS DMG, and Linux AppImage receives:

* ``CHANGELOG.md`` — always required.
* ``THIRD_PARTY_LICENSES.md`` when the release-only file has been generated.
  That file is gitignored, so a normal CI checkout falls back to the tracked
  ``dev-docs/info/BUNDLED_PACKAGES_AND_FONTS_LICENSES.md`` inventory.
* ``LICENSE`` (or ``LICENSE.txt`` / ``LICENSE.md``), the project license —
  always required.

Usage (from the repository root)::

    python scripts/stage_release_documents.py --dest packaging/windows

Exit code: 0 when the changelog, a third-party notice, and the project license
were staged, 1 otherwise.
"""

from __future__ import annotations

import argparse
import shutil
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]
_CHANGELOG = "CHANGELOG.md"
_LICENSE_CANDIDATES = ("LICENSE", "LICENSE.txt", "LICENSE.md")
_THIRD_PARTY_CANDIDATES = (
    "THIRD_PARTY_LICENSES.md",
    "dev-docs/info/BUNDLED_PACKAGES_AND_FONTS_LICENSES.md",
)


class ReleaseDocumentError(ValueError):
    """Raised when a required release document cannot be staged."""


@dataclass(frozen=True)
class StagedDocuments:
    """Names copied into the archive staging directory."""

    copied: tuple[str, ...]


def _first_existing(repo_root: Path, candidates: Sequence[str]) -> Path | None:
    for relative in candidates:
        candidate = repo_root / relative
        if candidate.is_file():
            return candidate
    return None


def stage_release_documents(
    dest: Path, repo_root: Path | None = None
) -> StagedDocuments:
    """Copy the changelog, third-party notice, and project license to ``dest``."""

    root = repo_root if repo_root is not None else _REPO_ROOT
    changelog = root / _CHANGELOG
    if not changelog.is_file():
        raise ReleaseDocumentError("CHANGELOG.md is missing")
    third_party = _first_existing(root, _THIRD_PARTY_CANDIDATES)
    if third_party is None:
        raise ReleaseDocumentError("no third-party notice file was found")
    license_file = _first_existing(root, _LICENSE_CANDIDATES)
    if license_file is None:
        raise ReleaseDocumentError("LICENSE is missing")

    dest.mkdir(parents=True, exist_ok=True)
    copied: list[str] = []
    for source in (changelog, third_party, license_file):
        shutil.copy2(source, dest / source.name)
        copied.append(source.name)

    return StagedDocuments(copied=tuple(copied))


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Stage changelog and attribution documents for a release archive."
    )
    parser.add_argument("--dest", type=Path, required=True)
    parser.add_argument("--repo-root", type=Path, default=_REPO_ROOT)
    args = parser.parse_args(argv)

    try:
        staged = stage_release_documents(args.dest, args.repo_root)
    except ReleaseDocumentError as failure:
        print(f"Could not stage release documents: {failure}", file=sys.stderr)
        return 1
    except OSError:
        print("Could not stage release documents: file copy failed.", file=sys.stderr)
        return 1

    print("Staged release documents:")
    for document in staged.copied:
        print(f"  {document}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
