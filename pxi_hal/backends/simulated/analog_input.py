"""Simulated AnalogInput — scriptable readings.

``set_next_read`` queues engineering-unit values the next reads return; once the
queue drains, reads return the configured constant (default 0.0). The ``scale``
metadata is stored (real adapters apply it raw->engineering) but not re-applied to
already-engineering scripted values, so tests stay predictable.
"""

from __future__ import annotations

from collections import deque

from pxi_hal.capabilities.analog_input import AnalogInput
from pxi_hal.validation import require_count


class SimulatedAnalogInput(AnalogInput):
    def __init__(self, *, channel=None, scale=None, limits=None, constant=0.0,
                 terminal_config="default", input_min=-10.0, input_max=10.0):
        # terminal_config / input range are hardware-config metadata: validated
        # and stored (so config is portable to the real backend) but not applied
        # by the simulator, which is scripted directly in engineering units.
        super().__init__(channel=channel, scale=scale, limits=limits,
                         terminal_config=terminal_config,
                         input_min=input_min, input_max=input_max)
        self._constant = float(constant)
        self._scripted: deque[float] = deque()

    def _open(self) -> None:
        pass

    def _close(self) -> None:
        pass

    def read(self) -> float:
        self._require_open()
        if self._scripted:
            return self._scripted.popleft()
        return self._constant

    def read_many(self, count: int) -> list[float]:
        self._require_open()
        require_count("read_many count", count)
        return [self.read() for _ in range(count)]

    # --- test scripting helpers (not part of the HAL contract) ---
    def set_next_read(self, *values: float) -> None:
        self._scripted.extend(float(v) for v in values)

    def set_constant(self, value: float) -> None:
        """Set the value returned once the scripted queue is empty."""
        self._constant = float(value)
