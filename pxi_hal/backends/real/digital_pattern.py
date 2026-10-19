"""Real DigitalPattern adapter for NI PXI-6537 via NI-DAQmx.

Status: code-complete, HW-PENDING. Cannot be executed without the card + the
NI-DAQmx runtime; validate with tests/hw/ on the PXI machine before trusting it.

Lifecycle: unlike the other real adapters, this one does not hold a single
task across its lifetime. DigitalPattern is used for *both* clocked generation
(write_pattern) and clocked acquisition (acquire_pattern) on the same port, but
a DAQmx task is unidirectional (DO or DI) — so each call opens its own
finite-sample task, runs it to completion, and closes it. ``_open()`` only
validates the channel and confirms the driver is importable; no task is held
between calls. A sample word is the port's bit pattern (bit *n* = line *n*),
matching the simulator's word model; words are validated to fit ``num_lines``
before import, so malformed input fails the same way with or without NI
software installed. nidaqmx is imported lazily inside _open()/each method.
"""

from __future__ import annotations

import re
from typing import Sequence

from pxi_hal.capabilities.digital_pattern import DigitalPattern
from pxi_hal.errors import ConfigError
from pxi_hal.validation import require_count, require_positive

_PORT_CHANNEL = re.compile(r"port\d+")


class RealDigitalPattern(DigitalPattern):
    def __init__(self, *, resource: str, channel: str, num_lines: int = 8) -> None:
        super().__init__(channel=channel, num_lines=num_lines)
        self._resource = resource

    @property
    def physical_channel(self) -> str:
        """Full DAQmx physical channel, e.g. 'PXI1Slot6/port0'."""
        return f"{self._resource}/{self._channel}"

    def _require_port_channel(self) -> None:
        # Allowlist (not a denylist): exactly one 'portN' channel — a line-level
        # channel (e.g. 'port0/line3') belongs to DigitalIO, not DigitalPattern.
        if not _PORT_CHANNEL.fullmatch(self._channel or ""):
            raise ConfigError(
                f"DigitalPattern channel must be a single 'portN' channel "
                f"(e.g. 'port0'); got {self._channel!r}"
            )

    def _validate_word(self, word: int) -> int:
        w = int(word)
        if w < 0 or w >= (1 << self._num_lines):
            raise ValueError(
                f"pattern word {word!r} does not fit in {self._num_lines} lines "
                f"(0..{(1 << self._num_lines) - 1})"
            )
        return w

    def _open(self) -> None:
        # Validate before importing the driver so misconfig fails the same way
        # with or without NI software installed.
        self._require_port_channel()
        import nidaqmx  # noqa: F401  (confirms the driver is importable at start())

    def _close(self) -> None:
        pass  # no task is held between calls; nothing to release here

    def write_pattern(self, samples: Sequence[int], clock_hz: float) -> None:
        self._require_open()
        words = [self._validate_word(s) for s in samples]
        require_count("pattern length", len(words))
        rate = require_positive("clock_hz", clock_hz)

        import nidaqmx
        from nidaqmx.constants import AcquisitionType, LineGrouping

        with nidaqmx.Task() as task:
            task.do_channels.add_do_chan(
                self.physical_channel, line_grouping=LineGrouping.CHAN_FOR_ALL_LINES
            )
            task.timing.cfg_samp_clk_timing(
                rate=rate, sample_mode=AcquisitionType.FINITE, samps_per_chan=len(words)
            )
            task.write(words, auto_start=False)
            task.start()
            task.wait_until_done()
            task.stop()

    def acquire_pattern(self, num_samples: int, clock_hz: float) -> list[int]:
        self._require_open()
        require_count("num_samples", num_samples)
        rate = require_positive("clock_hz", clock_hz)

        import nidaqmx
        from nidaqmx.constants import AcquisitionType, LineGrouping

        with nidaqmx.Task() as task:
            task.di_channels.add_di_chan(
                self.physical_channel, line_grouping=LineGrouping.CHAN_FOR_ALL_LINES
            )
            task.timing.cfg_samp_clk_timing(
                rate=rate, sample_mode=AcquisitionType.FINITE, samps_per_chan=num_samples
            )
            task.start()
            data = task.read(number_of_samples_per_channel=num_samples)
            task.stop()
        return [self._validate_word(int(d)) for d in data]
