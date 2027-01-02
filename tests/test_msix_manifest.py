# test_msix_manifest.py
#
# Qt-free guard for the MSIX prototype manifest (windows/msix/AppxManifest.xml,
# rendered by scripts/build_msix_manifest.py). Parses the rendered XML only.

"""Assertions on the rendered MSIX manifest."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from defusedxml import ElementTree as DefusedET

# Parsed manifest element (xml.etree Element via defusedxml); Any avoids importing xml.etree.
Element = Any

_ROOT = Path(__file__).resolve().parents[1]
_SCRIPTS = _ROOT / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import build_msix_manifest as bmm

_NS = {
    "m": "http://schemas.microsoft.com/appx/manifest/foundation/windows10",
    "uap": "http://schemas.microsoft.com/appx/manifest/uap/windows10",
    "rescap": "http://schemas.microsoft.com/appx/manifest/foundation/windows10/restrictedcapabilities",
}
_UAP10 = "{http://schemas.microsoft.com/appx/manifest/uap/windows10/10}"


def _ver(text: str) -> tuple[int, ...]:
    return tuple(int(p) for p in text.split("."))


@pytest.fixture(scope="module")
def root() -> Element:
    return DefusedET.fromstring(bmm.render_manifest(bmm.read_app_version()))


def test_version_is_four_part_from_version_py(root: Element) -> None:
    version = root.find("m:Identity", _NS).get("Version")
    assert version == bmm.to_msix_version(bmm.read_app_version())
    assert len(version.split(".")) == 4


@pytest.mark.parametrize(
    ("src", "expected"),
    [("0.5.0", "0.5.0.0"), ("1.2.3", "1.2.3.0"), ("1.2.3-rc1", "1.2.3.0")],
)
def test_to_msix_version(src: str, expected: str) -> None:
    assert bmm.to_msix_version(src) == expected


@pytest.mark.parametrize("bad", ["1.2", "1.2.3.4", "a.b.c", "1.2.70000"])
def test_to_msix_version_rejects_bad(bad: str) -> None:
    with pytest.raises(ValueError):
        bmm.to_msix_version(bad)


def test_exactly_one_full_trust_declaration_form(root: Element) -> None:
    app = root.find("m:Applications/m:Application", _NS)
    entry_point = "EntryPoint" in app.attrib
    uap10_form = {f"{_UAP10}RuntimeBehavior", f"{_UAP10}TrustLevel"} <= set(app.attrib)
    uap10_partial = bool(
        {f"{_UAP10}RuntimeBehavior", f"{_UAP10}TrustLevel"} & set(app.attrib)
    )
    assert entry_point != uap10_form, "specify exactly one of EntryPoint or uap10 form"
    if not uap10_form:
        assert not uap10_partial
    if uap10_form:
        assert app.get(f"{_UAP10}RuntimeBehavior") == "packagedClassicApp"
        assert app.get(f"{_UAP10}TrustLevel") == "mediumIL"


def test_run_full_trust_capability(root: Element) -> None:
    names = [
        c.get("Name") for c in root.findall("m:Capabilities/rescap:Capability", _NS)
    ]
    assert "runFullTrust" in names


def test_target_device_family_versions(root: Element) -> None:
    tdf = root.find("m:Dependencies/m:TargetDeviceFamily", _NS)
    min_v, max_v = tdf.get("MinVersion"), tdf.get("MaxVersionTested")
    assert min_v and max_v, "both MinVersion and MaxVersionTested are required"
    assert _ver(max_v) >= _ver(min_v)
    assert _ver(min_v) >= (10, 0, 19041, 0)


def test_processor_architecture_x64(root: Element) -> None:
    assert root.find("m:Identity", _NS).get("ProcessorArchitecture") == "x64"


def test_publisher_matches_cert_subject_constant(root: Element) -> None:
    identity = root.find("m:Identity", _NS)
    assert identity.get("Publisher") == bmm.CERT_SUBJECT
    assert identity.get("Name") == bmm.IDENTITY_NAME


def test_no_file_association_extension(root: Element) -> None:
    assert root.find(".//m:Extensions", _NS) is None


def test_referenced_assets_exist(root: Element) -> None:
    refs = [root.find("m:Properties/m:Logo", _NS).text]
    visual = root.find("m:Applications/m:Application/uap:VisualElements", _NS)
    refs += [visual.get("Square150x150Logo"), visual.get("Square44x44Logo")]
    for ref in refs:
        path = bmm.MSIX_DIR / ref.replace("\\", "/")
        assert path.is_file(), ref


def test_build_stages_copy_without_mutating_dist(tmp_path: Path) -> None:
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / bmm.EXECUTABLE_NAME).write_bytes(b"MZ")
    out = tmp_path / "stage"
    version = bmm.build(dist, out)
    assert version == bmm.to_msix_version(bmm.read_app_version())
    assert (out / "AppxManifest.xml").is_file()
    assert (out / "assets" / "StoreLogo.png").is_file()
    assert not (dist / "AppxManifest.xml").exists()


def test_cli_rejects_mismatched_version(tmp_path: Path) -> None:
    result = subprocess.run(
        [
            sys.executable,
            str(_SCRIPTS / "build_msix_manifest.py"),
            "--dist",
            str(tmp_path),
            "--version",
            "9.9.9",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode != 0


def test_application_id_and_executable(root: Element) -> None:
    app = root.find("m:Applications/m:Application", _NS)
    assert app.get("Id") == bmm.IDENTITY_NAME
    assert app.get("Executable") == bmm.EXECUTABLE_NAME


@pytest.mark.parametrize(("name", "size"), list(bmm.LOGO_SIZES.items()))
def test_committed_logo_sizes(name: str, size: int) -> None:
    from PIL import Image

    with Image.open(bmm.ASSETS_DIR / name) as img:
        assert img.size == (size, size)


def test_generate_assets_writes_expected_sizes(tmp_path: Path) -> None:
    from PIL import Image

    written = bmm.generate_assets(out_dir=tmp_path)
    assert {p.name for p in written} == set(bmm.LOGO_SIZES)
    for path in written:
        with Image.open(path) as img:
            assert img.size == (bmm.LOGO_SIZES[path.name],) * 2


def test_unresolved_placeholder_raises(tmp_path: Path) -> None:
    template = tmp_path / "AppxManifest.xml"
    template.write_text('<Package Name="{{UNKNOWN}}" />', "utf-8")
    with pytest.raises(ValueError):
        bmm.render_manifest("1.2.3", template=template)


def test_build_in_place_writes_into_dist(tmp_path: Path) -> None:
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / bmm.EXECUTABLE_NAME).write_bytes(b"MZ")
    bmm.build(dist, None)
    assert (dist / "AppxManifest.xml").is_file()
    assert (dist / "assets" / "StoreLogo.png").is_file()


@pytest.mark.parametrize("where", ["parent", "inside", "same"])
def test_build_refuses_dangerous_out_dir(tmp_path: Path, where: str) -> None:
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / bmm.EXECUTABLE_NAME).write_bytes(b"MZ")
    out = {"parent": tmp_path, "inside": dist / "stage", "same": dist}[where]
    with pytest.raises(ValueError):
        bmm.build(dist, out)
    assert (dist / bmm.EXECUTABLE_NAME).is_file()


def test_manifest_declares_a_language(root: Element) -> None:
    resource = root.find("m:Resources/m:Resource", _NS)
    assert resource is not None
    assert resource.get("Language") == "en-us"


def test_store_identity_reaches_the_manifest() -> None:
    identity = bmm.STORE_IDENTITY
    store = DefusedET.fromstring(bmm.render_manifest("1.0.0", identity=identity))
    node = store.find("m:Identity", _NS)
    assert node.get("Name") == identity.identity_name
    assert node.get("Publisher") == identity.publisher
    assert identity.publisher.startswith("CN=")
    assert identity.publisher != bmm.PUBLISHER
    props = store.find("m:Properties", _NS)
    assert props.find("m:DisplayName", _NS).text == identity.display_name
    assert (
        props.find("m:PublisherDisplayName", _NS).text
        == identity.publisher_display_name
    )
    visual = store.find("m:Applications/m:Application/uap:VisualElements", _NS)
    assert visual.get("DisplayName") == identity.display_name


def test_identity_values_are_escaped() -> None:
    identity = bmm.PackageIdentity("Sample.App", "CN=Sample", 'A & B "C"', "D < E")
    store = DefusedET.fromstring(bmm.render_manifest("1.0.0", identity=identity))
    visual = store.find("m:Applications/m:Application/uap:VisualElements", _NS)
    assert visual.get("DisplayName") == 'A & B "C"'
    assert store.find("m:Properties/m:PublisherDisplayName", _NS).text == "D < E"


@pytest.mark.parametrize("bad", ["0.5.0", "0.5.0-beta.3", "1.0.0-rc.1"])
def test_store_rejects_versions_it_cannot_publish(bad: str) -> None:
    with pytest.raises(ValueError):
        bmm.check_store_version(bad)


def test_store_accepts_a_final_version() -> None:
    bmm.check_store_version("1.0.0")


def test_unplated_icons_cover_both_themes() -> None:
    for form in ("unplated", "lightunplated"):
        for size in (16, 24, 32, 48, 256):
            name = f"Square44x44Logo.targetsize-{size}_altform-{form}.png"
            assert bmm.LOGO_SIZES[name] == size


def test_cli_store_stops_before_staging_when_not_ready(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / bmm.EXECUTABLE_NAME).write_bytes(b"MZ")
    out = tmp_path / "stage"
    monkeypatch.setattr(bmm, "read_app_version", lambda: "0.5.0")
    assert bmm.main(["--dist", str(dist), "--out-dir", str(out), "--store"]) == 1
    assert "1.0.0 or later" in capsys.readouterr().err
    assert not out.exists()


def test_cli_store_stages_the_store_identity(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / bmm.EXECUTABLE_NAME).write_bytes(b"MZ")
    out = tmp_path / "stage"
    monkeypatch.setattr(bmm, "read_app_version", lambda: "1.0.0")
    assert bmm.main(["--dist", str(dist), "--out-dir", str(out), "--store"]) == 0
    text = (out / "AppxManifest.xml").read_text("utf-8")
    assert bmm.STORE_IDENTITY.publisher in text
    assert 'Version="1.0.0.0"' in text
