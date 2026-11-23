"""Simulated AnalogOutput — records writes; enforces limits like the real one.

``writes`` holds only caller-commanded single-value writes; safe-state drives
(TestBench start/stop, bridge faults) appear only in ``history`` as
``("safe", value)``. ``value`` is the current output (None until first driven).
"""

from __future__ import annotations

from typing import Sequence

from pxi_hal.capabilities.analog_output import AnalogOutput
from pxi_hal.validation import require_count, require_positive


class SimulatedAnalogOutput(AnalogOutput):
    def __init__(self, *, channel=None, scale=None, limits=None, safe=None):
        super().__init__(channel=channel, scale=scale, limits=limits, safe=safe)
        self.writes: list[float] = []          # single-value writes, in order
        self.buffers: list[dict] = []          # write_many calls: {values, sample_rate}
        self.history: list[tuple[str, float]] = []  # ("write"|"safe", value), in order
        self._value: float | None = None
        self._driving_safe = False

    def _open(self) -> None:
        pass

    def _close(self) -> None:
        pass

    def write(self, value: float) -> None:
        self._require_open()
        # same finite + DUT-protection limit check the real adapter uses
        v = self._check_value(value)
        self._value = v
        if self._driving_safe:
            self.history.append(("safe", v))
        else:
            self.writes.append(v)
            self.history.append(("write", v))

    def drive_safe(self) -> None:
        self._driving_safe = True
        try:
            super().drive_safe()
        finally:
            self._driving_safe = False

    def write_many(self, values: Sequence[float], sample_rate: float | None = None) -> None:
        self._require_open()
        buf = [self._check_value(v) for v in values]
        require_count("write_many length", len(buf))
        if sample_rate is not None:
            require_positive("sample_rate", sample_rate)
        self.buffers.append({"values": buf, "sample_rate": sample_rate})
        self._value = buf[-1]

    # --- test assertion helpers (not part of the HAL contract) ---
    @property
    def value(self) -> float | None:
        """Current output value (last driven, safe or commanded)."""
        return self._value

    @property
    def last(self) -> float | None:
        return self.writes[-1] if self.writes else None

    def assert_wrote(self, *expected: float) -> None:
        exp = [float(v) for v in expected]
        assert self.writes == exp, f"writes {self.writes} != expected {exp}"
