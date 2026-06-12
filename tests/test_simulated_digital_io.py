"""T1.2 verification — the scriptable simulated DigitalIO."""

from __future__ import annotations

import pytest

from pxi_hal.backends.simulated.digital_io import SimulatedDigitalIO
from pxi_hal.errors import DirectionError


def _open(direction="output"):
    d = SimulatedDigitalIO(channel="port0/line3", direction=direction)
    d.open()
    return d


def test_set_and_read_back():
    d = _open("output")
    d.set_high()
    assert d.read() == 1
    d.set_low()
    assert d.read() == 0


def test_scripted_reads_then_fall_back_to_last_level():
    d = _open("input")
    d.set_next_read(1, 0, 1)
    assert [d.read(), d.read(), d.read()] == [1, 0, 1]
    assert d.read() == 0  # queue drained -> falls back to initial/last level


def test_cannot_drive_an_input_line():
    d = _open("input")
    with pytest.raises(DirectionError):
        d.set_high()


def test_operations_require_open():
    d = SimulatedDigitalIO(channel="x")  # not opened
    with pytest.raises(RuntimeError, match="not open"):
        d.set_high()
    with pytest.raises(RuntimeError, match="not open"):
        d.read()


def test_assert_sequence_accepts_strings_and_ints():
    d = _open("output")
    d.set_low()
    d.set_high()
    d.assert_sequence(["low", "high"])
    d.assert_sequence([0, 1])
    with pytest.raises(AssertionError):
        d.assert_sequence(["high"])


def test_assert_was_pulsed():
    d = _open("output")
    d.set_high()
    d.set_low()
    d.assert_was_pulsed()


def test_assert_was_pulsed_negative_when_only_high():
    d = _open("output")
    d.set_high()
    with pytest.raises(AssertionError):
        d.assert_was_pulsed()
