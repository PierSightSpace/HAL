"""Numeric input guards shared by capability implementations.

The simulator must reject values that real hardware could never accept — NaN/inf,
non-positive sample rates, negative counts, zero-or-negative acquisition sizes.
Otherwise a test passes against the sim and fails on the bench. These helpers are
the single place that discipline lives; both simulated and (future) real adapters
call them, so sim and real reject the same inputs.
"""

from __future__ import annotations

import math


def require_finite(name: str, value: float) -> float:
    v = float(value)
    if not math.isfinite(v):
        raise ValueError(f"{name} must be a finite number, got {value!r}")
    return v


def require_positive(name: str, value: float) -> float:
    v = require_finite(name, value)
    if v <= 0:
        raise ValueError(f"{name} must be > 0, got {value!r}")
    return v


def require_non_negative(name: str, value: float) -> float:
    v = require_finite(name, value)
    if v < 0:
        raise ValueError(f"{name} must be >= 0, got {value!r}")
    return v


def require_count(name: str, n: int) -> int:
    """Require a positive integer sample/acquisition count (rejects 0, negatives,
    bools, and floats)."""
    if isinstance(n, bool) or not isinstance(n, int) or n < 1:
        raise ValueError(f"{name} must be a positive integer, got {n!r}")
    return n
