"""``python -m pxi_hal.bridge`` — run the bridge service on the controller.

Example (controller on the private link 192.168.50.2, laptop at 192.168.50.1):

    python -m pxi_hal.bridge --config config/chassis/desktop-13aeuh7.yaml `
        --bind 192.168.50.2 --port 50100 --allow 192.168.50.1

Safety sequence: the TestBench starts (every output driven safe), the server
listens, and on any exit — Ctrl+C, Ctrl+Break, an error — every output is driven
safe again before the cards are released. A hard kill (Task Manager, power loss)
skips all of that; see docs/card-behaviour.md for what the pins then do.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import signal
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from pxi_hal.bridge.core import BridgeCore, EventLog
from pxi_hal.bridge.server import parse_allowlist, serve
from pxi_hal.config import BENCH_CONFIG_ENV, force_simulated, load_config
from pxi_hal.testbench import TestBench

DEFAULT_PORT = 50100

_log = logging.getLogger("pxi_hal.bridge")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="python -m pxi_hal.bridge",
        description="Expose this chassis's signals to the HIL API over TCP "
                    "(protocol: docs/bridge-protocol.md).")
    p.add_argument("--config", default=os.environ.get(BENCH_CONFIG_ENV),
                   help=f"chassis config YAML (default: ${BENCH_CONFIG_ENV})")
    p.add_argument("--chassis", default=None,
                   help="chassis name reported in hello (default: config file stem)")
    p.add_argument("--bind", default="127.0.0.1",
                   help="address to listen on, e.g. the private-link address "
                        "192.168.50.2 (default: 127.0.0.1)")
    p.add_argument("--port", type=int, default=DEFAULT_PORT,
                   help=f"TCP port (default: {DEFAULT_PORT})")
    p.add_argument("--allow", action="append", default=None, metavar="ADDR[/PREFIX]",
                   help="peer address or CIDR allowed to connect; repeatable "
                        "(default: 127.0.0.1 only)")
    p.add_argument("--lease-default", type=float, default=0.5, metavar="S",
                   help="lease when arm gives no lease_s (default: 0.5)")
    p.add_argument("--lease-max", type=float, default=5.0, metavar="S",
                   help="largest lease_s a client may request (default: 5.0)")
    p.add_argument("--event-log", default=None, metavar="PATH",
                   help="JSON-lines event log (default: "
                        "logs/bridge-events-<UTC time>.jsonl)")
    p.add_argument("--simulate", action="store_true",
                   help="force every card onto the simulated backend (no hardware "
                        "is touched); for exercising the service off-bench")
    p.add_argument("--log-level", default="INFO",
                   choices=["DEBUG", "INFO", "WARNING", "ERROR"])
    return p


async def _serve_until_signalled(core: BridgeCore, args) -> None:
    """Serve until Ctrl+Break / SIGTERM (or Ctrl+C) arrives.

    Ctrl+C: asyncio.run() cancels this task, so serve()'s ``finally`` runs
    core.shutdown("exit") before anything else is torn down. Ctrl+Break and
    console-close (SIGBREAK on Windows) and SIGTERM (POSIX) set the stop event
    instead of raising — raising inside the loop would let asyncio cancel the
    client tasks first, logging the safe-drive as a 'disconnect' lapse rather
    than an orderly 'exit'."""
    loop = asyncio.get_running_loop()
    stop = asyncio.Event()

    def _request_stop(signum, frame):
        loop.call_soon_threadsafe(stop.set)

    for name in ("SIGBREAK", "SIGTERM"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), _request_stop)
    await serve(core, args.bind, args.port, args.allow or ["127.0.0.1"], stop)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(level=args.log_level,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if not args.config:
        print(f"error: no chassis config; pass --config or set ${BENCH_CONFIG_ENV}",
              file=sys.stderr)
        return 2
    try:
        parse_allowlist(args.allow or ["127.0.0.1"])
    except ValueError as e:
        print(f"error: bad --allow entry: {e}", file=sys.stderr)
        return 2
    if not (0 < args.lease_default <= args.lease_max):
        print("error: need 0 < --lease-default <= --lease-max", file=sys.stderr)
        return 2

    config = load_config(args.config)
    if args.simulate:
        config = force_simulated(config)
        _log.warning("--simulate: all cards simulated; NO hardware will be driven")
    chassis = args.chassis or Path(args.config).stem
    log_path = args.event_log or (
        Path("logs") / f"bridge-events-{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}.jsonl")

    bench = TestBench(config)
    events = None
    core = None
    try:
        bench.start()  # opens every signal and drives each output safe
        events = EventLog(log_path, clock=time.perf_counter_ns)
        core = BridgeCore(bench, chassis=chassis, lease_default_s=args.lease_default,
                          lease_max_s=args.lease_max, event_log=events)
        _log.info("chassis %r up; %d signals exposed; event log %s",
                  chassis, len(core.signals), log_path)
        asyncio.run(_serve_until_signalled(core, args))
    except KeyboardInterrupt:
        _log.info("interrupted; driving outputs safe")
    finally:
        if core is not None:
            core.shutdown("exit")        # no-op if serve() already did it
        bench.stop()                     # drives safe again, then releases cards
        if events is not None:
            events.close()
        _log.info("stopped")
    return 0
