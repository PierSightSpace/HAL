"""Counter — edge counting and frequency measurement (e.g. NI PXI-6323 CTR).

Backed on real hardware by NI-DAQmx counter channels.
"""

from __future__ import annotations

from abc import abstractmethod
from enum import Enum

from pxi_hal.capabilities.resource import Resource
from pxi_hal.errors import ConfigError


class Edge(Enum):
    RISING = "rising"
    FALLING = "falling"

    @classmethod
    def coerce(cls, value: "Edge | str") -> "Edge":
        if isinstance(value, cls):
            return value
        try:
            return cls(str(value).lower())
        except ValueError:
            raise ConfigError(
                f"invalid edge {value!r}; expected 'rising' or 'falling'"
            ) from None


class CounterMode(Enum):
    COUNT = "count"
    FREQUENCY = "frequency"

    @classmethod
    def coerce(cls, value: "CounterMode | str") -> "CounterMode":
        if isinstance(value, cls):
            return value
        try:
            return cls(str(value).lower())
        except ValueError:
            raise ConfigError(
                f"invalid counter mode {value!r}; expected 'count' or 'frequency'"
            ) from None


class Counter(Resource):
    """Edge counter / frequency meter.

    NOTE for the real (NI-DAQmx) adapter: one counter input task is configured
    for a single measurement type. ``mode`` declares which one this signal is
    for; the real adapter configures the task accordingly and the other method
    is unavailable on that instance. The simulator supports both for convenience.
    """

    def __init__(self, *, channel: str | None = None,
                 edge: "Edge | str" = Edge.RISING,
                 mode: "CounterMode | str" = CounterMode.COUNT) -> None:
        super().__init__()
        self._channel = channel
        self._edge = Edge.coerce(edge)
        self._mode = CounterMode.coerce(mode)

    @property
    def channel(self) -> str | None:
        return self._channel

    @property
    def edge(self) -> Edge:
        return self._edge

    @property
    def mode(self) -> CounterMode:
        return self._mode

    @abstractmethod
    def count_edges(self) -> int:
        """Return the accumulated edge count since the last reset (>= 0)."""

    @abstractmethod
    def measure_frequency(self) -> float:
        """Return the measured input frequency in Hz (>= 0)."""

    @abstractmethod
    def reset(self) -> None:
        """Reset the accumulated count to zero."""
