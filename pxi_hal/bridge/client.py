"""Minimal blocking client for the bridge protocol.

A reference for the ``hil`` client and the transport used by the tests and the
latency tool. Not part of the HAL contract.
"""

from __future__ import annotations

import itertools
import json
import socket
from typing import Any


class BridgeClient:
    def __init__(self, host: str, port: int, timeout: float = 5.0) -> None:
        self._sock = socket.create_connection((host, port), timeout=timeout)
        self._sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self._rfile = self._sock.makefile("rb")
        self._ids = itertools.count(1)

    def send_raw(self, data: bytes) -> dict | None:
        """Send raw bytes and read one reply line (None on EOF)."""
        self._sock.sendall(data)
        line = self._rfile.readline()
        return json.loads(line) if line else None

    def request(self, op: str, **fields: Any) -> dict:
        req_id = next(self._ids)
        msg = {"op": op, "id": req_id, **fields}
        reply = self.send_raw((json.dumps(msg) + "\n").encode("utf-8"))
        if reply is None:
            raise ConnectionError("bridge closed the connection")
        if reply.get("id") != req_id:
            raise RuntimeError(f"reply id {reply.get('id')!r} != request id {req_id!r}")
        return reply

    def close(self) -> None:
        try:
            self._rfile.close()
        finally:
            self._sock.close()

    def __enter__(self) -> "BridgeClient":
        return self

    def __exit__(self, *exc) -> None:
        self.close()
