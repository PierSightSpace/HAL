"""Shared value-conditioning helpers for analog capabilities: linear scaling and
range limits. Both AnalogInput and AnalogOutput accept these as per-signal config.

Convention: ``limits`` are expressed in **engineering units** (the units the
caller reads/writes), and are checked against the value the caller passes.
``Scale`` maps between raw driver units and engineering units:
- AnalogInput  applies ``scale`` forward  (raw ADC -> engineering) via ``apply``.
- AnalogOutput applies ``scale`` backward (engineering -> raw DAC) via ``invert``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from pxi_hal.errors import ConfigError


@dataclass(frozen=True)
class Scale:
    """Linear transform between raw driver units and engineering units:
    ``engineering = gain * raw + offset``."""

    gain: float = 1.0
    offset: float = 0.0

    @classmethod
    def coerce(cls, value: "Scale | dict | None") -> "Scale":
        if value is None:
            return cls()
        if isinstance(value, cls):
            scale = value
        elif isinstance(value, dict):
            try:
                scale = cls(gain=float(value.get("gain", 1.0)),
                            offset=float(value.get("offset", 0.0)))
            except (TypeError, ValueError):
                raise ConfigError(
                    f"invalid scale {value!r}; gain/offset must be numbers"
                ) from None
        else:
            raise ConfigError(
                f"invalid scale {value!r}; expected {{gain, offset}} mapping"
            )
        if scale.gain == 0 or not math.isfinite(scale.gain):
            raise ConfigError(
                f"invalid scale gain {scale.gain!r}; must be non-zero and finite "
                f"(a zero gain is not invertible for analog output)"
            )
        return scale

    def apply(self, raw: float) -> float:
        """raw driver units -> engineering units."""
        return self.gain * raw + self.offset

    def invert(self, engineering: float) -> float:
        """engineering units -> raw driver units (inverse of apply)."""
        return (engineering - self.offset) / self.gain


@dataclass(frozen=True)
class Limits:
    """Inclusive [min, max] range in engineering units. Either bound may be None
    (open on that side)."""

    min: float | None = None
    max: float | None = None

    @classmethod
    def coerce(cls, value: "Limits | dict | list | tuple | None") -> "Limits | None":
        if value is None:
            return None
        if isinstance(value, cls):
            lo, hi = value.min, value.max
        elif isinstance(value, dict):
            lo, hi = value.get("min"), value.get("max")
        elif isinstance(value, (list, tuple)) and len(value) == 2:
            lo, hi = value
        else:
            raise ConfigError(
                f"invalid limits {value!r}; expected {{min, max}} or [min, max]"
            )
        lo = _opt_number("limits.min", lo)
        hi = _opt_number("limits.max", hi)
        if lo is not None and hi is not None and lo > hi:
            raise ConfigError(f"invalid limits: min ({lo}) > max ({hi})")
        return cls(min=lo, max=hi)

    def contains(self, value: float) -> bool:
        return ((self.min is None or value >= self.min)
                and (self.max is None or value <= self.max))


def _opt_number(name: str, value) -> float | None:
    if value is None:
        return None
    try:
        v = float(value)
    except (TypeError, ValueError):
        raise ConfigError(f"invalid {name} {value!r}; must be a number") from None
    if not math.isfinite(v):
        raise ConfigError(f"invalid {name} {value!r}; must be finite")
    return v
