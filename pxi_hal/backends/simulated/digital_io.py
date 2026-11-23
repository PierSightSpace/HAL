"""Simulated DigitalIO — scriptable, in-memory digital line.

Behavior:
- **reads** return scripted values first (queued via :meth:`set_next_read`), then
  fall back to the last level written (or the initial level).
- **writes** are recorded so tests can assert on them
  (:meth:`assert_sequence`, :meth:`assert_was_pulsed`). ``writes`` holds only
  caller-commanded writes; safe-state drives (TestBench start/stop, bridge
  faults) are kept out of it so DUT sequences read naturally, but appear in
  ``history`` as ``("safe", level)`` next to ``("write", level)`` entries.
  ``level`` is the line's current (driven or initial) level.

This lets a test author write real DUT-level logic now and verify it without
hardware; when the 6509 arrives, the scripting lines are removed and the same
test reads the real line.
"""

from __future__ import annotations

from collections import deque

from pxi_hal.capabilities.digital_io import DigitalIO, Direction, coerce_level
from pxi_hal.errors import DirectionError


# Kept as a module-level alias for backwards compatibility.
_norm = coerce_level


class SimulatedDigitalIO(DigitalIO):
    def __init__(self, *, channel: str | None = None,
                 direction: "Direction | str" = Direction.OUTPUT,
                 initial: object = 0, safe: object = None) -> None:
        super().__init__(channel=channel, direction=direction, safe=safe)
        self._level = _norm(initial)
        self._scripted: deque[int] = deque()
        self.writes: list[int] = []  # caller-commanded writes (0/1)
        self.history: list[tuple[str, int]] = []  # ("write"|"safe", level), in order
        self._driving_safe = False

    def _open(self) -> None:
        pass

    def _close(self) -> None:
        pass

    def set_state(self, high: bool) -> None:
        self._require_open()
        if self.direction is Direction.INPUT:
            raise DirectionError(f"cannot drive input line {self.channel!r}")
        self._level = _norm(high)
        if self._driving_safe:
            self.history.append(("safe", self._level))
        else:
            self.writes.append(self._level)
            self.history.append(("write", self._level))

    def read(self) -> int:
        self._require_open()
        if self._scripted:
            return self._scripted.popleft()
        return self._level

    def drive_safe(self) -> None:
        self._driving_safe = True
        try:
            super().drive_safe()
        finally:
            self._driving_safe = False

    # --- test scripting / assertion helpers (not part of the HAL contract) ---

    @property
    def level(self) -> int:
        """Current line level (last driven, safe or commanded; else initial)."""
        return self._level

    def set_next_read(self, *values: object) -> None:
        """Queue the value(s) the next read(s) will return."""
        self._scripted.extend(_norm(v) for v in values)

    def assert_sequence(self, expected) -> None:
        """Assert the recorded write history equals ``expected`` (states may be
        given as 0/1, bools, or 'low'/'high')."""
        exp = [_norm(v) for v in expected]
        assert self.writes == exp, f"write sequence {self.writes} != expected {exp}"

    def assert_was_pulsed(self) -> None:
        """Assert the line went high and later returned low (a pulse)."""
        high_seen = False
        for v in self.writes:
            if v == 1:
                high_seen = True
            elif v == 0 and high_seen:
                return
        raise AssertionError(
            f"line {self.channel!r} was not pulsed (writes={self.writes})"
        )
