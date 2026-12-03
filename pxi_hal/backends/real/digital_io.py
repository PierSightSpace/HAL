"""Real DigitalIO adapter (static, software-timed lines) via NI-DAQmx.

Used for the PXI-6509 and for static lines on the PXI-6537 (and any DAQmx card
with on-demand digital lines). Because the task stays open for the resource's
lifetime, an output line keeps its driven level for as long as the TestBench
(or the bridge service) runs — this is how a *held* level such as "SA1
deployed" is produced. What the pin does after close is card behaviour, to be
measured (docs/card-behaviour.md).

Status: code-complete, HW-PENDING. Cannot be executed without the card + the
NI-DAQmx runtime installed; validate with tests/hw/ on the PXI machine before
trusting it.

Lifecycle: a single on-demand DAQmx task is created in _open() (one task, one
line, CHAN_PER_LINE), started there, and closed in _close(). This capability is
*one static line*; multi-line/port channel strings are rejected at open() so scalar
read/write stays correct. Reading an OUTPUT line returns the last commanded
state (DAQmx digital-output tasks aren't readable; this software shadow matches
the simulator); reading an INPUT line reads the hardware. nidaqmx is imported
lazily inside _open().

Speed: the task is started once at open, and each write/read goes through the
one-line stream writer/reader. A task that is not started is started and stopped
by DAQmx around every write. Measured 2026-12-03 on PXI2Slot4 (PXIe-6537), one
line, 32 line tasks open: not started, task.write 97 us median; started,
task.write 28 us; started, stream writer 5.5 us.
"""

from __future__ import annotations

from pxi_hal.capabilities.digital_io import DigitalIO, Direction
from pxi_hal.errors import ConfigError, DirectionError


class RealDigitalIO(DigitalIO):
    def __init__(self, *, resource: str, channel: str,
                 direction: "Direction | str" = Direction.OUTPUT,
                 safe: object = None) -> None:
        super().__init__(channel=channel, direction=direction, safe=safe)
        self._resource = resource
        self._task = None       # nidaqmx.Task, created (and started) on open
        self._writer = None     # its one-line stream writer (outputs)
        self._reader = None     # its one-line stream reader (inputs)
        self._last_written = 0  # software shadow for output readback

    @property
    def physical_channel(self) -> str:
        """Full DAQmx physical channel, e.g. 'PXI1Slot2/port0/line3'."""
        return f"{self._resource}/{self._channel}"

    def _require_single_line(self) -> None:
        ch = self._channel
        if ":" in ch or "," in ch or "line" not in ch:
            raise ConfigError(
                f"DigitalIO is a single static line; channel {ch!r} looks like a "
                f"range/list/port. Use one line per signal, e.g. 'port0/line3'."
            )

    def _open(self) -> None:
        # Validate before importing the driver so misconfig fails the same way
        # with or without NI software installed.
        self._require_single_line()
        import nidaqmx
        from nidaqmx.constants import LineGrouping
        from nidaqmx.stream_readers import DigitalSingleChannelReader
        from nidaqmx.stream_writers import DigitalSingleChannelWriter

        # If add_*_chan fails, the task object still exists and _close() will
        # clear it (Resource.open() invokes _close() on a failed _open()).
        self._task = nidaqmx.Task()
        if self.direction is Direction.OUTPUT:
            self._task.do_channels.add_do_chan(
                self.physical_channel, line_grouping=LineGrouping.CHAN_PER_LINE
            )
        else:
            self._task.di_channels.add_di_chan(
                self.physical_channel, line_grouping=LineGrouping.CHAN_PER_LINE
            )
        self._task.start()  # once: an unstarted task is started and stopped around every write
        if self.direction is Direction.OUTPUT:
            self._writer = DigitalSingleChannelWriter(self._task.out_stream, auto_start=False)
        else:
            self._reader = DigitalSingleChannelReader(self._task.in_stream)

    def _close(self) -> None:
        # Best-effort + idempotent: may be called after a partial _open().
        self._writer = self._reader = None
        if self._task is not None:
            self._task.close()
            self._task = None

    def set_state(self, high: bool) -> None:
        self._require_open()
        if self.direction is Direction.INPUT:
            raise DirectionError(f"cannot drive input line {self.physical_channel!r}")
        value = 1 if high else 0
        self._writer.write_one_sample_one_line(bool(value))
        self._last_written = value

    def read(self) -> int:
        self._require_open()
        if self.direction is Direction.OUTPUT:
            # DO tasks aren't readable; return the last commanded state (matches
            # the simulator's readback semantics).
            return self._last_written
        return 1 if self._reader.read_one_sample_one_line() else 0
