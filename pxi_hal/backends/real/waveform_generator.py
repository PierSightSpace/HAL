"""Real WaveformGenerator adapter for NI PXI-5412 via NI-FGEN.

Status: code-complete, HW-PENDING. Cannot be executed without the card + the
NI-FGEN runtime; validate with tests/hw/test_waveform_generator_hw.py on the PXI
machine before trusting it.

Lifecycle: an nifgen.Session is opened in _open() and closed in _close(); the
arm/initiate sequence is isolated here so its quirks never leak into the
interface. nifgen is imported lazily inside _open().
"""

from __future__ import annotations

from typing import Sequence

from pxi_hal.capabilities.waveform_generator import Waveform, WaveformGenerator
from pxi_hal.validation import (
    require_count, require_finite, require_non_negative, require_positive,
)


class RealWaveformGenerator(WaveformGenerator):
    def __init__(self, *, resource: str, channel: str | None = None) -> None:
        super().__init__(channel=channel or "0")
        self._resource = resource
        self._session = None  # nifgen.Session, created on open

    def _open(self) -> None:
        import nifgen

        self._session = nifgen.Session(
            resource_name=self._resource, channel_name=self._channel
        )

    def _close(self) -> None:
        # Best-effort + idempotent: abort generation if running, then close.
        if self._session is not None:
            try:
                self._session.abort()
            except Exception:
                pass
            self._session.close()
            self._session = None

    def _channel_ref(self):
        return self._session.channels[self._channel]

    def generate_standard(self, waveform, frequency, amplitude, offset=0.0, phase=0.0):
        self._require_open()
        import nifgen

        wf = Waveform.coerce(waveform)
        freq = require_non_negative("frequency", frequency) if wf is Waveform.DC \
            else require_positive("frequency", frequency)
        self._session.output_mode = nifgen.OutputMode.FUNC
        self._channel_ref().configure_standard_waveform(
            waveform=getattr(nifgen.Waveform, wf.name),
            amplitude=require_non_negative("amplitude", amplitude),  # Vpp
            frequency=freq,
            dc_offset=require_finite("offset", offset),
            start_phase=require_finite("phase", phase),  # degrees
        )
        self._session.initiate()

    def generate_arbitrary(self, samples: Sequence[float], sample_rate: float) -> None:
        self._require_open()
        import nifgen

        buf = [require_finite("sample", s) for s in samples]
        require_count("arbitrary waveform length", len(buf))
        self._session.output_mode = nifgen.OutputMode.ARB
        self._session.arb_sample_rate = require_positive("sample_rate", sample_rate)
        handle = self._session.create_waveform(buf)
        self._channel_ref().configure_arb_waveform(handle, 1.0, 0.0)  # gain=1, offset=0
        self._session.initiate()

    def stop(self) -> None:
        self._require_open()
        self._session.abort()  # disables output -> safe idle
