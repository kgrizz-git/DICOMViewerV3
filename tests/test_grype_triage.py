"""Tests for scripts/grype_triage.py (origin classification and rollups)."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_SCRIPT = _ROOT / "scripts" / "grype_triage.py"
_SPEC = importlib.util.spec_from_file_location("grype_triage", _SCRIPT)
assert _SPEC and _SPEC.loader
_TRIAGE = importlib.util.module_from_spec(_SPEC)
sys.modules.setdefault("grype_triage", _TRIAGE)
_SPEC.loader.exec_module(_TRIAGE)


def _artifact(
    name: str = "pkg",
    *,
    version: str = "1.0",
    kind: str = "binary",
    purl: str = "",
    language: str = "",
    locations: list[str] | None = None,
) -> dict:
    return {
        "name": name,
        "version": version,
        "type": kind,
        "purl": purl,
        "language": language,
        "locations": [{"path": path} for path in locations or []],
    }


def _match(
    finding_id: str,
    severity: str,
    artifact: dict,
    *,
    fix_state: str = "",
    fix_versions: list[str] | None = None,
    related: list[str] | None = None,
) -> dict:
    return {
        "vulnerability": {
            "id": finding_id,
            "severity": severity,
            "fix": {
                "state": fix_state,
                "versions": fix_versions or [],
                "available": [{"version": version} for version in (fix_versions or [])],
            },
        },
        "relatedVulnerabilities": [
            {"id": related_id} for related_id in (related or [])
        ],
        "artifact": artifact,
    }


def _components(*names: str) -> list[dict]:
    return [{"name": name} for name in names]


def test_pypi_and_deb_origins() -> None:
    pypi = _artifact(
        purl="pkg:pypi/python-gdcm@3.2.6", kind="python", language="python"
    )
    deb = _artifact(purl="pkg:deb/ubuntu/libssl@3.0", kind="deb")
    assert _TRIAGE.classify_artifact(pypi, set())[0] == "python"
    assert _TRIAGE.classify_artifact(deb, set())[0] == "distro"


def test_wheel_native_segments_and_owner() -> None:
    cases = [
        ("PySide6/pyside6.abi3.dll", "pyside6.abi3", "pyside6"),
        ("_internal/PySide6/Qt6Core.dll", "pyside6.abi3", "pyside6"),
        ("Contents/Frameworks/PySide6/QtCore", "pyside6.abi3", "pyside6"),
        ("_internal/_gdcm/gdcmconv.exe", "python-gdcm", "python-gdcm"),
        ("_internal/vtkmodules/vtkCommonCore.dll", "vtk", "vtk"),
        ("_internal/PIL/_imaging.cpython-312-darwin.so", "pillow", "pillow"),
        ("_internal/numpy.libs/libopenblas.dylib", "numpy", "numpy"),
    ]
    for location, component, owner in cases:
        present = _TRIAGE.build_presence(_components(component))
        origin, detail, found_owner = _TRIAGE.classify_artifact(
            _artifact(locations=[location]), present
        )
        assert (origin, detail, found_owner) == ("wheel-native", "", owner), location


def test_wheel_native_without_owner_component() -> None:
    origin, detail, owner = _TRIAGE.classify_artifact(
        _artifact(locations=["_internal/PySide6/Qt6Core.dll"]), set()
    )
    assert (origin, detail, owner) == ("wheel-native", "", None)


def test_wheel_native_basename_patterns() -> None:
    for location in (
        "_internal/vendor/Qt6Core.dll",
        "_internal/vendor/libgdcmMSFF.3.2.6.dylib",
        "_internal/vendor/libjpeg.62.dylib",
    ):
        origin, _detail, owner = _TRIAGE.classify_artifact(
            _artifact(locations=[location]), set()
        )
        assert origin == "wheel-native"
        assert owner is None


def test_ffmpeg_runtime_and_unknown_origins() -> None:
    assert _TRIAGE.classify_artifact(
        _artifact(name="ffmpeg", locations=["_internal/ffmpeg/ffmpeg"]), set()
    )[:2] == ("other", "bundled-tool")
    for artifact in (
        _artifact(name="Python", locations=["_internal/python3.dll"]),
        _artifact(name="sqlite3", locations=["_internal/sqlite3.dll"]),
        _artifact(name="python", locations=["_internal/libpython3.12.so.1.0"]),
    ):
        assert _TRIAGE.classify_artifact(artifact, set())[:2] == ("other", "runtime")
    assert _TRIAGE.classify_artifact(
        _artifact(name="mystery", locations=["_internal/mystery.bin"]), set()
    )[:2] == ("other", "unknown")


def test_duplicate_merge_takes_highest_origin_and_unions_fix_data() -> None:
    matches = [
        _match(
            "CVE-1",
            "High",
            _artifact(
                "libssl",
                kind="deb",
                purl="pkg:deb/ubuntu/libssl@3.0",
                locations=["_internal/libssl.so.3"],
            ),
            fix_state="not-fixed",
        ),
        _match(
            "CVE-1",
            "Critical",
            _artifact(
                "libssl",
                kind="binary",
                locations=["_internal/libssl.so.3"],
            ),
            fix_state="fixed",
            fix_versions=["3.1"],
            related=["GHSA-1"],
        ),
    ]
    report = _TRIAGE.classify_findings(matches)
    assert len(report.findings) == 1
    finding = report.findings[0]
    assert finding.origin == "distro"
    assert finding.severity == "Critical"
    assert finding.fix_state == "fixed"
    assert finding.fix_versions == ("3.1",)
    assert finding.ids == ("CVE-1", "GHSA-1")
    assert finding.match_count == 2
    assert finding.locations == ("_internal/libssl.so.3",)


def test_rollups_summary_and_top_items() -> None:
    matches = [
        _match("CVE-A", "High", _artifact(purl="pkg:pypi/numpy@2.5.4", kind="python")),
        _match(
            "CVE-B",
            "Critical",
            _artifact("ffmpeg", locations=["_internal/ffmpeg/ffmpeg"]),
            fix_state="fixed",
            fix_versions=["8.0"],
        ),
        _match(
            "CVE-C", "Medium", _artifact(purl="pkg:deb/ubuntu/openssl@3", kind="deb")
        ),
        _match("CVE-D", "Low", _artifact("mystery", locations=["_internal/x.bin"])),
    ]
    report = _TRIAGE.classify_findings(matches, platform="linux")
    rows = {row["origin"]: row for row in report.origin_rollup()}
    assert rows["python"]["severity"]["High"] == 1
    assert rows["other"]["severity"]["Critical"] == 1
    assert rows["distro"]["severity"]["Medium"] == 1
    assert rows["other"]["fixable_critical_high"] == 1
    assert [f.id for f in report.top_critical_high(5)] == ["CVE-B", "CVE-A"]

    summary = _TRIAGE.render_summary(report)
    assert "| python | 1 | 0 | 1 |" in summary
    assert "| other (bundled-tool 1, unknown 1) | 2 | 1 | 0 |" in summary
    assert "Top Critical/High" in summary
    assert "CVE-B" in summary and "CVE-A" in summary
    assert "_internal/ffmpeg" not in summary


def test_classified_output_shape_and_markdown() -> None:
    report = _TRIAGE.classify_findings(
        [
            _match(
                "CVE-A",
                "High",
                _artifact(
                    "pyside6.abi3",
                    locations=[f"_internal/PySide6/file{i}.dll" for i in range(25)],
                ),
                related=["GHSA-A"],
            )
        ],
        _components("pyside6.abi3"),
        tool_versions={"grype": "0.122.1", "syft": "1.57.2"},
        platform="windows",
    )
    data = _TRIAGE.triage_to_dict(report)
    assert data["schema"] == "grype-triage/v1"
    assert data["platform"] == "windows"
    assert data["tool_versions"]["syft"] == "1.57.2"
    assert data["origins"]["wheel-native"]["findings"] == 1
    finding = data["findings"][0]
    assert finding["owner"] == "pyside6"
    assert finding["ids"] == ["CVE-A", "GHSA-A"]
    assert len(finding["locations"]) == 20
    assert "## wheel-native" in _TRIAGE.render_markdown(report)
    assert "+22 more" in _TRIAGE.render_markdown(report)


def test_owner_presence_normalizes_names() -> None:
    present = _TRIAGE.build_presence(_components("pyside6.abi3", "python_gdcm"))
    assert _TRIAGE.owner_present("pyside6", present)
    assert _TRIAGE.owner_present("python-gdcm", present)
    assert not _TRIAGE.owner_present("numpy", present)


def test_malformed_components_are_ignored() -> None:
    report = _TRIAGE.classify_findings(
        [_match("CVE-A", "High", _artifact(locations=["_internal/x.bin"]))],
        [None, "junk", {"name": ""}, {"name": "pyside6.abi3"}],  # type: ignore[list-item]
    )
    assert report.owner_map_available is True
    assert report.findings[0].origin == "other"
    assert json.dumps(_TRIAGE.triage_to_dict(report))


def test_empty_fix_state_normalizes_to_unknown() -> None:
    report = _TRIAGE.classify_findings(
        [_match("CVE-A", "High", _artifact(name="mystery"))]
    )
    assert report.findings[0].fix_state == "unknown"
    assert _TRIAGE.triage_to_dict(report)["findings"][0]["fix_state"] == "unknown"


def test_summary_notes_wheel_native_findings_without_an_owner() -> None:
    report = _TRIAGE.classify_findings(
        [
            _match(
                "CVE-A",
                "High",
                _artifact(locations=["_internal/PySide6/Qt6Core.dll"]),
            )
        ]
    )
    summary = _TRIAGE.render_summary(report)
    assert "with unknown ownership: 1" in summary
    assert "without an owner component" not in summary
    owned = _TRIAGE.render_summary(
        _TRIAGE.classify_findings(
            [
                _match(
                    "CVE-A",
                    "High",
                    _artifact(locations=["_internal/PySide6/Qt6Core.dll"]),
                )
            ],
            [],
        )
    )
    assert "without an owner component: 1" in owned
    assert "with unknown ownership: 1" in _TRIAGE.render_markdown(report)


def test_markdown_locationless_finding_uses_a_dash() -> None:
    report = _TRIAGE.classify_findings(
        [_match("CVE-A", "High", _artifact(name="mystery"))]
    )
    assert "| — |" in _TRIAGE.render_markdown(report)


def test_markdown_describes_unknown_ownership_without_owner_map() -> None:
    matches = [
        _match(
            "CVE-A",
            "High",
            _artifact(locations=["_internal/PySide6/Qt6Core.dll"]),
        )
    ]
    unavailable = _TRIAGE.render_markdown(_TRIAGE.classify_findings(matches))
    assert "Wheel owner map: unavailable" in unavailable
    assert "with unknown ownership: 1" in unavailable
    assert "without an owner component" not in unavailable

    available = _TRIAGE.render_markdown(_TRIAGE.classify_findings(matches, []))
    assert "Wheel owner map: unavailable" not in available
    assert "without an owner component: 1" in available
