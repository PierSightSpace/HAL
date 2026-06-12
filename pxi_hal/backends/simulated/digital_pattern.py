"""Simulated DigitalPattern — records generated patterns; scriptable acquisition."""

from __future__ import annotations

from collections import deque
from typing import Sequence

from pxi_hal.capabilities.digital_pattern import DigitalPattern


class SimulatedDigitalPattern(DigitalPattern):
    def __init__(self, *, channel=None, num_lines=8):
        super().__init__(channel=channel, num_lines=num_lines)
        self.generated: list[dict] = []          # write_pattern calls, in order
        self._scripted: deque[list[int]] = deque()

    def _open(self) -> None:
        pass

    def _close(self) -> None:
        pass

    def write_pattern(self, samples: Sequence[int], clock_hz: float) -> None:
        self._require_open()
        self.generated.append({"samples": list(samples), "clock_hz": float(clock_hz)})

    def acquire_pattern(self, num_samples: int, clock_hz: float) -> list[int]:
        self._require_open()
        if self._scripted:
            return self._scripted.popleft()
        return [0] * num_samples

    # --- test scripting / assertion helpers ---
    def set_next_acquisition(self, samples: Sequence[int]) -> None:
        self._scripted.append(list(samples))

    @property
    def last(self) -> dict | None:
        return self.generated[-1] if self.generated else None

    def assert_wrote_pattern(self, samples=None, clock_hz=None) -> None:
        assert self.generated, "no pattern was generated"
        last = self.last
        if samples is not None:
            assert last["samples"] == list(samples), \
                f"samples {last['samples']} != expected {list(samples)}"
        if clock_hz is not None:
            assert last["clock_hz"] == float(clock_hz), \
                f"clock_hz {last['clock_hz']} != expected {clock_hz}"
