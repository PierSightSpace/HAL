"""DigitalWatch — a set of static input lines watched for edges (change detection).

A DigitalIO input is read when someone asks. A DigitalWatch tells its listeners
the moment a line changes: on the real card the edge itself starts the read
(NI-DAQmx change detection, PXI-6509), so nothing polls. Each change carries the
level of every watched line, so a listener never has to read back.

The watched lines are given as one channel string, a comma-separated list of
single lines: "port2/line7,port5/line7". While the watch is open those lines
belong to it: on the 6509 another task cannot read them (DAQmx reserves them),
so `levels()` is the way to read them.
"""

from __future__ import annotations

from abc import abstractmethod
from dataclasses import dataclass
import re
import threading
import time
from typing import Callable, Mapping

from pxi_hal.capabilities.resource import Resource
from pxi_hal.errors import ConfigError

_LINE = re.compile(r"port(\d+)/line(\d+)")


def parse_lines(channel: str) -> tuple[str, ...]:
    """'port2/line7, port5/line7' -> ('port2/line7', 'port5/line7'); refuses ranges, ports and repeats."""
    lines: list[str] = []
    for part in str(channel or "").split(","):
        m = _LINE.fullmatch(part.strip().lower())
        if not m:
            raise ConfigError(f"DigitalWatch channel {channel!r}: {part.strip()!r} is not one line "
                              f"like 'port2/line7' (list lines with commas)")
        line = f"port{int(m[1])}/line{int(m[2])}"
        if line in lines:
            raise ConfigError(f"DigitalWatch channel {channel!r}: {line} is listed twice")
        lines.append(line)
    return tuple(lines)


@dataclass(frozen=True)
class WatchChange:
    seq: int                      # 1, 2, ... per watch; a listener can tell it missed none
    mono_ns: int                  # time.monotonic_ns() when the change was read
    perf_ns: int                  # time.perf_counter_ns() then: fine-grained, and on Windows (QPC) the
                                  # same clock in every process, so other processes can time against it
    changed: dict[str, int]       # the lines that changed, at their new level
    levels: dict[str, int]        # every watched line after the change


Listener = Callable[[WatchChange], None]


class DigitalWatch(Resource):
    """Abstract change-detecting input lines. Subclasses implement `_open`/`_close` and call `_publish`."""

    def __init__(self, *, channel: str) -> None:
        super().__init__()
        self._channel = channel
        self._lines = parse_lines(channel)
        self._levels: dict[str, int] = {}
        self._seq = 0
        self._lock = threading.Lock()             # one change is published completely before the next
        self._listeners: list[Listener] = []

    @property
    def channel(self) -> str:
        return self._channel

    @property
    def lines(self) -> tuple[str, ...]:
        return self._lines

    def levels(self) -> dict[str, int]:
        """Every watched line's level now (as of the last change). Empty until open."""
        self._require_open()
        with self._lock:
            return dict(self._levels)

    def subscribe(self, listener: Listener) -> None:
        """Call `listener(change)` on every change, on the thread that saw it. It must be quick and must
        not raise (an exception is swallowed so the watch keeps running)."""
        with self._lock:
            self._listeners.append(listener)

    # --- for subclasses ---------------------------------------------------------------------

    def _set_initial(self, levels: Mapping[str, int]) -> None:
        with self._lock:
            self._levels = {line: int(bool(levels[line])) for line in self._lines}
            self._seq = 0

    def _publish(self, levels: Mapping[str, int]) -> WatchChange | None:
        """A new full sample: record it and tell every listener what changed. None if nothing did."""
        with self._lock:
            new = {line: int(bool(levels[line])) for line in self._lines}
            changed = {line: v for line, v in new.items() if self._levels.get(line) != v}
            if not changed:
                return None
            self._seq += 1
            self._levels = new
            change = WatchChange(self._seq, time.monotonic_ns(), time.perf_counter_ns(), changed, dict(new))
            for listener in list(self._listeners):
                try:
                    listener(change)
                except Exception:                 # noqa: BLE001 - a bad listener must not stop the watch
                    pass
            return change

    @abstractmethod
    def _open(self) -> None:
        """Start watching; `_set_initial` before the first change can be published."""
