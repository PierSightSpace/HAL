"""Phase 2 — the five remaining capabilities, simulated, plus full-bench bring-up."""

from __future__ import annotations

import pytest

from pxi_hal.capabilities.analog_output import AnalogOutput
from pxi_hal.capabilities.waveform_generator import Waveform
from pxi_hal.config import CardSpec
from pxi_hal.errors import ConfigError
from pxi_hal.factory import get_backend


def _build(capability, channel="ch0", **options):
    res = get_backend(CardSpec("CARD", "simulated")).build(capability, channel, **options)
    res.open()
    return res


# --- WaveformGenerator (T2.1) -------------------------------------------------

def test_waveform_generator_sine_and_stop():
    wg = _build("WaveformGenerator")
    wg.generate_sine(frequency=1000, amplitude=1.0)
    wg.assert_generating(waveform="sine", frequency=1000.0, amplitude=1.0)
    assert wg.is_running
    wg.stop()
    wg.assert_stopped()


def test_waveform_generator_arbitrary():
    wg = _build("WaveformGenerator")
    wg.generate_arbitrary([0.0, 0.5, 1.0, 0.5], sample_rate=1e6)
    assert wg.last["kind"] == "arbitrary"
    assert wg.last["sample_rate"] == 1e6


# --- AnalogInput (T2.2) -------------------------------------------------------

def test_analog_input_scripted_reads_then_constant():
    ai = _build("AnalogInput", channel="ai0", limits={"min": 3.0, "max": 3.6})
    ai.set_next_read(3.3, 3.31)
    assert ai.read() == 3.3
    assert ai.read_many(1) == [3.31]
    ai.set_constant(0.0)
    assert ai.read() == 0.0


def test_analog_input_limits_helper():
    ai = _build("AnalogInput", channel="ai0", limits=[3.0, 3.6])
    assert ai.in_limits(3.3) is True
    assert ai.in_limits(2.9) is False


def test_analog_input_scale_metadata_parsed():
    ai = _build("AnalogInput", channel="ai0", scale={"gain": 2.0, "offset": 0.1})
    assert ai.scale.gain == 2.0
    assert ai.scale.offset == 0.1


# --- AnalogOutput (T2.3) ------------------------------------------------------

def test_analog_output_writes_recorded():
    ao = _build("AnalogOutput", channel="ao0")
    ao.write(1.0)
    ao.write(2.5)
    ao.assert_wrote(1.0, 2.5)
    assert ao.last == 2.5


def test_analog_output_limits_enforced_on_write():
    ao = _build("AnalogOutput", channel="ao0", limits={"min": 0.0, "max": 5.0})
    ao.write(5.0)  # at the boundary: allowed
    with pytest.raises(ValueError, match="exceeds limits"):
        ao.write(6.0)


def test_one_analog_output_interface_fits_6323_and_6739():
    # The explicit T2.3 check: same interface, two very different cards.
    ao_6323 = get_backend(CardSpec("PXI6323", "simulated")).build("AnalogOutput", "ao0")
    ao_6739 = get_backend(CardSpec("PXI6739", "simulated")).build("AnalogOutput", "ao0")
    for ao in (ao_6323, ao_6739):
        assert isinstance(ao, AnalogOutput)
        ao.open()
        ao.write(1.23)
        assert ao.last == 1.23
        ao.close()


# --- Counter (T2.4) -----------------------------------------------------------

def test_counter_count_reset_and_frequency():
    ctr = _build("Counter", channel="ctr0")
    ctr.set_count(5)
    assert ctr.count_edges() == 5
    ctr.set_next_count(10, 20)
    assert [ctr.count_edges(), ctr.count_edges()] == [10, 20]
    ctr.reset()
    assert ctr.count_edges() == 0
    ctr.set_next_frequency(1000.0)
    assert ctr.measure_frequency() == 1000.0


# --- SerialBus (T2.5) ---------------------------------------------------------

def test_serial_bus_query_with_scripted_response():
    bus = _build("SerialBus", channel="0", baud=115200, mode="rs232")
    bus.set_next_response(b"OK\r\n")
    assert bus.query(b"*IDN?\r\n") == b"OK\r\n"
    bus.assert_wrote(b"*IDN?\r\n")
    assert bus.baud == 115200


def test_serial_bus_no_response_returns_empty_by_default():
    bus = _build("SerialBus", channel="0")
    assert bus.query("PING") == b""  # loopback off by default -> empty, fails loudly


def test_serial_bus_loopback_is_opt_in():
    bus = _build("SerialBus", channel="0", loopback=True)
    assert bus.query("PING") == b"PING"  # str encoded, echoed back as bytes


# --- DigitalPattern (T2.6) ----------------------------------------------------

def test_digital_pattern_write_and_acquire():
    dp = _build("DigitalPattern", channel="port0", num_lines=8)
    dp.write_pattern([0b0001, 0b0010, 0b0100], clock_hz=10e6)
    dp.assert_wrote_pattern(samples=[1, 2, 4], clock_hz=10e6)
    dp.set_next_acquisition([0xAA, 0x55])
    assert dp.acquire_pattern(2, clock_hz=10e6) == [0xAA, 0x55]
    assert dp.acquire_pattern(3, clock_hz=10e6) == [0, 0, 0]  # default when undriven


# --- option validation carries to every capability ---------------------------

@pytest.mark.parametrize("capability", [
    "AnalogInput", "AnalogOutput", "Counter", "SerialBus", "DigitalPattern",
])
def test_unknown_option_rejected_for_every_capability(capability):
    with pytest.raises(ConfigError, match="unknown option"):
        _build(capability, channel="x", definitely_not_an_option=1)


# --- full six-card example config bring-up (T2.7) -----------------------------

def test_full_example_bench_brings_up_every_capability(bench):
    # 'bench' fixture starts config/bench_example.yaml (all 6 cards, simulated).
    bench["DUT_RESET"].set_high()
    bench["STATUS_LED"].set_next_read(1)
    assert bench["STATUS_LED"].read() == 1

    bench["STIMULUS"].generate_sine(1000, 1.0)
    bench["STIMULUS"].assert_generating(waveform="sine")

    bench["VBAT_SENSE"].set_next_read(3.3)
    v = bench["VBAT_SENSE"].read()
    assert bench["VBAT_SENSE"].in_limits(v)

    bench["DAC_OUT"].write(2.5)
    bench["AUX_DAC"].write(-5.0)
    bench["CLK_COUNT"].set_next_frequency(48e6)
    assert bench["CLK_COUNT"].measure_frequency() == 48e6

    bench["DUT_UART"].set_next_response(b"PONG")
    assert bench["DUT_UART"].query(b"PING") == b"PONG"

    bench["PATTERN_BUS"].write_pattern([1, 2, 3], clock_hz=1e6)
    bench["PATTERN_BUS"].assert_wrote_pattern(samples=[1, 2, 3])
