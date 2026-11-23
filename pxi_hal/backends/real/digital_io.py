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
line, CHAN_PER_LINE) and closed in _close(). This capability is *one static
line*; multi-line/port channel strings are rejected at open() so scalar
read/write stays correct. Reading an OUTPUT line returns the last commanded
state (DAQmx digital-output tasks aren't readable; this software shadow matches
the simulator); reading an INPUT line reads the hardware. nidaqmx is imported
lazily inside _open().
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
        self._task = None       # nidaqmx.Task, created on open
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

    def _close(self) -> None:
        # Best-effort + idempotent: may be called after a partial _open().
        if self._task is not None:
            self._task.close()
            self._task = None

    def set_state(self, high: bool) -> None:
        self._require_open()
        if self.direction is Direction.INPUT:
            raise DirectionError(f"cannot drive input line {self.physical_channel!r}")
        value = 1 if high else 0
        self._task.write(bool(value))  # on-demand write auto-starts the task
        self._last_written = value

    def read(self) -> int:
        self._require_open()
        if self.direction is Direction.OUTPUT:
            # DO tasks aren't readable; return the last commanded state (matches
            # the simulator's readback semantics).
            return self._last_written
        return 1 if self._task.read() else 0  # single DI line -> scalar bool
