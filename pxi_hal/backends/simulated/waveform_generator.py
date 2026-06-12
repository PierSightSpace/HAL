"""Simulated WaveformGenerator — records what was generated for assertions."""

from __future__ import annotations

from typing import Sequence

from pxi_hal.capabilities.waveform_generator import Waveform, WaveformGenerator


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
        self.history.append({
            "kind": "standard",
            "waveform": Waveform.coerce(waveform),
            "frequency": float(frequency),
            "amplitude": float(amplitude),
            "offset": float(offset),
            "phase": float(phase),
        })
        self._running = True

    def generate_arbitrary(self, samples: Sequence[float], sample_rate: float):
        self._require_open()
        self.history.append({
            "kind": "arbitrary",
            "samples": list(samples),
            "sample_rate": float(sample_rate),
        })
        self._running = True

    def stop(self) -> None:
        self._require_open()
        self._running = False
        self.history.append({"kind": "stop"})

    # --- test assertion helpers ---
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
