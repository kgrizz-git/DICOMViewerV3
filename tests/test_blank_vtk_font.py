"""Tests for leaving VTK's Aladdin-licensed "Arial" font out of the packaged app."""

from __future__ import annotations

import ast
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

_ROOT = Path(__file__).resolve().parents[1]
_SCRIPTS = _ROOT / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import blank_vtk_font as vtk_font
from blank_vtk_font import VtkFontError
from spec_build_support import BLANKED, run_spec

_LIBRARY = "libvtkRenderingFreeType.so"


def _segment(kind: int, body: bytes) -> bytes:
    return bytes([0x80, kind]) + len(body).to_bytes(4, "little") + body


def _font(name: str) -> bytes:
    """Return a small font file in the layout that VTK stores."""
    text = f"%!PS-AdobeFont-1.0: {name} 1.05\n/FontName /{name} def\n".encode()
    return (
        _segment(1, text)
        + _segment(2, b"\x80\x03 glyphs")
        + _segment(1, b"0" * 8)
        + b"\x80\x03"
    )


_FACES = [
    "URWGothicL-Book",
    "URWGothicL-Demi",
    "URWGothicL-BookObli",
    "URWGothicL-DemiObli",
]


def _library(faces: list[str]) -> bytes:
    return (
        b"\x7fELF code"
        + b"\x00".join(_font(face) for face in ["Courier", *faces])
        + b"tail"
    )


def _entries(tmp_path: Path, data: bytes) -> list[tuple[str, str, str]]:
    source = tmp_path / "installed" / _LIBRARY
    source.parent.mkdir()
    source.write_bytes(data)
    return [
        (f"vtkmodules/{_LIBRARY}", str(source), "BINARY"),
        (_LIBRARY, f"vtkmodules/{_LIBRARY}", "SYMLINK"),
        ("other.so", str(tmp_path / "other.so"), "BINARY"),
    ]


def test_only_the_problem_font_is_blanked() -> None:
    data = _library(_FACES)
    result, count = vtk_font.blank_font(data)
    assert count == 4
    assert len(result) == len(data)
    assert b"URWGothicL" not in result
    assert result.startswith(b"\x7fELF code" + _font("Courier"))
    assert result.endswith(b"tail")
    changed = sum(len(_font(face)) for face in _FACES)
    assert result.count(0) >= changed


def test_build_packages_a_changed_copy_and_keeps_the_installed_file(
    tmp_path: Path,
) -> None:
    data = _library(_FACES)
    entries = _entries(tmp_path, data)
    result = vtk_font.blank_font_in_binaries(entries, tmp_path / "work")
    assert result[1:] == entries[1:]
    name, source, kind = result[0]
    assert entries[0][::2] == (name, kind)
    assert source != entries[0][1]
    assert b"URWGothicL" not in Path(source).read_bytes()
    assert Path(entries[0][1]).read_bytes() == data


@pytest.mark.parametrize("faces", [[], _FACES[:3], [*_FACES, "URWGothicL-New"]])
def test_other_font_counts_stop_the_build(tmp_path: Path, faces: list[str]) -> None:
    entries = _entries(tmp_path, _library(faces))
    with pytest.raises(VtkFontError, match="Expected 4 files"):
        vtk_font.blank_font_in_binaries(entries, tmp_path / "work")


def test_missing_library_stops_the_build(tmp_path: Path) -> None:
    with pytest.raises(VtkFontError, match="found 0"):
        vtk_font.blank_font_in_binaries([("a.so", "a.so", "BINARY")], tmp_path)


@pytest.mark.parametrize(
    "data",
    [
        b"??????%!PS-AdobeFont-1.0: URWGothicL-Book",
        _font("URWGothicL-Book")[:-2],
        _font("URWGothicL-Book") + b"URWGothicL left in another form",
    ],
)
def test_unexpected_font_layout_stops_the_build(data: bytes) -> None:
    with pytest.raises(VtkFontError):
        vtk_font.blank_font(data)


def test_check_of_a_finished_build(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    library = tmp_path / "app" / _LIBRARY
    library.parent.mkdir()
    assert vtk_font.main(["--check", str(tmp_path)]) == 1
    assert "nothing was checked" in capsys.readouterr().err
    library.write_bytes(_library(_FACES))
    assert vtk_font.main(["--check", str(tmp_path)]) == 1
    error = capsys.readouterr().err
    assert "still contains" in error
    assert str(tmp_path) not in error
    library.write_bytes(vtk_font.blank_font(_library(_FACES))[0])
    assert vtk_font.main(["--check", str(tmp_path)]) == 0


def test_installed_vtk_has_the_font_where_the_build_expects_it(tmp_path: Path) -> None:
    """Fail here, not at release time, when a VTK update moves or changes the font."""
    installed = _installed_libraries()
    result = vtk_font.blank_font_in_binaries(installed, tmp_path)
    changed = [
        (Path(before[1]), Path(after[1]))
        for before, after in zip(installed, result, strict=True)
        if before != after
    ]
    assert len(changed) == 1
    original, copy = changed[0]
    assert copy.parent == tmp_path
    assert copy.stat().st_size == original.stat().st_size


def _installed_libraries() -> list[tuple[str, str, str]]:
    import vtkmodules

    package = Path(vtkmodules.__file__).parent
    folders = [
        folder for folder in (package, package.parent / "vtk.libs") if folder.is_dir()
    ]
    return [
        (path.name, str(path), "BINARY")
        for folder in folders
        for path in folder.rglob("*")
        if vtk_font.LIBRARY_NAME in path.name.lower() and not path.is_symlink()
    ]


# Renders a volume with and without the crop box, and saves both pictures.
_RENDER = """
import sys
import numpy
import vtkmodules.all as vtk
from vtkmodules.util.numpy_support import vtk_to_numpy

source = vtk.vtkRTAnalyticSource()
mapper = vtk.vtkSmartVolumeMapper()
mapper.SetInputConnection(source.GetOutputPort())
colors = vtk.vtkColorTransferFunction()
colors.AddRGBPoint(40, 0, 0, 0.2)
colors.AddRGBPoint(270, 1, 0.8, 0.3)
opacity = vtk.vtkPiecewiseFunction()
opacity.AddPoint(100, 0)
opacity.AddPoint(270, 0.6)
volume = vtk.vtkVolume()
volume.SetMapper(mapper)
volume.GetProperty().SetColor(colors)
volume.GetProperty().SetScalarOpacity(opacity)
renderer = vtk.vtkRenderer()
renderer.AddVolume(volume)
window = vtk.vtkRenderWindow()
window.SetOffScreenRendering(1)
window.SetSize(300, 300)
window.AddRenderer(renderer)
interactor = vtk.vtkGenericRenderWindowInteractor()
interactor.SetRenderWindow(window)

def picture():
    window.Render()
    grab = vtk.vtkWindowToImageFilter()
    grab.SetInput(window)
    grab.ReadFrontBufferOff()
    grab.Update()
    return vtk_to_numpy(grab.GetOutput().GetPointData().GetScalars()).copy()

plain = picture()
box = vtk.vtkBoxWidget2()
shape = vtk.vtkBoxRepresentation()
shape.SetPlaceFactor(1.0)
shape.PlaceWidget(renderer.ComputeVisiblePropBounds())
box.SetRepresentation(shape)
box.SetInteractor(interactor)
box.On()
numpy.savez(sys.argv[1], plain=plain, box=picture())
with open("/proc/self/maps") as maps:
    print("library:", *{line.split()[-1] for line in maps if "libvtkRenderingFreeType.so" in line})
"""


_NO_GRAPHICS = re.compile(r"X server|DISPLAY|OpenGL|EGL|OSMesa|GLX")


@pytest.mark.skipif(sys.platform != "linux", reason="swaps the library with LD_PRELOAD")
def test_volume_and_crop_box_look_the_same_without_the_font(tmp_path: Path) -> None:
    """The viewer's 3D scene and its crop box don't use the font."""
    import numpy as np

    libraries = _installed_libraries()
    package = str(Path(next(s for n, s, _k in libraries if n == _LIBRARY)).parent)
    copy = next(
        source
        for name, source, _kind in vtk_font.blank_font_in_binaries(libraries, tmp_path)
        if name == _LIBRARY
    )
    pictures = {}
    for label, extra in (
        ("installed", {}),
        ("blanked", {"LD_PRELOAD": copy, "LD_LIBRARY_PATH": package}),
    ):
        saved = tmp_path / f"{label}.npz"
        result = subprocess.run(
            [sys.executable, "-c", _RENDER, str(saved)],
            capture_output=True,
            text=True,
            check=False,
            env={**os.environ, **extra},
        )
        no_graphics = _NO_GRAPHICS.search(result.stderr)
        if label == "installed" and result.returncode != 0 and no_graphics:
            pytest.skip("VTK can't render without a display here")
        assert result.returncode == 0, result.stderr
        assert (str(tmp_path) in result.stdout) == (label == "blanked"), result.stdout
        with np.load(saved) as data:
            pictures[label] = {
                name: data[name].astype(int) for name in ("plain", "box")
            }

    installed, blanked = pictures["installed"], pictures["blanked"]
    if not installed["plain"].any():
        pytest.skip("VTK draws an empty picture here")
    assert (installed["plain"] != installed["box"]).any(), "the crop box was not drawn"
    for name in ("plain", "box"):
        assert np.abs(installed[name] - blanked[name]).max() <= 1, name


def test_viewer_uses_no_vtk_text() -> None:
    """VTK text in its default font shows nothing in the packaged app. Use a Qt label."""
    parts = (
        "Text",
        "Annotation",
        "Caption",
        "ScalarBar",
        "AxesActor",
        "CubeAxes",
        "AnnotatedCube",
        "LabeledData",
        "LabelPlacement",
        "Legend",
        "ChartXY",
    )
    offenders = []
    for path in sorted((_ROOT / "src").rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            name = getattr(node, "attr", None) or getattr(node, "id", None)
            if isinstance(node, ast.alias):
                name = node.name
            if (
                isinstance(name, str)
                and name.startswith("vtk")
                and "Texture" not in name
                and any(part in name for part in parts)
            ):
                offenders.append(f"{path.relative_to(_ROOT)}: {name}")
    assert not offenders, "VTK text in the viewer:\n" + "\n".join(offenders)


def test_spec_and_workflow_use_the_script(monkeypatch: pytest.MonkeyPatch) -> None:
    library = ("vtkRenderingFreeType.so", "library", "BINARY")
    run = run_spec(monkeypatch, binaries=[library])
    assert library in run.license_input, "the license step needs the installed path"
    assert (library[0], library[1] + BLANKED, library[2]) in run.packaged
    assert library not in run.packaged
    workflow = yaml.safe_load(
        (_ROOT / ".github" / "workflows" / "build.yml").read_text(encoding="utf-8")
    )
    steps = workflow["jobs"]["build"]["steps"]
    names = [step.get("name") for step in steps]
    check = names.index("Verify VTK's Arial font is not bundled")
    assert "blank_vtk_font.py --check dist" in steps[check]["run"]
    assert names.index("Build executable") < check
    assert check < names.index("Notarize and staple app (macOS)")
