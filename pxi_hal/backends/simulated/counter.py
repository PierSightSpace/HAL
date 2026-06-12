"""Simulated Counter — scriptable counts and frequencies."""

from __future__ import annotations

from collections import deque

from pxi_hal.capabilities.counter import Counter
from pxi_hal.validation import require_non_negative


def _require_count_value(value: int) -> int:
    if int(value) < 0:
        raise ValueError(f"edge count must be >= 0, got {value!r}")
    return int(value)


class SimulatedCounter(Counter):
    def __init__(self, *, channel=None, edge="rising", mode="count"):
        super().__init__(channel=channel, edge=edge, mode=mode)
        self._count = 0
        self._scripted_counts: deque[int] = deque()
        self._scripted_freqs: deque[float] = deque()
        self._frequency = 0.0

    def _open(self) -> None:
        pass

    def _close(self) -> None:
        pass

    def count_edges(self) -> int:
        self._require_open()
        if self._scripted_counts:
            return self._scripted_counts.popleft()
        return self._count

    def measure_frequency(self) -> float:
        self._require_open()
        if self._scripted_freqs:
            return self._scripted_freqs.popleft()
        return self._frequency

    def reset(self) -> None:
        self._require_open()
        self._count = 0
        self._scripted_counts.clear()  # counts represent readings since last reset

    # --- test scripting helpers (not part of the HAL contract) ---
    def set_next_count(self, *values: int) -> None:
        self._scripted_counts.extend(_require_count_value(v) for v in values)

    def set_count(self, value: int) -> None:
        self._count = _require_count_value(value)

    def set_next_frequency(self, *values: float) -> None:
        self._scripted_freqs.extend(require_non_negative("frequency", v) for v in values)
