"""AnalogOutput — analog voltage/current generation.

One interface serves both the low-channel-count NI PXI-6323 AO and the
high-channel-count NI PXI-6739: a channel is a channel. Nothing card-specific
(banking, simultaneous update) leaks into this contract — those belong inside the
real adapter. ``limits``, when set, are enforced on write to protect the DUT.
"""

from __future__ import annotations

import math
from abc import abstractmethod
from typing import Sequence

from pxi_hal.capabilities.resource import Resource
from pxi_hal.capabilities.scaling import Limits, Scale
from pxi_hal.errors import ConfigError, LimitError


class AnalogOutput(Resource):
    def __init__(self, *, channel: str | None = None,
                 scale: "Scale | dict | None" = None,
                 limits: "Limits | dict | list | None" = None,
                 safe: float | None = None) -> None:
        super().__init__()
        self._channel = channel
        self._scale = Scale.coerce(scale)
        self._limits = Limits.coerce(limits)
        # Safe value (engineering units): driven at TestBench start/stop and on
        # any bridge fault. Must itself satisfy the limits — a safe value that the
        # limit check would reject could never be applied. Optional here; config
        # parsing makes it mandatory for every configured output.
        if safe is None:
            self._safe: float | None = None
        else:
            if isinstance(safe, bool):
                raise ConfigError(f"AnalogOutput {channel!r} safe value must be a number")
            try:
                self._safe = self._check_value(safe)
            except (LimitError, TypeError, ValueError) as exc:
                raise ConfigError(f"AnalogOutput {channel!r} safe value invalid: {exc}") from None

    @property
    def safe(self) -> float | None:
        """Configured safe value (engineering units), or None."""
        return self._safe

    def drive_safe(self) -> None:
        """Drive the output to its safe value (no-op when closed)."""
        if not self.is_open:
            return
        if self._safe is None:
            raise ConfigError(
                f"AnalogOutput {self._channel!r} has no 'safe' value; refusing to "
                f"guess a safe voltage"
            )
        self.write(self._safe)

    @property
    def channel(self) -> str | None:
        return self._channel

    @property
    def scale(self) -> Scale:
        return self._scale

    @property
    def limits(self) -> Limits | None:
        return self._limits

    def _check_value(self, value: float) -> float:
        """Validate a single output value: finite and within configured limits
        (engineering units). Raises LimitError on a limit breach (DUT protection)."""
        v = float(value)
        if not math.isfinite(v):
            raise LimitError(f"output {value!r} on channel {self._channel!r} is not finite")
        if self._limits is not None and not self._limits.contains(v):
            raise LimitError(
                f"output {v} on channel {self._channel!r} exceeds limits "
                f"[{self._limits.min}, {self._limits.max}]"
            )
        return v

    @abstractmethod
    def write(self, value: float) -> None:
        """Drive a single value (engineering units)."""

    @abstractmethod
    def write_many(self, values: Sequence[float], sample_rate: float | None = None) -> None:
        """Drive a buffer of values (engineering units).

        ``sample_rate=None`` means software-timed sequential writes (as fast as
        the driver allows); a positive value means hardware-clocked finite
        generation at that rate."""
