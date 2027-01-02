#!/usr/bin/env python3
"""Render the MSIX manifest and logo assets for the PyInstaller one-folder output.

Stdlib + Pillow only. See dev-docs/plans/supporting/MSIX_PACKAGING_PROTOTYPE_PLAN.md.

Usage:
    python scripts/build_msix_manifest.py --dist dist/RadishDICOMViewer [--out-dir DIR]
    python scripts/build_msix_manifest.py --dist dist/RadishDICOMViewer --out-dir DIR --store
    python scripts/build_msix_manifest.py --generate-assets   # regenerate windows/msix/assets

With ``--out-dir`` the ``--dist`` tree is copied there first, so the original
``dist/`` stays byte-identical to the release artifact.

``--store`` renders the package for a Microsoft Store upload, with the name and
publisher in ``STORE_IDENTITY``.
"""

from __future__ import annotations

import argparse
import re
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path
from xml.sax.saxutils import escape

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


@dataclass(frozen=True)
class PackageIdentity:
    """The name and publisher values that the manifest carries."""

    identity_name: str
    publisher: str
    display_name: str
    publisher_display_name: str


PROTOTYPE_IDENTITY = PackageIdentity(
    identity_name=IDENTITY_NAME,
    publisher=PUBLISHER,
    display_name="Radish DICOM Viewer",
    publisher_display_name="Prototype",
)

# The values Partner Center shows under Product identity for the reserved name. They must
# match exactly. They are not secret: every published package contains them.
STORE_IDENTITY = PackageIdentity(
    identity_name="KevinGrizzard.RadishDICOMViewer",
    publisher="CN=2116AE5B-9FAC-41EB-A2B5-F1C493DC6CF7",
    display_name="Radish DICOM Viewer",
    publisher_display_name="Kevin Grizzard",
)

# The three logos that the manifest names.
_BASE_LOGO_SIZES = {
    "Square44x44Logo.png": 44,
    "StoreLogo.png": 50,
    "Square150x150Logo.png": 150,
}
# Taskbar and Start icons without the coloured plate, for dark and light themes.
# Windows finds these, and the scale-200 copies, only through resources.pri.
_UNPLATED_SIZES = (16, 24, 32, 48, 256)

# Logo file name -> pixel size.
LOGO_SIZES = {
    **_BASE_LOGO_SIZES,
    **{
        name.replace(".png", ".scale-200.png"): size * 2
        for name, size in _BASE_LOGO_SIZES.items()
    },
    **{
        f"Square44x44Logo.targetsize-{size}_altform-{form}.png": size
        for size in _UNPLATED_SIZES
        for form in ("unplated", "lightunplated")
    },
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


def check_store_version(version: str) -> None:
    """Raise ``ValueError`` if the Store would not take a package with this version."""
    if to_msix_version(version).startswith("0."):
        raise ValueError(
            f"the Store does not accept a version that starts with 0 (got {version})"
        )
    if "-" in version:
        # The suffix is dropped, so a beta and its final release would collide.
        raise ValueError(
            f"a Store package cannot carry a pre-release version ({version})"
        )


def render_manifest(
    version: str,
    template: Path = TEMPLATE_PATH,
    identity: PackageIdentity = PROTOTYPE_IDENTITY,
) -> str:
    """Return the manifest XML with identity placeholders filled in."""
    text = template.read_text("utf-8")
    values = {
        "IDENTITY_NAME": identity.identity_name,
        "PUBLISHER": identity.publisher,
        "DISPLAY_NAME": identity.display_name,
        "PUBLISHER_DISPLAY_NAME": identity.publisher_display_name,
        "VERSION": to_msix_version(version),
    }
    for key, value in values.items():
        text = text.replace("{{" + key + "}}", escape(value, {'"': "&quot;"}))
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


def build(
    dist: Path,
    out_dir: Path | None,
    identity: PackageIdentity = PROTOTYPE_IDENTITY,
) -> str:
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
        render_manifest(read_app_version(), identity=identity),
        "utf-8",
        newline="\n",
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
    parser.add_argument(
        "--store",
        action="store_true",
        help="use the Partner Center identity and apply the Store's version rules",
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
    identity = PROTOTYPE_IDENTITY
    if args.store:
        try:
            check_store_version(read_app_version())
        except ValueError:
            print(
                "error: the Store needs a final version of 1.0.0 or later",
                file=sys.stderr,
            )
            return 1
        identity = STORE_IDENTITY
    try:
        msix_version = build(args.dist, args.out_dir, identity)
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
