"""Simulated DigitalPattern — records generated patterns; scriptable acquisition."""

from __future__ import annotations

from collections import deque
from typing import Sequence

from pxi_hal.capabilities.digital_pattern import DigitalPattern
from pxi_hal.validation import require_count, require_positive


class SimulatedDigitalPattern(DigitalPattern):
    def __init__(self, *, channel=None, num_lines=8):
        super().__init__(channel=channel, num_lines=num_lines)
        self.generated: list[dict] = []          # write_pattern calls, in order
        self._scripted: deque[list[int]] = deque()

    def _open(self) -> None:
        pass

    def _close(self) -> None:
        pass

    def _validate_word(self, word: int) -> int:
        w = int(word)
        # A sample word must fit in num_lines bits — real 6537 can't drive a bit
        # above its line count, nor a negative word.
        if w < 0 or w >= (1 << self._num_lines):
            raise ValueError(
                f"pattern word {word!r} does not fit in {self._num_lines} lines "
                f"(0..{(1 << self._num_lines) - 1})"
            )
        return w

    def write_pattern(self, samples: Sequence[int], clock_hz: float) -> None:
        self._require_open()
        words = [self._validate_word(s) for s in samples]
        require_count("pattern length", len(words))
        self.generated.append(
            {"samples": words, "clock_hz": require_positive("clock_hz", clock_hz)}
        )

    def acquire_pattern(self, num_samples: int, clock_hz: float) -> list[int]:
        self._require_open()
        require_count("num_samples", num_samples)
        require_positive("clock_hz", clock_hz)
        if self._scripted:
            data = self._scripted.popleft()
        else:
            data = [0] * num_samples
        # Always return exactly num_samples, like real hardware: truncate or
        # zero-pad scripted data that doesn't match the requested length.
        data = [self._validate_word(w) for w in data[:num_samples]]
        if len(data) < num_samples:
            data += [0] * (num_samples - len(data))
        return data

    # --- test scripting / assertion helpers (not part of the HAL contract) ---
    def set_next_acquisition(self, samples: Sequence[int]) -> None:
        self._scripted.append([self._validate_word(s) for s in samples])

    @property
    def last(self) -> dict | None:
        return self.generated[-1] if self.generated else None

    def assert_wrote_pattern(self, samples=None, clock_hz=None) -> None:
        assert self.generated, "no pattern was generated"
        last = self.last
        if samples is not None:
            assert last["samples"] == list(samples), \
                f"samples {last['samples']} != expected {list(samples)}"
        if clock_hz is not None:
            assert last["clock_hz"] == float(clock_hz), \
                f"clock_hz {last['clock_hz']} != expected {clock_hz}"
