"""WaveformGenerator — arbitrary/standard waveform generation (e.g. NI PXI-5412).

Backed on real hardware by NI-FGEN. Generates standard function waveforms
(sine/square/...) or arbitrary sample buffers on a single output channel.
"""

from __future__ import annotations

from abc import abstractmethod
from enum import Enum
from typing import Sequence

from pxi_hal.capabilities.resource import Resource
from pxi_hal.errors import ConfigError


class Waveform(Enum):
    SINE = "sine"
    SQUARE = "square"
    TRIANGLE = "triangle"
    RAMP_UP = "ramp_up"
    RAMP_DOWN = "ramp_down"
    DC = "dc"
    NOISE = "noise"

    @classmethod
    def coerce(cls, value: "Waveform | str") -> "Waveform":
        if isinstance(value, cls):
            return value
        try:
            return cls(str(value).lower())
        except ValueError:
            raise ConfigError(
                f"invalid waveform {value!r}; expected one of "
                f"{[w.value for w in cls]}"
            ) from None


class WaveformGenerator(Resource):
    """Abstract single-channel waveform generator."""

    def __init__(self, *, channel: str | None = None) -> None:
        super().__init__()
        self._channel = channel

    @property
    def channel(self) -> str | None:
        return self._channel

    @abstractmethod
    def generate_standard(self, waveform: "Waveform | str", frequency: float,
                          amplitude: float, offset: float = 0.0,
                          phase: float = 0.0) -> None:
        """Begin generating a standard function waveform.

        Units: ``frequency`` Hz (>0; ignored for DC), ``amplitude`` Vpp (>=0),
        ``offset`` V, ``phase`` degrees."""

    @abstractmethod
    def generate_arbitrary(self, samples: Sequence[float], sample_rate: float) -> None:
        """Begin generating an arbitrary waveform from a sample buffer at
        ``sample_rate`` samples/s (>0).

        Samples must be normalized to [-1.0, +1.0] (NI-FGEN requirement); output
        scaling is the generator's job, not the data's."""

    @abstractmethod
    def stop(self) -> None:
        """Stop generation and disable the output (safe idle = output disabled,
        no signal driven)."""

    def drive_safe(self) -> None:
        """Safe state for a generator = stopped, output disabled. Needs no config."""
        if self.is_open:
            self.stop()

    def generate_sine(self, frequency: float, amplitude: float,
                      offset: float = 0.0) -> None:
        self.generate_standard(Waveform.SINE, frequency, amplitude, offset)
