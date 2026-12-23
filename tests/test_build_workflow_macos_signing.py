"""Structural and behavior checks for macOS signing/notarization in build.yml."""

from __future__ import annotations

import os
import plistlib
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

_ROOT = Path(__file__).resolve().parents[1]
_WORKFLOW_PATH = _ROOT / ".github" / "workflows" / "build.yml"
_WORKFLOW = yaml.safe_load(_WORKFLOW_PATH.read_text())
_ENTITLEMENTS = _ROOT / "scripts" / "macos" / "entitlements.plist"
_NOTARIZE_SCRIPT = _ROOT / "scripts" / "macos" / "notarize.sh"

_IMPORT = "Import Developer ID certificate (macOS)"
_SIGN = "Sign macOS app (Developer ID, hardened runtime)"
_NOTARIZE_APP = "Notarize and staple app (macOS)"
_NOTARIZE_DMG = "Notarize and staple DMG (macOS)"
_APP_SMOKE = "Verify the frozen app opens a folder and exports"
_CLEANUP = "Remove signing certificate (macOS)"
_SECRETS = (
    "APPLE_CERTIFICATE_P12",
    "APPLE_CERTIFICATE_PASSWORD",
    "APPLE_ID",
    "APPLE_APP_SPECIFIC_PASSWORD",
    "APPLE_TEAM_ID",
)
_ENTITLEMENTS_EXPECTED = {
    "com.apple.security.cs.allow-jit": True,
    "com.apple.security.cs.allow-unsigned-executable-memory": True,
    "com.apple.security.cs.disable-library-validation": True,
}
_XCRUN_STUB = """\
#!/usr/bin/env bash
printf '%s\\n' "$*" >> "$XCRUN_LOG"
if [ "$1" = "notarytool" ] && [ "$2" = "submit" ]; then
  if [ "$FAKE_NOTARY_STATUS" = "Accepted" ]; then
    printf '{"id":"sub-accepted","status":"Accepted"}\\n'
  else
    printf '{"id":"sub-rejected","status":"Invalid"}\\n'
  fi
  exit 0
fi
if [ "$1" = "notarytool" ] && [ "$2" = "log" ]; then
  printf '{"issues":[]}\\n'
  exit 0
fi
exit 2
"""


def _steps() -> list[dict]:
    return _WORKFLOW["jobs"]["build"]["steps"]


def _by_name(name: str) -> dict:
    return next(step for step in _steps() if step.get("name") == name)


def _names() -> list[str]:
    return [step.get("name") for step in _steps()]


def _indexed(script: str, needles: list[str]) -> list[int]:
    return [script.index(needle) for needle in needles]


def _assert_smoke_step_runs_only_after_success(step: dict) -> None:
    """Pin GitHub Actions' default success() failure policy for the smoke step."""
    assert not step.get("continue-on-error")
    if "if" not in step:
        return
    condition = step["if"]
    assert isinstance(condition, str), "smoke step if condition must be a string"
    normalized = re.sub(r"\s+", " ", condition.strip())
    if normalized.startswith("${{") and normalized.endswith("}}"):
        normalized = normalized[3:-2].strip()
    assert normalized == "success()"


def _strip_shell_comment(line: str) -> str:
    """Remove a shell comment beginning at an unquoted ``#`` word start."""
    quote: str | None = None
    escaped = False
    for index, char in enumerate(line):
        if escaped:
            escaped = False
            continue
        if char == "\\" and quote != "'":
            escaped = True
            continue
        if quote is not None:
            if char == quote:
                quote = None
            continue
        if char in {"'", '"'}:
            quote = char
            continue
        if char == "#" and (index == 0 or line[index - 1].isspace()):
            return line[:index]
    return line


def _shell_control_depth(lines: list[str]) -> int:
    """Return the open shell control-flow block depth for ``lines``."""
    depth = 0
    for raw in lines:
        line = _strip_shell_comment(raw.strip())
        if not line:
            continue
        keyword = line.split(None, 1)[0]
        if keyword in {"if", "for", "while", "until", "case"}:
            depth += 1
        elif keyword in {"fi", "done", "esac"}:
            depth = max(0, depth - 1)
    return depth


def _has_unquoted_shell_control(text: str) -> bool:
    """Return whether ``text`` has unquoted shell control operators."""
    quote: str | None = None
    escaped = False
    for char in text:
        if escaped:
            escaped = False
            continue
        if char == "\\" and quote != "'":
            escaped = True
            continue
        if quote is not None:
            if char == quote:
                quote = None
            continue
        if char in {"'", '"'}:
            quote = char
            continue
        if char in ";|&":
            return True
    return False


def _smoke_invocation(script: str) -> str:
    """Return the non-comment check_frozen_app.py command, joining continuations."""
    lines = script.splitlines()
    command_pattern = re.compile(
        r"^(?:\S*/)?python(?:\d+(?:\.\d+)?)?\s+scripts/check_frozen_app\.py(?:\s|$)"
    )
    for index, raw in enumerate(lines):
        line = _strip_shell_comment(raw.strip()).rstrip()
        if not line or not command_pattern.match(line):
            continue
        assert _shell_control_depth(lines[:index]) == 0, (
            "smoke command must not be inside shell control flow"
        )
        command = [line]
        while command[-1].endswith("\\"):
            command[-1] = command[-1][:-1].rstrip()
            index += 1
            assert index < len(lines), "unterminated line continuation"
            continuation = _strip_shell_comment(lines[index].strip()).rstrip()
            if not continuation or lines[index].strip().startswith("#"):
                # A shell comment ends at its newline; a trailing backslash is
                # part of the comment and does not continue the command.
                break
            command.append(continuation)
        joined = " ".join(command)
        assert not _has_unquoted_shell_control(joined), (
            "smoke command must not be masked by shell control operators"
        )
        return joined
    raise AssertionError("check_frozen_app.py is not invoked in the smoke step")


@pytest.mark.parametrize(
    "condition",
    [
        None,
        "success()",
        " ${{ success() }} ",
        "${{success()}}",
    ],
)
def test_smoke_step_policy_accepts_success_only_conditions(condition: str | None) -> None:
    step = {} if condition is None else {"if": condition}
    _assert_smoke_step_runs_only_after_success(step)


@pytest.mark.parametrize(
    "condition",
    [
        "always()",
        "${{ always() }}",
        "success() && always()",
        "success() && false || always()",
        "success() && false",
        "success() && matrix.os == 'macos-latest'",
        "success() && github.event_name == 'workflow_dispatch'",
        "failure()",
        "cancelled()",
        "true",
        True,
    ],
)
def test_smoke_step_policy_rejects_other_conditions(condition: object) -> None:
    with pytest.raises(AssertionError):
        _assert_smoke_step_runs_only_after_success({"if": condition})


def test_smoke_step_policy_rejects_continue_on_error() -> None:
    with pytest.raises(AssertionError):
        _assert_smoke_step_runs_only_after_success({"continue-on-error": True})


def test_signing_and_app_notarization_precede_evidence_and_dmg() -> None:
    """The SBOM/Grype evidence and DMG must cover the signed, stapled app."""
    names = _names()
    ordered = [
        "Build executable",
        _IMPORT,
        _SIGN,
        "Verify frozen decoder contract and GDCM inventory",
        "Upload frozen decoder report",
        _NOTARIZE_APP,
        "Prepare release evidence environment",
        "Create DMG (macOS)",
    ]
    indices = [names.index(name) for name in ordered]
    assert indices == sorted(indices)


def test_frozen_app_smoke_runs_after_signing_and_before_notarization() -> None:
    """The built app opens a folder and exports after the signing step, before notarization."""
    names = _names()
    smoke = names.index(_APP_SMOKE)
    assert names.index(_SIGN) < smoke < names.index(_NOTARIZE_APP)
    step = _by_name(_APP_SMOKE)
    # GitHub Actions treats an absent `if` as success(), not always(); pin the
    # workflow's actual success-only failure policy and keep smoke failures fatal.
    _assert_smoke_step_runs_only_after_success(step)
    script = step["run"]
    assert re.search(
        r'^\s*macos-\*\)\s+executable="dist/DICOMViewerV3\.app/Contents/MacOS/DICOMViewerV3"\s*;;',
        script,
        re.MULTILINE,
    )
    invocation = _smoke_invocation(script)
    assert invocation == (
        "python scripts/check_frozen_app.py "
        '--executable "${executable}" '
        "--fixtures tests/fixtures/dicom_decoder "
        '--report "${RUNNER_TEMP}/frozen-app-report-${{ matrix.os }}.json"'
    )


@pytest.mark.parametrize(
    ("prefix", "suffix"),
    [
        ("if false; then\n  ", "\nfi\n"),
        ("case macos-latest in\n  macos-latest)\n    ", "\n    ;;\nesac\n"),
    ],
)
def test_smoke_invocation_rejects_control_flow_wrapped_command(
    prefix: str, suffix: str
) -> None:
    """The smoke command must be a top-level command, not conditional on flow."""
    script = (
        f"{prefix}python scripts/check_frozen_app.py "
        f'--executable "${{executable}}"{suffix}'
    )
    with pytest.raises(AssertionError, match="control flow"):
        _smoke_invocation(script)


def test_smoke_invocation_rejects_failure_masking() -> None:
    """Masking a nonzero smoke result must not satisfy the guard."""
    script = (
        "python scripts/check_frozen_app.py \\\n"
        '  --executable "${executable}" \\\n'
        "  --fixtures tests/fixtures/dicom_decoder \\\n"
        '  --report "${RUNNER_TEMP}/report.json" || true\n'
    )
    with pytest.raises(AssertionError, match="shell control operators"):
        _smoke_invocation(script)


def test_smoke_invocation_strips_inline_comments_and_preserves_quoted_hash() -> None:
    """Inline comments are excluded; a quoted # remains part of the argument."""
    commented = (
        "python scripts/check_frozen_app.py \\\n"
        '  --executable "${executable}" # --fixtures tests/fixtures/dicom_decoder\n'
    )
    invocation = _smoke_invocation(commented)
    assert invocation == 'python scripts/check_frozen_app.py --executable "${executable}"'
    assert "--fixtures" not in invocation

    quoted = (
        "python scripts/check_frozen_app.py \\\n"
        '  --report "/tmp/report#1.json" # --fixtures x\n'
    )
    assert _smoke_invocation(quoted) == (
        'python scripts/check_frozen_app.py --report "/tmp/report#1.json"'
    )


def test_smoke_invocation_requires_python_command_and_ignores_decoys() -> None:
    """A decoy line cannot satisfy the guard; a full python invocation is returned."""
    script = (
        'echo "python scripts/check_frozen_app.py is next"\n'
        "python scripts/check_frozen_app.py \\\n"
        '  --executable "${executable}" \\\n'
        "  --fixtures tests/fixtures/dicom_decoder \\\n"
        '  --report "${RUNNER_TEMP}/report.json"\n'
    )
    invocation = _smoke_invocation(script)
    assert invocation.startswith("python scripts/check_frozen_app.py ")
    assert "--fixtures tests/fixtures/dicom_decoder" in invocation
    assert '--report "${RUNNER_TEMP}/report.json"' in invocation


def test_smoke_invocation_rejects_unterminated_continuation() -> None:
    """A trailing backslash with no following line is a broken command."""
    with pytest.raises(AssertionError, match="unterminated line continuation"):
        _smoke_invocation("python scripts/check_frozen_app.py \\")


@pytest.mark.parametrize("comment_line", ["# stop here", "# stop here \\"])
def test_smoke_invocation_stops_at_comment_line(comment_line: str) -> None:
    """A shell comment ends at its newline even when it ends with a backslash."""
    script = (
        "python scripts/check_frozen_app.py \\\n"
        '  --executable "${executable}" \\\n'
        f"  {comment_line}\n"
        "  --fixtures tests/fixtures/dicom_decoder \\\n"
        '  --report "${RUNNER_TEMP}/report.json"\n'
    )
    invocation = _smoke_invocation(script)
    assert (
        invocation
        == 'python scripts/check_frozen_app.py --executable "${executable}"'
    )


def test_dmg_notarization_runs_after_dmg_verification_and_before_upload() -> None:
    names = _names()
    notarize = names.index(_NOTARIZE_DMG)
    assert names.index("Verify DMG contents (macOS)") < notarize
    assert notarize < names.index("Upload build artifacts (macOS)")
    assert notarize < names.index("Create Release (macOS DMG, tag push or manual publish)")


def test_import_step_fails_closed_on_release_builds() -> None:
    step = _by_name(_IMPORT)
    assert step["id"] == "macos_signing"
    assert "matrix.os == 'macos-latest'" in step["if"]
    require = step["env"]["REQUIRE_SIGNING"]
    assert "startsWith(github.ref, 'refs/tags/')" in require
    assert "inputs.publish_to_release == true" in require
    for secret in _SECRETS:
        assert step["env"][secret] == "${{ secrets." + secret + " }}"
    script = step["run"]
    missing_loop = script.split("for name in", 1)[1].split("; do", 1)[0]
    for secret in _SECRETS:
        assert secret in missing_loop
    gate = script.index('if [ "${REQUIRE_SIGNING}" = "true" ]; then')
    fail = script.index("exit 1", gate)
    warn = script.index("enabled=false", gate)
    assert gate < fail < warn
    assert 'echo "enabled=true" >> "$GITHUB_OUTPUT"' in script


def test_import_step_keeps_secret_material_private_and_scoped() -> None:
    step = _by_name(_IMPORT)
    assert 'KEYCHAIN_PATH="$RUNNER_TEMP/app-signing.keychain-db"' in step["run"]
    script = step["run"]
    assert script.index("umask 077") < script.index("cert.p12")
    for command in (
        "security create-keychain",
        "security set-keychain-settings",
        "security unlock-keychain",
        "security import",
        "security set-key-partition-list",
    ):
        assert command in script
    assert 'rm -f "$RUNNER_TEMP/cert.p12"' in script
    assert "head -1 || true" in script


def test_sign_step_is_inside_out_with_hardened_runtime() -> None:
    step = _by_name(_SIGN)
    assert "matrix.os == 'macos-latest'" in step["if"]
    assert "steps.macos_signing.outputs.enabled == 'true'" in step["if"]
    assert step["timeout-minutes"] >= 60
    script = step["run"]
    assert "grep 'Mach-O' >/dev/null" in script
    assert "grep -q 'Mach-O'" not in script
    order = _indexed(
        script,
        [
            "-type f -print0",
            "-name '*.framework'",
            '--entitlements "$ENTITLEMENTS"',
            "codesign --verify --deep --strict",
        ],
    )
    assert order == sorted(order)
    assert script.count("--options runtime") == 3
    assert script.count("--timestamp") == 3


def test_app_notarization_is_stapled_and_verified_before_dmg() -> None:
    step = _by_name(_NOTARIZE_APP)
    assert step["if"] == (
        "matrix.os == 'macos-latest' && steps.macos_signing.outputs.enabled == 'true'"
    )
    assert step["timeout-minutes"] >= 60
    for secret in ("APPLE_ID", "APPLE_APP_SPECIFIC_PASSWORD", "APPLE_TEAM_ID"):
        assert step["env"][secret] == "${{ secrets." + secret + " }}"
    script = step["run"]
    order = _indexed(
        script,
        [
            "ditto -c -k --keepParent",
            'bash scripts/macos/notarize.sh "$ZIP"',
            'xcrun stapler staple "$APP"',
            'xcrun stapler validate "$APP"',
            'spctl --assess --type execute --verbose=2 "$APP"',
        ],
    )
    assert order == sorted(order)
    assert 'rm -f "$ZIP"' in script


def test_dmg_notarization_staples_and_validates_inner_app() -> None:
    step = _by_name(_NOTARIZE_DMG)
    assert "matrix.os == 'macos-latest'" in step["if"]
    assert "steps.macos_signing.outputs.enabled == 'true'" in step["if"]
    assert step["timeout-minutes"] >= 60
    assert step["env"]["IDENTITY"] == "${{ steps.macos_signing.outputs.identity }}"
    for secret in ("APPLE_ID", "APPLE_APP_SPECIFIC_PASSWORD", "APPLE_TEAM_ID"):
        assert step["env"][secret] == "${{ secrets." + secret + " }}"
    script = step["run"]
    order = _indexed(
        script,
        [
            'codesign --force --timestamp --sign "$IDENTITY" "$DMG_NAME"',
            'codesign --verify --verbose=2 "$DMG_NAME"',
            'bash scripts/macos/notarize.sh "$DMG_NAME"',
            'xcrun stapler staple "$DMG_NAME"',
            'xcrun stapler validate "$DMG_NAME"',
            'spctl --assess --type open --context context:primary-signature --verbose=2 "$DMG_NAME"',
            'hdiutil attach "$DMG_NAME"',
            'xcrun stapler validate "$MOUNT_POINT/DICOMViewerV3.app"',
            'spctl --assess --type execute --verbose=2 "$MOUNT_POINT/DICOMViewerV3.app"',
        ],
    )
    assert order == sorted(order)
    assert "trap cleanup_dmg EXIT" in script
    assert "notarytool" not in script


def test_notarize_helper_gates_on_accepted_status() -> None:
    script = _NOTARIZE_SCRIPT.read_text()
    assert "notarytool submit" in script
    assert "--wait --output-format json" in script
    gate = script.index('if [ "$status" != "Accepted" ]; then')
    log_call = script.index("xcrun notarytool log")
    fail = script.index("exit 1", log_call)
    assert gate < log_call < fail
    for name in ("APPLE_ID", "APPLE_APP_SPECIFIC_PASSWORD", "APPLE_TEAM_ID"):
        assert f"${name}" in script


def _fake_xcrun_bin(tmp_path: Path) -> tuple[Path, Path]:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    log = tmp_path / "xcrun.log"
    xcrun = bin_dir / "xcrun"
    xcrun.write_text(_XCRUN_STUB)
    xcrun.chmod(0o755)
    (bin_dir / "python").symlink_to(sys.executable)
    return bin_dir, log


_POSIX_ONLY = pytest.mark.skipif(
    os.name == "nt", reason="runs the macOS notarize script with POSIX stubs"
)


def _run_notarize(
    tmp_path: Path, status: str, artifact: Path | None
) -> tuple[subprocess.CompletedProcess[str], list[str]]:
    bin_dir, log = _fake_xcrun_bin(tmp_path)
    env = {
        "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
        "XCRUN_LOG": str(log),
        "FAKE_NOTARY_STATUS": status,
        "APPLE_ID": "test-apple-id",
        "APPLE_APP_SPECIFIC_PASSWORD": "test-app-password",
        "APPLE_TEAM_ID": "TESTTEAMID",
    }
    target = artifact if artifact is not None else tmp_path / "missing.dmg"
    result = subprocess.run(
        ["bash", str(_NOTARIZE_SCRIPT), str(target)],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    calls = log.read_text().splitlines() if log.exists() else []
    return result, calls


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash is required")
@_POSIX_ONLY
def test_notarize_helper_accepts_accepted_submission(tmp_path: Path) -> None:
    artifact = tmp_path / "App.zip"
    artifact.write_bytes(b"x")
    result, calls = _run_notarize(tmp_path, "Accepted", artifact)
    assert result.returncode == 0, result.stderr
    assert "sub-accepted" in result.stdout
    submit = next(call for call in calls if call.startswith("notarytool submit"))
    assert str(artifact) in submit
    assert "--wait --output-format json" in submit
    assert "--apple-id test-apple-id" in submit
    assert "--password test-app-password" in submit
    assert "--team-id TESTTEAMID" in submit
    assert not any(call.startswith("notarytool log") for call in calls)


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash is required")
@_POSIX_ONLY
def test_notarize_helper_rejects_non_accepted_and_dumps_log(tmp_path: Path) -> None:
    artifact = tmp_path / "App.zip"
    artifact.write_bytes(b"x")
    result, calls = _run_notarize(tmp_path, "Invalid", artifact)
    assert result.returncode == 1
    assert "finished with status 'Invalid'" in result.stderr
    assert "sub-rejected" in result.stdout
    assert any(call.startswith("notarytool log sub-rejected") for call in calls)


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash is required")
@_POSIX_ONLY
def test_notarize_helper_requires_an_existing_artifact(tmp_path: Path) -> None:
    result, calls = _run_notarize(tmp_path, "Accepted", None)
    assert result.returncode == 1
    assert "artifact not found" in result.stderr
    assert calls == []


def test_entitlements_are_exactly_the_reviewed_minimum() -> None:
    assert plistlib.loads(_ENTITLEMENTS.read_bytes()) == _ENTITLEMENTS_EXPECTED


def test_cleanup_always_restores_then_deletes_and_removes_temp_files() -> None:
    step = _by_name(_CLEANUP)
    assert "always()" in step["if"]
    assert "matrix.os == 'macos-latest'" in step["if"]
    assert "steps.macos_signing.outcome != 'skipped'" in step["if"]
    script = step["run"]
    assert script.index("security list-keychains") < script.index("security delete-keychain")
    assert "original-keychains.txt" in script
    assert 'rm -f "$RUNNER_TEMP/cert.p12" "$RUNNER_TEMP/original-keychains.txt"' in script
    assert "set -uo pipefail" in script


def test_secret_values_are_never_echoed() -> None:
    sources = (_WORKFLOW_PATH.read_text(), _NOTARIZE_SCRIPT.read_text())
    for text in sources:
        for line in text.splitlines():
            for secret in (*_SECRETS, "KEYCHAIN_PASSWORD"):
                if secret in line:
                    assert not re.search(r"echo .*\$\{?" + secret, line), line
