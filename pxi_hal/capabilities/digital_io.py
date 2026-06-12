"""DigitalIO — static digital I/O on a single line (e.g. NI PXI-6509).

This is *static* set/get: drive a line high/low, read a line's level. It is
deliberately separate from clocked digital pattern generation/acquisition
(``DigitalPattern``, PXI-6537), which has a fundamentally different model
(streamed vectors + sample clock).
"""

from __future__ import annotations

from abc import abstractmethod
from enum import Enum

from pxi_hal.capabilities.resource import Resource
from pxi_hal.errors import DirectionError


class Direction(Enum):
    """Whether a line is wired/configured as an input or an output."""

    INPUT = "input"
    OUTPUT = "output"

    @classmethod
    def coerce(cls, value: "Direction | str") -> "Direction":
        """Accept either a Direction or a case-insensitive string from config."""
        if isinstance(value, cls):
            return value
        try:
            return cls(str(value).lower())
        except ValueError:
            raise DirectionError(
                f"invalid direction {value!r}; expected 'input' or 'output'"
            ) from None


class DigitalIO(Resource):
    """Abstract single-line static digital I/O.

    Subclasses implement :meth:`set_state` and :meth:`read`. ``set_high`` /
    ``set_low`` are convenience wrappers. Output lines may be driven and read
    back; input lines may only be read.
    """

    def __init__(self, *, channel: str | None = None,
                 direction: "Direction | str" = Direction.OUTPUT) -> None:
        super().__init__()
        self._channel = channel
        self._direction = Direction.coerce(direction)

    @property
    def channel(self) -> str | None:
        return self._channel

    @property
    def direction(self) -> Direction:
        return self._direction

    def set_high(self) -> None:
        self.set_state(True)

    def set_low(self) -> None:
        self.set_state(False)

    @abstractmethod
    def set_state(self, high: bool) -> None:
        """Drive the line high (True) or low (False)."""

    @abstractmethod
    def read(self) -> int:
        """Return the line level as 0 or 1.

        On an INPUT line this is the measured level. On an OUTPUT line it is the
        last commanded state (a software shadow) — digital-output tasks are not
        hardware-readable, so output readback reflects what was last driven."""
