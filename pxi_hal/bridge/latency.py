"""Measure bridge per-request timing against a running service.

    python -m pxi_hal.bridge.latency --port 50100 --signal AO_00 --values 0 1 -n 1000

Arms a session, issues ``n`` single-signal ``set`` requests alternating between
the given values, disarms, and prints for each of:

- round trip   (client clock: send -> reply received; includes the network)
- controller   (t_done_ns - t_rx_ns: request received -> last driver call done)
- driver write (t_signal_ns - t_rx_ns: request received -> this signal's write returned)

the median, 99th percentile and maximum, in microseconds. ``--selftest`` runs a
service in-process against a config (simulated cards make it hardware-free).
"""

from __future__ import annotations

import argparse
import statistics
import time

from pxi_hal.bridge.client import BridgeClient


def _pct(sorted_vals: list[float], p: float) -> float:
    if not sorted_vals:
        return float("nan")
    k = max(0, min(len(sorted_vals) - 1, int(round(p / 100 * len(sorted_vals) + 0.5)) - 1))
    return sorted_vals[k]


def summarize(name: str, ns: list[int]) -> str:
    us = sorted(v / 1000 for v in ns)
    return (f"{name:<13} n={len(us):<6} median={statistics.median(us):9.1f} us  "
            f"p99={_pct(us, 99):9.1f} us  max={us[-1]:9.1f} us")


def measure(host: str, port: int, signal: str, values: list, n: int) -> dict[str, list[int]]:
    rtt, ctrl, drv = [], [], []
    with BridgeClient(host, port) as c:
        armed = c.request("arm", tag="latency", lease_s=2.0)
        if not armed["ok"]:
            raise SystemExit(f"arm failed: {armed}")
        sid = armed["session"]
        try:
            for i in range(n):
                v = values[i % len(values)]
                t0 = time.perf_counter_ns()
                r = c.request("set", session=sid, values={signal: v})
                t1 = time.perf_counter_ns()
                if not r["ok"]:
                    raise SystemExit(f"set failed: {r}")
                rtt.append(t1 - t0)
                ctrl.append(r["t_done_ns"] - r["t_rx_ns"])
                drv.append(r["results"][signal]["t_signal_ns"] - r["t_rx_ns"])
        finally:
            c.request("disarm", session=sid)
    return {"round trip": rtt, "controller": ctrl, "driver write": drv}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m pxi_hal.bridge.latency")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=50100)
    p.add_argument("--signal", required=True, help="output signal to write")
    p.add_argument("--values", nargs="+", required=True,
                   help="values to alternate (numbers; for digital use 0 1)")
    p.add_argument("-n", type=int, default=1000)
    p.add_argument("--selftest", metavar="CONFIG",
                   help="start an in-process service on this config and measure it")
    p.add_argument("--simulate", action="store_true",
                   help="with --selftest: force every card simulated (no hardware)")
    args = p.parse_args(argv)
    values = [float(v) if "." in v else int(v) for v in args.values]

    thread = bench = None
    host, port = args.host, args.port
    if args.selftest:
        from pxi_hal.bridge.core import BridgeCore
        from pxi_hal.bridge.server import BridgeThread
        from pxi_hal.config import force_simulated, load_config
        from pxi_hal.testbench import TestBench
        cfg = load_config(args.selftest)
        bench = TestBench(force_simulated(cfg) if args.simulate else cfg)
        bench.start()
        thread = BridgeThread(BridgeCore(bench, chassis="selftest")).start()
        host, port = "127.0.0.1", thread.port
    try:
        stats = measure(host, port, args.signal, values, args.n)
    finally:
        if thread is not None:
            thread.stop()
        if bench is not None:
            bench.stop()
    for name, ns in stats.items():
        print(summarize(name, ns))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
