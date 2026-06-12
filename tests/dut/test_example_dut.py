"""Example DUT-layer tests — the pattern you'll follow for your real DUT.

Each test scripts the simulated sensors/responses (test-only helpers, used HERE in
tests — never in the DUT class), exercises a product-level DUT method, and asserts
on behavior. Everything runs sim-only, no hardware.

Note: the simulators record each signal's writes independently, so these tests
assert per-signal behavior and final state. They cannot directly assert ordering
*between* two different signals (there is no shared timeline) — where cross-signal
sequencing matters, prefer a behavioral check (e.g. power_on aborts on a bad rail).
"""

from __future__ import annotations

import pytest

from dut.example_dut import BatteryOutOfRange, ExampleDUT, PowerNotGood


def test_power_on_verifies_rail_then_releases_reset(dut):
    dut.bench[ExampleDUT.BATTERY].set_next_read(3.3)  # rail comes up good
    dut.power_on()
    dut.bench[ExampleDUT.RESET].assert_sequence(["low", "high"])  # held, then released
    assert dut.bench[ExampleDUT.SUPPLY].last == ExampleDUT.NOMINAL_SUPPLY_V


def test_power_on_aborts_and_safes_when_rail_not_good(dut):
    dut.bench[ExampleDUT.BATTERY].set_next_read(1.0)  # rail never reaches spec
    with pytest.raises(PowerNotGood):
        dut.power_on()
    # reset was NOT released (still only the initial low), and supply backed off.
    dut.bench[ExampleDUT.RESET].assert_sequence(["low"])
    assert dut.bench[ExampleDUT.SUPPLY].last == 0.0


def test_power_off_safes_bench(dut):
    dut.apply_stimulus()
    dut.power_off()
    dut.bench[ExampleDUT.STIMULUS].assert_stopped()
    assert dut.bench[ExampleDUT.RESET].writes[-1] == 0  # held in reset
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


def test_apply_and_stop_stimulus(dut):
    dut.apply_stimulus(frequency=2000.0, amplitude=0.5)
    dut.bench[ExampleDUT.STIMULUS].assert_generating(
        waveform="sine", frequency=2000.0, amplitude=0.5
    )
    dut.stop_stimulus()
    dut.bench[ExampleDUT.STIMULUS].assert_stopped()


def test_ping(dut):
    dut.bench[ExampleDUT.UART].set_next_response(b"PONG\n")
    assert dut.ping() is True
    dut.bench[ExampleDUT.UART].assert_wrote(b"PING\n")
