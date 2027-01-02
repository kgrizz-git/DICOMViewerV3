#!/usr/bin/env python3
"""Render the MSIX manifest and logo assets for the PyInstaller one-folder output.

Stdlib + Pillow only. See dev-docs/plans/supporting/MSIX_PACKAGING_PROTOTYPE_PLAN.md.

Usage:
    python scripts/build_msix_manifest.py --dist dist/RadishDICOMViewer [--out-dir DIR]
    python scripts/build_msix_manifest.py --generate-assets   # regenerate windows/msix/assets

With ``--out-dir`` the ``--dist`` tree is copied there first, so the original
``dist/`` stays byte-identical to the release artifact.
"""

from __future__ import annotations

import argparse
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MSIX_DIR = ROOT / "windows" / "msix"
TEMPLATE_PATH = MSIX_DIR / "AppxManifest.xml"
ASSETS_DIR = MSIX_DIR / "assets"
ICON_PATH = ROOT / "resources" / "icons" / "app-icon.png"
VERSION_FILE = ROOT / "src" / "version.py"

# Shared identity constants (manifest template placeholders; also asserted in tests).
IDENTITY_NAME = "RadishDICOMViewer"
# Prototype-only placeholder. The signing certificate subject MUST equal this.
PUBLISHER = "CN=Prototype"
CERT_SUBJECT = PUBLISHER
EXECUTABLE_NAME = "RadishDICOMViewer.exe"

# Logo file name -> pixel size.
LOGO_SIZES = {
    "Square44x44Logo.png": 44,
    "StoreLogo.png": 50,
    "Square150x150Logo.png": 150,
}


def read_app_version(version_file: Path = VERSION_FILE) -> str:
    """Return ``__version__`` from ``src/version.py`` without importing the app."""
    match = re.search(
        r'^__version__\s*=\s*"([^"]+)"', version_file.read_text("utf-8"), re.M
    )
    if not match:
        raise ValueError(f"__version__ not found in {version_file}")
    return match.group(1)


def to_msix_version(version: str) -> str:
    """Convert ``X.Y.Z`` (optionally with pre-release/build suffix) to ``X.Y.Z.0``."""
    core = re.split(r"[-+]", version, maxsplit=1)[0]
    parts = core.split(".")
    if len(parts) != 3 or not all(p.isdigit() for p in parts):
        raise ValueError(f"Expected X.Y.Z version, got {version!r}")
    if any(int(p) > 65535 for p in parts):
        raise ValueError(f"Version component exceeds 65535: {version!r}")
    return ".".join(str(int(p)) for p in parts) + ".0"


def render_manifest(version: str, template: Path = TEMPLATE_PATH) -> str:
    """Return the manifest XML with identity placeholders filled in."""
    text = template.read_text("utf-8")
    values = {
        "IDENTITY_NAME": IDENTITY_NAME,
        "PUBLISHER": PUBLISHER,
        "VERSION": to_msix_version(version),
    }
    for key, value in values.items():
        text = text.replace("{{" + key + "}}", value)
    if "{{" in text:
        raise ValueError("Unresolved placeholder left in manifest template")
    return text


def generate_assets(out_dir: Path = ASSETS_DIR, icon: Path = ICON_PATH) -> list[Path]:
    """Generate the Store logos from the square PNG app icon."""
    from PIL import Image

    with Image.open(icon) as src:
        base = src.convert("RGBA")
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for name, size in LOGO_SIZES.items():
        target = out_dir / name
        base.resize((size, size), Image.Resampling.LANCZOS).save(
            target, format="PNG", optimize=True
        )
        written.append(target)
    return written


def _check_safe_out_dir(dist: Path, out_dir: Path) -> None:
    """Refuse an --out-dir whose deletion would destroy --dist or a whole tree."""
    out_res, dist_res = out_dir.resolve(), dist.resolve()
    if out_res == dist_res:
        raise ValueError("--out-dir must differ from --dist; omit it to render in place")
    if out_res == Path(out_res.anchor) or out_res in dist_res.parents:
        raise ValueError("--out-dir must not be a filesystem root or contain --dist")
    if dist_res in out_res.parents:
        raise ValueError("--out-dir must not be inside --dist")


def build(dist: Path, out_dir: Path | None) -> str:
    """Render manifest + assets into the package root; return the MSIX version."""
    if not (dist / EXECUTABLE_NAME).is_file():
        raise FileNotFoundError(f"{EXECUTABLE_NAME} not found in {dist}")
    missing = [n for n in LOGO_SIZES if not (ASSETS_DIR / n).is_file()]
    if missing:
        raise FileNotFoundError(f"Missing logo assets in {ASSETS_DIR}: {missing}")
    target = dist
    if out_dir is not None:
        _check_safe_out_dir(dist, out_dir)
        if out_dir.exists():
            shutil.rmtree(out_dir)
        shutil.copytree(dist, out_dir)
        target = out_dir
    msix_version = to_msix_version(read_app_version())
    (target / "AppxManifest.xml").write_text(
        render_manifest(read_app_version()), "utf-8", newline="\n"
    )
    shutil.copytree(ASSETS_DIR, target / "assets", dirs_exist_ok=True)
    return msix_version


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Render the MSIX manifest and logo assets."
    )
    parser.add_argument(
        "--dist", type=Path, help="PyInstaller one-folder output (dist/RadishDICOMViewer)"
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=None,
        help="stage into a copy instead of mutating --dist",
    )
    parser.add_argument(
        "--version", default=None, help="expected X.Y.Z; must match src/version.py"
    )
    parser.add_argument(
        "--generate-assets",
        action="store_true",
        help="regenerate windows/msix/assets from the icon",
    )
    args = parser.parse_args(argv)

    if args.generate_assets:
        written = generate_assets()
        print(f"wrote {len(written)} logo assets to windows/msix/assets")
        return 0
    if args.dist is None:
        parser.error("--dist is required unless --generate-assets is used")
    if args.version is not None and args.version != read_app_version():
        parser.error(
            f"--version {args.version} does not match src/version.py {read_app_version()}"
        )
    try:
        msix_version = build(args.dist, args.out_dir)
    except FileNotFoundError:
        if not (args.dist / EXECUTABLE_NAME).is_file():
            print(f"error: {EXECUTABLE_NAME} not found in --dist", file=sys.stderr)
        else:
            print("error: logo assets missing; run --generate-assets", file=sys.stderr)
        return 1
    except ValueError:
        print("error: invalid --out-dir or version (see build())", file=sys.stderr)
        return 1
    except OSError:
        print("error: could not stage or write the MSIX package files", file=sys.stderr)
        return 1
    print(msix_version)
    return 0


if __name__ == "__main__":
    sys.exit(main())
