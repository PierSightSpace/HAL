"""AnalogInput — analog voltage/current measurement (e.g. NI PXI-6323 AI).

Backed on real hardware by NI-DAQmx. ``scale`` (raw->engineering units) and
``limits`` (expected range) are optional per-signal metadata; ``in_limits()`` is a
convenience for test-case pass/fail checks.
"""

from __future__ import annotations

from abc import abstractmethod

from pxi_hal.capabilities.resource import Resource
from pxi_hal.capabilities.scaling import Limits, Scale


class AnalogInput(Resource):
    def __init__(self, *, channel: str | None = None,
                 scale: "Scale | dict | None" = None,
                 limits: "Limits | dict | list | None" = None) -> None:
        super().__init__()
        self._channel = channel
        self._scale = Scale.coerce(scale)
        self._limits = Limits.coerce(limits)

    @property
    def channel(self) -> str | None:
        return self._channel

    @property
    def scale(self) -> Scale:
        return self._scale

    @property
    def limits(self) -> Limits | None:
        return self._limits

    @abstractmethod
    def read(self) -> float:
        """Read a single sample in engineering units."""

    @abstractmethod
    def read_many(self, count: int) -> list[float]:
        """Read ``count`` samples in engineering units."""

    def in_limits(self, value: float) -> bool:
        """True if ``value`` is within configured limits (or no limits set)."""
        return self._limits is None or self._limits.contains(value)
