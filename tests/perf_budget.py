"""Timing helpers for tests that assert scaling rather than raw speed.

The suite runs under ``pytest-cov`` with ``-n auto`` on shared hardware, so an
absolute wall-clock budget measures scheduler contention as much as the code
under test: the same parse can take tens of milliseconds on an idle laptop and
seconds on a loaded machine. These helpers compare two sizes inside one
process instead. Alternating the two measurements keeps a load spike from
landing on only one of them, and keeping the fastest observation of each
discards a one-off stall without hiding a regression that slows every run.
"""

from __future__ import annotations

import math
import time
from collections.abc import Callable


def fastest_pair(
    first: Callable[[], object],
    second: Callable[[], object],
    *,
    repeats: int = 3,
) -> tuple[float, float]:
    """Time two operations alternately; return each one's fastest run.

    Args:
        first: The smaller workload.
        second: The larger workload.
        repeats: Number of alternations. Must be at least two so both
            operations are timed in both orders and each gets a warm run.

    Returns:
        ``(first_seconds, second_seconds)``, each the minimum observation.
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
            start = time.perf_counter()
            func()
            elapsed = time.perf_counter() - start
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
    noise, so pick it below ``size_ratio`` (otherwise a quadratic regression
    still passes).

    Args:
        small_seconds: Fastest time for the smaller workload.
        large_seconds: Fastest time for the larger workload.
        size_ratio: Larger workload size divided by smaller workload size.
        allowance: Permitted multiple above linear growth.
        label: Operation name for the failure message.
    """
    assert small_seconds > 0.0, f"{label}: smaller measurement was not positive"
    observed = large_seconds / small_seconds
    limit = size_ratio * allowance
    assert observed < limit, (
        f"{label}: {observed:.2f}x time for {size_ratio:g}x work "
        f"(limit {limit:.1f}x; small={small_seconds * 1000:.1f} ms, "
        f"large={large_seconds * 1000:.1f} ms). Time grew faster than the "
        "workload; this is a scaling regression, not machine load."
    )
