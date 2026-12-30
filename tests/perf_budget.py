"""Timing helpers for tests that assert scaling rather than raw speed.

The suite runs under ``pytest-cov`` with ``-n auto`` on shared hardware, so an
absolute wall-clock budget measures scheduler contention as much as the code
under test: the same parse can take tens of milliseconds on an idle laptop and
seconds on a loaded machine. These helpers compare two sizes inside one
process instead, using CPU time so that waiting for a busy machine does not
count. Alternating the two measurements keeps a load spike from landing on only
one of them, and keeping the fastest observation of each discards a one-off
stall without hiding a regression that slows every run. Cyclic GC is suspended
during each sample so allocation-triggered collections are not measured as
algorithm cost.
"""

from __future__ import annotations

import gc
import math
import threading
import time
from collections.abc import Callable

# Windows advances process_time in steps of about 16 ms, so each measurement
# must span many steps for the ratio between two of them to mean anything.
_MIN_SAMPLE_SECONDS = 0.2
_GC_STATE_LOCK = threading.Lock()


def _cpu_seconds_per_call(func: Callable[[], object]) -> float:
    """Run ``func`` until the sample is long enough; return CPU time per call.

    Cyclic GC is paused for the sample under a lock. Collections triggered by
    allocation counts rather than by the workload add superlinear CPU spikes to
    larger Qt trees and made the Windows scaling gate flaky. The exact GC state
    observed on entry is restored in ``finally``, even if ``func`` toggled it.
    """
    with _GC_STATE_LOCK:
        gc_was_enabled = gc.isenabled()
        try:
            gc.disable()
            calls = 0
            start = time.process_time()
            while True:
                func()
                # A callback that re-enables GC must not contaminate the rest
                # of the sample.
                gc.disable()
                calls += 1
                elapsed = time.process_time() - start
                if elapsed >= _MIN_SAMPLE_SECONDS:
                    return elapsed / calls
        finally:
            if gc_was_enabled:
                gc.enable()
            else:
                gc.disable()


def fastest_pair(
    first: Callable[[], object],
    second: Callable[[], object],
    *,
    repeats: int = 3,
) -> tuple[float, float]:
    """Time two operations alternately; return each one's fastest CPU time.

    Args:
        first: The smaller workload.
        second: The larger workload.
        repeats: Number of alternations. Must be at least two so both
            operations are timed in both orders and each gets a warm run.

    Returns:
        ``(first_seconds, second_seconds)``, each the minimum per-call CPU time.
    """
    if repeats < 2:
        raise ValueError(
            "repeats must be at least 2 to warm and cross-check both operations"
        )

    first_best = math.inf
    second_best = math.inf
    for index in range(repeats):
        order = ((first, True), (second, False))
        if index % 2:
            order = tuple(reversed(order))
        for func, is_first in order:
            elapsed = _cpu_seconds_per_call(func)
            if is_first:
                first_best = min(first_best, elapsed)
            else:
                second_best = min(second_best, elapsed)
    return first_best, second_best


def assert_near_linear(
    small_seconds: float,
    large_seconds: float,
    *,
    size_ratio: float,
    allowance: float,
    label: str,
) -> None:
    """Assert that growth stayed within ``size_ratio * allowance``.

    ``size_ratio`` is how much more work the larger measurement does. Linear
    growth costs ``size_ratio`` times as much; quadratic growth costs
    ``size_ratio ** 2``. The allowance covers cache, allocator, and scheduling
    noise that CPU time still sees, so pick it below ``size_ratio`` (otherwise a quadratic regression
    still passes).

    Args:
        small_seconds: Fastest CPU time for the smaller workload.
        large_seconds: Fastest CPU time for the larger workload.
        size_ratio: Larger workload size divided by smaller workload size.
        allowance: Permitted multiple above linear growth.
        label: Operation name for the failure message.
    """
    assert small_seconds > 0.0, f"{label}: smaller measurement was not positive"
    observed = large_seconds / small_seconds
    limit = size_ratio * allowance
    assert observed < limit, (
        f"{label}: {observed:.2f}x CPU time for {size_ratio:g}x work "
        f"(limit {limit:.1f}x; small={small_seconds * 1000:.1f} ms, "
        f"large={large_seconds * 1000:.1f} ms). Time grew faster than the "
        "workload; this is a scaling regression, not machine load."
    )
