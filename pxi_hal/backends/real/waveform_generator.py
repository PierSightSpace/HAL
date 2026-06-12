"""Real WaveformGenerator adapter for NI PXI-5412 via NI-FGEN.

Status: code-complete, HW-PENDING. Cannot be executed without the card + the
NI-FGEN runtime; validate with tests/hw/ on the PXI machine before trusting it.

Lifecycle: an nifgen.Session is opened in _open() and closed in _close(). The
arm sequence — abort any prior generation, (re)configure, enable the output,
initiate — is isolated here so its quirks never leak into the interface:
- the analog output connector is off until ``output_enabled = True`` (without it
  the session generates but nothing reaches the BNC);
- NI-FGEN forbids reconfiguring while generating, so each generate_* aborts first;
- arbitrary memory is cleared before re-creating a waveform to avoid leaking
  onboard memory on repeated arms;
- arbitrary sample data must be normalized to [-1.0, +1.0] (NI-FGEN requirement);
- stop() disables the output (quiescent safe state), not just abort.
nifgen is imported lazily inside _open()/methods.
"""

from __future__ import annotations

from typing import Sequence

from pxi_hal.capabilities.waveform_generator import Waveform, WaveformGenerator
from pxi_hal.validation import (
    require_count, require_finite, require_non_negative, require_positive,
)


def _ni_waveform(nifgen, wf: Waveform):
    """Map our Waveform to nifgen.Waveform with a clear error if unsupported."""
    try:
        return getattr(nifgen.Waveform, wf.name)
    except AttributeError:
        raise ValueError(f"waveform {wf.value!r} is not supported by NI-FGEN") from None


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
        # Best-effort + idempotent: tolerate a session that never generated.
        if self._session is not None:
            session, self._session = self._session, None
            try:
                session.abort()
            except Exception:
                pass
            try:
                session.disable()
            except Exception:
                pass
            session.close()

    def _channel_ref(self):
        return self._session.channels[self._channel]

    def _abort_quietly(self) -> None:
        # Must not reconfigure while generating; aborting an idle session is a no-op.
        try:
            self._session.abort()
        except Exception:
            pass

    def generate_standard(self, waveform, frequency, amplitude, offset=0.0, phase=0.0):
        self._require_open()
        import nifgen

        wf = Waveform.coerce(waveform)
        freq = require_non_negative("frequency", frequency) if wf is Waveform.DC \
            else require_positive("frequency", frequency)
        amp = require_non_negative("amplitude", amplitude)   # Vpp
        off = require_finite("offset", offset)
        ph = require_finite("phase", phase)                  # degrees

        self._abort_quietly()
        self._session.output_mode = nifgen.OutputMode.FUNC
        ch = self._channel_ref()
        ch.configure_standard_waveform(
            waveform=_ni_waveform(nifgen, wf),
            amplitude=amp, frequency=freq, dc_offset=off, start_phase=ph,
        )
        ch.output_enabled = True       # without this, nothing reaches the connector
        self._session.initiate()

    def generate_arbitrary(self, samples: Sequence[float], sample_rate: float) -> None:
        self._require_open()
        import nifgen

        buf = [require_finite("sample", s) for s in samples]
        require_count("arbitrary waveform length", len(buf))
        for s in buf:  # NI-FGEN requires normalized data
            if not -1.0 <= s <= 1.0:
                raise ValueError(
                    f"arbitrary sample {s!r} outside normalized range [-1.0, 1.0]"
                )
        rate = require_positive("sample_rate", sample_rate)

        self._abort_quietly()
        self._session.clear_arb_memory()   # avoid leaking handles on re-arm
        self._session.output_mode = nifgen.OutputMode.ARB
        self._session.arb_sample_rate = rate
        handle = self._session.create_waveform_numpy(buf)
        ch = self._channel_ref()
        ch.configure_arb_waveform(handle, 1.0, 0.0)  # gain=1, offset=0 (data is normalized)
        ch.output_enabled = True
        self._session.initiate()

    def stop(self) -> None:
        self._require_open()
        self._abort_quietly()
        self._session.disable()  # quiescent: analog output + exported signals off
