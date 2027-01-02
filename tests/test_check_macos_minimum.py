"""Tests for the check that keeps the Mac app working on older macOS versions."""

from __future__ import annotations

import os
import struct
from pathlib import Path

import pytest
import yaml

from scripts import build_lgpl_ffmpeg
from scripts import check_macos_minimum as check

_ROOT = Path(__file__).resolve().parents[1]
_WORKFLOWS = _ROOT / ".github" / "workflows"
_IOS = 2


def _macho(
    major: int,
    minor: int = 0,
    patch: int = 0,
    *,
    platform: int = 1,
    legacy: bool = False,
) -> bytes:
    """Return a minimal Mach-O image: an unrelated command, then the version one."""
    version = (major << 16) | (minor << 8) | patch
    other = struct.pack("<4I", 0x1B, 16, 0, 0)
    if legacy:
        command = struct.pack("<4I", 0x24, 16, version, 0)
    else:
        command = struct.pack("<6I", 0x32, 24, platform, version, 0, 0)
    size = len(other) + len(command)
    return (
        struct.pack("<8I", 0xFEEDFACF, 0x0100000C, 0, 6, 2, size, 0, 0)
        + other
        + command
    )


def _fat(*images: bytes, wide: bool = False) -> bytes:
    """Return a universal file that holds ``images``."""
    entry = struct.Struct(">2I2Q2I" if wide else ">5I")
    offset = 8 + entry.size * len(images)
    table = b""
    for image in images:
        fields = (0x0100000C, 0, offset, len(image), 0)
        table += entry.pack(*fields, 0) if wide else entry.pack(*fields)
        offset += len(image)
    magic = 0xCAFEBABF if wide else 0xCAFEBABE
    return struct.pack(">2I", magic, len(images)) + table + b"".join(images)


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        (_macho(15), (15, 0, 0)),
        (_macho(12, 3), (12, 3, 0)),
        (_macho(15, 0, 1), (15, 0, 1)),
        (_macho(11, legacy=True), (11, 0, 0)),
        (_fat(_macho(11), _macho(26)), (26, 0, 0)),
        (_fat(_macho(13), _macho(12), wide=True), (13, 0, 0)),
        (_macho(26, platform=_IOS), None),
        (_macho(26)[:40], None),
        (b"\xca\xfe\xba\xbe\x00\x00\x00\x41" + b"\0" * 64, None),
        (b"plain text, long enough to look at", None),
        (b"", None),
    ],
    ids=[
        "thin",
        "minor",
        "patch",
        "legacy",
        "universal",
        "universal64",
        "ios",
        "truncated",
        "java-class",
        "text",
        "empty",
    ],
)
def test_reads_the_newest_macos_minimum(
    tmp_path: Path, content: bytes, expected: tuple[int, int, int] | None
) -> None:
    path = tmp_path / "file"
    path.write_bytes(content)
    assert check.macos_minimum(path) == expected


def test_a_patch_only_version_above_the_limit_fails(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _package(tmp_path, "PySide6/QtCore.abi3.so", _macho(15, 0, 1))
    assert check.main([str(tmp_path)]) == 1
    assert "needs macOS 15.0.1: PySide6/ (QtCore.abi3.so)" in capsys.readouterr().err


def _package(root: Path, name: str, content: bytes) -> None:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)


def test_passes_at_the_limit(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _package(tmp_path, "PySide6/QtCore.abi3.so", _macho(15))
    _package(tmp_path, "numpy/core.so", _macho(11))
    _package(tmp_path, "numpy/readme.txt", b"text")
    assert check.main([str(tmp_path)]) == 0
    assert (
        "2 macOS binaries; the newest minimum is macOS 15.0" in capsys.readouterr().out
    )


def test_fails_above_the_limit_and_explains_both_choices(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    for module in ("QtCore", "QtGui", "QtWidgets", "QtXml"):
        _package(tmp_path, f"PySide6/{module}.abi3.so", _macho(26))
    _package(tmp_path, "numpy/core.so", _macho(15, 1))
    assert check.main([str(tmp_path)]) == 1
    message = capsys.readouterr().err
    assert "needs macOS 26.0: PySide6/ (QtCore.abi3.so, QtGui.abi3.so, " in message
    assert "and 1 more)" in message
    assert "needs macOS 15.1: numpy/ (core.so)" in message
    for part in ("older Macs", "Keep older Macs", "Take the update", "CHANGELOG.md"):
        assert part in message


def test_a_folder_without_binaries_is_an_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "readme.txt").write_text("nothing here", encoding="utf-8")
    assert check.main([str(tmp_path)]) == 1
    assert check.main([str(tmp_path / "missing")]) == 1
    assert "no macOS binaries found" in capsys.readouterr().err


@pytest.mark.skipif(os.name == "nt", reason="symlinks need extra rights on Windows")
def test_symlinks_are_not_counted_twice(tmp_path: Path) -> None:
    _package(tmp_path, "Qt.framework/Versions/A/Qt", _macho(13))
    (tmp_path / "Qt.framework" / "Qt").symlink_to("Versions/A/Qt")
    assert list(check.scan(tmp_path)) == [Path("Qt.framework/Versions/A/Qt")]


def _steps(workflow: str, job: str) -> list[dict]:
    text = (_WORKFLOWS / workflow).read_text(encoding="utf-8")
    return yaml.safe_load(text)["jobs"][job]["steps"]


def test_ci_checks_the_locked_packages_on_a_mac() -> None:
    text = (_WORKFLOWS / "ci.yml").read_text(encoding="utf-8")
    job = yaml.safe_load(text)["jobs"]["macos-minimum"]
    # The build uses the same runner, and pip picks wheels by the runner's macOS.
    build = (_WORKFLOWS / "build.yml").read_text(encoding="utf-8")
    assert job["runs-on"] == "macos-latest"
    assert (
        "macos-latest"
        in yaml.safe_load(build)["jobs"]["build"]["strategy"]["matrix"]["os"]
    )
    assert job["needs"] == ["privacy-gates"]
    assert job["permissions"] == {"contents": "read"}
    assert "continue-on-error" not in job
    runs = [step.get("run", "") for step in job["steps"]]
    install = next(i for i, run in enumerate(runs) if "pip install" in run)
    assert "--require-hashes" in runs[install]
    assert "-r requirements.txt" in runs[install]
    assert "scripts/check_macos_minimum.py" in runs[install + 1]


def test_build_checks_the_app_before_it_is_signed() -> None:
    steps = _steps("build.yml", "build")
    names = [step.get("name") for step in steps]
    index = names.index("Verify the app's minimum macOS version")
    assert names.index("Build executable") < index
    assert index < names.index("Import Developer ID certificate (macOS)")
    assert steps[index]["if"] == "matrix.os == 'macos-latest'"
    assert "check_macos_minimum.py dist/RadishDICOMViewer.app" in steps[index]["run"]


def test_ffmpeg_is_compiled_for_the_oldest_supported_macos() -> None:
    target = build_lgpl_ffmpeg.MACOS_DEPLOYMENT_TARGET
    assert target == check.format_version(check.OLDEST_SUPPORTED_MACOS)
    key = next(
        step["run"]
        for step in _steps("build.yml", "build")
        if step.get("id") == "ffmpeg_cache_key"
    )
    # Without it in the key, the cache would keep serving the older build.
    assert "{MACOS_DEPLOYMENT_TARGET}" in key
