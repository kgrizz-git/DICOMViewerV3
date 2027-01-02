#!/usr/bin/env python3
"""Collect a license text for every component that PyInstaller packages.

``RadishDICOMViewer.spec`` calls :func:`collect_license_entries` with the files that
PyInstaller is about to package. Each file is traced to the component it came
from: a Python package, Python itself, an Ubuntu system library, or the
Microsoft runtime. The texts go next to the tracked ones in
``resources/licenses/third_party/`` inside the app, with an ``INDEX.txt``.

A packaged Python package must also be pinned in ``requirements.txt``. The build
installs PyInstaller and the docs tools into the same environment, and
PyInstaller packages any optional import it can find there.

Problems raise :class:`LicenseCollectionError`. Messages name packages and file
names only, never host paths, because CI logs are public.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from importlib import metadata
from pathlib import Path, PurePosixPath

#: Folder for the texts, in the repository and inside the app.
BUNDLE_DIR = "resources/licenses/third_party"
INDEX_NAME = "INDEX.txt"

#: Tracked texts for what a package's own files leave out. Keys are normalized names.
PACKAGE_TEXTS: dict[str, tuple[str, ...]] = {
    "argue": ("argue-quaac.txt",),
    "cryptography": ("openssl.txt",),
    "matplotlib": ("matplotlib.txt",),
    "pyjpegls": ("pyjpegls.txt",),
    "pylibjpeg-openjpeg": ("openjpeg.txt",),
    "pyside6": ("qt-lgpl.txt", "qt-third-party.txt"),
    "pyside6-addons": ("qt-lgpl.txt", "qt-third-party.txt"),
    "pyside6-essentials": ("qt-lgpl.txt", "qt-third-party.txt"),
    "python-gdcm": ("gdcm.txt", "openssl.txt"),
    "quaac": ("argue-quaac.txt",),
    "shiboken6": ("qt-lgpl.txt",),
    "simpleitk": ("itk.txt",),
    "sqlcipher3": ("sqlcipher.txt", "openssl.txt"),
    "vtk": ("vtk.txt",),
}
PYTHON_TEXTS = ("python.txt", "openssl.txt", "tcl-tk.txt")
#: Always listed: PyInstaller's bootloader and Community Hooks runtime hooks
#: can be embedded in the app, and the icons are resources.
ALWAYS_LISTED = (
    ("PyInstaller bootloader", "pyinstaller.txt"),
    ("PyInstaller Community Hooks", "pyinstaller-hooks-contrib.txt"),
    ("Icons", "icons.txt"),
)
#: Build tools whose helper files PyInstaller may package. Not pinned for the app.
BUILD_TOOLS = frozenset({"pyinstaller", "pyinstaller-hooks-contrib"})

#: Libraries that a build machine can supply from outside Python and its packages.
_NATIVE_FILE_TEXTS: tuple[tuple[re.Pattern[str], str, str], ...] = (
    (
        re.compile(
            r"(api-ms-win-.*|ucrtbase|vcruntime\d+.*|msvcp\d+.*|concrt\d+.*)\.dll"
        ),
        "Microsoft C and C++ runtime",
        "microsoft-runtime.txt",
    ),
    (re.compile(r"lib(crypto|ssl)[-.\d].*\.(dll|dylib)"), "OpenSSL", "openssl.txt"),
)
_LICENSE_FILE = re.compile(
    r"(licen[cs]e|copying|copyright|notice|authors)([-_.].*)?", re.IGNORECASE
)
#: The app uses Qt under the LGPL, so the wheels' commercial terms don't apply.
_UNUSED_LICENSES = frozenset({"licenseref-qt-commercial.txt"})
#: Prefixes that a Linux system Python shares with every other system library.
_SHARED_PREFIXES = frozenset({"/", "/usr", "/usr/local"})
_PYTHON_PART = re.compile(r"(lib)?python\d.*")
_NOT_A_TEXT = (".py", ".pyc", ".pyi", ".pyd", ".so", ".json")
_COMMON_LICENSE = re.compile(
    r"/usr/share/common-licenses/([A-Za-z0-9.+-]*[A-Za-z0-9+])"
)
_PIN = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)==", re.MULTILINE)

Entry = tuple[str, str, str]


class LicenseCollectionError(ValueError):
    """Raised when a packaged component has no license text or isn't pinned."""


@dataclass
class _Component:
    name: str
    version: str = ""
    texts: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class SystemPackage:
    """An Ubuntu package that owns a packaged system library."""

    name: str
    version: str
    copyright_file: Path


def normalize_name(name: str) -> str:
    """Return the PEP 503 form of a package name."""
    return re.sub(r"[-_.]+", "-", name).lower()


def pinned_packages(requirements: Path) -> frozenset[str]:
    """Return the normalized names pinned in a requirements lock."""
    text = requirements.read_text(encoding="utf-8")
    return frozenset(normalize_name(name) for name in _PIN.findall(text))


def _key(path: str | os.PathLike[str]) -> str:
    return os.path.normcase(os.path.realpath(path))


def _is_under(path: str, folder: str | os.PathLike[str]) -> bool:
    root = _key(folder)
    return path == root or path.startswith(root.rstrip(os.sep) + os.sep)


def _license_files(dist: metadata.Distribution) -> list[tuple[str, Path]]:
    """Return ``(path inside the app folder, source)`` for a package's own texts."""
    found: list[tuple[str, Path]] = []
    for item in dist.files or ():
        name = item.name.lower()
        if name.endswith(_NOT_A_TEXT) or name in _UNUSED_LICENSES:
            continue
        parts = [part for part in PurePosixPath(str(item)).parts if part != ".."]
        in_info = parts[0].endswith(".dist-info")
        # Packages declare their texts in dist-info/licenses, under any file name.
        declared = in_info and parts[1] == "licenses"
        if not declared and not _LICENSE_FILE.fullmatch(name):
            continue
        parts = parts[1 + declared if in_info else 0 :]
        source = Path(str(dist.locate_file(item)))
        if source.is_file():
            found.append(("/".join(parts), source))
    return sorted(found)


def find_system_packages(paths: Sequence[str]) -> dict[str, SystemPackage]:
    """Map library paths to the Debian or Ubuntu packages that own them."""
    owners: dict[str, SystemPackage] = {}
    for path in paths:
        # Merged-/usr systems record a library under either spelling.
        real = os.path.realpath(path)
        spellings = {path, real}
        spellings |= {
            p.removeprefix("/usr") for p in (path, real) if p.startswith("/usr/lib")
        }
        spellings |= {f"/usr{p}" for p in (path, real) if p.startswith("/lib")}
        try:
            result = subprocess.run(
                ["dpkg-query", "--search", *sorted(spellings)],
                capture_output=True,
                text=True,
                check=False,
            )
        except FileNotFoundError:
            return owners
        for line in result.stdout.splitlines():
            package, separator, _ = line.partition(": ")
            if not separator or package.startswith("diversion"):
                continue
            package = package.split(",")[0]
            name = package.split(":")[0]
            version = subprocess.run(
                ["dpkg-query", "--show", "--showformat=${Version}", package],
                capture_output=True,
                text=True,
                check=False,
            ).stdout.strip()
            owners[path] = SystemPackage(
                name, version, Path("/usr/share/doc") / name / "copyright"
            )
            break
    return owners


class _Collector:
    """Trace packaged files to components and gather their texts."""

    def __init__(self, repo_root: Path) -> None:
        self.text_dir = repo_root / BUNDLE_DIR
        self.components: dict[str, _Component] = {}
        self.datas: list[Entry] = []
        self.problems: set[str] = set()

    def tracked(self, component: _Component, names: Iterable[str]) -> None:
        for name in names:
            if (self.text_dir / name).is_file():
                component.texts.append(name)
            else:
                self.problems.add(
                    f"{component.name}: {name} is missing from {BUNDLE_DIR}"
                )

    def add_package(self, dist: metadata.Distribution, pinned: frozenset[str]) -> None:
        name = dist.metadata["Name"]
        key = normalize_name(name)
        if key in BUILD_TOOLS or f"package {key}" in self.components:
            return
        component = _Component(name, dist.version)
        self.components[f"package {key}"] = component
        if key not in pinned:
            self.problems.add(
                f"{name}: packaged but not in requirements.txt. Exclude it in "
                "scripts/pyinstaller_exclude_lists.py, or add it as a dependency"
            )
            return
        folder = f"python/{key}-{dist.version}"
        for relative, source in _license_files(dist):
            component.texts.append(f"{folder}/{relative}")
            self.datas.append(
                (f"{BUNDLE_DIR}/{folder}/{relative}", str(source), "DATA")
            )
        self.tracked(component, PACKAGE_TEXTS.get(key, ()))
        if not component.texts:
            self.problems.add(f"{name}: no license text. Add one to {BUNDLE_DIR}")

    def add_simple(self, name: str, texts: Iterable[str], version: str = "") -> None:
        if name not in self.components:
            self.components[name] = component = _Component(name, version)
            self.tracked(component, texts)

    def add_known_native(self, source: str) -> bool:
        """Add the component for a runtime library that is recognized by its name."""
        file_name = re.split(r"[\\/]", source)[-1].lower()
        for pattern, name, text in _NATIVE_FILE_TEXTS:
            if pattern.fullmatch(file_name):
                self.add_simple(name, (text,))
                return True
        return False

    def add_system_package(self, package: SystemPackage, common_licenses: Path) -> None:
        key = f"system {package.name}"
        if key in self.components:
            return
        component = _Component(f"{package.name} (Ubuntu)", package.version)
        self.components[key] = component
        if not package.copyright_file.is_file():
            self.problems.add(f"{package.name}: its copyright file is not installed")
            return
        self._add_linux_text(
            component, f"linux/{package.name}.txt", package.copyright_file
        )
        text = package.copyright_file.read_text(encoding="utf-8", errors="replace")
        for name in sorted(set(_COMMON_LICENSE.findall(text))):
            source = common_licenses / name
            if not source.is_file():
                self.problems.add(
                    f"{package.name}: its notice refers to {name}, which is not installed"
                )
                continue
            self._add_linux_text(component, f"linux/common-licenses/{name}.txt", source)

    def _add_linux_text(
        self, component: _Component, relative: str, source: Path
    ) -> None:
        component.texts.append(relative)
        entry = (f"{BUNDLE_DIR}/{relative}", str(source), "DATA")
        if entry not in self.datas:
            self.datas.append(entry)

    def write_index(self, target: Path) -> None:
        lines = [
            "Third-party components in this app",
            "==================================",
            "",
            "Each component is followed by its license texts, as paths in this folder.",
            "Components marked (Ubuntu) are unmodified libraries from Ubuntu packages.",
            "Their source code is at https://packages.ubuntu.com under the same names.",
            "Not listed: fonts, whose licenses are in resources/fonts/, and FFmpeg, whose",
            "license is in ffmpeg/.",
            "",
        ]
        for component in sorted(self.components.values(), key=lambda c: c.name.lower()):
            lines.append(f"{component.name} {component.version}".rstrip())
            lines.extend(f"    {text}" for text in dict.fromkeys(component.texts))
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _is_python_file(path: str, root: str) -> bool:
    """Return whether ``path`` belongs to the Python installed at ``root``."""
    if not _is_under(path, root) or _in_site_packages(path):
        return False
    if _key(root) not in _SHARED_PREFIXES:
        return True
    return any(_PYTHON_PART.fullmatch(part) for part in path.split(os.sep))


def _in_site_packages(path: str) -> bool:
    return not {"site-packages", "dist-packages"}.isdisjoint(re.split(r"[\\/]", path))


def _is_app_file(path: str, repo_root: Path) -> bool:
    """Return whether the repository holds this file, apart from a virtual environment."""
    return _is_under(path, repo_root) and not _in_site_packages(path)


def _packaged_sources(entries: Iterable[Entry]) -> dict[str, str]:
    """Return ``{normalized source path: source path}``, without links and stand-ins."""
    sources: dict[str, str] = {}
    for _name, source, kind in entries:
        # Links point inside the app; namespace packages have "-" or no source.
        if kind != "SYMLINK" and source and os.path.isabs(source):
            sources.setdefault(_key(source), source)
    return sources


def _package_owners(
    distributions: Iterable[metadata.Distribution],
) -> dict[str, metadata.Distribution]:
    owners: dict[str, metadata.Distribution] = {}
    for dist in distributions:
        for item in dist.files or ():
            owners[_key(str(dist.locate_file(item)))] = dist
    return owners


def collect_license_entries(
    entries: Iterable[Entry],
    *,
    repo_root: Path,
    work_dir: Path,
    distributions: Iterable[metadata.Distribution] | None = None,
    python_roots: Sequence[str] | None = None,
    system_packages: Callable[
        [Sequence[str]], dict[str, SystemPackage]
    ] = find_system_packages,
    common_licenses: Path = Path("/usr/share/common-licenses"),
) -> list[Entry]:
    """Return PyInstaller data entries with the texts for every packaged component.

    Args:
        entries: ``(name in the app, source path, kind)`` for the files to package.
        repo_root: Repository root, which holds the tracked texts and the lock.
        work_dir: Build folder for the generated index.
        distributions: Installed packages. Defaults to the running environment.
        python_roots: Folders of the Python installation.
        system_packages: Finds the Linux packages that own libraries.
        common_licenses: Folder of the license texts that Ubuntu packages refer to.

    Raises:
        LicenseCollectionError: If a component has no text, isn't pinned, or can't
            be identified. The message lists every problem.
    """
    installed = metadata.distributions() if distributions is None else distributions
    roots = (
        (sys.base_prefix, sys.base_exec_prefix)
        if python_roots is None
        else python_roots
    )
    pinned = pinned_packages(repo_root / "requirements.txt")
    owners = _package_owners(installed)
    collector = _Collector(repo_root)
    unowned: list[str] = []

    for key, source in sorted(_packaged_sources(entries).items()):
        # Python and some packages bring their own copies of these.
        known_native = collector.add_known_native(source)
        if key in owners:
            collector.add_package(owners[key], pinned)
        elif _is_app_file(key, repo_root):
            continue  # The app itself, and FFmpeg, which has its own notice.
        elif any(_is_python_file(key, root) for root in roots):
            collector.add_simple(
                "Python", PYTHON_TEXTS, ".".join(map(str, sys.version_info[:3]))
            )
        elif not known_native:
            unowned.append(source)

    found = system_packages(unowned) if unowned else {}
    for source in unowned:
        if source in found:
            collector.add_system_package(found[source], common_licenses)
        else:
            collector.problems.add(
                f"{Path(source).name}: can't tell where this file is from"
            )

    for name, text in ALWAYS_LISTED:
        collector.add_simple(name, (text,))
    if collector.problems:
        raise LicenseCollectionError(
            "License texts are incomplete:\n  "
            + "\n  ".join(sorted(collector.problems))
        )
    index = work_dir / INDEX_NAME
    collector.write_index(index)
    return [*collector.datas, (f"{BUNDLE_DIR}/{INDEX_NAME}", str(index), "DATA")]
