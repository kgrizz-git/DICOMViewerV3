"""Guard first-party dynamic imports against silent omission from frozen builds.

PyInstaller follows static imports only. A first-party module loaded through
``importlib.import_module("...")`` is left out of the bundle unless the spec lists
it in ``hiddenimports``; v0.5.0-beta.1 and beta.2 could not open files for that
reason. This test parses source and spec; it neither builds nor executes them.
It sees direct calls only, not other loader APIs or an aliased import function; the
frozen smoke in ``scripts/check_frozen_app.py`` is the backstop.
"""

from __future__ import annotations

import ast
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
_SPEC = _ROOT / "RadishDICOMViewer.spec"
_IMPORT_CALLS = {"import_module", "__import__"}

# Reviewed calls whose module name is not a literal: (path under src, expression).
# Add an entry only when the name can never be a first-party module.
_REVIEWED_NON_LITERAL: set[tuple[str, str]] = set()


def _is_first_party(name: str, src: Path) -> bool:
    target = src.joinpath(*name.split("."))
    return target.with_suffix(".py").is_file() or (target / "__init__.py").is_file()


def _dynamic_imports(src: Path) -> tuple[dict[str, list[str]], list[tuple[str, str]]]:
    """Return first-party targets with call sites, and calls with computed names."""
    targets: dict[str, list[str]] = {}
    non_literal: list[tuple[str, str]] = []
    for path in sorted(src.rglob("*.py")):
        relative = path.relative_to(src).as_posix()
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            called = (
                func.attr
                if isinstance(func, ast.Attribute)
                else func.id
                if isinstance(func, ast.Name)
                else ""
            )
            if called not in _IMPORT_CALLS:
                continue
            argument = node.args[0] if node.args else None
            if (
                not isinstance(argument, ast.Constant)
                or not isinstance(argument.value, str)
                or argument.value.startswith(".")  # Relative: needs review too.
            ):
                non_literal.append((relative, ast.unparse(node)))
            elif _is_first_party(argument.value, src):
                targets.setdefault(argument.value, []).append(
                    f"{relative}:{node.lineno}"
                )
    return targets, non_literal


def _spec_hidden_imports(spec_source: str) -> set[str]:
    for node in ast.walk(ast.parse(spec_source)):
        if isinstance(node, ast.keyword) and node.arg == "hiddenimports":
            return {
                item.value
                for item in ast.walk(node.value)
                if isinstance(item, ast.Constant) and isinstance(item.value, str)
            }
    raise AssertionError("hiddenimports not found in the PyInstaller spec")


def _missing(src: Path, spec_source: str) -> dict[str, list[str]]:
    targets, _ = _dynamic_imports(src)
    hidden = _spec_hidden_imports(spec_source)
    return {name: sites for name, sites in targets.items() if name not in hidden}


def test_first_party_dynamic_imports_are_bundled() -> None:
    missing = _missing(_SRC, _SPEC.read_text(encoding="utf-8"))
    assert not missing, (
        "Add these dynamically imported modules to hiddenimports in "
        f"RadishDICOMViewer.spec, or frozen builds will fail at runtime: {missing}"
    )


def test_known_dynamic_imports_are_detected() -> None:
    targets, _ = _dynamic_imports(_SRC)
    assert {"core.loading_pipeline_async", "core.roi_export_csv"} <= set(targets)


def test_computed_module_names_are_reviewed() -> None:
    _, non_literal = _dynamic_imports(_SRC)
    unreviewed = set(non_literal) - _REVIEWED_NON_LITERAL
    assert not unreviewed, f"Review computed dynamic imports: {sorted(unreviewed)}"


def test_guard_reports_a_missing_module(tmp_path: Path) -> None:
    package = tmp_path / "core"
    package.mkdir()
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "lazy.py").write_text("", encoding="utf-8")
    (package / "caller.py").write_text(
        'import importlib\nimportlib.import_module("core.lazy")\n'
        'importlib.import_module("cv2")\nimportlib.import_module(name)\n'
        'importlib.import_module(".lazy", "core")\n',
        encoding="utf-8",
    )

    assert _missing(tmp_path, "Analysis(hiddenimports=['core'])") == {
        "core.lazy": ["core/caller.py:2"]
    }
    assert not _missing(tmp_path, "Analysis(hiddenimports=['core.lazy'])")
    assert _dynamic_imports(tmp_path)[1] == [
        ("core/caller.py", "importlib.import_module(name)"),
        ("core/caller.py", "importlib.import_module('.lazy', 'core')"),
    ]
