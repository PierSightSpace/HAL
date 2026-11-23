"""Bridge state machine: sessions, lease, safety, event log. No sockets.

All methods run on one thread (the server's event loop), so hardware access is
serialized and no locking is needed. Every path that can leave outputs in an
unknown state ends in :meth:`BridgeCore._drive_safe`:

- lease runs out                     -> lapse, cause ``lease_expired``
- the armed connection drops         -> lapse, cause ``disconnect``
- a driver call fails during ``set`` -> lapse, cause ``hardware``
- ``disarm``                         -> safe, session ended
- service shutdown                   -> safe, cause ``exit``

A lapse ends the session; output resumes only after a fresh ``arm``.
"""

from __future__ import annotations

import json
import logging
import secrets
import time
from collections import OrderedDict
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, TextIO

from pxi_hal import __version__ as _HAL_VERSION
from pxi_hal.bridge.protocol import (
    MAX_TAG_CHARS, PROTOCOL_VERSION, BridgeError, SignalInfo, build_signal_table,
    coerce_set_value, decode_request,
)
from pxi_hal.testbench import TestBench

_log = logging.getLogger(__name__)

SERVICE_VERSION = _HAL_VERSION
_NS = 1_000_000_000
_EXPIRED_MEMORY = 32  # how many lapsed session ids to remember for lease_expired


class EventLog:
    """Append-only JSON-lines event log: the controller half of a run's evidence.

    One line per state change, each with ``t_ns`` from the same monotonic clock
    as the reply timestamps plus a UTC wall-clock ``wall`` for humans. Flushed
    per line so a crash loses at most the line being written."""

    def __init__(self, path: str | Path | None, clock: Callable[[], int]) -> None:
        self._clock = clock
        self.path = Path(path) if path is not None else None
        self._fh: TextIO | None = None
        if self.path is not None:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self._fh = open(self.path, "a", encoding="utf-8")

    def write(self, event: str, **fields: Any) -> dict:
        rec = {"event": event, "t_ns": self._clock(),
               "wall": datetime.now(timezone.utc).isoformat(timespec="microseconds"),
               **fields}
        if self._fh is not None:
            try:
                self._fh.write(json.dumps(rec, default=str, separators=(",", ":")) + "\n")
                self._fh.flush()
            except Exception:
                _log.exception("event log write failed")
        return rec

    def close(self) -> None:
        if self._fh is not None:
            self._fh.close()
            self._fh = None


@dataclass
class _Session:
    id: str
    conn: str
    tag: str | None
    lease_ns: int
    deadline_ns: int
    armed_t_ns: int


class BridgeCore:
    """Protocol handler bound to one *started* TestBench."""

    def __init__(self, bench: TestBench, *, chassis: str,
                 lease_default_s: float = 0.5, lease_max_s: float = 5.0,
                 event_log: EventLog | None = None,
                 clock: Callable[[], int] = time.perf_counter_ns) -> None:
        if not bench.started:
            raise RuntimeError("BridgeCore needs a started TestBench")
        if not (0 < lease_default_s <= lease_max_s):
            raise ValueError("need 0 < lease_default_s <= lease_max_s")
        self._bench = bench
        self._chassis = chassis
        self._lease_default_s = float(lease_default_s)
        self._lease_max_s = float(lease_max_s)
        self.clock = clock
        self._events = event_log if event_log is not None else EventLog(None, clock)
        self._signals: dict[str, SignalInfo] = build_signal_table(bench.config)
        self._session: _Session | None = None
        self._expired: OrderedDict[str, str] = OrderedDict()  # session id -> cause
        self._last_lapse: dict | None = None
        self._commanded: dict[str, Any] = {}
        self._measured: dict[str, dict] = {}
        self._shut_down = False
        self.counters = {"requests": 0, "errors": 0, "arms": 0, "sets": 0,
                         "signals_written": 0, "lapses": 0, "safe_failures": 0}
        self._reset_commanded()
        self._events.write("start", chassis=chassis, protocol=PROTOCOL_VERSION,
                           service_version=SERVICE_VERSION,
                           lease_default_s=self._lease_default_s,
                           lease_max_s=self._lease_max_s,
                           signals=sorted(self._signals))
        # TestBench.start() already drove everything safe; record that it holds.
        self._events.write("safe", reason="start", failures={})

    # ------------------------------------------------------------------ helpers

    @property
    def signals(self) -> dict[str, SignalInfo]:
        return self._signals

    @property
    def armed(self) -> bool:
        return self._session is not None

    def log_event(self, event: str, **fields: Any) -> None:
        self._events.write(event, **fields)

    def _reset_commanded(self, failed: set[str] = frozenset()) -> None:
        for name, info in self._signals.items():
            if info.is_output:
                # A signal whose safe drive failed is in an unknown state.
                self._commanded[name] = None if name in failed else info.safe

    def _drive_safe(self, reason: str) -> dict[str, str]:
        failures = {name: f"{type(e).__name__}: {e}"
                    for name, e in self._bench.drive_all_safe().items()}
        self._reset_commanded(set(failures))
        self.counters["safe_failures"] += len(failures)
        self._events.write("safe", reason=reason, failures=failures)
        for name, err in failures.items():
            self._events.write("error", where="drive_safe", signal=name, detail=err)
        return failures

    def _lapse(self, cause: str) -> None:
        s = self._session
        if s is None:
            return
        self._session = None
        self._expired[s.id] = cause
        while len(self._expired) > _EXPIRED_MEMORY:
            self._expired.popitem(last=False)
        failures = self._drive_safe(reason=cause)
        now = self.clock()
        self._last_lapse = {"cause": cause, "session": s.id, "tag": s.tag, "t_ns": now,
                            "safe_failures": failures}
        self.counters["lapses"] += 1
        self._events.write("lapse", cause=cause, session=s.id, tag=s.tag, conn=s.conn)
        _log.warning("session %s (%s) lapsed: %s", s.id, s.tag, cause)

    def check_lease(self, now: int | None = None) -> None:
        """Lapse the session if its lease has run out. Called by the watchdog and
        at the start of every request (so a late request never beats a lapse)."""
        s = self._session
        if s is not None and (self.clock() if now is None else now) >= s.deadline_ns:
            self._lapse("lease_expired")

    def seconds_to_deadline(self) -> float | None:
        s = self._session
        if s is None:
            return None
        return (s.deadline_ns - self.clock()) / _NS

    def on_connect(self, conn: str, peer: str) -> None:
        self._events.write("connect", conn=conn, peer=peer)

    def on_disconnect(self, conn: str) -> None:
        self._events.write("disconnect", conn=conn)
        if self._session is not None and self._session.conn == conn:
            self._lapse("disconnect")

    def shutdown(self, cause: str = "exit") -> None:
        """Drive every output safe and end any session. Idempotent."""
        if self._shut_down:
            return
        self._shut_down = True
        if self._session is not None:
            self._lapse(cause)
        else:
            self._drive_safe(reason=cause)
        self._events.write("exit", cause=cause, counters=dict(self.counters))

    # ----------------------------------------------------------------- dispatch

    def handle_line(self, conn: str, line: bytes, t_rx_ns: int) -> dict:
        """Handle one request line; always returns a reply dict (never raises)."""
        self.counters["requests"] += 1
        req_id = None
        try:
            req = decode_request(line)
            req_id = req.get("id")
            op = req.get("op")
            handler = self._OPS.get(op) if isinstance(op, str) else None
            if handler is None:
                raise BridgeError("bad_request", f"unknown or missing op {op!r}")
            self.check_lease()
            if self._shut_down:
                raise BridgeError("not_armed", "service is shutting down")
            fields = handler(self, conn, req)
            reply = {"id": req_id, "ok": True, **fields}
        except BridgeError as e:
            self.counters["errors"] += 1
            reply = {"id": req_id, "ok": False, "error": e.reason, "detail": e.detail,
                     **e.extra}
        except Exception as e:  # defensive: a bug must not kill the connection
            _log.exception("unexpected error handling request")
            self.counters["errors"] += 1
            self._events.write("error", where="handle", detail=repr(e))
            reply = {"id": req_id, "ok": False, "error": "hardware",
                     "detail": f"internal error: {type(e).__name__}: {e}"}
        reply["t_rx_ns"] = t_rx_ns
        reply["t_done_ns"] = self.clock()
        return reply

    # -------------------------------------------------------------- session ops

    def _require_session(self, conn: str, req: dict) -> _Session:
        sid = req.get("session")
        if not isinstance(sid, str):
            raise BridgeError("bad_request", "missing or non-string 'session'")
        s = self._session
        if s is None:
            if sid in self._expired:
                raise BridgeError("lease_expired",
                                  f"session ended ({self._expired[sid]}); arm again")
            raise BridgeError("not_armed", "no session is armed")
        if sid != s.id:
            raise BridgeError("wrong_session", "session id does not match the armed session")
        if conn != s.conn:
            raise BridgeError("wrong_session", "session belongs to another connection")
        return s

    def _op_hello(self, conn: str, req: dict) -> dict:
        return {
            "protocol": PROTOCOL_VERSION,
            "chassis": self._chassis,
            "service_version": SERVICE_VERSION,
            "lease_default_s": self._lease_default_s,
            "lease_max_s": self._lease_max_s,
            "signals": {n: i.describe() for n, i in self._signals.items()},
            # Additive (protocol 1): t_signal_ns is when the driver call returned
            # (commanded), not a hardware-timestamped pin edge. See brief item 7.
            "timing": {"clock": "perf_counter_ns", "t_signal": "commanded"},
        }

    def _op_arm(self, conn: str, req: dict) -> dict:
        lease_s = req.get("lease_s", self._lease_default_s)
        if isinstance(lease_s, bool) or not isinstance(lease_s, (int, float)) \
                or not (0 < lease_s <= self._lease_max_s):
            raise BridgeError("bad_request",
                              f"lease_s must be a number in (0, {self._lease_max_s}]")
        tag = req.get("tag")
        if tag is not None and (not isinstance(tag, str) or len(tag) > MAX_TAG_CHARS):
            raise BridgeError("bad_request", f"tag must be a string of <= {MAX_TAG_CHARS} chars")
        if self._session is not None:
            raise BridgeError("busy", f"another session is armed (tag={self._session.tag!r})")
        # Outputs are already safe (start/lapse/disarm all end there); re-assert
        # it so a session never starts from a stale or failed state.
        failures = self._drive_safe(reason="arm")
        if failures:
            raise BridgeError("hardware", "could not drive outputs safe; not arming",
                              failures=failures)
        now = self.clock()
        lease_ns = int(lease_s * _NS)
        s = _Session(id=secrets.token_hex(8), conn=conn, tag=tag, lease_ns=lease_ns,
                     deadline_ns=now + lease_ns, armed_t_ns=now)
        self._session = s
        self.counters["arms"] += 1
        self._events.write("arm", session=s.id, tag=tag, conn=conn, lease_s=float(lease_s))
        return {"session": s.id, "lease_s": float(lease_s)}

    def _op_renew(self, conn: str, req: dict) -> dict:
        s = self._require_session(conn, req)
        s.deadline_ns = self.clock() + s.lease_ns
        return {"lease_expires_in_s": s.lease_ns / _NS}

    def _op_set(self, conn: str, req: dict) -> dict:
        s = self._require_session(conn, req)
        # Proof of life from the armed client: restart the lease even if the
        # values below are rejected.
        s.deadline_ns = self.clock() + s.lease_ns
        values = req.get("values")
        if not isinstance(values, dict) or not values:
            raise BridgeError("bad_request", "'values' must be a non-empty object")

        # 1) Validate everything before writing anything.
        plan: list[tuple[str, SignalInfo, Any]] = []
        for name, raw in values.items():
            info = self._signals.get(name)
            if info is None:
                raise BridgeError("unknown_signal", f"no signal {name!r}", signal=name)
            if not info.is_output:
                raise BridgeError("not_output", f"signal {name!r} is an input", signal=name)
            plan.append((name, info, coerce_set_value(info, raw)))

        # 2) Write in the given order.
        results: dict[str, dict] = {}
        for name, info, v in plan:
            res = self._bench[name]
            try:
                if info.capability == "DigitalIO":
                    res.set_state(v)
                    shown: Any = int(v)
                else:
                    res.write(v)
                    shown = v
            except Exception as e:
                detail = f"{type(e).__name__}: {e}"
                self._events.write("error", where="set", signal=name, detail=detail,
                                   session=s.id)
                self._lapse("hardware")
                raise BridgeError("hardware", f"writing {name!r} failed: {detail}; "
                                  f"all outputs driven safe, session ended",
                                  signal=name, results=results) from None
            t_sig = self.clock()
            self._commanded[name] = shown
            results[name] = {"value": shown, "t_signal_ns": t_sig}

        self.counters["sets"] += 1
        self.counters["signals_written"] += len(results)
        self._events.write("set", session=s.id,
                           values={n: r["value"] for n, r in results.items()},
                           t_signal_ns={n: r["t_signal_ns"] for n, r in results.items()})
        return {"results": results, "lease_expires_in_s": s.lease_ns / _NS}

    def _op_get(self, conn: str, req: dict) -> dict:
        names = req.get("names")
        if names is None:
            names = list(self._signals)
        elif not isinstance(names, list) or not all(isinstance(n, str) for n in names):
            raise BridgeError("bad_request", "'names' must be a list of strings")
        for n in names:
            if n not in self._signals:
                raise BridgeError("unknown_signal", f"no signal {n!r}", signal=n)
        out: dict[str, dict] = {}
        for n in names:
            info = self._signals[n]
            if info.is_output:
                out[n] = {"value": self._commanded.get(n), "source": "commanded"}
                continue
            try:
                raw = self._bench[n].read()
            except Exception as e:
                raise BridgeError("hardware", f"reading {n!r} failed: "
                                  f"{type(e).__name__}: {e}", signal=n) from None
            entry = {"value": raw, "source": "measured", "t_ns": self.clock()}
            self._measured[n] = entry
            out[n] = entry
        return {"values": out}

    def _op_status(self, conn: str, req: dict) -> dict:
        s = self._session
        sigs = {}
        for n, info in self._signals.items():
            if info.is_output:
                sigs[n] = {"value": self._commanded.get(n), "source": "commanded"}
            else:
                m = self._measured.get(n)
                sigs[n] = {"value": m["value"] if m else None, "source": "measured",
                           "t_ns": m["t_ns"] if m else None}
        return {
            "armed": s is not None,
            "tag": s.tag if s else None,
            "owned_by_you": bool(s and s.conn == conn),
            "lease_s": s.lease_ns / _NS if s else None,
            "lease_remaining_s": max(0.0, (s.deadline_ns - self.clock()) / _NS) if s else None,
            "last_lapse": self._last_lapse,
            "signals": sigs,
            "counters": dict(self.counters),
        }

    def _op_disarm(self, conn: str, req: dict) -> dict:
        s = self._require_session(conn, req)
        self._session = None
        failures = self._drive_safe(reason="disarm")
        self._events.write("disarm", session=s.id, tag=s.tag)
        if failures:
            raise BridgeError("hardware", "session ended but some outputs failed to go safe",
                              failures=failures)
        return {}

    _OPS: dict[str, Callable[["BridgeCore", str, dict], dict]] = {
        "hello": _op_hello,
        "arm": _op_arm,
        "renew": _op_renew,
        "set": _op_set,
        "get": _op_get,
        "status": _op_status,
        "disarm": _op_disarm,
    }
