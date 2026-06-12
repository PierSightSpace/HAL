"""Real AnalogInput adapter for NI PXI-6323 via NI-DAQmx.

Status: code-complete, HW-PENDING. Cannot be executed without the card + the
NI-DAQmx runtime; validate with tests/hw/ on the PXI machine before trusting it.

Lifecycle: a single on-demand AI voltage task is created in _open() and closed in
_close(). One channel only (enforced before the NI import). DAQmx returns volts
(raw); the configured ``scale`` maps raw -> engineering units. The task is created
with the configured ``terminal_config`` and input range (``input_min``/``input_max``)
rather than the driver defaults — the driver default is +/-5 V (clips the 6323's
+/-10 V range) and DEFAULT terminal config (differential on a 6323, wrong for
single-ended wiring), both of which silently mismeasure. nidaqmx imported lazily.
"""

from __future__ import annotations

import re

from pxi_hal.capabilities.analog_input import AnalogInput
from pxi_hal.errors import ConfigError
from pxi_hal.validation import require_count

_AI_CHANNEL = re.compile(r"ai\d+")


class RealAnalogInput(AnalogInput):
    def __init__(self, *, resource: str, channel: str, scale=None, limits=None,
                 terminal_config="default", input_min=-10.0, input_max=10.0) -> None:
        super().__init__(channel=channel, scale=scale, limits=limits,
                         terminal_config=terminal_config,
                         input_min=input_min, input_max=input_max)
        self._resource = resource
        self._task = None  # nidaqmx.Task, created on open

    @property
    def physical_channel(self) -> str:
        """Full DAQmx physical channel, e.g. 'PXI1Slot4/ai0'."""
        return f"{self._resource}/{self._channel}"

    def _require_single_channel(self) -> None:
        # Allowlist (not a denylist): exactly one 'aiN' channel, so read() stays
        # scalar and an empty/typo/range string fails at open(), not in the driver.
        if not _AI_CHANNEL.fullmatch(self._channel or ""):
            raise ConfigError(
                f"AnalogInput channel must be a single 'aiN' channel (e.g. 'ai0'); "
                f"got {self._channel!r}"
            )

    def _open(self) -> None:
        # Validate before importing the driver so misconfig fails the same way
        # with or without NI software installed.
        self._require_single_channel()
        import nidaqmx
        from nidaqmx.constants import TerminalConfiguration

        tc = {
            "default": TerminalConfiguration.DEFAULT,
            "rse": TerminalConfiguration.RSE,
            "nrse": TerminalConfiguration.NRSE,
            "differential": TerminalConfiguration.DIFF,
            "pseudodifferential": TerminalConfiguration.PSEUDO_DIFF,
        }[self._terminal_config]

        # If add_ai_voltage_chan fails, the task object still exists and _close()
        # will clear it (Resource.open() invokes _close() on a failed _open()).
        self._task = nidaqmx.Task()
        self._task.ai_channels.add_ai_voltage_chan(
            self.physical_channel,
            terminal_config=tc,
            min_val=self._input_min,
            max_val=self._input_max,
        )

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
