"""Example DUT-layer tests — the pattern you'll follow for your real DUT.

Each test scripts the simulated sensors/responses, exercises a product-level DUT
method, and asserts on behavior. Every one of these runs sim-only, no hardware.
"""

from __future__ import annotations

import pytest

from dut.example_dut import BatteryOutOfRange, ExampleDUT


def test_power_on_sequence(dut):
    dut.power_on()
    # reset was held low then released high, and the supply was set to nominal.
    dut.bench[ExampleDUT.RESET].assert_sequence(["low", "high"])
    assert dut.bench[ExampleDUT.SUPPLY].last == ExampleDUT.NOMINAL_SUPPLY_V


def test_power_off_drops_supply(dut):
    dut.power_off()
    assert dut.bench[ExampleDUT.SUPPLY].last == 0.0


def test_reset_is_active_low_pulse(dut):
    dut.reset()
    dut.bench[ExampleDUT.RESET].assert_sequence(["low", "high"])


def test_is_alive_reads_status_line(dut):
    dut.bench[ExampleDUT.ALIVE].set_next_read(1)
    assert dut.is_alive() is True
    dut.bench[ExampleDUT.ALIVE].set_next_read(0)
    assert dut.is_alive() is False


def test_read_battery_in_range(dut):
    dut.bench[ExampleDUT.BATTERY].set_next_read(3.3)
    assert dut.read_battery() == 3.3


def test_read_battery_out_of_range_raises(dut):
    dut.bench[ExampleDUT.BATTERY].set_next_read(2.5)  # below the 3.0 limit
    with pytest.raises(BatteryOutOfRange):
        dut.read_battery()


def test_apply_stimulus(dut):
    dut.apply_stimulus(frequency=2000.0, amplitude=0.5)
    dut.bench[ExampleDUT.STIMULUS].assert_generating(
        waveform="sine", frequency=2000.0, amplitude=0.5
    )


def test_ping(dut):
    dut.bench[ExampleDUT.UART].set_next_response(b"PONG\n")
    assert dut.ping() is True
    dut.bench[ExampleDUT.UART].assert_wrote(b"PING\n")
