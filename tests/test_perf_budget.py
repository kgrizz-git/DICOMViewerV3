"""Tests for the scaling measurement helpers in tests/perf_budget.py."""

from __future__ import annotations

import gc
import threading
import time
from collections.abc import Callable, Iterator

import perf_budget
import pytest
from perf_budget import fastest_pair


@pytest.fixture(autouse=True)
def _restore_gc_state() -> Iterator[None]:
    """Restore the process GC state after each test."""
    was_enabled = gc.isenabled()
    yield
    if was_enabled:
        gc.enable()
    else:
        gc.disable()


def test_fastest_pair_suspends_cyclic_gc_and_restores_state(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(perf_budget, "_MIN_SAMPLE_SECONDS", 0.0)
    gc.enable()
    states: list[bool] = []

    def observe() -> None:
        states.append(gc.isenabled())

    fastest_pair(observe, observe, repeats=2)
    assert states
    assert not any(states)
    assert gc.isenabled()


def test_fastest_pair_keeps_gc_disabled_when_caller_disabled_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(perf_budget, "_MIN_SAMPLE_SECONDS", 0.0)
    gc.disable()
    states: list[bool] = []

    def observe() -> None:
        states.append(gc.isenabled())

    fastest_pair(observe, observe, repeats=2)
    assert states
    assert not any(states)
    assert not gc.isenabled()


def test_fastest_pair_restores_gc_after_an_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(perf_budget, "_MIN_SAMPLE_SECONDS", 0.0)
    gc.enable()

    def boom() -> None:
        assert not gc.isenabled()
        raise RuntimeError("boom")

    assert gc.isenabled()
    with pytest.raises(RuntimeError, match="boom"):
        fastest_pair(boom, boom, repeats=2)
    assert gc.isenabled()


@pytest.mark.parametrize(
    ("initial_enabled", "toggle"),
    [(True, gc.disable), (False, gc.enable)],
)
def test_fastest_pair_restores_gc_state_when_callback_toggles_it(
    monkeypatch: pytest.MonkeyPatch,
    initial_enabled: bool,
    toggle: Callable[[], None],
) -> None:
    monkeypatch.setattr(perf_budget, "_MIN_SAMPLE_SECONDS", 0.0)
    if initial_enabled:
        gc.enable()
    else:
        gc.disable()

    fastest_pair(toggle, toggle, repeats=2)
    assert gc.isenabled() is initial_enabled


def test_fastest_pair_re_disables_gc_after_a_callback_enables_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(perf_budget, "_MIN_SAMPLE_SECONDS", 0.005)
    gc.enable()
    states: list[bool] = []

    def enable_gc() -> None:
        states.append(gc.isenabled())
        gc.enable()

    fastest_pair(enable_gc, enable_gc, repeats=2)
    assert len(states) > 1
    assert not any(states)
    assert gc.isenabled()


def test_fastest_pair_serializes_samples_across_threads(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(perf_budget, "_MIN_SAMPLE_SECONDS", 0.0)
    active = 0
    max_active = 0
    state_lock = threading.Lock()

    def work() -> None:
        nonlocal active, max_active
        with state_lock:
            active += 1
            max_active = max(max_active, active)
        time.sleep(0.005)
        with state_lock:
            active -= 1

    threads = [
        threading.Thread(target=fastest_pair, args=(work, work)) for _ in range(2)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert max_active == 1
