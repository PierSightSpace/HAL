"""T1.6 verification — the full stack, end to end, simulated-only.

Mirrors the spec's example: script a sensor line, drive a reset, assert behavior.
This is the walking skeleton: config -> factory -> backend -> manager -> test,
running with no NI hardware or software present.
"""

from __future__ import annotations


def test_dut_boot_sequence_runs_sim_only(bench):
    # Arrange: tell the simulated status line what it will read.
    bench["STATUS_LED"].set_next_read(1)

    # Act: a DUT "power_on"-style sequence — release reset.
    bench["DUT_RESET"].set_low()
    bench["DUT_RESET"].set_high()

    # Assert: sensor read + the exact control sequence that was driven.
    assert bench["STATUS_LED"].read() == 1
    bench["DUT_RESET"].assert_sequence(["low", "high"])


def test_reset_pulse_is_observable(bench):
    rst = bench["DUT_RESET"]
    rst.set_high()
    rst.set_low()
    rst.assert_was_pulsed()


def test_signal_membership(bench):
    assert "DUT_RESET" in bench
    assert "STATUS_LED" in bench
    assert "GHOST" not in bench
