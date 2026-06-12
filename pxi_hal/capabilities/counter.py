"""Counter — edge counting and frequency measurement (e.g. NI PXI-6323 CTR).

Backed on real hardware by NI-DAQmx counter channels.
"""

from __future__ import annotations

from abc import abstractmethod
from enum import Enum

from pxi_hal.capabilities.resource import Resource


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
            raise ValueError(
                f"invalid edge {value!r}; expected 'rising' or 'falling'"
            ) from None


class Counter(Resource):
    def __init__(self, *, channel: str | None = None,
                 edge: "Edge | str" = Edge.RISING) -> None:
        super().__init__()
        self._channel = channel
        self._edge = Edge.coerce(edge)

    @property
    def channel(self) -> str | None:
        return self._channel

    @property
    def edge(self) -> Edge:
        return self._edge

    @abstractmethod
    def count_edges(self) -> int:
        """Return the accumulated edge count since the last reset."""

    @abstractmethod
    def measure_frequency(self) -> float:
        """Return the measured input frequency in Hz."""

    @abstractmethod
    def reset(self) -> None:
        """Reset the accumulated count to zero."""
