"""Resource lookups must work in a frozen build, not only from source.

A path built by walking up from ``__file__`` is correct in a checkout but lands
outside a PyInstaller bundle, whose data lives under ``sys._MEIPASS``. That
made every toolbar icon and both help dialogs fail in packaged builds while all
tests passed. Code must resolve ``resources/`` through ``utils.resource_paths``.
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

import pytest

from utils import resource_paths
from utils.resource_paths import app_root, resource_path

SRC = Path(__file__).resolve().parents[1] / "src"

# Modules allowed to use ``__file__``, each for a reason other than finding
# bundled resources. Adding one needs the same justification.
FILE_DUNDER_ALLOWED = {
    "utils/resource_paths.py": "the single resolver for resources/",
    "core/decoder_fixture_smoke.py": "re-launches main.py, source runs only",
    "core/mpr_cache.py": "source-root guard for the cache location",
    "utils/config/lut_config.py": "source-root guard for the config location",
    "utils/config_manager.py": "source-root guard for the config location",
    "utils/debug_log.py": "source-root guard for the debug log location",
    "utils/privacy/structural_schema.py": "schema bundled beside its module (spec)",
}


def _modules_using_file_dunder() -> set[str]:
    found: set[str] = set()
    for path in SRC.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        if any(
            isinstance(node, ast.Name) and node.id == "__file__"
            for node in ast.walk(tree)
        ):
            found.add(path.relative_to(SRC).as_posix())
    return found


def test_only_reviewed_modules_use_file_dunder() -> None:
    unexpected = sorted(_modules_using_file_dunder() - FILE_DUNDER_ALLOWED.keys())
    assert not unexpected, (
        "Resolve resources with utils.resource_paths (frozen-safe), not __file__: "
        f"{unexpected}"
    )


def test_allow_list_has_no_stale_entries() -> None:
    stale = sorted(FILE_DUNDER_ALLOWED.keys() - _modules_using_file_dunder())
    assert not stale, f"Remove from FILE_DUNDER_ALLOWED: {stale}"


def test_source_root_contains_resources() -> None:
    assert (app_root() / "resources").is_dir()
    assert resource_path("icons", "toolbar").is_dir()


def test_frozen_root_is_meipass(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    assert app_root() == tmp_path
    assert resource_path("help", "x.html") == tmp_path / "resources" / "help" / "x.html"


def test_frozen_without_meipass_falls_back_to_source(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.delattr(sys, "_MEIPASS", raising=False)
    assert app_root() == resource_paths._SOURCE_ROOT


@pytest.mark.parametrize(
    "parts",
    [
        ("help", "quick_start_guide.html"),
        ("help", "fusion_technical_doc.html"),
        ("cursors", "magnifier.png"),
        ("icons", "app-icon.png"),
    ],
)
def test_resources_the_app_loads_by_name_exist(parts: tuple[str, ...]) -> None:
    assert resource_path(*parts).is_file()
