"""Real DigitalIO adapter for NI PXI-6509 via NI-DAQmx.

Status: code-complete, HW-PENDING. Cannot be executed without the card + the
NI-DAQmx runtime installed; validate with tests/hw/test_digital_io_hw.py on the
PXI machine before trusting it.

Lifecycle: a single on-demand DAQmx task is created in _open() (one task per
line, CHAN_PER_LINE) and closed in _close(). nidaqmx is imported lazily inside
_open() so this module stays importable on a machine with no NI software.
"""

from __future__ import annotations

from pxi_hal.capabilities.digital_io import DigitalIO, Direction
from pxi_hal.errors import DirectionError


class RealDigitalIO(DigitalIO):
    def __init__(self, *, resource: str, channel: str,
                 direction: "Direction | str" = Direction.OUTPUT) -> None:
        super().__init__(channel=channel, direction=direction)
        self._resource = resource
        self._task = None  # nidaqmx.Task, created on open

    @property
    def physical_channel(self) -> str:
        """Full DAQmx physical channel, e.g. 'PXI1Slot2/port0/line3'."""
        return f"{self._resource}/{self._channel}"

    def _open(self) -> None:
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
        self._task.write(bool(high))  # on-demand write auto-starts the task

    def read(self) -> int:
        self._require_open()
        return 1 if self._task.read() else 0
