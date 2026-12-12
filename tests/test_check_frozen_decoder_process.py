"""Real-process tests for the frozen decoder checker's timeout kill.

These start actual ``/bin/sh`` smokes and kill them with the real
``_kill_process_tree``. The fake-process contract tests stay in
``tests/test_check_frozen_decoder.py``.
"""

from __future__ import annotations

import contextlib
import importlib.util
import os
import signal
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[1]
_SPEC = importlib.util.spec_from_file_location(
    "check_frozen_decoder", _ROOT / "scripts" / "check_frozen_decoder.py"
)
assert _SPEC is not None
assert _SPEC.loader is not None
_MODULE = importlib.util.module_from_spec(_SPEC)
sys.modules.setdefault("check_frozen_decoder", _MODULE)
_SPEC.loader.exec_module(_MODULE)

pytestmark = pytest.mark.skipif(os.name == "nt", reason="POSIX process-group tests")

_POLL_INTERVAL_SECONDS = 0.02
_READINESS_TIMEOUT_SECONDS = 30.0
_DEATH_TIMEOUT_SECONDS = 10.0


def _process_state(pid: int) -> str:
    """Return the POSIX state field for *pid*, or "" when it no longer exists."""
    try:
        result = subprocess.run(
            ["ps", "-o", "stat=", "-p", str(pid)],
            capture_output=True,
            check=False,
            text=True,
            timeout=_DEATH_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired:
        return ""
    return result.stdout.strip()


def _process_alive(pid: int) -> bool:
    """Signalable and not a zombie still waiting for launchd/init to reap it."""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    # kill(pid, 0) already succeeded, so an empty state means ``ps`` itself
    # failed under load: report alive rather than risk a false "dead".
    return not _process_state(pid).startswith("Z")


def _read_pid(path: Path) -> int | None:
    """The complete pid from *path*, or None while it is missing or still empty."""
    try:
        text = path.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return int(text) if text.isdigit() else None


def _wait_until(predicate: Callable[[], bool], timeout: float, message: str) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(_POLL_INTERVAL_SECONDS)
    assert predicate(), message


def _force_reap(process: subprocess.Popen[bytes]) -> None:
    """Kill what is left of the smoke and never block on an escaped pipe holder."""
    if process.returncode is not None:
        return
    _MODULE._kill_process_tree(process)
    try:
        process.communicate(timeout=_DEATH_TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired:
        process.kill()
        for stream in (process.stdout, process.stderr):
            if stream is not None:
                stream.close()
        # Teardown must not mask the test's real failure with a second timeout.
        with contextlib.suppress(subprocess.TimeoutExpired):
            process.wait(timeout=_DEATH_TIMEOUT_SECONDS)


def _write_sleeping_smoke(path: Path) -> None:
    path.write_text(
        '#!/bin/sh\nsleep 30 &\necho $! > "$(dirname "$0")/descendant.pid"\nsleep 30\n',
        encoding="utf-8",
    )
    path.chmod(0o755)


def test_real_process_group_kill_kills_sleeping_descendant(tmp_path: Path) -> None:
    """The real group kill must take out the grandchild holding the smoke pipes.

    The smoke is started directly so the kill is ordered after the script
    reported a complete pid; ``_run_smoke``'s timeout wiring is covered by
    ``test_timeout_kills_process_tree`` and
    ``test_real_timeout_kills_smoke_that_never_writes_a_report``.
    """
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    executable = bundle / "fake-smoke"
    _write_sleeping_smoke(executable)
    pid_file = bundle / "descendant.pid"

    descendant: int | None = None
    process = _MODULE._spawn_smoke(executable, tmp_path)
    try:
        _wait_until(
            lambda: _read_pid(pid_file) is not None,
            _READINESS_TIMEOUT_SECONDS,
            "fake smoke never wrote a complete descendant.pid",
        )
        descendant = _read_pid(pid_file)
        assert descendant is not None
        pid = descendant
        assert _process_alive(pid)

        _MODULE._kill_process_tree(process)

        # EOF can only arrive once the descendant is gone: it holds the
        # inherited write ends, so a surviving grandchild blocks this call.
        assert process.communicate(timeout=_DEATH_TIMEOUT_SECONDS) == (b"", b"")

        _wait_until(
            lambda: not _process_alive(pid),
            _DEATH_TIMEOUT_SECONDS,
            f"descendant {pid} survived the process-group kill",
        )
    finally:
        if descendant is not None:
            try:
                os.kill(descendant, getattr(signal, "SIGKILL", signal.SIGTERM))
            except (ProcessLookupError, PermissionError):
                pass
        _force_reap(process)


def test_real_timeout_kills_smoke_that_never_writes_a_report(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """`_run_smoke`'s timeout path must really kill and reap the direct child."""
    executable = tmp_path / "fake-smoke"
    executable.write_text("#!/bin/sh\nsleep 30\n", encoding="utf-8")
    executable.chmod(0o755)

    real_spawn = _MODULE._spawn_smoke
    spawned: list[int] = []

    def recording_spawn(
        executable_path: Path, fixtures: Path
    ) -> subprocess.Popen[bytes]:
        process = real_spawn(executable_path, fixtures)
        spawned.append(process.pid)
        return process

    monkeypatch.setattr(_MODULE, "_spawn_smoke", recording_spawn)

    outcome = _MODULE._run_smoke(executable, tmp_path, 1)

    assert outcome.timed_out is True
    assert outcome.exit_code is None
    assert len(spawned) == 1
    _wait_until(
        lambda: not _process_alive(spawned[0]),
        _DEATH_TIMEOUT_SECONDS,
        "timed-out smoke process survived the group kill",
    )
