"""Safety checks for the Dependabot hashed-lock recompile workflow.

The workflow runs with the base repository's token. These tests pin the
constraints that keep it from executing a pull request's own code.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

_ROOT = Path(__file__).resolve().parent.parent
_WORKFLOW = _ROOT / ".github" / "workflows" / "dependabot-recompile-locks.yml"
_CI = _ROOT / ".github" / "workflows" / "ci.yml"


def test_workflow_trusts_the_base_compiler_and_dependabot_only() -> None:
    text = _WORKFLOW.read_text(encoding="utf-8")
    assert "pull_request_target:" in text
    assert "github.actor == 'dependabot[bot]'" in text
    # The actor alone is spoofable from a fork; these pin the real gate.
    assert "github.event.pull_request.user.login == 'dependabot[bot]'" in text
    assert "github.event.pull_request.head.repo.full_name == github.repository" in text
    assert "startsWith(github.event.pull_request.head.ref, 'dependabot/pip/')" in text
    assert '"--untrusted-inputs"' in text
    assert "uses: actions/checkout" not in text
    assert "git checkout" not in text
    assert "git fetch" not in text
    assert "application/vnd.github.raw" in text
    # Both scripts come from the base commit, never from the pull request.
    assert "BASE_SHA: ${{ github.sha }}" in text
    assert (
        'for name in ("scripts/compile_requirements.py", "scripts/check_version_references.py"):\n'
        "              download(name, base_sha, root / name)"
    ) in text
    assert "/git/commits/" in text
    assert "--upgrade" not in text
    assert (
        'download("requirements-dev.in", base_sha, root / "base-requirements-dev.in")'
    ) in text
    assert (
        'base_requirements = (root / "base-requirements-dev.in").read_text(encoding="utf-8")'
    ) in text
    assert (
        're.search(r"^uv==(\\d+\\.\\d+\\.\\d+)\\s*(?:#.*)?$", base_requirements, re.MULTILINE)'
    ) in text
    assert re.findall(r"^\s*uv_pin\s*=\s*(.+)$", text, re.MULTILINE) == [
        "match.group(1)"
    ]
    assignment = text.index("uv_pin = match.group(1)")
    assert assignment < text.index('f"uv=={uv_pin}"')
    assert assignment < text.index('"--uv-version",')
    assert (
        'head_requirements = (root / "requirements-dev.in").read_text(encoding="utf-8")'
    ) in text
    assert (
        're.search(r"^uv==(\\d+\\.\\d+\\.\\d+)\\s*(?:#.*)?$", head_requirements, re.MULTILINE)'
    ) in text
    assert "head_match is None" in text
    missing_head_pin = text.index(
        'raise SystemExit("uv== pin missing from requirements-dev.in")'
    )
    assert missing_head_pin < text.index('f"uv=={uv_pin}"')
    assert "head_match.group(1) != uv_pin" in text
    pin_change = re.search(
        r'raise SystemExit\(\s*'
        r'"uv compiler pin changed; install the new compiler and recompile locks manually"\s*'
        r"\)",
        text,
    )
    assert pin_change is not None
    assert '["python", "-m", "pip", "install", f"uv=={uv_pin}"]' in text
    assert re.search(r'"--uv-version",\s+uv_pin,', text)
    assert "uv== pin missing from base requirements-dev.in" in text
    assert "UV_VERSION pin missing from the base compiler" not in text
    install = re.search(
        r'\["python", "-m", "pip", "install", f"uv==\{uv_pin\}"\]', text
    )
    compile_call = re.search(
        r'\[\s*"python",\s*"scripts/compile_requirements\.py",\s*"--untrusted-inputs"',
        text,
    )
    assert install is not None
    assert compile_call is not None
    mismatch = text.index("head_match.group(1) != uv_pin")
    assert mismatch < pin_change.start() < install.start() < compile_call.start()
    assert missing_head_pin < install.start()
    for name in (
        "requirements.in",
        "requirements-dev.in",
        "requirements-build.in",
        "requirements-docs.in",
        "requirements.txt",
        "requirements-dev.txt",
        "requirements-build.txt",
        "requirements-docs.txt",
        "requirements-phi-tools.txt",
    ):
        assert f'"{name}"' in text


def test_dependabot_does_not_bump_the_uv_compiler_pin() -> None:
    config = yaml.safe_load(
        (_ROOT / ".github" / "dependabot.yml").read_text(encoding="utf-8")
    )
    pip = next(
        update
        for update in config["updates"]
        if update["package-ecosystem"] == "pip"
    )
    assert {"dependency-name": "uv"} in pip["ignore"]


_PYSIDE6_MACOS_MESSAGE = """
STOP: merging this probably drops support for older Macs.

requirements.in now pins PySide6 {found}. PySide6 6.11.3, the last 6.11
release, is built for macOS 15. PySide6 6.12.0 and 6.12.1 are built for
macOS 26, so a Mac app made with them may not open on anything older.

6.11.3 gets no more Qt security fixes, so this update may still be worth taking.
1. Check whether this version still needs macOS 26: run `vtool -show-build` on
   QtWidgets.abi3.so and Shiboken.abi3.so from its macOS wheels, and read "minos".
2. Then choose:
   - Keep older Macs: close the pull request and leave PySide6 at the old pin.
   - Take the update: change the limit in this test, the PySide6 comment in
     requirements.in, and the PySide6 ignore rule in .github/dependabot.yml.
     If minos is above 15, also tell users in CHANGELOG.md.
"""


def test_dependabot_offers_only_patch_and_security_updates_for_pyside6() -> None:
    config = yaml.safe_load(
        (_ROOT / ".github" / "dependabot.yml").read_text(encoding="utf-8")
    )
    pip = next(
        update
        for update in config["updates"]
        if update["package-ecosystem"] == "pip"
    )
    # No `versions` key: that would also block Dependabot security updates.
    assert {
        "dependency-name": "PySide6",
        "update-types": [
            "version-update:semver-minor",
            "version-update:semver-major",
        ],
    } in pip["ignore"]


def test_pyside6_pin_still_supports_older_macs() -> None:
    requirements = (_ROOT / "requirements.in").read_text(encoding="utf-8")
    pin = re.search(r"^PySide6==(\d+)\.(\d+)\S*", requirements, re.MULTILINE)
    assert pin is not None, "PySide6 needs an exact pin in requirements.in"
    if (int(pin[1]), int(pin[2])) >= (6, 12):
        found = pin[0].removeprefix("PySide6==")
        pytest.fail(_PYSIDE6_MACOS_MESSAGE.format(found=found), pytrace=False)


def test_ci_can_be_dispatched_after_a_token_push() -> None:
    text = _CI.read_text(encoding="utf-8")
    assert "\n  workflow_dispatch:\n" in text
    workflow = _WORKFLOW.read_text(encoding="utf-8")
    assert "gh workflow run ci.yml --ref" in workflow


def test_token_stays_out_of_build_env_and_gh_names_the_repo() -> None:
    text = _WORKFLOW.read_text(encoding="utf-8")
    # Package installs and sdist builds must not inherit the write token.
    assert text.count("env=clean_env") == 3
    # No checkout, so gh pr/workflow commands need GH_REPO.
    assert "GH_REPO: ${{ github.repository }}" in text
    dispatch = text.index("gh workflow run ci.yml")
    assert dispatch < text.index("gh pr comment")


def test_gh_api_payload_is_read_from_stdin() -> None:
    text = _WORKFLOW.read_text(encoding="utf-8")
    # Without --input -, gh api ignores stdin and sends POST/PATCH bodies empty.
    assert 'command += ["--input", "-"]' in text


def test_push_uses_app_token_so_required_checks_run() -> None:
    text = _WORKFLOW.read_text(encoding="utf-8")
    # workflow_dispatch checks do not satisfy ruleset required checks, so the
    # push must come from a token whose pushes start pull_request workflows.
    assert "actions/create-github-app-token@" in text
    assert "permission-contents: write" in text
    assert "secrets.DEPENDABOT_LOCKS_APP_CLIENT_ID" in text
    assert "secrets.DEPENDABOT_LOCKS_APP_PRIVATE_KEY" in text
    assert "PUSH_TOKEN: ${{ steps.app.outputs.token || github.token }}" in text
    # Git writes use the push token; the build env must not see it.
    assert '"GH_TOKEN": os.environ["PUSH_TOKEN"]' in text
    assert '"PUSH_TOKEN")' in text
