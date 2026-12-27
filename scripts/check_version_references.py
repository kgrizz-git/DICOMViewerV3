#!/usr/bin/env python3
"""Check that version numbers repeated outside the requirements files agree.

The ``requirements*.in`` floors and compiled locks are the source of truth.
Three kinds of copy are compared with them:

- ``package==X`` / ``package>=X`` text in workflows, code, and current-state docs;
- ``tested_version`` in the security tool inventory, for tools that are locked;
- one bundled-license row for each direct application dependency.

Dated plans, assessments, and history are not scanned, and neither are Markdown
lines that contain an ISO date, because they describe an earlier state. Versions written as prose ("numpy 2.5.5") are not checked, and a
reference to a newer version than ours is allowed ("wait for pydicom>=3").
``--fix`` rewrites the version numbers. License rows need a person, and so do the
PHI tools' ``tested_version`` entries, because CI does not run those tools.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

INVENTORY = "security/security-tool-inventory.json"
LICENSES = "dev-docs/info/BUNDLED_PACKAGES_AND_FONTS_LICENSES.md"
LICENSE_SECTION = "## Python application dependencies\n"
PHI_REQUIREMENTS = "requirements-phi-tools.txt"
LOCKS = (
    "requirements.txt",
    "requirements-dev.txt",
    "requirements-build.txt",
    "requirements-docs.txt",
)
SCANNED = (
    ".github/workflows/*.yml",
    "scripts/**/*.py",
    "src/**/*.py",
    "user-docs/**/*.md",
    "README.md",
    "AGENTS.md",
    "dev-docs/CONTRIBUTING.md",
    "dev-docs/DEVELOPER_SETUP.md",
    "dev-docs/SECURITY_TOOLS_CLI_GUIDE.md",
    "dev-docs/info/BUILDING_EXECUTABLES.md",
    "dev-docs/info/PYLINAC_*.md",
)

_VERSION = r"[0-9]+(?:\.[0-9]+)*(?:\.?(?:a|b|rc|post|dev)[0-9]+)?"
_REFERENCE = re.compile(
    # Spaces are allowed only before a dotted version, so `requests >= 2` in code
    # is not read as a requirement.
    r"(?<![\w.-])(?P<name>[A-Za-z][\w.-]*)(?:(?P<op>==|>=)| (?P<spaced>==|>=) (?=[0-9]+\.))"
    rf"(?P<version>{_VERSION})(?![\w*]|\.[\w*])"
)
_ISO_DATE = re.compile(r"\b20[0-9]{2}-[0-9]{2}-[0-9]{2}\b")
_PIN = re.compile(rf"^([A-Za-z][\w.-]*)(?:\[[^\]]*\])?==({_VERSION})", re.MULTILINE)
_FLOOR = re.compile(rf"^([A-Za-z][\w.-]*)(?:\[[^\]]*\])?>=({_VERSION})", re.MULTILINE)
_DIRECT = re.compile(r"^([A-Za-z][\w.-]*)", re.MULTILINE)


def _normalize(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _order(version: str) -> tuple[tuple[int, ...], int, int]:
    """Return a sort key: numeric release, then dev < a < b < rc < final < post."""
    release, suffix, number = re.split(r"(dev|a|b|rc|post|$)", version, maxsplit=1)
    numbers = [int(part) for part in release.rstrip(".").split(".")]
    while len(numbers) > 1 and numbers[-1] == 0:
        numbers.pop()
    stage = ("dev", "a", "b", "rc", "", "post").index(suffix)
    return tuple(numbers), stage, int(number or 0)


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def _write(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8", newline="\n")


def _collect(pattern: re.Pattern[str], texts: list[str]) -> dict[str, str]:
    """Map package to version; the first text that names a package wins."""
    found: dict[str, str] = {}
    for text in texts:
        for name, version in pattern.findall(text):
            found.setdefault(_normalize(name), version)
    return found


def expected_versions(root: Path) -> tuple[dict[str, str], dict[str, str]]:
    """Return ``(exact, floors)`` for every package with a known version."""
    inputs = [_read(path) for path in sorted(root.glob("requirements*.in"))]
    locks = [_read(root / name) for name in (*LOCKS, PHI_REQUIREMENTS)]
    exact = _collect(_PIN, locks)
    # Tools installed outside the locks (semgrep, zizmor) use the inventory.
    for tool in _inventory_tools(root):
        version = str(tool.get("tested_version", ""))
        if re.fullmatch(_VERSION, version):
            exact.setdefault(_normalize(str(tool.get("id", ""))), version)
    return exact, _collect(_FLOOR, inputs)


def _inventory_tools(root: Path) -> list[dict[str, Any]]:
    text = _read(root / INVENTORY)
    return json.loads(text).get("tools", []) if text else []


def _scanned_files(root: Path) -> Iterator[Path]:
    for pattern in SCANNED:
        yield from sorted(path for path in root.glob(pattern) if path.is_file())


def check_references(root: Path, *, fix: bool = False) -> list[str]:
    """Report ``package==X`` and ``package>=X`` text older than the requirements."""
    exact, floors = expected_versions(root)
    errors: list[str] = []
    for path in _scanned_files(root):
        text = _read(path)
        pieces: list[str] = []
        end = 0
        for match in _REFERENCE.finditer(text):
            op = match["op"] or match["spaced"]
            known = exact if op == "==" else floors
            want = known.get(_normalize(match["name"]))
            if want is None or _order(match["version"]) >= _order(want):
                continue
            line = text.count("\n", 0, match.start()) + 1
            if path.suffix == ".md" and _ISO_DATE.search(text.splitlines()[line - 1]):
                continue
            errors.append(
                f"{path.relative_to(root).as_posix()}:{line}: {match[0]} should be "
                f"{match['name']}{op}{want}"
            )
            pieces += [text[end : match.start("version")], want]
            end = match.end("version")
        if fix and pieces:
            _write(path, "".join(pieces) + text[end:])
    return errors


def check_inventory(root: Path, *, fix: bool = False) -> list[str]:
    """Compare locked tools' ``tested_version`` with the version in the lock."""
    ci_locked = _collect(_PIN, [_read(root / name) for name in LOCKS])
    locked = _collect(_PIN, [_read(root / PHI_REQUIREMENTS)]) | ci_locked
    path = root / INVENTORY
    original = text = _read(path)
    errors: list[str] = []
    for tool in _inventory_tools(root):
        name = _normalize(str(tool.get("id", "")))
        want = locked.get(name)
        recorded = str(tool.get("tested_version", ""))
        found = re.match(_VERSION, recorded)
        if want is None or (found and found[0] == want):
            continue
        error = f"{INVENTORY}: {tool['id']} records {recorded}, lock has {want}"
        if name not in ci_locked:
            errors.append(f"{error}; run the tool before recording it")
            continue
        errors.append(error)
        if fix and found:
            entry = re.compile(
                rf'("id": "{re.escape(tool["id"])}",(?:(?!"id":).)*?"tested_version": ")'
                rf"{re.escape(found[0])}",
                re.DOTALL,
            )
            text = entry.sub(rf"\g<1>{want}", text, count=1)
    if text != original:
        _write(path, text)
    return errors


def check_license_rows(root: Path) -> list[str]:
    """Require a license entry for each direct application dependency."""
    section = _read(root / LICENSES).partition(LICENSE_SECTION)[2].split("\n## ")[0]
    rows = re.findall(r"^\| \*\*([A-Za-z][\w.-]*)\*\* \|", section, re.MULTILINE)
    # Test-only packages are named in one sentence below the table.
    for line in re.findall(r"^\*\*Test-only\*\*.*$", section, re.MULTILINE):
        rows += re.findall(r"\*\*([A-Za-z][\w.-]*)\*\*", line)
    listed = {_normalize(name) for name in rows}
    direct = {_normalize(n) for n in _DIRECT.findall(_read(root / "requirements.in"))}
    return [f"{LICENSES}: no row for {name}" for name in sorted(direct - listed)]


def find_problems(root: Path) -> list[str]:
    return [*check_references(root), *check_inventory(root), *check_license_rows(root)]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    parser.add_argument("--fix", action="store_true", help="Rewrite stale version numbers.")
    parser.add_argument(
        "--fix-inventory",
        action="store_true",
        help="Update only the inventory, and leave other problems to the full check.",
    )
    args = parser.parse_args()
    root = args.root.resolve()
    if args.fix_inventory:
        # The Dependabot workflow has only the requirement files and the inventory.
        check_inventory(root, fix=True)
        for problem in check_inventory(root):
            print(problem)
        return 0
    if args.fix:
        before = find_problems(root)
        check_inventory(root, fix=True)
        check_references(root, fix=True)
        for change in sorted(set(before) - set(find_problems(root))):
            print(f"fixed {change}")
    problems = find_problems(root)
    if problems:
        print("Version reference check failed:", file=sys.stderr)
        for problem in problems:
            print(f"  {problem}", file=sys.stderr)
        print("Run: python scripts/check_version_references.py --fix", file=sys.stderr)
        return 1
    print("OK: version references match the requirements files")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
