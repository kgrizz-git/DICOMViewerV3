"""Tests for scripts/release_sbom.py (wheel record, sanitize, Grype summary, verify)."""

from __future__ import annotations

import importlib.util
import json
import shutil
import zipfile
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[1]
_SCRIPT = _ROOT / "scripts" / "release_sbom.py"
_SPEC = importlib.util.spec_from_file_location("release_sbom", _SCRIPT)
assert _SPEC and _SPEC.loader
_SBOM = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_SBOM)

_WHEEL_NAME = "python_gdcm-3.2.6-cp312-cp312-macosx_11_0_arm64.whl"


def _write_wheel(path: Path) -> None:
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(
            "python_gdcm-3.2.6.dist-info/METADATA",
            "Name: python-gdcm\nVersion: 3.2.6\nRequires-Python: >=3.9\n\n",
        )
        archive.writestr("gdcm.py", "")


def _lock_with(tmp_path: Path, hashes: list[str]) -> Path:
    lines = ["python-gdcm==3.2.6 \\"]
    for index, digest in enumerate(hashes):
        suffix = " \\" if index < len(hashes) - 1 else ""
        lines.append(f"    --hash=sha256:{digest}{suffix}")
    lines += ["other==1.0 \\", f"    --hash=sha256:{'1' * 64}"]
    lock = tmp_path / "requirements.txt"
    lock.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return lock


def test_record_wheel_writes_path_free_evidence(tmp_path: Path, monkeypatch) -> None:
    staging = tmp_path / "staging.whl"
    _write_wheel(staging)
    digest = _SBOM._sha256(staging)
    dest = tmp_path / "wheels"
    lock = _lock_with(tmp_path, [digest, "2" * 64])
    out = tmp_path / "wheel.json"

    class Result:
        returncode = 0

    def fake_run(*_args, **_kwargs):
        dest.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(staging, dest / _WHEEL_NAME)
        return Result()

    monkeypatch.setattr(_SBOM.subprocess, "run", fake_run)

    code = _SBOM.main(
        [
            "record-wheel",
            "--requirements",
            str(lock),
            "--name",
            "python-gdcm",
            "--dest",
            str(dest),
            "--out",
            str(out),
            "--python",
            "python",
            "--runner-os",
            "macos",
            "--runner-arch",
            "arm64",
        ]
    )

    assert code == 0
    record = json.loads(out.read_text())
    assert record["filename"] == _WHEEL_NAME
    assert record["version"] == "3.2.6"
    assert record["platform_tag"] == "macosx_11_0_arm64"
    assert record["sha256"] == digest
    assert record["lock_verified"] is True
    assert str(tmp_path) not in out.read_text()


def test_record_wheel_rejects_unlocked_hash(tmp_path: Path, monkeypatch) -> None:
    staging = tmp_path / "staging.whl"
    _write_wheel(staging)
    dest = tmp_path / "wheels"
    lock = _lock_with(tmp_path, ["0" * 64])

    class Result:
        returncode = 0

    def fake_run(*_args, **_kwargs):
        dest.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(staging, dest / _WHEEL_NAME)
        return Result()

    monkeypatch.setattr(_SBOM.subprocess, "run", fake_run)
    code = _SBOM.main(
        [
            "record-wheel",
            "--requirements",
            str(lock),
            "--name",
            "python-gdcm",
            "--dest",
            str(dest),
            "--out",
            str(tmp_path / "wheel.json"),
            "--python",
            "python",
        ]
    )
    assert code == 1


def test_record_wheel_requires_an_empty_dest(tmp_path: Path) -> None:
    dest = tmp_path / "wheels"
    dest.mkdir()
    (dest / "leftover.whl").write_bytes(b"x")
    lock = _lock_with(tmp_path, ["0" * 64])
    assert (
        _SBOM.main(
            [
                "record-wheel",
                "--requirements",
                str(lock),
                "--name",
                "python-gdcm",
                "--dest",
                str(dest),
                "--out",
                str(tmp_path / "wheel.json"),
                "--python",
                "python",
            ]
        )
        == 1
    )


def test_record_wheel_requires_one_stanza(tmp_path: Path) -> None:
    lock = tmp_path / "requirements.txt"
    lock.write_text("other==1.0\n", encoding="utf-8")
    with pytest.raises(_SBOM.EvidenceError, match="exactly one"):
        _SBOM._wheel_sha256(lock, "python-gdcm")


def _bom(tmp_path: Path) -> dict:
    bundle = tmp_path / "dist" / "RadishDICOMViewer"
    return {
        "bomFormat": "CycloneDX",
        "metadata": {"component": {"name": str(bundle), "bom-ref": "root"}},
        "components": [
            {"name": "python-gdcm", "bom-ref": "gdcm"},
            {"name": "pip", "bom-ref": "pip"},
            {"name": "cyclonedx-bom", "bom-ref": "cdx"},
        ],
        "dependencies": [
            {"ref": "root", "dependsOn": ["gdcm", "pip", "cdx"]},
            {"ref": "pip", "dependsOn": []},
            {"ref": "cdx", "dependsOn": []},
        ],
        "evidence": [
            {
                "occurrences": [
                    {
                        "location": str(
                            bundle / "Contents" / "Frameworks" / "libgdcm.dylib"
                        )
                    }
                ]
            }
        ],
    }


def test_sanitize_strips_components_and_repairs_graph(tmp_path: Path) -> None:
    bom = _bom(tmp_path)
    source = tmp_path / "env.cdx.json"
    source.write_text(json.dumps(bom))
    out = tmp_path / "clean.cdx.json"

    code = _SBOM.main(
        [
            "sanitize",
            "--input",
            str(source),
            "--output",
            str(out),
            "--bundle",
            str(tmp_path / "dist" / "RadishDICOMViewer"),
            "--strip-components",
            "pip,cyclonedx-bom",
        ]
    )

    assert code == 0
    cleaned = json.loads(out.read_text())
    assert [c["name"] for c in cleaned["components"]] == ["python-gdcm"]
    assert cleaned["dependencies"] == [{"ref": "root", "dependsOn": ["gdcm"]}]
    assert cleaned["metadata"]["component"]["name"] == "RadishDICOMViewer"
    location = cleaned["evidence"][0]["occurrences"][0]["location"]
    assert location == "Contents/Frameworks/libgdcm.dylib"
    assert str(tmp_path) not in out.read_text()


def test_sanitize_rejects_runner_paths_without_echoing_values(
    tmp_path: Path, capsys
) -> None:
    bom = _bom(tmp_path)
    bom["evidence"][0]["occurrences"][0]["location"] = (
        "/home/runner/work/repo/repo/x.dylib"
    )
    source = tmp_path / "env.cdx.json"
    source.write_text(json.dumps(bom))

    code = _SBOM.main(["sanitize", "--input", str(source)])

    assert code == 1
    captured = capsys.readouterr()
    assert "home" in captured.out
    assert "/home/runner" not in captured.out
    assert "/home/runner" not in captured.err


@pytest.mark.parametrize("content", [None, "", "{not json"])
def test_sanitize_skip_missing_exits_zero(tmp_path: Path, capsys, content) -> None:
    source = tmp_path / "grype.json"
    if content is not None:
        source.write_text(content, encoding="utf-8")
    code = _SBOM.main(["sanitize", "--input", str(source), "--skip-missing"])
    assert code == 0
    assert "skipping" in capsys.readouterr().out


def test_grype_summary_counts_and_missing_report(tmp_path: Path) -> None:
    report = tmp_path / "grype.json"
    report.write_text(
        json.dumps(
            {
                "matches": [
                    {
                        "vulnerability": {"id": "CVE-1", "severity": "High"},
                        "artifact": {"name": "foo", "version": "1.0"},
                    },
                    {
                        "vulnerability": {"id": "CVE-2", "severity": "Critical"},
                        "artifact": {"name": "bar", "version": "2.0"},
                    },
                ]
            }
        )
    )
    out = tmp_path / "summary.md"
    assert (
        _SBOM.main(
            [
                "grype-summary",
                "--json",
                str(report),
                "--out",
                str(out),
                "--grype-exit",
                "0",
            ]
        )
        == 0
    )
    text = out.read_text()
    assert "Unique findings: **2** (2 matches)" in text
    assert "Critical/High: **2**" in text
    assert "| other (unknown 2) | 2 | 1 | 1 |" in text
    assert "CVE-2" in text and "CVE-1" in text

    missing = tmp_path / "missing.json"
    out2 = tmp_path / "summary2.md"
    assert (
        _SBOM.main(
            [
                "grype-summary",
                "--json",
                str(missing),
                "--out",
                str(out2),
                "--grype-exit",
                "1",
            ]
        )
        == 0
    )
    assert "did not produce a report" in out2.read_text()


def _write_evidence(directory: Path, wheel_ok: bool = True) -> None:
    directory.mkdir()
    (directory / "python-gdcm-wheel-linux.json").write_text(
        json.dumps({"lock_verified": wheel_ok, "filename": "x.whl"})
    )
    (directory / "THIRD_PARTY_LICENSES-linux.md").write_text(
        "License examples mention /tmp/build and /usr/share/doc; that is fine.\n"
    )
    (directory / "grype-linux.json").write_text("{truncated")


def test_verify_artifacts_pass_narrow_text_and_remove_bad_grype(
    tmp_path: Path, capsys
) -> None:
    directory = tmp_path / "evidence"
    _write_evidence(directory)
    assert _SBOM.main(["verify-artifacts", "--dir", str(directory)]) == 0
    assert "removed" in capsys.readouterr().out
    assert not (directory / "grype-linux.json").exists()


def test_detector_scans_paths_outside_url_tokens() -> None:
    assert _SBOM.find_paths({"v": "https://example.com/home/runner"}) == []
    hits = _SBOM.find_paths({"v": "see https://example.com/x then /home/runner/y"})
    assert [category for _, category in hits] == ["home"]
    assert [
        category for _, category in _SBOM.find_paths({"v": "file:///home/runner/x"})
    ] == ["file"]


def test_verify_artifacts_rejects_runner_paths_and_unverified_wheel(
    tmp_path: Path,
) -> None:
    directory = tmp_path / "evidence"
    _write_evidence(directory, wheel_ok=False)
    (directory / "bundle-linux.cdx.json").write_text(
        json.dumps(
            {
                "components": [
                    {"name": "x", "properties": ["prefix /Users/runner/secret"]}
                ]
            }
        )
    )
    assert _SBOM.main(["verify-artifacts", "--dir", str(directory)]) == 1


@pytest.mark.parametrize(
    "text,category",
    [
        ("/Users/runner/work/file", "home"),
        ("/Users/runner", "home"),
        ("C:\\hostedtoolcache\\Python", "drive"),
        ("prefix D:/a/repo/file", "drive"),
        ("\\\\server\\share\\x", "unc"),
        ("/opt/hostedtoolcache/Python/3.12/x", "toolcache"),
        ("/tmp/release-evidence/x", "tmproot"),
        ("/d/a/repo/repo/dist/x", "msys"),
        ("file:///home/runner/x", "file"),
    ],
)
def test_detector_categories(text: str, category: str) -> None:
    hits = _SBOM.find_paths({"v": text})
    assert [hit[1] for hit in hits] == [category]


def _write_grype_fixture(directory: Path) -> tuple[Path, Path]:
    report = directory / "grype-linux.json"
    report.write_text(
        json.dumps(
            {
                "descriptor": {
                    "name": "grype",
                    "version": "0.122.1",
                    "db": {"status": {"schemaVersion": "v6.1.10"}},
                },
                "matches": [
                    {
                        "vulnerability": {
                            "id": "CVE-1",
                            "severity": "High",
                            "fix": {"state": "fixed", "versions": ["9.9"]},
                        },
                        "artifact": {
                            "name": "libssl",
                            "version": "3.0",
                            "type": "deb",
                            "purl": "pkg:deb/ubuntu/libssl@3.0",
                            "locations": [{"path": "/_internal/libssl.so.3"}],
                        },
                    },
                    {
                        "vulnerability": {"id": "CVE-2", "severity": "High"},
                        "artifact": {
                            "name": "pyside6.abi3",
                            "version": "6.11.2",
                            "type": "binary",
                            "locations": [
                                {"path": "/_internal/PySide6/pyside6.abi3.dll"}
                            ],
                        },
                    },
                ],
            }
        )
    )
    sbom = directory / "bundle-linux.cdx.json"
    sbom.write_text(
        json.dumps(
            {
                "metadata": {
                    "tools": {"components": [{"name": "syft", "version": "1.57.2"}]}
                },
                "components": [
                    {
                        "name": "pyside6.abi3",
                        "properties": [
                            {
                                "name": "syft:location:0:path",
                                "value": "/_internal/PySide6/pyside6.abi3.dll",
                            }
                        ],
                    }
                ],
            }
        )
    )
    return report, sbom


def test_grype_summary_writes_classified_artifacts(tmp_path: Path) -> None:
    report, sbom = _write_grype_fixture(tmp_path)
    summary = tmp_path / "summary.md"
    classified = tmp_path / "grype-classified-linux.json"
    classified_md = tmp_path / "grype-classified-linux.md"

    assert (
        _SBOM.main(
            [
                "grype-summary",
                "--json",
                str(report),
                "--bundle-sbom",
                str(sbom),
                "--classified-out",
                str(classified),
                "--classified-markdown",
                str(classified_md),
                "--out",
                str(summary),
                "--platform",
                "linux",
                "--top",
                "1",
            ]
        )
        == 0
    )
    top_lines = [
        line for line in summary.read_text().splitlines() if line.startswith("- `")
    ]
    assert len(top_lines) == 1

    data = json.loads(classified.read_text())
    assert data["schema"] == "grype-triage/v1"
    assert data["platform"] == "linux"
    assert data["tool_versions"]["grype"] == "0.122.1"
    assert data["tool_versions"]["syft"] == "1.57.2"
    assert data["tool_versions"]["grype_db_schema"] == "v6.1.10"
    origins = {finding["package"]: finding for finding in data["findings"]}
    assert origins["libssl"]["origin"] == "distro"
    assert origins["pyside6.abi3"]["origin"] == "wheel-native"
    assert origins["pyside6.abi3"]["owner"] == "pyside6"
    assert "distro" in classified_md.read_text()
    assert _SBOM.find_paths(data) == []
    assert _SBOM.find_paths(classified_md.read_text(), narrow=True) == []


@pytest.mark.parametrize("tools_components", [{"name": "syft"}, "syft", None, 5])
def test_grype_summary_tolerates_malformed_tools_metadata(
    tmp_path: Path, tools_components
) -> None:
    report, _sbom = _write_grype_fixture(tmp_path)
    bundle = tmp_path / "odd.cdx.json"
    bundle.write_text(
        json.dumps(
            {"metadata": {"tools": {"components": tools_components}}, "components": []}
        )
    )
    summary = tmp_path / "summary.md"
    args = ["grype-summary", "--json", str(report), "--bundle-sbom", str(bundle)]
    assert _SBOM.main([*args, "--out", str(summary)]) == 0
    assert "syft" not in summary.read_text()


def test_grype_summary_degrades_without_a_valid_bundle_sbom(tmp_path: Path) -> None:
    report, _sbom = _write_grype_fixture(tmp_path)
    broken = tmp_path / "broken.cdx.json"
    broken.write_text("{not json")
    summary = tmp_path / "summary.md"
    assert (
        _SBOM.main(
            [
                "grype-summary",
                "--json",
                str(report),
                "--bundle-sbom",
                str(broken),
                "--out",
                str(summary),
            ]
        )
        == 0
    )
    assert "owner map: unavailable" in summary.read_text()


def test_verify_artifacts_covers_classified_evidence(tmp_path: Path) -> None:
    directory = tmp_path / "evidence"
    directory.mkdir()
    (directory / "grype-classified-linux.md").write_text(
        "Locations like /tmp/build are fine in a license-like doc.\n"
    )
    (directory / "grype-classified-linux.json").write_text(
        json.dumps({"findings": [{"locations": ["/_internal/libssl.so.3"]}]})
    )
    (directory / "grype-linux.json").write_text("{truncated")
    assert _SBOM.main(["verify-artifacts", "--dir", str(directory)]) == 0

    (directory / "grype-classified-linux.json").write_text(
        json.dumps({"findings": [{"locations": ["/home/runner/work/x"]}]})
    )
    assert _SBOM.main(["verify-artifacts", "--dir", str(directory)]) == 1

    (directory / "grype-classified-linux.json").write_text("{truncated")
    assert _SBOM.main(["verify-artifacts", "--dir", str(directory)]) == 1


def test_advisory_descriptions_are_not_runner_evidence() -> None:
    report = {
        "descriptor": {
            "configuration": {"db": {"cache-dir": "/home/runner/.cache/grype"}}
        },
        "matches": [
            {
                "vulnerability": {
                    "id": "CVE-TEST",
                    "description": "Vendor note: C:\\Users\\runner\\vendor\\x is public text.",
                },
                "relatedVulnerabilities": [
                    {"id": "CVE-TEST-2", "description": "Also D:/a/repo/repo/notes."}
                ],
                "artifact": {"name": "sample", "version": "1.0"},
            }
        ],
        "components": [
            {
                "name": "sample",
                "properties": [
                    {"name": "syft:location:0:path", "value": "C:\\Users\\runner\\x"}
                ],
            }
        ],
    }
    hits = _SBOM.find_paths(report)
    assert [pointer for pointer, _ in hits] == [
        "$.descriptor.configuration.db.cache-dir",
        "$.components[0].properties[0].value",
    ]


def test_rewrite_prefixes_use_longest_first(tmp_path: Path) -> None:
    source = tmp_path / "sbom.json"
    source.write_text(json.dumps({"v": "/base/child/x"}))
    code = _SBOM.main(
        [
            "sanitize",
            "--input",
            str(source),
            "--rewrite-prefix",
            "/base=<base>",
            "--rewrite-prefix",
            "/base/child=<child>",
        ]
    )
    assert code == 0
    assert json.loads(source.read_text())["v"] == "<child>/x"


def test_detector_scans_dict_keys_and_msys_home() -> None:
    assert [c for _, c in _SBOM.find_paths({"/Users/runner/x": "safe"})] == ["home"]
    assert [c for _, c in _SBOM.find_paths({"v": "/c/Users/runner/x"})] == ["msys"]
    assert [c for _, c in _SBOM.find_paths({"v": "/d/a/repo/x"})] == ["msys"]


def test_sanitize_does_not_write_an_unsafe_report(tmp_path: Path) -> None:
    bom = _bom(tmp_path)
    bom["evidence"][0]["occurrences"][0]["location"] = "/home/runner/work/x"
    source = tmp_path / "env.cdx.json"
    source.write_text(json.dumps(bom))
    out = tmp_path / "clean.cdx.json"
    assert _SBOM.main(["sanitize", "--input", str(source), "--output", str(out)]) == 1
    assert not out.exists()


def test_sanitize_repairs_compositions(tmp_path: Path) -> None:
    bom = _bom(tmp_path)
    bom.pop("evidence", None)
    bom["metadata"]["component"]["name"] = "release-env"
    bom["compositions"] = [
        {
            "aggregate": "complete",
            "assemblies": ["pip", "gdcm"],
            "dependencies": ["pip"],
        }
    ]
    source = tmp_path / "env.cdx.json"
    source.write_text(json.dumps(bom))
    out = tmp_path / "clean.cdx.json"
    code = _SBOM.main(
        [
            "sanitize",
            "--input",
            str(source),
            "--output",
            str(out),
            "--strip-components",
            "pip,cyclonedx-bom",
        ]
    )
    assert code == 0
    cleaned = json.loads(out.read_text())
    composition = cleaned["compositions"][0]
    assert composition["assemblies"] == ["gdcm"]
    assert composition["dependencies"] == []


def test_drive_detection_ignores_cpe_backslash_escapes() -> None:
    # Real Syft CPEs contain ":\" sequences with an escaped quote or "<", not a path.
    cpe = 'cpe:2.3:a:\\"vendor_project\\"_\\\\<project:product:1.0:*:*:*:*:*:*:*'
    assert _SBOM.find_paths({"cpe": cpe}) == []
    assert _SBOM.find_paths({"v": "cpe:2.3:a:\\<vendor:product"}) == []
    assert [c for _, c in _SBOM.find_paths({"v": "C:\\Users\\runner"})] == ["drive"]
    assert [c for _, c in _SBOM.find_paths({"v": "D:/data/x"})] == ["drive"]


def test_detector_narrow_excludes_generic_temp_but_keeps_msys() -> None:
    assert _SBOM.find_paths({"v": "/tmp/x"}, narrow=True) == []
    assert [h[1] for h in _SBOM.find_paths({"v": "/d/a/x"}, narrow=True)] == ["msys"]
    assert (
        _SBOM.find_paths({"v": "https://example.com/Users/runner"}, narrow=True) == []
    )


_FIXTURES = _ROOT / "tests" / "fixtures" / "sbom"


def test_grype_report_prefix_rewrite_covers_source_and_db_paths(tmp_path: Path) -> None:
    """Real Grype output records the SBOM target plus DB cache/status paths."""
    report = {
        "source": {
            "type": "sbom-file",
            "target": "/home/runner/work/_temp/bundle.json",
        },
        "descriptor": {
            "configuration": {"db": {"cache-dir": "/home/runner/.cache/grype"}},
            "db": {"status": {"path": "/home/runner/.cache/grype/6/vulnerability.db"}},
        },
        "matches": [],
    }
    source = tmp_path / "grype.json"
    source.write_text(json.dumps(report))

    code = _SBOM.main(
        [
            "sanitize",
            "--input",
            str(source),
            "--rewrite-prefix",
            "/home/runner=<runner-profile>",
        ]
    )

    assert code == 0
    cleaned = json.loads(source.read_text())
    assert _SBOM.find_paths(cleaned) == []


def test_real_syft_fixture_is_detected_and_sanitized(tmp_path: Path) -> None:
    raw = json.loads((_FIXTURES / "syft_bundle_raw.cdx.json").read_text())
    assert any(category == "home" for _, category in _SBOM.find_paths(raw))

    out = tmp_path / "clean.cdx.json"
    code = _SBOM.main(
        [
            "sanitize",
            "--input",
            str(_FIXTURES / "syft_bundle_raw.cdx.json"),
            "--output",
            str(out),
            "--rewrite-prefix",
            "/Users/runner=<runner-home>",
        ]
    )

    assert code == 0
    assert _SBOM.find_paths(json.loads(out.read_text())) == []


def test_real_cyclonedx_environment_fixture_sanitizes_clean(tmp_path: Path) -> None:
    out = tmp_path / "env.cdx.json"
    code = _SBOM.main(
        [
            "sanitize",
            "--input",
            str(_FIXTURES / "cyclonedx_env_raw.cdx.json"),
            "--output",
            str(out),
            "--strip-components",
            "pip,cyclonedx-bom,pip-licenses",
        ]
    )

    assert code == 0
    cleaned = json.loads(out.read_text())
    names = {component.get("name") for component in cleaned.get("components", [])}
    assert not names & {"pip", "cyclonedx-bom", "pip-licenses"}
    assert _SBOM.find_paths(cleaned) == []


def test_real_pip_licenses_fixture_is_path_free() -> None:
    text = (_FIXTURES / "pip_licenses_raw.md").read_text(encoding="utf-8")
    assert _SBOM.find_paths(text, narrow=True) == []


def test_pointer_never_echoes_path_like_key() -> None:
    pointers = [p for p, _ in _SBOM._iter_strings({"/Users/runner/x": {"a": "v"}})]
    assert all("/Users" not in p for p in pointers)
