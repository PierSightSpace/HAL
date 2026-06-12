"""Simulated SerialBus — records writes; scriptable responses via a receive buffer.

``set_next_response`` appends bytes to a receive buffer; read()/query() consume
from it, so partial reads don't lose the remainder (like a real serial RX buffer).
If the buffer is empty, read() returns b"" — a forgotten ``set_next_response``
fails loudly in the test rather than being masked. Pass ``loopback=True`` to opt
into echoing writes (for DUTs that genuinely echo).
"""

from __future__ import annotations

from pxi_hal.capabilities.serial_bus import SerialBus, to_bytes


class SimulatedSerialBus(SerialBus):
    def __init__(self, *, loopback: bool = False, **kwargs):
        super().__init__(**kwargs)
        self._loopback = bool(loopback)
        self.writes: list[bytes] = []
        self._rx = bytearray()  # pending received bytes

    def _open(self) -> None:
        pass

    def _close(self) -> None:
        self._rx.clear()

    def write(self, data) -> int:
        self._require_open()
        payload = to_bytes(data, self._encoding)
        self.writes.append(payload)
        if self._loopback:
            self._rx.extend(payload)
        return len(payload)

    def read(self, num_bytes: int = -1) -> bytes:
        self._require_open()
        if num_bytes < 0:
            out = bytes(self._rx)
            self._rx.clear()
        else:
            out = bytes(self._rx[:num_bytes])
            del self._rx[:num_bytes]
        return out

    def query(self, command) -> bytes:
        self.write(command)
        return self.read()

    # --- test scripting / assertion helpers (not part of the HAL contract) ---
    def set_next_response(self, *responses) -> None:
        for r in responses:
            self._rx.extend(to_bytes(r, self._encoding))

    def assert_wrote(self, *expected) -> None:
        exp = [to_bytes(e, self._encoding) for e in expected]
        assert self.writes == exp, f"writes {self.writes} != expected {exp}"
