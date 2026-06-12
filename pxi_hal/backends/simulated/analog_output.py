"""Simulated AnalogOutput — records writes; enforces limits like the real one."""

from __future__ import annotations

from typing import Sequence

from pxi_hal.capabilities.analog_output import AnalogOutput


class SimulatedAnalogOutput(AnalogOutput):
    def __init__(self, *, channel=None, scale=None, limits=None):
        super().__init__(channel=channel, scale=scale, limits=limits)
        self.writes: list[float] = []          # single-value writes, in order
        self.buffers: list[list[float]] = []   # write_many buffers, in order

    def _open(self) -> None:
        pass

    def _close(self) -> None:
        pass

    def write(self, value: float) -> None:
        self._require_open()
        value = float(value)
        self._check_limits(value)  # same DUT-protection check the real adapter uses
        self.writes.append(value)

    def write_many(self, values: Sequence[float], sample_rate: float | None = None) -> None:
        self._require_open()
        buf = [float(v) for v in values]
        for v in buf:
            self._check_limits(v)
        self.buffers.append(buf)

    # --- test assertion helpers ---
    @property
    def last(self) -> float | None:
        return self.writes[-1] if self.writes else None

    def assert_wrote(self, *expected: float) -> None:
        exp = [float(v) for v in expected]
        assert self.writes == exp, f"writes {self.writes} != expected {exp}"
