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
from pxi_hal.errors import ConfigError, DirectionError


def coerce_level(state: object) -> int:
    """Normalize a line state to 0/1, rejecting impossible values.

    Accepts only bool, the ints 0/1, or 'high'/'low' (case-insensitive).
    Anything else (2, -1, [1], objects) raises ValueError — no caller may name a
    line state that real hardware could never produce."""
    if isinstance(state, bool):
        return int(state)
    if isinstance(state, str):
        s = state.lower()
        if s == "high":
            return 1
        if s == "low":
            return 0
        raise ValueError(f"invalid state {state!r}; expected 'high' or 'low'")
    if isinstance(state, int) and state in (0, 1):
        return state
    raise ValueError(
        f"invalid digital state {state!r}; expected 0, 1, bool, 'high', or 'low'"
    )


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
                 direction: "Direction | str" = Direction.OUTPUT,
                 safe: object = None) -> None:
        super().__init__()
        self._channel = channel
        self._direction = Direction.coerce(direction)
        # Safe level for an OUTPUT line: driven at TestBench start/stop and on any
        # bridge fault. Optional here (so a resource can be built standalone);
        # config parsing makes it mandatory for every configured output.
        if safe is None:
            self._safe: int | None = None
        else:
            if self._direction is Direction.INPUT:
                raise ConfigError(
                    f"DigitalIO input {channel!r} cannot have a 'safe' value; "
                    f"only outputs are driven"
                )
            try:
                self._safe = coerce_level(safe)
            except ValueError as exc:
                raise ConfigError(f"DigitalIO {channel!r} safe value: {exc}") from None

    @property
    def channel(self) -> str | None:
        return self._channel

    @property
    def direction(self) -> Direction:
        return self._direction

    @property
    def safe(self) -> int | None:
        """Configured safe level (0/1) for an output, or None."""
        return self._safe

    def drive_safe(self) -> None:
        """Drive an output line to its safe level (no-op for inputs/closed)."""
        if not self.is_open or self._direction is not Direction.OUTPUT:
            return
        if self._safe is None:
            raise ConfigError(
                f"DigitalIO output {self._channel!r} has no 'safe' value; refusing "
                f"to guess a safe level"
            )
        self.set_state(bool(self._safe))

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
