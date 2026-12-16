"""Structural checks for the macOS signing/notarization steps in build.yml."""

from __future__ import annotations

import re
from pathlib import Path

import yaml

_ROOT = Path(__file__).resolve().parents[1]
_WORKFLOW_PATH = _ROOT / ".github" / "workflows" / "build.yml"
_WORKFLOW = yaml.safe_load(_WORKFLOW_PATH.read_text())
_ENTITLEMENTS = _ROOT / "scripts" / "macos" / "entitlements.plist"

_IMPORT = "Import Developer ID certificate (macOS)"
_SIGN = "Sign macOS app (Developer ID, hardened runtime)"
_NOTARIZE = "Notarize and staple DMG (macOS)"
_CLEANUP = "Remove signing certificate (macOS)"
_SECRETS = (
    "APPLE_CERTIFICATE_P12",
    "APPLE_CERTIFICATE_PASSWORD",
    "APPLE_ID",
    "APPLE_APP_SPECIFIC_PASSWORD",
    "APPLE_TEAM_ID",
)


def _steps() -> list[dict]:
    return _WORKFLOW["jobs"]["build"]["steps"]


def _by_name(name: str) -> dict:
    return next(step for step in _steps() if step.get("name") == name)


def _names() -> list[str]:
    return [step.get("name") for step in _steps()]


def test_signing_runs_after_the_build_and_before_evidence() -> None:
    """The SBOM/Grype evidence must describe the shipped, signed binaries."""
    names = _names()
    build = names.index("Build executable")
    import_cert = names.index(_IMPORT)
    sign = names.index(_SIGN)
    syft = names.index("Generate Syft SBOM for the frozen bundle")
    assert build < import_cert < sign < syft


def test_notarization_runs_between_dmg_verification_and_upload() -> None:
    names = _names()
    notarize = names.index(_NOTARIZE)
    assert names.index("Verify DMG contents (macOS)") < notarize
    assert notarize < names.index("Upload build artifacts (macOS)")
    assert notarize < names.index("Create Release (macOS DMG, tag push or manual publish)")


def test_signing_fails_closed_on_release_builds() -> None:
    step = _by_name(_IMPORT)
    assert step["id"] == "macos_signing"
    assert "matrix.os == 'macos-latest'" in step["if"]
    require = step["env"]["REQUIRE_SIGNING"]
    assert "startsWith(github.ref, 'refs/tags/')" in require
    assert "inputs.publish_to_release == true" in require
    for secret in _SECRETS:
        assert step["env"][secret] == "${{ secrets." + secret + " }}"
    script = step["run"]
    assert "exit 1" in script
    assert "enabled=false" in script
    assert "enabled=true" in script


def test_sign_step_is_inside_out_with_hardened_runtime() -> None:
    step = _by_name(_SIGN)
    assert "steps.macos_signing.outputs.enabled == 'true'" in step["if"]
    assert isinstance(step.get("timeout-minutes"), int)
    script = step["run"]
    assert "scripts/macos/entitlements.plist" in script
    assert "--options runtime" in script
    assert "--timestamp" in script
    assert "-name '*.framework'" in script
    assert "codesign --verify --deep --strict" in script
    # The outer bundle is signed with entitlements only after nested code.
    assert script.index('--entitlements "$ENTITLEMENTS"') > script.index("-name '*.framework'")


def test_notarization_is_stapled_and_assessed_before_upload() -> None:
    script = _by_name(_NOTARIZE)["run"]
    for needle in (
        "notarytool submit",
        "--wait",
        "--output-format json",
        "stapler staple",
        "stapler validate",
        "spctl --assess",
    ):
        assert needle in script, needle


def test_cleanup_always_runs_and_restores_keychains() -> None:
    step = _by_name(_CLEANUP)
    assert "always()" in step["if"]
    assert "matrix.os == 'macos-latest'" in step["if"]
    assert "steps.macos_signing.outcome != 'skipped'" in step["if"]
    script = step["run"]
    assert "delete-keychain" in script
    assert "list-keychains" in script


def test_entitlements_are_the_reviewed_minimum() -> None:
    text = _ENTITLEMENTS.read_text()
    assert text.count("<key>") == 3
    for key in (
        "com.apple.security.cs.allow-jit",
        "com.apple.security.cs.allow-unsigned-executable-memory",
        "com.apple.security.cs.disable-library-validation",
    ):
        assert key in text


def test_secret_values_are_never_echoed() -> None:
    for line in _WORKFLOW_PATH.read_text().splitlines():
        for secret in (*_SECRETS, "KEYCHAIN_PASSWORD"):
            if secret in line:
                assert not re.search(r"echo .*\$\{?" + secret, line), line
