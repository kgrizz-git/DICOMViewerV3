"""Report a privacy-safe inventory of GDCM assets in a frozen application bundle.

Write the JSON report outside the checkout as release evidence. It deliberately
uses paths relative to the supplied bundle and does not infer licenses from file
names; the release/compliance owner must reconcile the result with the exact
wheel and upstream notice materials.

Asset selection and GPL-plugin/``libjpeg`` classification are shared with
``scripts/check_frozen_decoder.py`` through ``scripts.gdcm_bundle_assets`` so
the release inventory and the CI gate cannot disagree. ``pylibjpeg_libjpeg_paths``
keeps its historical name for backward compatibility but reports every
forbidden GPL JPEG artifact: the ``pylibjpeg-libjpeg`` package, its wheel
metadata/``.libs`` containers, and any libjpeg-GPL copy.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from scripts.gdcm_bundle_assets import (
    bundle_files,
    is_forbidden_jpeg_artifact,
    is_gdcm_asset,
    is_review_only_libjpeg,
    sha256_file,
)


def build_inventory(bundle: Path) -> dict[str, object]:
    """Return GDCM assets and potential removed-plugin paths with relative names only."""
    files = bundle_files(bundle)
    forbidden = [relative for relative in files if is_forbidden_jpeg_artifact(relative)]
    forbidden_set = set(forbidden)
    return {
        "gdcm_assets": [
            {"path": relative.as_posix(), "sha256": sha256_file(bundle / relative)}
            for relative in files
            if relative not in forbidden_set and is_gdcm_asset(relative)
        ],
        # Historical key name; holds all forbidden GPL JPEG artifacts. Forbidden
        # paths are excluded from the review-only list, matching the CI gate.
        "pylibjpeg_libjpeg_paths": [relative.as_posix() for relative in forbidden],
        "other_libjpeg_paths_requiring_component_review": [
            relative.as_posix()
            for relative in files
            if relative not in forbidden_set and is_review_only_libjpeg(relative)
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path, help="Frozen app bundle directory")
    args = parser.parse_args()
    bundle = args.bundle.resolve()
    if not bundle.is_dir():
        parser.error("bundle must be an existing directory")
    print(json.dumps(build_inventory(bundle), sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
