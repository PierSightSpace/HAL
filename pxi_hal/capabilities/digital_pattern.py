"""DigitalPattern — clocked digital pattern generation/acquisition (NI PXI-6537).

Deliberately separate from DigitalIO (PXI-6509): this is *clocked* streaming of
digital sample words against a sample clock, not static line set/get. Backed on
real hardware by NI-DAQmx.
"""

from __future__ import annotations

from abc import abstractmethod
from typing import Sequence

from pxi_hal.capabilities.resource import Resource


class DigitalPattern(Resource):
    def __init__(self, *, channel: str | None = None, num_lines: int = 8) -> None:
        super().__init__()
        self._channel = channel
        self._num_lines = int(num_lines)

    @property
    def channel(self) -> str | None:
        return self._channel

    @property
    def num_lines(self) -> int:
        return self._num_lines

    @abstractmethod
    def write_pattern(self, samples: Sequence[int], clock_hz: float) -> None:
        """Generate a sequence of digital sample words at ``clock_hz``."""

    @abstractmethod
    def acquire_pattern(self, num_samples: int, clock_hz: float) -> list[int]:
        """Acquire ``num_samples`` digital sample words at ``clock_hz``."""
