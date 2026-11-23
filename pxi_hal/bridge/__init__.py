"""Bridge service: exposes a started TestBench's signals over TCP to the HIL API.

The laptop (``hil`` repo) runs the physics plant and its followers; only the
step "set this signal to this value" crosses the LAN to this service. The wire
protocol is documented in ``docs/bridge-protocol.md`` and is a contract with the
``hil`` client: change it only by bumping ``PROTOCOL_VERSION``.

Layout:

- :mod:`pxi_hal.bridge.protocol` — protocol constants, errors, signal table and
  value checking (no I/O).
- :mod:`pxi_hal.bridge.core`     — the session / lease / safety state machine and
  the event log (no sockets; unit-testable).
- :mod:`pxi_hal.bridge.server`   — asyncio TCP transport, peer allowlist, lease
  watchdog.
- :mod:`pxi_hal.bridge.cli`      — ``python -m pxi_hal.bridge`` entry point.
- :mod:`pxi_hal.bridge.client`   — minimal blocking reference client.
- :mod:`pxi_hal.bridge.latency`  — per-request timing measurement tool.

Nothing here imports an NI driver; with a simulated chassis config the whole
service runs on any machine.
"""

from pxi_hal.bridge.protocol import PROTOCOL_VERSION

__all__ = ["PROTOCOL_VERSION"]
