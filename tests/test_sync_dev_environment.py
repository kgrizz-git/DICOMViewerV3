"""Tests for the explicit, direnv-aware development dependency sync."""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parent.parent
_SCRIPT = _ROOT / "scripts" / "sync_dev_environment.py"
_spec = importlib.util.spec_from_file_location("sync_dev_environment", _SCRIPT)
assert _spec is not None
assert _spec.loader is not None
sync = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sync)

KNOWN_MISMATCH_LINES = (
    "semgrep 1.177.0 has requirement click~=8.4.2, but you have click 8.5.0.",
    "semgrep 1.177.0 has requirement tomli~=2.4.0, but you have tomli 2.5.0.",
)


def _repo(tmp_path: Path) -> Path:
    (tmp_path / "requirements.txt").write_text("example==1\n", encoding="utf-8")
    (tmp_path / "requirements-dev.txt").write_text(
        "-r requirements.txt\nscanner==1\n", encoding="utf-8"
    )
    return tmp_path


def test_digest_changes_when_requirements_change(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    before = sync.requirements_digest(repo)
    (repo / "requirements-dev.txt").write_text("scanner==2\n", encoding="utf-8")

    assert sync.requirements_digest(repo) != before


def test_stamp_round_trip(tmp_path: Path) -> None:
    venv = tmp_path / ".venv"
    venv.mkdir()

    sync.write_stamp(venv, "abc123")

    assert sync.stamp_matches(venv, "abc123")
    assert not sync.stamp_matches(venv, "different")


def test_project_venv_rejects_unrelated_prefix(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    (repo / ".venv").mkdir()

    assert sync.project_venv(repo, tmp_path / "elsewhere") is None


def test_project_venv_accepts_repo_venv(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    venv = repo / ".venv"
    venv.mkdir()

    assert sync.project_venv(repo, venv) == venv.resolve()


def test_tracks_compiled_locks_not_floor_files() -> None:
    assert sync.REQUIREMENT_FILES == ("requirements.txt", "requirements-dev.txt")
    assert all(name.endswith(".txt") for name in sync.REQUIREMENT_FILES)


def test_real_repo_lock_files_exist_and_digest() -> None:
    for name in sync.REQUIREMENT_FILES:
        assert (_ROOT / name).is_file()
    assert len(sync.requirements_digest(_ROOT)) == 64


def test_digest_ignores_floor_file_edits(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    (repo / "requirements.in").write_text("example>=1\n", encoding="utf-8")
    before = sync.requirements_digest(repo)
    (repo / "requirements.in").write_text("example>=2\n", encoding="utf-8")

    assert sync.requirements_digest(repo) == before


def test_record_audit_reports_missing_files(tmp_path: Path) -> None:
    site = tmp_path / "site-packages"
    dist = site / "pyside6-6.12.1.dist-info"
    dist.mkdir(parents=True)
    (dist / "RECORD").write_text(
        "PySide6/QtWidgets.pyi,sha256=abc,10\n"
        "PySide6/Missing.pyi,sha256=abc,5\n"
        "../../../bin/pyside6-deploy,,\n",
        encoding="utf-8",
    )
    (site / "PySide6").mkdir()
    (site / "PySide6" / "QtWidgets.pyi").write_text("x", encoding="utf-8")

    problems = sync.record_audit_problems(site)

    assert problems == ["pyside6-6.12.1.dist-info: RECORD lists 1 missing file(s)"]


def test_record_audit_ignores_dist_infos_outside_scope(tmp_path: Path) -> None:
    site = tmp_path / "site-packages"
    dist = site / "scipy-1.0.dist-info"
    dist.mkdir(parents=True)
    (dist / "RECORD").write_text("scipy/missing.pyi,,\n", encoding="utf-8")

    assert sync.record_audit_problems(site) == []


def test_record_path_is_auditable() -> None:
    assert sync.record_path_is_auditable("PySide6/QtWidgets.pyi")
    assert not sync.record_path_is_auditable("../bin/pyside6-deploy")
    assert not sync.record_path_is_auditable("/absolute/path")


def test_run_import_smoke_runs_required_code_in_subprocess(monkeypatch: pytest.MonkeyPatch) -> None:
    commands: list[list[str]] = []

    class _FakeSubprocess:
        @staticmethod
        def run(cmd, **kwargs: object) -> subprocess.CompletedProcess[str]:
            commands.append(cmd)
            return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(sync, "subprocess", _FakeSubprocess)
    sync.run_import_smoke(sys.executable)

    assert commands[0][:2] == [sys.executable, "-c"]
    code = commands[0][2]
    assert "import PySide6" in code
    assert "assert PySide6.__file__ is not None" in code
    assert "from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg" in code


def test_run_import_smoke_raises_on_nonzero_exit(monkeypatch: pytest.MonkeyPatch) -> None:
    class _FailingSubprocess:
        @staticmethod
        def run(cmd, **kwargs: object) -> subprocess.CompletedProcess[str]:
            return subprocess.CompletedProcess(cmd, 1)

    monkeypatch.setattr(sync, "subprocess", _FailingSubprocess)

    with pytest.raises(RuntimeError):
        sync.run_import_smoke(sys.executable)


def test_pip_check_findings_allowlist_known_mismatches(monkeypatch: pytest.MonkeyPatch) -> None:
    class _FakeSubprocess:
        @staticmethod
        def run(cmd, **kwargs: object) -> subprocess.CompletedProcess[str]:
            stdout = "\n".join(KNOWN_MISMATCH_LINES) + "\n"
            return subprocess.CompletedProcess(cmd, 1, stdout=stdout)

    monkeypatch.setattr(sync, "subprocess", _FakeSubprocess)

    fatal, others = sync.pip_check_findings(sys.executable)

    assert fatal == []
    assert others == []


def test_pip_check_findings_separates_pyside6_conflicts_from_others(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    output = (
        "PySide6 6.12.1 has requirement foo, but you have PySide6 6.12.0.\n"
        "somepkg 1.0 has requirement bar>=2, but you have somepkg 0.9.\n"
    )

    class _FakeSubprocess:
        @staticmethod
        def run(cmd, **kwargs: object) -> subprocess.CompletedProcess[str]:
            return subprocess.CompletedProcess(cmd, 1, stdout=output)

    monkeypatch.setattr(sync, "subprocess", _FakeSubprocess)

    fatal, others = sync.pip_check_findings(sys.executable)

    assert fatal == [sync._QT_CONFLICT]
    assert others == [sync._OTHER_CONFLICT]


def test_pip_check_findings_fails_lowercase_canonical_pyside6_lines(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pyside_line = (
        "pyside6-essentials 6.11.3 has requirement shiboken6==6.11.3, "
        "but you have shiboken6 6.11.2."
    )
    shiboken_line = (
        "shiboken6 6.11.2 has requirement pyside6==6.11.3, but you have pyside6 6.11.2."
    )
    other_line = "somepkg 1.0 has requirement bar>=2, but you have somepkg 0.9."
    output = "\n".join([pyside_line, shiboken_line, other_line]) + "\n"

    class _FakeSubprocess:
        @staticmethod
        def run(cmd, **kwargs: object) -> subprocess.CompletedProcess[str]:
            return subprocess.CompletedProcess(cmd, 1, stdout=output)

    monkeypatch.setattr(sync, "subprocess", _FakeSubprocess)

    fatal, others = sync.pip_check_findings(sys.executable)

    assert fatal == [sync._QT_CONFLICT, sync._QT_CONFLICT]
    assert others == [sync._OTHER_CONFLICT]


def test_pip_check_distinguishes_unrelated_names_containing_qt_prefix() -> None:
    lines = [
        "notpyside6helper 1.0 has requirement dependency>=2, but you have dependency 1.0.",
        "somepkg 1.0 requires notshiboken6helper, which is not installed.",
    ]

    fatal, others = sync.classify_pip_conflicts(lines)

    assert fatal == []
    assert others == [sync._OTHER_CONFLICT, sync._OTHER_CONFLICT]


def _broken_fake_site_packages(tmp_path: Path) -> Path:
    site = tmp_path / "site-packages"
    dist = site / "pyside6-6.12.1.dist-info"
    dist.mkdir(parents=True)
    (dist / "RECORD").write_text(
        "PySide6/QtWidgets.pyi,sha256=abc,10\n"
        "PySide6/Missing.pyi,sha256=abc,5\n",
        encoding="utf-8",
    )
    (site / "PySide6").mkdir()
    (site / "PySide6" / "QtWidgets.pyi").write_text("x", encoding="utf-8")
    return site


def test_verify_venv_reports_missing_record_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    site = _broken_fake_site_packages(tmp_path)
    monkeypatch.setattr(sync, "find_site_packages", lambda venv: site)
    monkeypatch.setattr(sync, "qt_version_problems", lambda site, lock: [])
    monkeypatch.setattr(sync, "run_import_smoke", lambda interpreter: None)
    monkeypatch.setattr(sync, "pip_check_findings", lambda interpreter: ([], []))

    problems, warnings = sync.verify_venv(tmp_path / ".venv")

    assert problems == ["pyside6-6.12.1.dist-info: RECORD lists 1 missing file(s)"]
    assert warnings == []


def test_verify_venv_passes_on_healthy_fake_venv(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    site = tmp_path / "site-packages"
    dist = site / "shiboken6-6.12.1.dist-info"
    dist.mkdir(parents=True)
    (dist / "RECORD").write_text("shiboken6/Shiboken.pyi,sha256=abc,10\n", encoding="utf-8")
    (site / "shiboken6").mkdir()
    (site / "shiboken6" / "Shiboken.pyi").write_text("x", encoding="utf-8")
    monkeypatch.setattr(sync, "find_site_packages", lambda venv: site)
    monkeypatch.setattr(sync, "qt_version_problems", lambda site, lock: [])
    monkeypatch.setattr(sync, "run_import_smoke", lambda interpreter: None)
    monkeypatch.setattr(sync, "pip_check_findings", lambda interpreter: ([], []))

    problems, warnings = sync.verify_venv(tmp_path / ".venv")

    assert problems == []
    assert warnings == []


def test_verify_venv_separates_pip_check_findings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    py_side6_conflict = "PySide6 6.12.1 has requirement foo, but you have PySide6 6.12.0."
    other_conflict = "somepkg 1.0 has requirement bar>=2, but you have somepkg 0.9."
    site = tmp_path / "site-packages"
    monkeypatch.setattr(sync, "find_site_packages", lambda venv: site)
    monkeypatch.setattr(sync, "qt_version_problems", lambda site, lock: [])
    monkeypatch.setattr(sync, "run_import_smoke", lambda interpreter: None)
    monkeypatch.setattr(
        sync, "pip_check_findings", lambda interpreter: ([py_side6_conflict], [other_conflict])
    )

    problems, warnings = sync.verify_venv(tmp_path / ".venv")

    assert problems == [f"pip check: {py_side6_conflict}"]
    assert warnings == [other_conflict]


def test_verify_venv_reports_missing_site_packages(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sync, "find_site_packages", lambda venv: None)
    monkeypatch.setattr(sync, "run_import_smoke", lambda interpreter: None)
    monkeypatch.setattr(sync, "pip_check_findings", lambda interpreter: ([], []))

    problems, warnings = sync.verify_venv(tmp_path / ".venv")

    assert problems == ["venv has no site-packages directory"]
    assert warnings == []


def test_main_verifies_on_stamp_match_early_return(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    venv = tmp_path / ".venv"
    venv.mkdir()
    digest = sync.requirements_digest(_ROOT)
    sync.write_stamp(venv, digest)
    monkeypatch.setattr(sync, "project_venv", lambda root, prefix=None: venv)
    monkeypatch.setattr(sys, "argv", ["sync_dev_environment.py"])
    monkeypatch.setattr(sync, "verify_venv", lambda v, interpreter=None: (["broken"], []))

    rc = sync.main()

    assert rc == 1
    assert (venv / sync.STAMP_NAME).read_text(encoding="ascii").strip() == digest


def test_main_returns_zero_when_stamp_match_and_verification_passes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    venv = tmp_path / ".venv"
    venv.mkdir()
    digest = sync.requirements_digest(_ROOT)
    sync.write_stamp(venv, digest)
    monkeypatch.setattr(sync, "project_venv", lambda root, prefix=None: venv)
    monkeypatch.setattr(sys, "argv", ["sync_dev_environment.py"])
    monkeypatch.setattr(sync, "verify_venv", lambda v, interpreter=None: ([], []))

    rc = sync.main()

    assert rc == 0


def test_check_mode_skips_verification(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    venv = tmp_path / ".venv"
    venv.mkdir()
    digest = sync.requirements_digest(_ROOT)
    sync.write_stamp(venv, digest)
    monkeypatch.setattr(sync, "project_venv", lambda root, prefix=None: venv)
    monkeypatch.setattr(sys, "argv", ["sync_dev_environment.py", "--check"])

    def fail_verify(v, interpreter=None) -> tuple[list[str], list[str]]:
        raise AssertionError("verify_venv must not run in --check mode")

    monkeypatch.setattr(sync, "verify_venv", fail_verify)

    assert sync.main() == 0


def test_main_install_path_verifies_before_writing_stamp(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    venv = tmp_path / ".venv"
    venv.mkdir()
    monkeypatch.setattr(sync, "project_venv", lambda root, prefix=None: venv)
    monkeypatch.setattr(sys, "argv", ["sync_dev_environment.py"])

    calls: list[str] = []

    class _FakePip:
        @staticmethod
        def run(cmd, **kwargs: object) -> subprocess.CompletedProcess[list[str]]:
            calls.append("pip-install")
            return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(sync, "subprocess", _FakePip)

    def fake_verify(v, interpreter=None) -> tuple[list[str], list[str]]:
        calls.append("verify")
        return [], []

    monkeypatch.setattr(sync, "verify_venv", fake_verify)

    rc = sync.main()

    assert rc == 0
    assert calls == ["pip-install", "verify"]
    assert (venv / sync.STAMP_NAME).is_file()
    assert "Development dependencies are synchronized." in capsys.readouterr().out


def test_main_install_path_does_not_write_stamp_when_verification_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    venv = tmp_path / ".venv"
    venv.mkdir()
    monkeypatch.setattr(sync, "project_venv", lambda root, prefix=None: venv)
    monkeypatch.setattr(sys, "argv", ["sync_dev_environment.py"])

    class _FakePip:
        @staticmethod
        def run(cmd, **kwargs: object) -> subprocess.CompletedProcess[list[str]]:
            return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(sync, "subprocess", _FakePip)
    monkeypatch.setattr(sync, "verify_venv", lambda v, interpreter=None: (["broken venv"], []))

    rc = sync.main()

    assert rc == 1
    assert not (venv / sync.STAMP_NAME).exists()
    err = capsys.readouterr().err
    assert "Radish DICOM Viewer dependency check failed: broken venv" in err


@pytest.mark.parametrize(
    ("returncode", "stdout", "stderr"),
    [
        (1, "", "/private/synthetic/path/python: No module named pip"),
        (1, "Traceback (most recent call last):", ""),
        (1, "", ""),
        (2, "somepkg 1.0 requires missing, which is not installed.", ""),
        (1, "somepkg 1.0 requires missing, which is not installed.", "Traceback"),
        (0, "No broken requirements found.", "WARNING: invalid metadata"),
        (0, "", ""),
    ],
)
def test_unrecognized_pip_output_fails_closed(monkeypatch, returncode, stdout, stderr):
    def fake_run(cmd, **kwargs):
        return subprocess.CompletedProcess(cmd, returncode, stdout=stdout, stderr=stderr)

    monkeypatch.setattr(sync.subprocess, "run", fake_run)
    fatal, others = sync.pip_check_findings(sys.executable)
    assert fatal == [sync._PIP_CHECK_FAILED]
    assert others == []


def test_pip_check_success_and_recognized_missing_dependency(monkeypatch):
    def fake_run(cmd, **kwargs):
        return subprocess.CompletedProcess(cmd, 0, stdout="No broken requirements found.")

    monkeypatch.setattr(sync.subprocess, "run", fake_run)
    assert sync.pip_check_findings(sys.executable) == ([], [])

    def missing(cmd, **kwargs):
        return subprocess.CompletedProcess(
            cmd, 1, stdout="somepkg 1.0 requires absent, which is not installed."
        )

    monkeypatch.setattr(sync.subprocess, "run", missing)
    assert sync.pip_check_findings(sys.executable) == ([], [sync._OTHER_CONFLICT])


def _qt_environment(root: Path, locked: str, installed: str) -> tuple[Path, Path]:
    venv = root / ".venv"
    site = venv / "lib" / "python3.12" / "site-packages"
    site.mkdir(parents=True)
    lock = root / "requirements-dev.txt"
    names = ("pyside6", "pyside6-addons", "pyside6-essentials", "shiboken6")
    lock.write_text("".join(f"{name}=={locked}\n" for name in names), encoding="utf-8")
    for name in names:
        _qt_dist(site, name, installed)
    return venv, site


def _qt_dist(site: Path, name: str, version: str) -> Path:
    info = site / f"{name.replace('-', '_')}-{version}.dist-info"
    info.mkdir()
    (info / "METADATA").write_text(
        f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n", encoding="utf-8"
    )
    (info / "RECORD").write_text("", encoding="utf-8")
    return info


def test_read_versions_from_real_compiled_lock():
    pins = sync.locked_qt_versions(_ROOT / "requirements-dev.txt")
    assert {"pyside6", "pyside6-addons", "pyside6-essentials", "shiboken6"} <= pins.keys()


def test_coherent_but_wrong_qt_versions_fail_with_current_stamp(tmp_path, monkeypatch, capsys):
    venv, _ = _qt_environment(tmp_path, "6.11.3", "6.12.1")
    (tmp_path / "requirements.txt").write_text("pyside6==6.11.3\n", encoding="utf-8")
    digest = sync.requirements_digest(tmp_path)
    sync.write_stamp(venv, digest)
    monkeypatch.setattr(sync, "__file__", str(tmp_path / "scripts/sync_dev_environment.py"))
    monkeypatch.setattr(sync, "project_venv", lambda root, prefix=None: venv)
    monkeypatch.setattr(sync, "run_import_smoke", lambda interpreter: None)
    monkeypatch.setattr(sync, "pip_check_findings", lambda interpreter: ([], []))
    monkeypatch.setattr(sys, "argv", ["sync_dev_environment.py"])
    assert sync.main() == 1
    assert "installed version differs from the dev lock" in capsys.readouterr().err
    assert sync.stamp_matches(venv, digest)


def test_qt_versions_reject_unlocked_and_duplicate_distributions(tmp_path):
    venv, site = _qt_environment(tmp_path, "6.11.3", "6.11.3")
    lock = venv.parent / "requirements-dev.txt"
    assert sync.qt_version_problems(site, lock) == []
    _qt_dist(site, "pyside6-pdf", "6.12.1.140")
    _qt_dist(site, "shiboken6", "6.12.1")
    assert sync.qt_version_problems(site, lock) == [
        "shiboken6: multiple installed Qt distributions",
        "unexpected PySide6/Shiboken distribution outside the dev lock",
    ]


def test_qt_versions_reject_missing_or_invalid_metadata(tmp_path):
    venv, site = _qt_environment(tmp_path, "6.11.3", "6.11.3")
    lock = venv.parent / "requirements-dev.txt"
    (site / "shiboken6-6.11.3.dist-info" / "METADATA").unlink()
    assert sync.qt_version_problems(site, lock) == [
        "could not verify Qt distributions against the dev lock"
    ]
    (site / "shiboken6-6.11.3.dist-info" / "RECORD").unlink()
    (site / "shiboken6-6.11.3.dist-info").rmdir()
    assert sync.qt_version_problems(site, lock) == ["shiboken6: locked Qt distribution is missing"]


def test_pip_execution_error_does_not_write_stamp_or_print_paths(tmp_path, monkeypatch, capsys):
    venv, _ = _qt_environment(tmp_path, "6.11.3", "6.11.3")
    (tmp_path / "requirements.txt").write_text("pyside6==6.11.3\n", encoding="utf-8")
    monkeypatch.setattr(sync, "__file__", str(tmp_path / "scripts/sync_dev_environment.py"))
    monkeypatch.setattr(sync, "project_venv", lambda root, prefix=None: venv)
    monkeypatch.setattr(sync, "run_import_smoke", lambda interpreter: None)
    monkeypatch.setattr(sys, "argv", ["sync_dev_environment.py"])

    def fake_run(cmd, **kwargs):
        if "install" in cmd:
            return subprocess.CompletedProcess(cmd, 0)
        return subprocess.CompletedProcess(
            cmd, 1, stderr="/private/synthetic/path/python: No module named pip"
        )

    monkeypatch.setattr(sync.subprocess, "run", fake_run)
    assert sync.main() == 1
    assert not (venv / sync.STAMP_NAME).exists()
    err = capsys.readouterr().err
    assert sync._PIP_CHECK_FAILED in err
    assert "/private/synthetic/path" not in err
