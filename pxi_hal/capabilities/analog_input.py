"""AnalogInput — analog voltage/current measurement (e.g. NI PXI-6323 AI).

Backed on real hardware by NI-DAQmx. Per-signal config:
- ``scale``  (raw->engineering units; applied by the real adapter, see scaling.py)
- ``limits`` (expected engineering-unit range for pass/fail via in_limits)
- ``terminal_config`` (rse / nrse / differential / pseudodifferential / default):
  MUST match the physical wiring. There is no safe universal default — a wrong
  terminal config silently mismeasures (e.g. differential on a single-ended
  source reads the wrong pin pair). Set it per signal.
- ``input_min`` / ``input_max``: the ADC input voltage range in volts. Defaults to
  the 6323's full +/-10 V (never clips; tighten for better resolution). This is
  the hardware range, distinct from ``limits`` (engineering-unit pass/fail).
"""

from __future__ import annotations

from abc import abstractmethod

from pxi_hal.capabilities.resource import Resource
from pxi_hal.capabilities.scaling import Limits, Scale
from pxi_hal.errors import ConfigError

TERMINAL_CONFIGS = ("default", "rse", "nrse", "differential", "pseudodifferential")


class AnalogInput(Resource):
    def __init__(self, *, channel: str | None = None,
                 scale: "Scale | dict | None" = None,
                 limits: "Limits | dict | list | None" = None,
                 terminal_config: str = "default",
                 input_min: float = -10.0,
                 input_max: float = 10.0) -> None:
        super().__init__()
        self._channel = channel
        self._scale = Scale.coerce(scale)
        self._limits = Limits.coerce(limits)

        tc = str(terminal_config).lower()
        if tc not in TERMINAL_CONFIGS:
            raise ConfigError(
                f"invalid terminal_config {terminal_config!r}; expected one of "
                f"{TERMINAL_CONFIGS}"
            )
        self._terminal_config = tc

        try:
            self._input_min = float(input_min)
            self._input_max = float(input_max)
        except (TypeError, ValueError):
            raise ConfigError(
                f"input_min/input_max must be numbers, got "
                f"{input_min!r}/{input_max!r}"
            ) from None
        if self._input_min >= self._input_max:
            raise ConfigError(
                f"input_min ({self._input_min}) must be < input_max ({self._input_max})"
            )

    @property
    def channel(self) -> str | None:
        return self._channel

    @property
    def scale(self) -> Scale:
        return self._scale

    @property
    def limits(self) -> Limits | None:
        return self._limits

    @property
    def terminal_config(self) -> str:
        return self._terminal_config

    @property
    def input_range(self) -> tuple[float, float]:
        return (self._input_min, self._input_max)

    @abstractmethod
    def read(self) -> float:
        """Read a single sample in engineering units."""

    @abstractmethod
    def read_many(self, count: int) -> list[float]:
        """Read ``count`` samples in engineering units."""

    def in_limits(self, value: float) -> bool:
        """True if ``value`` is within configured limits (or no limits set)."""
        return self._limits is None or self._limits.contains(value)
