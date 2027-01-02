"""Tests for the redacted, read-only pre-push Git metadata gate."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from scripts import git_hook_pre_push_privacy as pre_push

ROOT = Path(__file__).resolve().parent.parent
ZERO_OID = "0" * 40


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args],
        cwd=repo,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()


def _init_repo(
    tmp_path: Path, email: str = "1+synthetic@users.noreply.github.com"
) -> Path:
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.name", "Synthetic Author")
    _git(tmp_path, "config", "user.email", email)
    (tmp_path / "README.md").write_text("synthetic\n", encoding="utf-8")
    _git(tmp_path, "add", "README.md")
    _git(tmp_path, "commit", "-qm", "Initial synthetic snapshot")
    return tmp_path


def _line(repo: Path, old_oid: str = ZERO_OID, ref: str = "refs/heads/main") -> str:
    """Build one pre-push stdin line; a zero old-oid denotes an initial push."""
    return f"{ref} {_git(repo, 'rev-parse', 'HEAD')} {ref} {old_oid}\n"


def _deletion_line(repo: Path, ref: str = "refs/heads/retired-branch") -> str:
    """Build Git's pre-push stdin representation of a branch deletion."""
    return f"(delete) {ZERO_OID} {ref} {_git(repo, 'rev-parse', 'HEAD')}\n"


def test_initial_push_zero_oid_covers_all_reachable_commits(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    first = _git(repo, "rev-parse", "HEAD")
    (repo / "README.md").write_text("synthetic update\n", encoding="utf-8")
    _git(repo, "commit", "-qam", "Synthetic update")

    assert (
        pre_push.validate_push(
            repo, _line(repo), remote_url="https://github.com/example/repo.git"
        )
        == {}
    )
    assert first != _git(repo, "rev-parse", "HEAD")


def test_parse_updates_ignores_blank_records() -> None:
    """A no-op update stream has no metadata to inspect or block."""
    assert pre_push.parse_updates("\n\n") == ([], {})


def test_deletion_update_validates_remote_ref_but_not_git_delete_marker(
    tmp_path: Path,
) -> None:
    repo = _init_repo(tmp_path)

    assert pre_push.validate_push(repo, _deletion_line(repo)) == {}


def test_deletion_update_blocks_sensitive_remote_ref_without_echoing_value(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _init_repo(tmp_path)
    marker = "SentinelRef9876"
    ref = f"refs/heads/mrn-{marker}"
    monkeypatch.setattr(sys, "stdin", __import__("io").StringIO(_deletion_line(repo, ref)))

    assert pre_push.main(["--root", str(repo)]) == 1
    stderr = capsys.readouterr().err
    assert "patient or study identifier in ref" in stderr
    assert marker not in stderr


def test_malformed_deletion_update_is_blocked(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    malformed = (
        f"refs/heads/not-a-deletion {ZERO_OID} refs/heads/retired-branch "
        f"{_git(repo, 'rev-parse', 'HEAD')}\n"
    )

    assert pre_push.validate_push(repo, malformed) == {"malformed deletion update": 1}


def test_nonzero_base_checks_only_new_commits(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path, email="legacy@example.test")
    base = _git(repo, "rev-parse", "HEAD")
    _git(repo, "config", "user.email", "1+synthetic@users.noreply.github.com")
    (repo / "README.md").write_text("new safe commit\n", encoding="utf-8")
    _git(repo, "commit", "-qam", "New safe commit")

    assert pre_push.validate_push(repo, _line(repo, base)) == {}


def test_initial_branch_push_excludes_commits_already_on_target_remote(
    tmp_path: Path,
) -> None:
    repo = _init_repo(tmp_path, email="legacy@example.test")
    main_commit = _git(repo, "rev-parse", "HEAD")
    _git(repo, "update-ref", "refs/remotes/origin/main", main_commit)
    _git(repo, "config", "user.email", "new-branch@example.test")
    (repo / "README.md").write_text("branch update\n", encoding="utf-8")
    _git(repo, "commit", "-qam", "Branch update")

    assert pre_push.validate_push(repo, _line(repo), remote_name="origin") == {
        "author email policy": 1
    }


def test_initial_push_blocks_non_noreply_author_without_echoing_value(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    marker = "SentinelAuthor9876"
    repo = _init_repo(tmp_path, email=f"{marker}@example.test")
    monkeypatch.setattr(sys, "stdin", __import__("io").StringIO(_line(repo)))

    assert pre_push.main(["--root", str(repo)]) == 1
    stderr = capsys.readouterr().err
    assert "author email policy" in stderr
    assert marker not in stderr


def test_sensitive_ref_is_blocked_without_echoing_value(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _init_repo(tmp_path)
    marker = "SentinelRef9876"
    ref = f"refs/heads/mrn-{marker}"
    monkeypatch.setattr(sys, "stdin", __import__("io").StringIO(_line(repo, ref=ref)))

    assert pre_push.main(["--root", str(repo)]) == 1
    stderr = capsys.readouterr().err
    assert "patient or study identifier in ref" in stderr
    assert marker not in stderr


def test_remote_url_userinfo_is_blocked_without_echoing_value(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _init_repo(tmp_path)
    marker = "SentinelRemote9876"
    monkeypatch.setattr(sys, "stdin", __import__("io").StringIO(_line(repo)))

    assert (
        pre_push.main(
            [
                "--root",
                str(repo),
                "--remote-url",
                f"https://{marker}:credential@example.test/repo.git",
            ]
        )
        == 1
    )
    stderr = capsys.readouterr().err
    assert "remote URL userinfo" in stderr
    assert marker not in stderr


def test_cli_reads_stdin_and_does_not_mutate_refs(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    before = _git(repo, "show-ref")
    completed = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / "git_hook_pre_push_privacy.py"),
            "--root",
            str(repo),
            "--remote-url",
            "https://github.com/example/repo.git",
        ],
        cwd=ROOT,
        input=_line(repo),
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 0
    assert "CLEAN" in completed.stdout
    assert _git(repo, "show-ref") == before


def test_tracked_hook_replays_ref_updates_to_all_stdin_consumers() -> None:
    hook = (ROOT / ".githooks" / "pre-push").read_text(encoding="utf-8")

    capture = 'PUSH_UPDATES="$(cat)"'
    metadata = '"$REPO_ROOT/scripts/git_hook_pre_push_privacy.py"'
    security = '"$REPO_ROOT/scripts/git-hook-security-gate.py"'
    sonar = '"$REPO_ROOT/scripts/check_local_sonarqube_hook.py" --pre-push'
    assert capture in hook
    assert hook.index(capture) < hook.index(metadata) < hook.index(sonar) < hook.index(security)
    assert hook.count("printf '%s\\n' \"$PUSH_UPDATES\"") == 3


@pytest.mark.parametrize(
    "email", ["cursoragent@cursor.com", "noreply@anthropic.com", "NoReply@Anthropic.com"]
)
def test_known_bot_authors_are_allowed(tmp_path: Path, email: str) -> None:
    repo = _init_repo(tmp_path, email=email)
    assert pre_push.validate_push(repo, _line(repo)) == {}


@pytest.mark.parametrize(
    "email",
    ["person@cursor.com", "person@anthropic.com", "xcursoragent@cursor.com", "noreply@anthropic.com.example.test"],
)
def test_bot_allowlist_matches_exact_addresses_only(tmp_path: Path, email: str) -> None:
    repo = _init_repo(tmp_path, email=email)
    assert pre_push.validate_push(repo, _line(repo)) == {"author email policy": 1}


def test_range_mode_checks_only_commits_after_base(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = _init_repo(tmp_path, email="legacy@example.test")
    base = _git(repo, "rev-parse", "HEAD")
    _git(repo, "config", "user.email", "1+synthetic@users.noreply.github.com")
    _git(repo, "commit", "-q", "--allow-empty", "-m", "Allowed commit")
    args = ["--root", str(repo), "--range-base", base, "--range-head"]
    assert pre_push.main([*args, _git(repo, "rev-parse", "HEAD")]) == 0

    _git(repo, "config", "user.email", "private-marker@example.test")
    _git(repo, "commit", "-q", "--allow-empty", "-m", "Private commit")
    _git(repo, "config", "user.email", "1+synthetic@users.noreply.github.com")
    _git(repo, "commit", "-q", "--allow-empty", "-m", "Allowed tip")
    capsys.readouterr()
    assert pre_push.main([*args, _git(repo, "rev-parse", "HEAD")]) == 1
    stderr = capsys.readouterr().err
    assert "author email policy: 1" in stderr
    assert "private-marker" not in stderr


@pytest.mark.parametrize(
    "base,category",
    [
        ("", "invalid object ID"),
        ("--all", "invalid object ID"),
        ("f" * 40, "commit range could not be inspected"),
    ],
)
def test_range_mode_fails_closed(tmp_path: Path, base: str, category: str) -> None:
    repo = _init_repo(tmp_path)
    head = _git(repo, "rev-parse", "HEAD")
    assert pre_push.validate_range(repo, base, head) == {category: 1}


def test_range_mode_needs_both_ends(tmp_path: Path) -> None:
    with pytest.raises(SystemExit) as excinfo:
        pre_push.main(["--root", str(tmp_path), "--range-base", "a" * 40])
    assert excinfo.value.code == 2


def test_ci_runs_the_author_check_in_the_required_secrets_job() -> None:
    text = (ROOT / ".github/workflows/privacy-gates.yml").read_text(encoding="utf-8")
    job = text.split("  no-secrets-scan:", 1)[1].split("  phi-artifact-scan:", 1)[0]
    assert "fetch-depth: 0" in job
    step = job.split("- name: Check pull request author emails", 1)[1].split("- name:", 1)[0]
    assert "if: github.event_name == 'pull_request'" in step
    assert "scripts/git_hook_pre_push_privacy.py" in step
    assert '--range-base "$BASE_SHA" --range-head "$HEAD_SHA"' in step
    assert "continue-on-error" not in step
