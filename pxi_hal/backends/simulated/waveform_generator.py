"""Simulated WaveformGenerator — records what was generated for assertions."""

from __future__ import annotations

from typing import Sequence

from pxi_hal.capabilities.waveform_generator import Waveform, WaveformGenerator
from pxi_hal.validation import (
    require_count, require_finite, require_non_negative, require_positive,
)


class SimulatedWaveformGenerator(WaveformGenerator):
    def __init__(self, *, channel: str | None = None) -> None:
        super().__init__(channel=channel)
        self.history: list[dict] = []  # every generate/stop call, in order
        self._running = False

    def _open(self) -> None:
        pass

    def _close(self) -> None:
        self._running = False

    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def last(self) -> dict | None:
        return self.history[-1] if self.history else None

    def generate_standard(self, waveform, frequency, amplitude, offset=0.0, phase=0.0):
        self._require_open()
        wf = Waveform.coerce(waveform)
        # DC has no frequency; everything else needs a positive frequency.
        freq = require_non_negative("frequency", frequency) if wf is Waveform.DC \
            else require_positive("frequency", frequency)
        self.history.append({
            "kind": "standard",
            "waveform": wf,
            "frequency": freq,
            "amplitude": require_non_negative("amplitude", amplitude),  # Vpp
            "offset": require_finite("offset", offset),
            "phase": require_finite("phase", phase),
        })
        self._running = True

    def generate_arbitrary(self, samples: Sequence[float], sample_rate: float):
        self._require_open()
        buf = [require_finite("sample", s) for s in samples]
        require_count("arbitrary waveform length", len(buf))
        for s in buf:  # normalized data, same constraint the real FGEN enforces
            if not -1.0 <= s <= 1.0:
                raise ValueError(
                    f"arbitrary sample {s!r} outside normalized range [-1.0, 1.0]"
                )
        self.history.append({
            "kind": "arbitrary",
            "samples": buf,
            "sample_rate": require_positive("sample_rate", sample_rate),
        })
        self._running = True

    def stop(self) -> None:
        self._require_open()
        self._running = False
        self.history.append({"kind": "stop"})

    # --- test assertion helpers (not part of the HAL contract) ---
    def assert_generating(self, **expected) -> None:
        assert self._running, "generator is not running"
        last = self.last or {}
        for key, want in expected.items():
            got = last.get(key)
            if key == "waveform":
                want = Waveform.coerce(want)
            assert got == want, f"{key}: got {got!r}, expected {want!r}"

    def assert_stopped(self) -> None:
        assert not self._running, "generator is still running"
