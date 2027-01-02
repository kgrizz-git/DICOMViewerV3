"""Run ``RadishDICOMViewer.spec`` with stand-ins for PyInstaller and the slow build steps.

A test can then check what the spec passes to PyInstaller and what it packages. A
search of the spec's text would also match a line that is commented out.
"""

from __future__ import annotations

import runpy
import sys
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

_ROOT = Path(__file__).resolve().parents[1]
LICENSE_INDEX = "resources/licenses/third_party/INDEX.txt"
BLANKED = " (font blanked)"

Entry = tuple[str, str, str]


@dataclass
class SpecRun:
    """What one run of the spec did."""

    excludes: tuple[str, ...] = ()
    license_input: list[Entry] = field(default_factory=list)
    packaged: list[Entry] = field(default_factory=list)

    def packaged_names(self) -> set[str]:
        return {name for name, _source, _kind in self.packaged}


def run_spec(
    monkeypatch: pytest.MonkeyPatch,
    *,
    binaries: Iterable[Entry] = (),
    datas: Iterable[Entry] = (),
) -> SpecRun:
    """Run the spec as if PyInstaller had found ``binaries`` and ``datas``."""
    run = SpecRun()

    def analysis(*_args: object, **options: object) -> SimpleNamespace:
        excludes = options["excludes"]
        assert isinstance(excludes, list)
        run.excludes = tuple(excludes)
        return SimpleNamespace(
            pure=[("main", "src/main.py", "PYMODULE")],
            scripts=[],
            zipfiles=[],
            zipped_data=[],
            binaries=list(binaries),
            datas=list(datas),
        )

    def collect(_exe: object, *tables: list[Entry], **_options: object) -> None:
        run.packaged = [entry for table in tables for entry in table]

    def collect_license_entries(
        entries: list[Entry], **_options: object
    ) -> list[Entry]:
        run.license_input = list(entries)
        return [(LICENSE_INDEX, "index", "DATA")]

    def blank_font_in_binaries(entries: list[Entry], _work_dir: Path) -> list[Entry]:
        return [(name, source + BLANKED, kind) for name, source, kind in entries]

    def nothing(*_args: object, **_options: object) -> list[Entry]:
        return []

    def staged(source: Path, name: str) -> Entry:
        return (name, str(source), "DATA")

    stand_ins: dict[str, dict[str, object]] = {
        "PyInstaller": {},
        "PyInstaller.utils": {},
        "PyInstaller.utils.hooks": {
            "collect_data_files": nothing,
            "collect_dynamic_libs": nothing,
            "copy_metadata": nothing,
        },
        "src": {},
        "src.version": {"__version__": "1.2.3"},
        "collect_bundled_licenses": {
            "LicenseCollectionError": ValueError,
            "collect_license_entries": collect_license_entries,
        },
        "blank_vtk_font": {"blank_font_in_binaries": blank_font_in_binaries},
        "build_lgpl_ffmpeg": {
            "pyinstaller_binary_entry": staged,
            "pyinstaller_data_entry": staged,
        },
    }
    for name, contents in stand_ins.items():
        module = ModuleType(name)
        vars(module).update(contents)
        monkeypatch.setitem(sys.modules, name, module)
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.chdir(_ROOT)
    runpy.run_path(
        str(_ROOT / "RadishDICOMViewer.spec"),
        init_globals={
            "SPECPATH": str(_ROOT),
            "Analysis": analysis,
            "PYZ": nothing,
            "EXE": nothing,
            "COLLECT": collect,
            "BUNDLE": nothing,
        },
    )
    return run
