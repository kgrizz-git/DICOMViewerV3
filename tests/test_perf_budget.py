"""Tests for the scaling measurement helpers in tests/perf_budget.py."""

from __future__ import annotations

import gc

import perf_budget
import pytest
from perf_budget import fastest_pair


def test_fastest_pair_suspends_cyclic_gc_and_restores_state(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(perf_budget, "_MIN_SAMPLE_SECONDS", 0.0)
    states: list[bool] = []

    def observe() -> None:
        states.append(gc.isenabled())

    assert gc.isenabled()
    fastest_pair(observe, observe, repeats=2)
    assert states
    assert not any(states)
    assert gc.isenabled()


def test_fastest_pair_keeps_gc_disabled_when_caller_disabled_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(perf_budget, "_MIN_SAMPLE_SECONDS", 0.0)
    gc.disable()
    try:
        fastest_pair(lambda: None, lambda: None, repeats=2)
        assert not gc.isenabled()
    finally:
        gc.enable()


def test_fastest_pair_restores_gc_after_an_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(perf_budget, "_MIN_SAMPLE_SECONDS", 0.0)

    def boom() -> None:
        raise RuntimeError("boom")

    assert gc.isenabled()
    with pytest.raises(RuntimeError, match="boom"):
        fastest_pair(boom, boom, repeats=2)
    assert gc.isenabled()
