"""AnalogOutput — analog voltage/current generation.

One interface serves both the low-channel-count NI PXI-6323 AO and the
high-channel-count NI PXI-6739: a channel is a channel. Nothing card-specific
(banking, simultaneous update) leaks into this contract — those belong inside the
real adapter. ``limits``, when set, are enforced on write to protect the DUT.
"""

from __future__ import annotations

from abc import abstractmethod
from typing import Sequence

from pxi_hal.capabilities.resource import Resource
from pxi_hal.capabilities.scaling import Limits, Scale


class AnalogOutput(Resource):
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

    def _check_limits(self, value: float) -> None:
        """Raise if a write would exceed configured limits (DUT protection)."""
        if self._limits is not None and not self._limits.contains(value):
            raise ValueError(
                f"output {value} on channel {self._channel!r} exceeds limits "
                f"[{self._limits.min}, {self._limits.max}]"
            )

    @abstractmethod
    def write(self, value: float) -> None:
        """Drive a single value (engineering units)."""

    @abstractmethod
    def write_many(self, values: Sequence[float], sample_rate: float | None = None) -> None:
        """Drive a buffer of values, optionally clocked at ``sample_rate``."""
