"""T1.5 verification — the TestBench manager lifecycle."""

from __future__ import annotations

import pytest

from pxi_hal.config import parse_config
from pxi_hal.errors import UnknownCapabilityError, UnknownSignalError
from pxi_hal.testbench import TestBench

CFG = {
    "cards": {"PXI6509": {"backend": "simulated", "resource": "PXI1Slot2"}},
    "signals": {
        "DUT_RESET": {
            "card": "PXI6509", "capability": "DigitalIO",
            "channel": "port0/line3", "direction": "output", "safe": "low",
        },
        "STATUS_LED": {
            "card": "PXI6509", "capability": "DigitalIO",
            "channel": "port0/line0", "direction": "input",
        },
    },
}


def _bench():
    return TestBench(parse_config(CFG))


def test_start_opens_all_signals_and_getitem_works():
    tb = _bench()
    tb.start()
    assert tb.started is True
    assert tb["DUT_RESET"].is_open is True
    tb["DUT_RESET"].set_high()
    tb.stop()
    assert tb.started is False


def test_getitem_before_start_raises():
    tb = _bench()
    with pytest.raises(RuntimeError, match="not started"):
        tb["DUT_RESET"]


def test_getitem_after_stop_raises():
    tb = _bench()
    tb.start()
    tb.stop()
    with pytest.raises(RuntimeError, match="not started"):
        tb["DUT_RESET"]


def test_unknown_signal_raises():
    tb = _bench()
    tb.start()
    try:
        with pytest.raises(UnknownSignalError):
            tb["NO_SUCH_SIGNAL"]
    finally:
        tb.stop()


def test_start_is_idempotent():
    tb = _bench()
    tb.start()
    first = tb["DUT_RESET"]
    tb.start()  # no-op; must not rebuild resources
    assert tb["DUT_RESET"] is first
    tb.stop()


def test_stop_is_idempotent():
    tb = _bench()
    tb.start()
    tb.stop()
    tb.stop()  # no error


def test_context_manager_closes_resources_even_on_exception():
    tb = _bench()
    captured = {}
    with pytest.raises(ValueError):
        with tb as bench:
            captured["reset"] = bench["DUT_RESET"]
            captured["led"] = bench["STATUS_LED"]
            assert captured["reset"].is_open is True
            raise ValueError("boom mid-session")
    assert captured["reset"].is_open is False
    assert captured["led"].is_open is False


def test_partial_start_rolls_back_and_leaves_bench_unusable():
    bad = {
        "cards": {"C": {"backend": "simulated"}},
        "signals": {
            "GOOD": {
                "card": "C", "capability": "DigitalIO",
                "channel": "p0/l0", "direction": "output", "safe": "low",
            },
            # built after GOOD; unknown capability raises mid-start
            "BAD": {"card": "C", "capability": "Telepathy", "channel": "p0/l1"},
        },
    }
    tb = TestBench(parse_config(bad))
    with pytest.raises(UnknownCapabilityError):
        tb.start()
    assert tb.started is False
    with pytest.raises(RuntimeError):
        tb["GOOD"]  # rolled back; bench is not usable
