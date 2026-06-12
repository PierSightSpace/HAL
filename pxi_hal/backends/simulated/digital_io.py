"""Simulated DigitalIO — scriptable, in-memory digital line.

Behavior:
- **reads** return scripted values first (queued via :meth:`set_next_read`), then
  fall back to the last level written (or the initial level).
- **writes** are recorded so tests can assert on them
  (:meth:`assert_sequence`, :meth:`assert_was_pulsed`).

This lets a test author write real DUT-level logic now and verify it without
hardware; when the 6509 arrives, the scripting lines are removed and the same
test reads the real line.
"""

from __future__ import annotations

from collections import deque

from pxi_hal.capabilities.digital_io import DigitalIO, Direction
from pxi_hal.errors import DirectionError


def _norm(state: object) -> int:
    """Normalize a line state to 0/1, rejecting impossible values.

    Accepts only bool, the ints 0/1, or 'high'/'low'. Anything else (2, -1,
    [1], objects) raises — the simulator must not let a test inject a line
    state that real hardware could never produce."""
    if isinstance(state, bool):
        return int(state)
    if isinstance(state, str):
        s = state.lower()
        if s == "high":
            return 1
        if s == "low":
            return 0
        raise ValueError(f"invalid state {state!r}; expected 'high' or 'low'")
    if isinstance(state, int) and state in (0, 1):
        return state
    raise ValueError(
        f"invalid digital state {state!r}; expected 0, 1, bool, 'high', or 'low'"
    )


class SimulatedDigitalIO(DigitalIO):
    def __init__(self, *, channel: str | None = None,
                 direction: "Direction | str" = Direction.OUTPUT,
                 initial: object = 0) -> None:
        super().__init__(channel=channel, direction=direction)
        self._level = _norm(initial)
        self._scripted: deque[int] = deque()
        self.writes: list[int] = []  # recorded write history (0/1)

    def _open(self) -> None:
        pass

    def _close(self) -> None:
        pass

    def set_state(self, high: bool) -> None:
        self._require_open()
        if self.direction is Direction.INPUT:
            raise DirectionError(f"cannot drive input line {self.channel!r}")
        self._level = _norm(high)
        self.writes.append(self._level)

    def read(self) -> int:
        self._require_open()
        if self._scripted:
            return self._scripted.popleft()
        return self._level

    # --- test scripting / assertion helpers (not part of the HAL contract) ---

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
