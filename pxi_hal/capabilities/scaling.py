"""Shared value-conditioning helpers for analog capabilities: linear scaling and
range limits. Both AnalogInput and AnalogOutput accept these as per-signal config.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Scale:
    """Linear transform applied between raw driver units and engineering units."""

    gain: float = 1.0
    offset: float = 0.0

    @classmethod
    def coerce(cls, value: "Scale | dict | None") -> "Scale":
        if value is None:
            return cls()
        if isinstance(value, cls):
            return value
        if isinstance(value, dict):
            return cls(gain=float(value.get("gain", 1.0)),
                       offset=float(value.get("offset", 0.0)))
        raise ValueError(
            f"invalid scale {value!r}; expected {{gain, offset}} mapping"
        )

    def apply(self, raw: float) -> float:
        return self.gain * raw + self.offset


@dataclass(frozen=True)
class Limits:
    """Optional inclusive [min, max] range. Either bound may be None (open)."""

    min: float | None = None
    max: float | None = None

    @classmethod
    def coerce(cls, value: "Limits | dict | list | tuple | None") -> "Limits | None":
        if value is None:
            return None
        if isinstance(value, cls):
            return value
        if isinstance(value, dict):
            return cls(min=value.get("min"), max=value.get("max"))
        if isinstance(value, (list, tuple)) and len(value) == 2:
            return cls(min=value[0], max=value[1])
        raise ValueError(
            f"invalid limits {value!r}; expected {{min, max}} or [min, max]"
        )

    def contains(self, value: float) -> bool:
        return ((self.min is None or value >= self.min)
                and (self.max is None or value <= self.max))
