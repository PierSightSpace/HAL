"""Regression tests for the doubt-driven review of Phase 2.

Each guards a finding: the simulator must reject inputs real hardware can't accept,
and interfaces must be internally consistent and Phase-3-ready.
"""

from __future__ import annotations

import pytest

from pxi_hal.capabilities.scaling import Limits, Scale
from pxi_hal.config import CardSpec
from pxi_hal.errors import ConfigError, LimitError, PxiHalError
from pxi_hal.factory import get_backend


def _build(capability, channel="ch0", **options):
    res = get_backend(CardSpec("CARD", "simulated")).build(capability, channel, **options)
    res.open()
    return res


# --- Theme A: sims reject impossible inputs ----------------------------------

def test_analog_output_rejects_non_finite():
    ao = _build("AnalogOutput", channel="ao0")
    for bad in (float("nan"), float("inf")):
        with pytest.raises(LimitError):
            ao.write(bad)


def test_analog_output_limit_error_is_also_value_error_and_pxihal():
    ao = _build("AnalogOutput", channel="ao0", limits={"min": 0.0, "max": 5.0})
    with pytest.raises(ValueError):
        ao.write(6.0)
    with pytest.raises(PxiHalError):
        ao.write(6.0)


def test_counter_rejects_negative_values():
    ctr = _build("Counter", channel="ctr0")
    with pytest.raises(ValueError):
        ctr.set_count(-1)
    with pytest.raises(ValueError):
        ctr.set_next_frequency(-10.0)


def test_waveform_rejects_bad_timing():
    wg = _build("WaveformGenerator")
    with pytest.raises(ValueError):
        wg.generate_standard("sine", frequency=0, amplitude=1.0)   # freq must be >0
    with pytest.raises(ValueError):
        wg.generate_standard("sine", frequency=1000, amplitude=-1)  # amplitude >=0
    with pytest.raises(ValueError):
        wg.generate_arbitrary([0.0, 1.0], sample_rate=0)


def test_waveform_arbitrary_rejects_out_of_normalized_range():
    wg = _build("WaveformGenerator")
    with pytest.raises(ValueError, match="normalized range"):
        wg.generate_arbitrary([0.0, 1.5], sample_rate=1e6)   # 1.5 > 1.0


def test_digital_pattern_rejects_word_too_wide():
    dp = _build("DigitalPattern", channel="p", num_lines=8)
    with pytest.raises(ValueError):
        dp.write_pattern([0x100], clock_hz=1e6)   # 9th bit, num_lines=8
    with pytest.raises(ValueError):
        dp.write_pattern([-1], clock_hz=1e6)


def test_read_and_acquire_reject_nonpositive_count():
    ai = _build("AnalogInput", channel="ai0")
    with pytest.raises(ValueError):
        ai.read_many(0)
    dp = _build("DigitalPattern", channel="p")
    with pytest.raises(ValueError):
        dp.acquire_pattern(0, clock_hz=1e6)


# --- Theme G: acquire returns exactly num_samples ----------------------------

def test_acquire_returns_exactly_num_samples():
    dp = _build("DigitalPattern", channel="p", num_lines=8)
    dp.set_next_acquisition([1, 2, 3])
    assert dp.acquire_pattern(2, clock_hz=1e6) == [1, 2]      # truncated
    dp.set_next_acquisition([9])
    assert dp.acquire_pattern(3, clock_hz=1e6) == [9, 0, 0]   # zero-padded


# --- Theme B/C: Scale invert + gain guard; Limits validation -----------------

def test_scale_invert_round_trips():
    s = Scale.coerce({"gain": 2.0, "offset": 1.0})
    assert s.apply(3.0) == 7.0
    assert s.invert(7.0) == 3.0


def test_scale_zero_gain_rejected():
    with pytest.raises(ConfigError):
        Scale.coerce({"gain": 0.0})


def test_limits_min_greater_than_max_rejected():
    with pytest.raises(ConfigError):
        Limits.coerce({"min": 5.0, "max": 0.0})


# --- Theme D: coercion failures are in the PxiHalError family ----------------

def test_invalid_enum_options_raise_pxihal_error():
    with pytest.raises(PxiHalError):
        _build("Counter", channel="c", edge="sideways")
    with pytest.raises(PxiHalError):
        _build("SerialBus", channel="0", mode="rs999")


# --- Theme E: serial framing exposed + validated -----------------------------

def test_serial_framing_fields_exposed():
    bus = _build("SerialBus", channel="0", data_bits=7, stop_bits=2, parity="even")
    assert (bus.data_bits, bus.stop_bits, bus.parity) == (7, 2, "even")
    assert bus.channel == "0"  # uniform .channel alias


def test_serial_invalid_framing_rejected():
    with pytest.raises(ConfigError):
        _build("SerialBus", channel="0", baud=-9600)
    with pytest.raises(ConfigError):
        _build("SerialBus", channel="0", parity="banana")


# --- Theme F: serial buffer keeps remainder; no silent loopback --------------

def test_serial_partial_read_keeps_remainder():
    bus = _build("SerialBus", channel="0")
    bus.set_next_response(b"ABCDE")
    assert bus.read(2) == b"AB"
    assert bus.read(3) == b"CDE"   # remainder preserved, not discarded


# --- Theme I: write_many records sample_rate ---------------------------------

def test_write_many_records_sample_rate():
    ao = _build("AnalogOutput", channel="ao0")
    ao.write_many([0.0, 1.0, 2.0], sample_rate=1e6)
    assert ao.buffers[-1] == {"values": [0.0, 1.0, 2.0], "sample_rate": 1e6}


# --- Theme H: counter reset clears scripted reads ----------------------------

def test_counter_reset_clears_scripted_counts():
    ctr = _build("Counter", channel="ctr0")
    ctr.set_next_count(10)
    ctr.reset()
    assert ctr.count_edges() == 0
