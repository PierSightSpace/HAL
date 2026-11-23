"""Regression tests for issues found in the doubt-driven review of Phase 1.

Each test name references the finding it guards (F1..F7 in the reconcile table).
"""

from __future__ import annotations

import pytest

from pxi_hal.backends.simulated.digital_io import SimulatedDigitalIO
from pxi_hal.capabilities.resource import Resource
from pxi_hal.config import CardSpec, parse_config
from pxi_hal.errors import ConfigError, UnknownCapabilityError
from pxi_hal.factory import get_backend
from pxi_hal.testbench import TestBench


# --- F1: a failed _open() must clean up partial allocation -------------------

class _FailingOpen(Resource):
    def __init__(self):
        super().__init__()
        self.events: list[str] = []

    def _open(self):
        self.events.append("open")  # imagine: allocated a handle here...
        raise RuntimeError("open failed mid-config")  # ...then failed

    def _close(self):
        self.events.append("close")  # must run to release the partial handle


def test_F1_failed_open_runs_cleanup_close_and_stays_closed():
    r = _FailingOpen()
    with pytest.raises(RuntimeError, match="open failed"):
        r.open()
    assert r.is_open is False
    assert r.events == ["open", "close"], "cleanup _close() did not run after failed _open()"


# --- F2: unknown options rejected; supported options forwarded ---------------

def test_F2_unknown_option_is_rejected_loudly():
    backend = get_backend(CardSpec("C", "simulated"))
    with pytest.raises(ConfigError, match="unknown option"):
        backend.build("DigitalIO", "port0/line0", direciton="input")  # typo


def test_F2_initial_option_is_forwarded():
    backend = get_backend(CardSpec("C", "simulated"))
    res = backend.build("DigitalIO", "port0/line0", direction="input", initial="high")
    res.open()
    assert res.read() == 1  # initial honored, not silently dropped to 0


# --- F3: malformed config fails loudly and names the offending signal --------

def test_F3_invalid_capability_type_named_signal():
    bad = {
        "cards": {"C": {"backend": "simulated"}},
        "signals": {"X": {"card": "C", "capability": [], "channel": "p0/l0"}},
    }
    with pytest.raises(ConfigError, match="signal 'X' has invalid capability"):
        parse_config(bad)


def test_F3_invalid_channel_type_named_signal():
    bad = {
        "cards": {"C": {"backend": "simulated"}},
        "signals": {"X": {"card": "C", "capability": "DigitalIO", "channel": None}},
    }
    with pytest.raises(ConfigError, match="signal 'X' has invalid channel"):
        parse_config(bad)


def test_F3_invalid_resource_type_named_card():
    bad = {
        "cards": {"C": {"backend": "simulated", "resource": 5}},
        "signals": {"X": {"card": "C", "capability": "DigitalIO", "channel": "p0/l0"}},
    }
    with pytest.raises(ConfigError, match="card 'C' has invalid resource"):
        parse_config(bad)


def test_F3_failed_start_stamps_offending_signal_and_preserves_type():
    bad = {
        "cards": {"C": {"backend": "simulated"}},
        "signals": {"BAD": {"card": "C", "capability": "Nope", "channel": "p0/l0"}},
    }
    tb = TestBench(parse_config(bad))
    with pytest.raises(UnknownCapabilityError) as ei:  # original type preserved
        tb.start()
    notes = getattr(ei.value, "__notes__", [])
    assert any("BAD" in n for n in notes), "error did not name the offending signal"


# --- F4: duplicate physical channel binding is rejected ----------------------

def test_F4_duplicate_channel_binding_rejected():
    bad = {
        "cards": {"C": {"backend": "simulated"}},
        "signals": {
            "A": {"card": "C", "capability": "DigitalIO", "channel": "port0/line0",
                  "safe": "low"},
            "B": {"card": "C", "capability": "DigitalIO", "channel": "port0/line0",
                  "safe": "low"},
        },
    }
    with pytest.raises(ConfigError, match="both map to"):
        parse_config(bad)


# --- F6: simulator rejects impossible line states ----------------------------

def test_F6_set_state_rejects_impossible_values():
    d = SimulatedDigitalIO(channel="x", direction="output")
    d.open()
    for impossible in (2, -1, [1]):
        with pytest.raises(ValueError):
            d.set_state(impossible)


def test_F6_set_next_read_rejects_impossible_values():
    d = SimulatedDigitalIO(channel="x", direction="input")
    d.open()
    with pytest.raises(ValueError):
        d.set_next_read(2)


# --- F7: membership is answerable before start() and stable after stop() -----

def test_F7_membership_independent_of_lifecycle():
    cfg = {
        "cards": {"C": {"backend": "simulated"}},
        "signals": {"SIG": {"card": "C", "capability": "DigitalIO", "channel": "p0/l0",
                            "safe": "low"}},
    }
    tb = TestBench(parse_config(cfg))
    assert "SIG" in tb           # before start()
    assert "GHOST" not in tb
    tb.start()
    assert "SIG" in tb           # while started
    tb.stop()
    assert "SIG" in tb           # still configured after stop()
