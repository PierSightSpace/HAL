"""Simulated DigitalWatch: lines start at `initial`; a test changes them with `inject`."""

from __future__ import annotations

from typing import Mapping

from pxi_hal.capabilities.digital_io import coerce_level
from pxi_hal.capabilities.digital_watch import DigitalWatch, WatchChange
from pxi_hal.errors import ConfigError


class SimulatedDigitalWatch(DigitalWatch):
    def __init__(self, *, channel: str, initial: object = 0) -> None:
        super().__init__(channel=channel)
        self._initial = coerce_level(initial)

    def _open(self) -> None:
        self._set_initial({line: self._initial for line in self.lines})

    def _close(self) -> None:
        pass

    # --- test scripting (not part of the HAL contract) ---

    def inject(self, levels: Mapping[str, object]) -> WatchChange | None:
        """Lines change as if the pins did: {"port2/line7": 1}. Listeners run now, on this thread."""
        self._require_open()
        unknown = set(levels) - set(self.lines)
        if unknown:
            raise ConfigError(f"not watched: {sorted(unknown)}")
        current = self.levels()
        current.update({line: coerce_level(v) for line, v in levels.items()})
        return self._publish(current)
