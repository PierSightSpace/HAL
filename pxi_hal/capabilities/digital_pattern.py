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

    def drive_safe(self) -> None:
        """Safe state for a pattern port = idle: no generation in progress.

        ``write_pattern`` is blocking and finite (it returns only after the last
        sample), so whenever control is back in Python no pattern is running and
        there is nothing to stop. This capability does NOT hold a level between
        patterns; what the lines do after a finite pattern ends (hold the last
        word, or tri-state) is card behaviour that must be measured — see
        docs/card-behaviour.md. A level that must be held (e.g. "SA1 deployed")
        belongs on a ``DigitalIO`` line, whose task stays open and which has a
        configured safe level."""

    @abstractmethod
    def write_pattern(self, samples: Sequence[int], clock_hz: float) -> None:
        """Generate a sequence of digital sample words at ``clock_hz``."""

    @abstractmethod
    def acquire_pattern(self, num_samples: int, clock_hz: float) -> list[int]:
        """Acquire ``num_samples`` digital sample words at ``clock_hz``."""
