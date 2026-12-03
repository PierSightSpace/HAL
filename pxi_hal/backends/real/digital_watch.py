"""Real DigitalWatch via NI-DAQmx change detection (PXI-6509 and other static DIO cards).

One DAQmx task, one channel per watched line. Opening it:

  1. reads every line on demand (the starting levels);
  2. sets change-detection timing on every line, both edges, continuous;
  3. registers an every-1-sample callback and starts the task.

From then on the card itself takes a sample of every line the moment any of them
changes, and the driver calls back on its own thread: the callback reads all
samples waiting and publishes each one. Nothing polls.

While the task runs, DAQmx reserves those lines: another task cannot read them.
A change between step 1 and step 3 (a few ms at open) is seen at the next edge,
which carries every line's level.

Measured 2026-12-03 on PXI2Slot3 (PXI-6509): change detection on all 96 lines
starts; a second task on a watched line fails with -200587 (reserved).
"""

from __future__ import annotations

from pxi_hal.capabilities.digital_watch import DigitalWatch

BUFFER_SAMPLES = 1000      # changes the driver can hold before the callback reads them


class RealDigitalWatch(DigitalWatch):
    def __init__(self, *, resource: str, channel: str) -> None:
        super().__init__(channel=channel)
        self._resource = resource
        self._task = None
        self._callback = None                     # kept alive: the driver holds only a C pointer to it
        self.errors = 0                           # callbacks that failed to read (see last_error)
        self.last_error: str | None = None

    def physical(self, line: str) -> str:
        return f"{self._resource}/{line}"

    def _open(self) -> None:
        import nidaqmx
        import numpy as np
        from nidaqmx.constants import AcquisitionType, LineGrouping
        from nidaqmx.stream_readers import DigitalMultiChannelReader

        task = self._task = nidaqmx.Task()
        for line in self.lines:
            task.di_channels.add_di_chan(self.physical(line), line_grouping=LineGrouping.CHAN_PER_LINE)
        first = task.read()                       # on demand: one bool per line (a bare bool for one line)
        first = first if isinstance(first, list) else [first]
        self._set_initial(dict(zip(self.lines, first)))

        everything = ",".join(self.physical(line) for line in self.lines)
        task.timing.cfg_change_detection_timing(rising_edge_chan=everything, falling_edge_chan=everything,
                                                sample_mode=AcquisitionType.CONTINUOUS,
                                                samps_per_chan=BUFFER_SAMPLES)
        reader = DigitalMultiChannelReader(task.in_stream)
        count = len(self.lines)

        def on_samples(task_handle, event_type, number_of_samples, callback_data) -> int:
            try:
                waiting = task.in_stream.avail_samp_per_chan
                if waiting:
                    data = np.empty((count, waiting), dtype=np.uint32)
                    reader.read_many_sample_port_uint32(data, number_of_samples_per_channel=waiting)
                    for i in range(waiting):          # a one-line channel reads non-zero when high
                        self._publish({line: int(data[k, i] != 0) for k, line in enumerate(self.lines)})
            except Exception as error:            # noqa: BLE001 - never raise into the driver
                self.errors += 1
                self.last_error = str(error)
            return 0

        self._callback = on_samples
        task.register_every_n_samples_acquired_into_buffer_event(1, on_samples)
        task.start()

    def _close(self) -> None:
        if self._task is not None:
            try:
                self._task.close()
            finally:
                self._task = None
                self._callback = None
