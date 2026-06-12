"""Simulated SerialBus — records writes; scriptable responses, with loopback.

``set_next_response`` queues responses for read()/query(). If nothing is queued,
the bus loops back the most recent write (a common DUT-echo test pattern).
"""

from __future__ import annotations

from collections import deque

from pxi_hal.capabilities.serial_bus import SerialBus, to_bytes


class SimulatedSerialBus(SerialBus):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.writes: list[bytes] = []
        self._responses: deque[bytes] = deque()
        self._last_write = b""

    def _open(self) -> None:
        pass

    def _close(self) -> None:
        pass

    def write(self, data) -> int:
        self._require_open()
        payload = to_bytes(data, self._encoding)
        self.writes.append(payload)
        self._last_write = payload
        return len(payload)

    def read(self, num_bytes: int = -1) -> bytes:
        self._require_open()
        if self._responses:
            resp = self._responses.popleft()
        else:
            resp = self._last_write  # loopback
        return resp if num_bytes < 0 else resp[:num_bytes]

    def query(self, command) -> bytes:
        self.write(command)
        return self.read()

    # --- test scripting helpers ---
    def set_next_response(self, *responses) -> None:
        self._responses.extend(to_bytes(r, self._encoding) for r in responses)

    def assert_wrote(self, *expected) -> None:
        exp = [to_bytes(e, self._encoding) for e in expected]
        assert self.writes == exp, f"writes {self.writes} != expected {exp}"
