"""Real AnalogOutput adapter for NI PXI-6323 / PXI-6739 via NI-DAQmx.

Status: code-complete, HW-PENDING. Cannot be executed without the card + the
NI-DAQmx runtime; validate with tests/hw/ on the PXI machine before trusting it.

Lifecycle: a single on-demand AO voltage task is created in _open() and closed
in _close(). One channel only (enforced before the NI import). ``limits``
(engineering units, DUT protection) are checked on every write via the base
class's ``_check_value`` — this matches the simulated backend, which also
checks limits but never applies ``scale`` on write; the two backends must
reject/accept the same values. nidaqmx is imported lazily inside _open().
"""

from __future__ import annotations

import re
from typing import Sequence

from pxi_hal.capabilities.analog_output import AnalogOutput
from pxi_hal.errors import ConfigError
from pxi_hal.validation import require_count, require_positive

_AO_CHANNEL = re.compile(r"ao\d+")


class RealAnalogOutput(AnalogOutput):
    def __init__(self, *, resource: str, channel: str, scale=None, limits=None,
                 safe=None) -> None:
        super().__init__(channel=channel, scale=scale, limits=limits, safe=safe)
        self._resource = resource
        self._task = None  # nidaqmx.Task, created on open

    @property
    def physical_channel(self) -> str:
        """Full DAQmx physical channel, e.g. 'PXI2Slot4_2/ao0'."""
        return f"{self._resource}/{self._channel}"

    def _require_single_channel(self) -> None:
        # Allowlist (not a denylist): exactly one 'aoN' channel, so write()
        # stays scalar and an empty/typo/range string fails at open(), not in
        # the driver.
        if not _AO_CHANNEL.fullmatch(self._channel or ""):
            raise ConfigError(
                f"AnalogOutput channel must be a single 'aoN' channel (e.g. 'ao0'); "
                f"got {self._channel!r}"
            )

    def _open(self) -> None:
        # Validate before importing the driver so misconfig fails the same way
        # with or without NI software installed.
        self._require_single_channel()
        import nidaqmx

        # If add_ao_voltage_chan fails, the task object still exists and
        # _close() will clear it (Resource.open() invokes _close() on a
        # failed _open()).
        self._task = nidaqmx.Task()
        self._task.ao_channels.add_ao_voltage_chan(self.physical_channel)

    def _close(self) -> None:
        # Best-effort + idempotent: may be called after a partial _open().
        if self._task is not None:
            self._task.close()
            self._task = None

    def write(self, value: float) -> None:
        self._require_open()
        v = self._check_value(value)
        self._task.write(v, auto_start=True)  # on-demand write auto-starts the task

    def write_many(self, values: Sequence[float], sample_rate: float | None = None) -> None:
        self._require_open()
        buf = [self._check_value(v) for v in values]
        require_count("write_many length", len(buf))
        if sample_rate is None:
            # Software-timed: one on-demand write of the whole buffer, as
            # fast as the driver allows.
            self._task.write(buf, auto_start=True)
            return
        require_positive("sample_rate", sample_rate)
        from nidaqmx.constants import AcquisitionType

        self._task.timing.cfg_samp_clk_timing(
            rate=sample_rate, sample_mode=AcquisitionType.FINITE, samps_per_chan=len(buf)
        )
        self._task.write(buf, auto_start=False)
        self._task.start()
        self._task.wait_until_done()
        self._task.stop()
