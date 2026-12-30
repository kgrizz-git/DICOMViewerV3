# test_pyinstaller_exclude_audit.py
#
# Guards matplotlib backend/writer, PIL Tk helper, readline, and build-only package
# excludes: fails if application (or test) code imports a stripped module.
#
# Limits: AST import analysis only — does not scan site-packages (pylinac, etc.)
# or dynamic imports (importlib, string backend names to matplotlib.use()).

"""Audit imports against PyInstaller exclude lists (see scripts/pyinstaller_exclude_lists.py)."""

from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path

import pytest

# Project root (parent of tests/)
_ROOT = Path(__file__).resolve().parents[1]
_SCRIPTS = _ROOT / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

from collect_bundled_licenses import normalize_name, pinned_packages
from pyinstaller_exclude_lists import (
    BUILD_ONLY_PACKAGE_EXCLUDES,
    MATPLOTLIB_BACKEND_AND_WRITER_EXCLUDES,
    PIL_TK_RELATED_EXCLUDES,
    READLINE_EXCLUDES,
    is_qt_virtual_keyboard_entry,
)
from spec_build_support import run_spec


def _python_files_under(root: Path) -> list[Path]:
    return sorted(p for p in root.rglob("*.py") if p.is_file())


def _collect_import_module_names(tree: ast.AST) -> set[str]:
    """Return fully-qualified module strings from top-level import nodes."""
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                names.add(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.level != 0 or not node.module:
                continue
            names.add(node.module)
            # `from PIL import ImageTk` -> PIL.ImageTk (not just `PIL`).
            if node.module == "PIL":
                for alias in node.names:
                    if alias.name == "*":
                        continue
                    names.add(f"PIL.{alias.name}")
    return names


def _import_conflicts_excludes(imported: str, excludes: tuple[str, ...]) -> list[str]:
    """Return exclude entries that ban this imported module name."""
    hits: list[str] = []
    for exc in excludes:
        if imported == exc or imported.startswith(exc + "."):
            hits.append(exc)
    return hits


@pytest.mark.parametrize("root_name", ["src", "tests"])
def test_matplotlib_excluded_backends_not_imported(root_name: str) -> None:
    root = _ROOT / root_name
    assert root.is_dir(), f"missing {root}"
    offenders: list[str] = []
    for path in _python_files_under(root):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for mod in _collect_import_module_names(tree):
            if not mod.startswith("matplotlib.backends."):
                continue
            bad = _import_conflicts_excludes(mod, MATPLOTLIB_BACKEND_AND_WRITER_EXCLUDES)
            for exc in bad:
                offenders.append(f"{path.relative_to(_ROOT)}: imports {mod!r} (excluded {exc!r})")
    assert not offenders, "Excluded matplotlib backends imported:\n" + "\n".join(offenders)


@pytest.mark.parametrize("root_name", ["src", "tests"])
def test_pil_tk_helpers_not_imported(root_name: str) -> None:
    """Frozen app excludes PIL.ImageTk / PIL._tkinter_finder; fail if src/tests import them."""
    root = _ROOT / root_name
    assert root.is_dir(), f"missing {root}"
    offenders: list[str] = []
    for path in _python_files_under(root):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for mod in _collect_import_module_names(tree):
            bad = _import_conflicts_excludes(mod, PIL_TK_RELATED_EXCLUDES)
            for exc in bad:
                offenders.append(f"{path.relative_to(_ROOT)}: imports {mod!r} (excluded {exc!r})")
    assert not offenders, "Excluded PIL Tk helper modules imported:\n" + "\n".join(offenders)


@pytest.mark.parametrize("root_name", ["src", "tests"])
def test_readline_not_imported(root_name: str) -> None:
    """Frozen app excludes readline (GNU Readline on Linux); fail if src/tests import it."""
    root = _ROOT / root_name
    assert root.is_dir(), f"missing {root}"
    offenders = [
        f"{path.relative_to(_ROOT)}: imports {mod!r}"
        for path in _python_files_under(root)
        for mod in _collect_import_module_names(
            ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        )
        if _import_conflicts_excludes(mod, READLINE_EXCLUDES)
    ]
    assert not offenders, "Excluded readline module imported:\n" + "\n".join(offenders)


def test_stdlib_terminal_modules_load_without_readline() -> None:
    """The bundled modules that can use readline must still load when it is missing."""
    code = (
        "import sys; sys.modules['readline'] = None; "
        "import cmd, code, pdb, rlcompleter; "
        "code.InteractiveConsole(); pdb.Pdb()"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr


def test_spec_passes_every_exclude_list(monkeypatch: pytest.MonkeyPatch) -> None:
    """PyInstaller gets each shared list, including GNU Readline's module."""
    assert READLINE_EXCLUDES == ("readline",)
    expected = {
        *READLINE_EXCLUDES,
        *BUILD_ONLY_PACKAGE_EXCLUDES,
        *PIL_TK_RELATED_EXCLUDES,
        *MATPLOTLIB_BACKEND_AND_WRITER_EXCLUDES,
    }
    assert expected <= set(run_spec(monkeypatch).excludes)


@pytest.mark.parametrize("root_name", ["src", "tests"])
def test_build_only_packages_not_imported(root_name: str) -> None:
    """The frozen app leaves these packages out; fail if src/tests import one."""
    offenders = [
        f"{path.relative_to(_ROOT)}: imports {mod!r}"
        for path in _python_files_under(_ROOT / root_name)
        for mod in _collect_import_module_names(
            ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        )
        if _import_conflicts_excludes(mod, BUILD_ONLY_PACKAGE_EXCLUDES)
    ]
    assert not offenders, "Build-only package imported:\n" + "\n".join(offenders)


def test_build_only_packages_are_not_app_requirements() -> None:
    """A package that the app starts to need must leave the exclude list."""
    pinned = pinned_packages(_ROOT / "requirements.txt")
    assert "numpy" in pinned
    assert not pinned & {normalize_name(name) for name in BUILD_ONLY_PACKAGE_EXCLUDES}


def test_libraries_work_without_build_only_packages() -> None:
    """The libraries with an optional import of an excluded package work without it."""
    code = f"""
import io
import sys

for name in {BUILD_ONLY_PACKAGE_EXCLUDES!r}:
    sys.modules[name] = None  # Importing it now raises ImportError, as in the app.

if sys.platform == "linux":
    import cffi
import fontTools.ttLib
import imageio
import numpy
import openpyxl
import pydicom
import pygments.formatters
import pygments.lexers
import pylinac
import pyparsing
import pytest
import requests
import tabulate
import tifffile

book = openpyxl.Workbook()
book.active["A1"] = "value"
saved = io.BytesIO()
book.save(saved)
saved.seek(0)
assert openpyxl.load_workbook(saved).active["A1"].value == "value"

image = numpy.arange(12, dtype=numpy.uint16).reshape(3, 4)
for write, read in (
    (tifffile.imwrite, tifffile.imread),
    (lambda f, a: imageio.imwrite(f, a, format=".png"), imageio.imread),
):
    saved = io.BytesIO()
    write(saved, image)
    saved.seek(0)
    assert (read(saved) == image).all()

assert "1" in tabulate.tabulate([[1, 2]], headers=["a", "b"])
assert "1" in pygments.highlight(
    b"a = 1", pygments.lexers.PythonLexer(), pygments.formatters.NullFormatter()
)
response = requests.Response()
response._content = "caf\\u00e9".encode()
assert response.text
"""
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr


def test_histogram_uses_qtagg_backend_only() -> None:
    """Regression: histogram must keep using backend_qtagg (matches hiddenimports)."""
    hw = _ROOT / "src" / "tools" / "histogram_widget.py"
    text = hw.read_text(encoding="utf-8")
    assert "backend_qtagg" in text
    assert "backend_qt5agg" not in text
    assert "backend_qt4agg" not in text


# Names as they appeared in the published 0.5.0-beta.3 packages.
@pytest.mark.parametrize(
    "bundle_name",
    [
        r"PySide6\Qt6VirtualKeyboard.dll",
        r"PySide6\plugins\platforminputcontexts\qtvirtualkeyboardplugin.dll",
        "PySide6/Qt/lib/libQt6VirtualKeyboard.so.6",
        "libQt6VirtualKeyboardQml.so.6",
        "PySide6/Qt/plugins/platforminputcontexts/libqtvirtualkeyboardplugin.so",
        "PySide6/Qt/lib/QtVirtualKeyboard.framework/Versions/A/QtVirtualKeyboard",
        "QtVirtualKeyboardQml",
        "PySide6/Qt/plugins/platforminputcontexts/libqtvirtualkeyboardplugin.dylib",
    ],
)
def test_qt_virtual_keyboard_files_are_dropped(bundle_name: str) -> None:
    """The keyboard is GPL-3.0 or commercial only, so no build may contain it."""
    assert is_qt_virtual_keyboard_entry((bundle_name, "source", "BINARY"))


@pytest.mark.parametrize(
    "bundle_name",
    [
        "PySide6/Qt/plugins/platforminputcontexts/libibusplatforminputcontextplugin.so",
        "PySide6/Qt/plugins/platforms/libqxcb.so",
        r"PySide6\Qt6Gui.dll",
        "PySide6/Qt/lib/QtWidgets.framework/Versions/A/QtWidgets",
    ],
)
def test_other_qt_files_are_kept(bundle_name: str) -> None:
    """Only the keyboard goes; other input and platform plugins stay."""
    assert not is_qt_virtual_keyboard_entry((bundle_name, "source", "BINARY"))


def test_spec_does_not_package_the_virtual_keyboard(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The spec drops the keyboard's files whether they are binaries or data."""
    run = run_spec(
        monkeypatch,
        binaries=[
            ("PySide6/Qt/lib/libQt6VirtualKeyboard.so.6", "keyboard", "BINARY"),
            ("PySide6/Qt/lib/libQt6Gui.so.6", "gui", "BINARY"),
        ],
        datas=[
            ("PySide6/Qt/lib/QtVirtualKeyboard.framework/Resources", "k", "DATA"),
            ("resources/icons/app-icon.ico", "icon", "DATA"),
        ],
    )
    names = run.packaged_names()
    assert not any("virtualkeyboard" in name.lower() for name in names)
    assert {"PySide6/Qt/lib/libQt6Gui.so.6", "resources/icons/app-icon.ico"} <= names
