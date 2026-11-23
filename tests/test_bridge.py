"""Bridge service over real TCP on localhost (brief section 5 item 5).

Runs the service against the simulated backend, using the real chassis file
(config/chassis/desktop-13aeuh7.yaml) with every card forced to simulated, so
the signal map under test is the one the controller will serve. Proves: lease
lapse, disconnect, rejected limit (nothing written), busy for a second client,
safe values on exit, and the event log.
"""

from __future__ import annotations

import json
import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

from pxi_hal.bridge.client import BridgeClient
from pxi_hal.bridge.core import BridgeCore, EventLog
from pxi_hal.bridge.protocol import MAX_LINE_BYTES, PROTOCOL_VERSION
from pxi_hal.bridge.server import BridgeThread
from pxi_hal.config import force_simulated, load_config
from pxi_hal.testbench import TestBench

REPO = Path(__file__).resolve().parents[1]
CHASSIS = REPO / "config" / "chassis" / "desktop-13aeuh7.yaml"
OUTPUTS = ["AO_00", "AO_01", "AO_02", "AO_03",
           "DIO_OUT_00", "DIO_OUT_01", "DIO_OUT_02", "DIO_OUT_03"]
INPUTS = ["DIO_IN_00", "DIO_IN_01"]


def _until(cond, timeout=2.0, step=0.01):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(step)
    return cond()


class Rig:
    def __init__(self, tmp_path, allowed=("127.0.0.1",), lease_default_s=0.5):
        self.bench = TestBench(force_simulated(load_config(CHASSIS)))
        self.bench.start()
        self.log_path = tmp_path / "events.jsonl"
        self.events = EventLog(self.log_path, clock=time.perf_counter_ns)
        self.core = BridgeCore(self.bench, chassis="test-chassis",
                               lease_default_s=lease_default_s, lease_max_s=5.0,
                               event_log=self.events)
        self.thread = BridgeThread(self.core, allowed_peers=allowed).start()
        self.clients: list[BridgeClient] = []
        self.stopped = False

    def client(self) -> BridgeClient:
        c = BridgeClient("127.0.0.1", self.thread.port, timeout=3.0)
        self.clients.append(c)
        return c

    def stop(self):
        if self.stopped:
            return
        self.stopped = True
        for c in self.clients:
            try:
                c.close()
            except OSError:
                pass
        self.thread.stop()
        self.bench.stop()
        self.events.close()

    def events_list(self) -> list[dict]:
        return [json.loads(line) for line in self.log_path.read_text("utf-8").splitlines()]

    def all_safe(self) -> bool:
        b = self.bench
        return (all(b[n].value == 0.0 for n in OUTPUTS if n.startswith("AO"))
                and all(b[n].level == 0 for n in OUTPUTS if n.startswith("DIO")))


@pytest.fixture
def rig(tmp_path):
    r = Rig(tmp_path)
    yield r
    r.stop()


def _arm(c, **kw):
    r = c.request("arm", **kw)
    assert r["ok"], r
    return r["session"]


# --- hello / discovery -------------------------------------------------------

def test_hello_describes_exactly_this_chassis(rig):
    r = rig.client().request("hello")
    assert r["ok"] and r["protocol"] == PROTOCOL_VERSION
    assert r["chassis"] == "test-chassis"
    assert r["lease_default_s"] == 0.5
    assert list(r["signals"]) == OUTPUTS[:4] + OUTPUTS[4:] + INPUTS
    assert r["signals"]["AO_00"] == {
        "capability": "AnalogOutput", "direction": "output", "units": "V",
        "limits": {"min": 0.0, "max": 5.0}, "safe": 0.0,
        "card": "PXI6739", "channel": "ao0"}
    assert r["signals"]["DIO_OUT_00"]["safe"] == 0
    assert r["signals"]["DIO_IN_00"]["direction"] == "input"
    assert r["signals"]["DIO_IN_00"]["safe"] is None
    assert r["timing"]["t_signal"] == "commanded"


def test_every_reply_carries_controller_timestamps(rig):
    c = rig.client()
    sid = _arm(c)
    r = c.request("set", session=sid, values={"AO_00": 1.0, "DIO_OUT_00": 1})
    assert r["ok"]
    t_sig = [v["t_signal_ns"] for v in r["results"].values()]
    assert r["t_rx_ns"] <= t_sig[0] <= t_sig[1] <= r["t_done_ns"]
    for op in ("hello", "status", "get"):
        rr = c.request(op)
        assert rr["t_rx_ns"] <= rr["t_done_ns"]
    bad = c.request("set", session=sid, values={"AO_00": 99})
    assert not bad["ok"] and bad["t_rx_ns"] <= bad["t_done_ns"]


# --- arm / set / get / status / disarm --------------------------------------

def test_happy_path_set_get_status_disarm(rig):
    c = rig.client()
    sid = _arm(c, tag="run-42", lease_s=1.0)
    r = c.request("set", session=sid, values={"AO_01": 2.5, "DIO_OUT_02": True})
    assert r["ok"], r
    assert r["results"]["AO_01"]["value"] == 2.5
    assert r["results"]["DIO_OUT_02"]["value"] == 1
    assert rig.bench["AO_01"].value == 2.5
    assert rig.bench["DIO_OUT_02"].level == 1

    rig.bench["DIO_IN_00"].set_next_read(1)
    g = c.request("get", names=["AO_01", "DIO_IN_00"])
    assert g["values"]["AO_01"] == {"value": 2.5, "source": "commanded"}
    assert g["values"]["DIO_IN_00"]["value"] == 1
    assert g["values"]["DIO_IN_00"]["source"] == "measured"

    s = c.request("status")
    assert s["armed"] and s["tag"] == "run-42" and s["owned_by_you"]
    assert 0 < s["lease_remaining_s"] <= 1.0
    assert s["signals"]["DIO_OUT_02"]["value"] == 1
    assert s["counters"]["sets"] == 1

    d = c.request("disarm", session=sid)
    assert d["ok"], d
    assert rig.all_safe()
    assert c.request("status")["armed"] is False


def test_set_writes_in_the_given_order(rig):
    c = rig.client()
    sid = _arm(c)
    order = ["DIO_OUT_03", "AO_02", "DIO_OUT_00", "AO_00"]
    r = c.request("set", session=sid,
                  values={"DIO_OUT_03": 1, "AO_02": 1.5, "DIO_OUT_00": 1, "AO_00": 0.5})
    assert list(r["results"]) == order
    ts = [r["results"][n]["t_signal_ns"] for n in order]
    assert ts == sorted(ts)


def test_outputs_stay_safe_after_arm_until_set(rig):
    c = rig.client()
    _arm(c)
    assert rig.all_safe()
    g = c.request("get", names=["AO_00", "DIO_OUT_00"])
    assert g["values"]["AO_00"]["value"] == 0.0
    assert g["values"]["DIO_OUT_00"]["value"] == 0


# --- rejection: nothing written ---------------------------------------------

def test_limit_rejection_writes_nothing(rig):
    c = rig.client()
    sid = _arm(c)
    before = {n: list(rig.bench[n].history) for n in OUTPUTS}
    r = c.request("set", session=sid, values={"AO_00": 1.0, "DIO_OUT_00": 1, "AO_01": 5.01})
    assert r["ok"] is False and r["error"] == "limit" and r["signal"] == "AO_01"
    assert {n: list(rig.bench[n].history) for n in OUTPUTS} == before
    assert rig.all_safe()


@pytest.mark.parametrize("values,error", [
    ({"AO_00": 1.0, "NOPE": 1}, "unknown_signal"),
    ({"AO_00": 1.0, "DIO_IN_00": 1}, "not_output"),
    ({"AO_00": 1.0, "DIO_OUT_00": 2}, "bad_request"),
    ({"AO_00": 1.0, "DIO_OUT_00": "high"}, "bad_request"),
    ({"AO_00": "1.0"}, "bad_request"),
    ({"AO_00": True}, "bad_request"),
    ({"AO_00": -0.1}, "limit"),
    ({}, "bad_request"),
])
def test_rejected_set_writes_nothing(rig, values, error):
    c = rig.client()
    sid = _arm(c)
    before = {n: list(rig.bench[n].history) for n in OUTPUTS}
    r = c.request("set", session=sid, values=values)
    assert r["ok"] is False and r["error"] == error, r
    assert {n: list(rig.bench[n].history) for n in OUTPUTS} == before


def test_nan_and_infinity_are_rejected(rig):
    c = rig.client()
    sid = _arm(c)
    raw = ('{"op":"set","id":1,"session":"%s","values":{"AO_00":NaN}}\n' % sid).encode()
    r = c.send_raw(raw)
    assert r["ok"] is False and r["error"] == "bad_request"
    assert rig.all_safe()


# --- sessions: busy / wrong_session / not_armed ------------------------------

def test_second_client_gets_busy_and_cannot_use_the_session(rig):
    a, b = rig.client(), rig.client()
    sid = _arm(a, tag="first")
    r = b.request("arm", tag="second")
    assert r["ok"] is False and r["error"] == "busy"
    # even holding the right id, another connection can't drive or renew it
    for op, extra in (("set", {"values": {"AO_00": 1.0}}), ("renew", {}), ("disarm", {})):
        rr = b.request(op, session=sid, **extra)
        assert rr["ok"] is False and rr["error"] == "wrong_session", (op, rr)
    assert rig.all_safe()
    # the second client can still observe
    assert b.request("status")["armed"] is True
    assert b.request("status")["owned_by_you"] is False


def test_not_armed_and_wrong_session(rig):
    c = rig.client()
    r = c.request("set", session="deadbeef", values={"AO_00": 1.0})
    assert r["error"] == "not_armed"
    _arm(c)
    r = c.request("renew", session="deadbeef")
    assert r["error"] == "wrong_session"
    r = c.request("arm")
    assert r["error"] == "busy"  # one session at a time, even for its owner


def test_arm_validates_lease_and_tag(rig):
    c = rig.client()
    for bad in (0, -1, 5.01, "1", True):
        r = c.request("arm", lease_s=bad)
        assert r["ok"] is False and r["error"] == "bad_request", bad
    r = c.request("arm", tag=123)
    assert r["error"] == "bad_request"
    r = c.request("arm", tag="x" * 257)
    assert r["error"] == "bad_request"
    assert c.request("arm", lease_s=5.0)["ok"]


# --- lease ---------------------------------------------------------------------

def test_lease_lapse_drives_safe_and_refuses_until_rearm(rig):
    c = rig.client()
    sid = _arm(c, lease_s=0.15, tag="lapse")
    assert c.request("set", session=sid, values={"AO_00": 3.0, "DIO_OUT_01": 1})["ok"]
    assert rig.bench["AO_00"].value == 3.0
    assert _until(lambda: rig.all_safe(), timeout=2.0)

    s = c.request("status")
    assert s["armed"] is False
    assert s["last_lapse"]["cause"] == "lease_expired"
    assert s["last_lapse"]["tag"] == "lapse"
    for op, extra in (("set", {"values": {"AO_00": 1.0}}), ("renew", {})):
        r = c.request(op, session=sid, **extra)
        assert r["ok"] is False and r["error"] == "lease_expired", r
    assert rig.all_safe()  # nothing resumed
    sid2 = _arm(c)
    assert sid2 != sid
    assert c.request("set", session=sid2, values={"AO_00": 1.0})["ok"]


def test_renew_and_set_keep_the_lease_alive(rig):
    c = rig.client()
    sid = _arm(c, lease_s=0.25)
    assert c.request("set", session=sid, values={"AO_00": 2.0})["ok"]
    end = time.monotonic() + 0.8
    i = 0
    while time.monotonic() < end:
        op = "renew" if i % 2 else "set"
        extra = {} if op == "renew" else {"values": {"AO_00": 2.0}}
        r = c.request(op, session=sid, **extra)
        assert r["ok"], r
        if op == "renew":
            assert r["lease_expires_in_s"] == pytest.approx(0.25)
        time.sleep(0.05)
        i += 1
    assert c.request("status")["armed"] is True
    assert rig.bench["AO_00"].value == 2.0


def test_late_request_is_lease_checked_before_it_is_applied(rig):
    # Even if the watchdog hasn't fired yet, a set after the deadline must not
    # be written. Drive the core directly to remove watchdog timing.
    core = rig.core
    conn = "unit#1"
    arm = core.handle_line(conn, b'{"op":"arm","id":1,"lease_s":0.05}', 0)
    sid = arm["session"]
    deadline = core._session.deadline_ns
    before = list(rig.bench["AO_00"].history)
    real_clock = core.clock
    core.clock = lambda: deadline + 1
    try:
        line = json.dumps({"op": "set", "id": 2, "session": sid,
                           "values": {"AO_00": 4.0}}).encode()
        r = core.handle_line(conn, line, deadline + 1)
    finally:
        core.clock = real_clock
    assert r["ok"] is False and r["error"] == "lease_expired"
    assert all(kind == "safe" for kind, _ in rig.bench["AO_00"].history[len(before):])


# --- disconnect ----------------------------------------------------------------

def test_disconnect_drives_safe_and_reconnect_does_not_resume(rig):
    a = rig.client()
    sid = _arm(a, lease_s=5.0, tag="dc")
    assert a.request("set", session=sid, values={"AO_03": 4.5, "DIO_OUT_03": 1})["ok"]
    a.close()
    assert _until(lambda: rig.all_safe(), timeout=2.0)

    b = rig.client()
    s = b.request("status")
    assert s["armed"] is False and s["last_lapse"]["cause"] == "disconnect"
    r = b.request("set", session=sid, values={"AO_03": 4.5})
    assert r["ok"] is False and r["error"] == "lease_expired"
    assert rig.all_safe()


def test_observer_disconnect_does_not_disturb_the_armed_session(rig):
    owner, observer = rig.client(), rig.client()
    sid = _arm(owner, lease_s=5.0)
    assert owner.request("set", session=sid, values={"AO_00": 1.25})["ok"]
    observer.request("status")
    observer.close()
    time.sleep(0.1)
    assert owner.request("status")["armed"] is True
    assert rig.bench["AO_00"].value == 1.25


# --- hardware failure ------------------------------------------------------------

def test_hardware_error_mid_set_ends_session_and_drives_safe(rig):
    c = rig.client()
    sid = _arm(c, lease_s=5.0)
    ao1 = rig.bench["AO_01"]
    real_write = ao1.write

    def failing_write(v):
        if not ao1._driving_safe:
            raise RuntimeError("DAQmx error -200000")
        return real_write(v)

    ao1.write = failing_write
    r = c.request("set", session=sid, values={"AO_00": 2.0, "AO_01": 2.0, "AO_02": 2.0})
    assert r["ok"] is False and r["error"] == "hardware" and r["signal"] == "AO_01"
    assert list(r["results"]) == ["AO_00"]          # what was written before the fault
    assert rig.all_safe()
    s = c.request("status")
    assert s["armed"] is False and s["last_lapse"]["cause"] == "hardware"
    assert rig.bench["AO_02"].writes == []           # never reached


# --- malformed input ------------------------------------------------------------

@pytest.mark.parametrize("raw", [b"not json\n", b"[1,2]\n", b'{"id":7}\n',
                                 b'{"op":"explode","id":7}\n', b"\xff\xfe\n", b"\n"])
def test_bad_requests_get_bad_request_and_connection_survives(rig, raw):
    c = rig.client()
    r = c.send_raw(raw)
    assert r["ok"] is False and r["error"] == "bad_request"
    assert c.request("hello")["ok"]


def test_id_is_echoed(rig):
    c = rig.client()
    r = c.send_raw(b'{"op":"hello","id":"abc-1"}\n')
    assert r["id"] == "abc-1"


def test_oversized_line_is_rejected_and_closed(rig):
    c = rig.client()
    r = c.send_raw(b'{"op":"hello","pad":"' + b"x" * (MAX_LINE_BYTES + 10) + b'"}\n')
    assert r["ok"] is False and r["error"] == "bad_request"
    assert c._rfile.readline() == b""  # server closed the connection


# --- peer allowlist ---------------------------------------------------------------

def test_peer_not_in_allowlist_is_rejected(tmp_path):
    r = Rig(tmp_path, allowed=("10.255.255.1",))
    try:
        s = socket.create_connection(("127.0.0.1", r.thread.port), timeout=3.0)
        try:
            s.sendall(b'{"op":"hello","id":1}\n')
            data = s.recv(100)
        except (ConnectionResetError, ConnectionAbortedError, BrokenPipeError):
            data = b""  # Windows reports the server's close as reset/abort
        s.close()
        assert data == b""
        assert _until(lambda: any(e["event"] == "reject" for e in r.events_list()))
    finally:
        r.stop()


# --- exit + event log ----------------------------------------------------------------

def test_safe_values_on_exit_and_event_log(tmp_path):
    r = Rig(tmp_path)
    c = r.client()
    sid = _arm(c, tag="evidence", lease_s=0.15)
    assert c.request("set", session=sid, values={"AO_00": 1.0, "DIO_OUT_00": 1})["ok"]
    assert _until(lambda: r.all_safe())                 # lapse
    sid2 = _arm(c, tag="evidence-2", lease_s=5.0)
    assert c.request("set", session=sid2, values={"AO_02": 4.0})["ok"]
    assert c.request("disarm", session=sid2)["ok"]
    sid3 = _arm(c, tag="evidence-3", lease_s=5.0)
    assert c.request("set", session=sid3, values={"AO_01": 3.0, "DIO_OUT_02": 1})["ok"]
    assert r.bench["AO_01"].value == 3.0

    r.thread.stop()                                     # service exits while armed
    assert r.all_safe()
    r.stop()

    events = r.events_list()
    kinds = [e["event"] for e in events]
    for k in ("start", "listen", "connect", "arm", "set", "lapse", "safe", "disarm", "exit"):
        assert k in kinds, (k, kinds)
    assert kinds[0] == "start"
    lapses = [e for e in events if e["event"] == "lapse"]
    assert [e["cause"] for e in lapses] == ["lease_expired", "exit"]
    assert kinds.index("exit") > kinds.index("lapse")
    ts = [e["t_ns"] for e in events]
    assert ts == sorted(ts)                              # one monotonic clock
    sets = [e for e in events if e["event"] == "set"]
    assert sets[0]["values"] == {"AO_00": 1.0, "DIO_OUT_00": 1}
    assert set(sets[0]["t_signal_ns"]) == {"AO_00", "DIO_OUT_00"}
    assert all("wall" in e for e in events)


# --- the real entry point ----------------------------------------------------------

def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_cli_rejects_missing_config(monkeypatch, capsys):
    from pxi_hal.bridge.cli import main
    monkeypatch.delenv("PXI_HAL_BENCH_CONFIG", raising=False)
    assert main([]) == 2
    assert "no chassis config" in capsys.readouterr().err


def test_cli_service_drives_safe_on_interrupt(tmp_path):
    """Run `python -m pxi_hal.bridge --simulate`, arm + set, interrupt it, and
    check the event log shows the exit safe-drive."""
    port = _free_port()
    log = tmp_path / "cli-events.jsonl"
    env = dict(os.environ, PYTHONPATH=str(REPO) + os.pathsep + os.environ.get("PYTHONPATH", ""))
    kwargs = {}
    if sys.platform == "win32":
        kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    proc = subprocess.Popen(
        [sys.executable, "-m", "pxi_hal.bridge", "--config", str(CHASSIS), "--simulate",
         "--port", str(port), "--event-log", str(log), "--log-level", "WARNING"],
        cwd=str(tmp_path), env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        **kwargs)
    try:
        def connectable():
            try:
                socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
                return True
            except OSError:
                return False
        assert _until(connectable, timeout=15.0, step=0.1), proc.stdout.read1(4096) \
            if proc.poll() is not None else "service did not start"
        with BridgeClient("127.0.0.1", port) as c:
            sid = _arm(c, lease_s=5.0, tag="cli")
            assert c.request("set", session=sid, values={"AO_00": 2.0})["ok"]
            if sys.platform == "win32":
                proc.send_signal(signal.CTRL_BREAK_EVENT)
            else:
                proc.send_signal(signal.SIGINT)
            assert proc.wait(timeout=15.0) == 0
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
    events = [json.loads(line) for line in log.read_text("utf-8").splitlines()]
    kinds = [e["event"] for e in events]
    assert "exit" in kinds
    exit_lapse = [e for e in events if e["event"] == "lapse"]
    assert exit_lapse and exit_lapse[-1]["cause"] == "exit"
    safes = [e for e in events if e["event"] == "safe" and e["reason"] == "exit"]
    assert safes and safes[-1]["failures"] == {}
