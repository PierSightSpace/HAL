"""asyncio TCP transport for the bridge: peer allowlist, line framing, watchdog.

One event loop thread does everything — reading requests, calling the core
(and through it the drivers), and checking the lease — so hardware access is
serialized. Consequence: a driver call that blocks also delays the lease
watchdog. A hung driver (or a killed process) therefore cannot be covered by
software; that case needs a card-level watchdog (docs/card-behaviour.md).

Timer resolution: on Windows the asyncio clock wakes at ~15.6 ms granularity, so
a lapse is detected up to ~16 ms after the deadline (plus any in-flight driver
call). Requests are also lease-checked on arrival, so a late ``set`` is never
applied after its lease has run out.
"""

from __future__ import annotations

import asyncio
import contextlib
import ipaddress
import itertools
import logging
import socket
import threading
from typing import Iterable

from pxi_hal.bridge.core import BridgeCore
from pxi_hal.bridge.protocol import MAX_LINE_BYTES, encode_reply

_log = logging.getLogger(__name__)

_WATCHDOG_MAX_SLEEP_S = 0.05
_WATCHDOG_MIN_SLEEP_S = 0.001


def parse_allowlist(entries: Iterable[str]) -> list[ipaddress._BaseNetwork]:
    """Parse peer allowlist entries: single addresses or CIDR networks."""
    nets = []
    for e in entries:
        nets.append(ipaddress.ip_network(e.strip(), strict=False))
    if not nets:
        raise ValueError("peer allowlist is empty; nobody could connect")
    return nets


def _peer_allowed(ip: str, nets: list) -> bool:
    try:
        addr = ipaddress.ip_address(ip.split("%")[0])
    except ValueError:
        return False
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped is not None:
        addr = addr.ipv4_mapped
    return any(addr in n for n in nets)


class BridgeServer:
    """Serves one :class:`BridgeCore` on ``host:port`` (port 0 = pick a free one)."""

    def __init__(self, core: BridgeCore, host: str, port: int,
                 allowed_peers: Iterable[str]) -> None:
        self.core = core
        self.host = host
        self.port = port
        self._allowed = parse_allowlist(allowed_peers)
        self._server: asyncio.base_events.Server | None = None
        self._watchdog: asyncio.Task | None = None
        self._writers: set[asyncio.StreamWriter] = set()
        self._ids = itertools.count(1)

    async def start(self) -> None:
        self._server = await asyncio.start_server(
            self._on_client, self.host, self.port, limit=MAX_LINE_BYTES)
        self.port = self._server.sockets[0].getsockname()[1]
        self._watchdog = asyncio.create_task(self._watchdog_loop())
        self.core.log_event("listen", host=self.host, port=self.port,
                            allowed=[str(n) for n in self._allowed])
        _log.info("bridge listening on %s:%s (allowed peers: %s)", self.host, self.port,
                  ", ".join(str(n) for n in self._allowed))

    async def close(self) -> None:
        if self._watchdog is not None:
            self._watchdog.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._watchdog
        if self._server is not None:
            self._server.close()
        for w in list(self._writers):
            w.close()
        if self._server is not None:
            with contextlib.suppress(Exception):
                await asyncio.wait_for(self._server.wait_closed(), timeout=2.0)

    async def _watchdog_loop(self) -> None:
        while True:
            try:
                self.core.check_lease()
            except Exception:
                _log.exception("lease watchdog error")
            remaining = self.core.seconds_to_deadline()
            if remaining is None:
                delay = _WATCHDOG_MAX_SLEEP_S
            else:
                delay = min(max(remaining, _WATCHDOG_MIN_SLEEP_S), _WATCHDOG_MAX_SLEEP_S)
            await asyncio.sleep(delay)

    async def _on_client(self, reader: asyncio.StreamReader,
                         writer: asyncio.StreamWriter) -> None:
        peer = writer.get_extra_info("peername") or ("?", 0)
        ip, port = str(peer[0]), peer[1]
        if not _peer_allowed(ip, self._allowed):
            self.core.log_event("reject", peer=f"{ip}:{port}")
            _log.warning("rejected connection from %s:%s (not in allowlist)", ip, port)
            writer.close()
            return
        sock = writer.get_extra_info("socket")
        if sock is not None:
            with contextlib.suppress(OSError):
                sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        conn = f"{ip}:{port}#{next(self._ids)}"
        self._writers.add(writer)
        self.core.on_connect(conn, f"{ip}:{port}")
        try:
            while True:
                try:
                    line = await reader.readuntil(b"\n")
                except asyncio.IncompleteReadError:
                    break  # EOF (a trailing partial line is discarded)
                except asyncio.LimitOverrunError:
                    t_rx = self.core.clock()
                    reply = self.core.handle_line(conn, b"", t_rx)
                    reply.update(error="bad_request",
                                 detail=f"request line exceeds {MAX_LINE_BYTES} bytes; closing")
                    writer.write(encode_reply(reply))
                    await writer.drain()
                    break
                t_rx = self.core.clock()
                reply = self.core.handle_line(conn, line, t_rx)
                writer.write(encode_reply(reply))
                await writer.drain()
        except (ConnectionError, OSError):
            pass
        finally:
            self._writers.discard(writer)
            self.core.on_disconnect(conn)
            writer.close()
            with contextlib.suppress(Exception):
                await writer.wait_closed()


async def serve(core: BridgeCore, host: str, port: int, allowed_peers: Iterable[str],
                stop: asyncio.Event, started: "threading.Event | None" = None,
                server_out: list | None = None) -> None:
    """Run until ``stop`` is set; then drive safe (core.shutdown) and close."""
    server = BridgeServer(core, host, port, allowed_peers)
    await server.start()
    if server_out is not None:
        server_out.append(server)
    if started is not None:
        started.set()
    try:
        await stop.wait()
    finally:
        core.shutdown("exit")   # safe first, then tear down the transport
        await server.close()


class BridgeThread:
    """Run a bridge server on a background thread (tests, embedding).

    ``start()`` returns once the socket is listening; ``port`` is then the bound
    port. ``stop()`` drives outputs safe (via ``core.shutdown``) and joins."""

    def __init__(self, core: BridgeCore, host: str = "127.0.0.1", port: int = 0,
                 allowed_peers: Iterable[str] = ("127.0.0.1",)) -> None:
        self.core = core
        self._host, self._port, self._allowed = host, port, list(allowed_peers)
        self._loop: asyncio.AbstractEventLoop | None = None
        self._stop: asyncio.Event | None = None
        self._started = threading.Event()
        self._servers: list[BridgeServer] = []
        self._thread: threading.Thread | None = None
        self._error: BaseException | None = None

    @property
    def port(self) -> int:
        return self._servers[0].port

    def start(self, timeout: float = 5.0) -> "BridgeThread":
        self._thread = threading.Thread(target=self._run, name="bridge", daemon=True)
        self._thread.start()
        if not self._started.wait(timeout):
            raise RuntimeError(f"bridge did not start: {self._error!r}")
        return self

    def _run(self) -> None:
        loop = asyncio.new_event_loop()
        self._loop = loop
        self._stop = asyncio.Event()
        try:
            loop.run_until_complete(serve(self.core, self._host, self._port,
                                          self._allowed, self._stop, self._started,
                                          self._servers))
        except BaseException as e:  # surfaced via start()/stop()
            self._error = e
            self._started.set()
        finally:
            loop.close()

    def call(self, fn, *args):
        """Run ``fn(*args)`` on the server's loop thread and return its result."""
        fut = asyncio.run_coroutine_threadsafe(_acall(fn, *args), self._loop)
        return fut.result(timeout=5.0)

    def stop(self, timeout: float = 5.0) -> None:
        if self._loop is not None and self._stop is not None and self._loop.is_running():
            self._loop.call_soon_threadsafe(self._stop.set)
        if self._thread is not None:
            self._thread.join(timeout)
        if self._error is not None:
            raise self._error


async def _acall(fn, *args):
    return fn(*args)
