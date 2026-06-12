"""Real AnalogInput adapter for NI PXI-6323 via NI-DAQmx.

Status: code-complete, HW-PENDING. Cannot be executed without the card + the
NI-DAQmx runtime; validate with tests/hw/ on the PXI machine before trusting it.

Lifecycle: a single on-demand AI voltage task is created in _open() and closed in
_close(). This capability is one channel; multi-channel strings are rejected at
open() so read() stays a scalar. DAQmx returns volts (raw); the configured
``scale`` maps raw -> engineering units. nidaqmx is imported lazily inside _open().

Extension points (left at driver defaults here, like the first DigitalIO/FGEN
adapters): NI-DAQmx add_ai_voltage_chan also takes terminal_config (RSE/NRSE/
DIFFERENTIAL) and an input min_val/max_val range. To make those configurable, add
them as options to BOTH the simulated and real AnalogInput allowed-option sets so
configs stay portable, then pass them through here.
"""

from __future__ import annotations

from pxi_hal.capabilities.analog_input import AnalogInput
from pxi_hal.errors import ConfigError
from pxi_hal.validation import require_count


class RealAnalogInput(AnalogInput):
    def __init__(self, *, resource: str, channel: str, scale=None, limits=None) -> None:
        super().__init__(channel=channel, scale=scale, limits=limits)
        self._resource = resource
        self._task = None  # nidaqmx.Task, created on open

    @property
    def physical_channel(self) -> str:
        """Full DAQmx physical channel, e.g. 'PXI1Slot4/ai0'."""
        return f"{self._resource}/{self._channel}"

    def _require_single_channel(self) -> None:
        ch = self._channel
        if ":" in ch or "," in ch:
            raise ConfigError(
                f"AnalogInput is a single channel; channel {ch!r} looks like a "
                f"range/list. Use one channel per signal, e.g. 'ai0'."
            )

    def _open(self) -> None:
        # Validate before importing the driver so misconfig fails the same way
        # with or without NI software installed.
        self._require_single_channel()
        import nidaqmx

        # If add_ai_voltage_chan fails, the task object still exists and _close()
        # will clear it (Resource.open() invokes _close() on a failed _open()).
        self._task = nidaqmx.Task()
        self._task.ai_channels.add_ai_voltage_chan(self.physical_channel)

    def _close(self) -> None:
        # Best-effort + idempotent: may be called after a partial _open().
        if self._task is not None:
            self._task.close()
            self._task = None

    def read(self) -> float:
        self._require_open()
        # DAQmx returns volts (raw); scale maps raw -> engineering units. Single
        # channel, single sample -> scalar float.
        return self._scale.apply(float(self._task.read()))

    def read_many(self, count: int) -> list[float]:
        self._require_open()
        require_count("read_many count", count)
        # On-demand, software-timed: read `count` single samples. Hardware-timed
        # finite acquisition (sample clock) is a future extension.
        return [self.read() for _ in range(count)]
