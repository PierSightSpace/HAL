"""Safe values in the HAL itself (bridge brief, section 5 item 2).

Every output signal has a configured safe value; TestBench drives it there at
start() before use and at stop() before release, continuing past individual
failures. Proven here, sim-only, for every output capability:

- DigitalIO (output)  -> configured safe level
- AnalogOutput        -> configured safe value
- WaveformGenerator   -> stopped / output disabled (no config needed)
- DigitalPattern      -> idle; nothing to drive (documented no-op)
"""

from __future__ import annotations

import pytest

from pxi_hal.config import parse_config
from pxi_hal.errors import ConfigError
from pxi_hal.testbench import TestBench

CFG = {
    "cards": {"C": {"backend": "simulated"}},
    "signals": {
        "RESET_N": {"card": "C", "capability": "DigitalIO", "channel": "port0/line0",
                    "direction": "output", "safe": "low"},
        "ENABLE": {"card": "C", "capability": "DigitalIO", "channel": "port0/line1",
                   "direction": "output", "safe": "high", "initial": 0},
        "STATUS": {"card": "C", "capability": "DigitalIO", "channel": "port1/line0",
                   "direction": "input"},
        "DAC": {"card": "C", "capability": "AnalogOutput", "channel": "ao0",
                "limits": {"min": 0.0, "max": 5.0}, "safe": 0.5},
        "GEN": {"card": "C", "capability": "WaveformGenerator", "channel": "0"},
        "PAT": {"card": "C", "capability": "DigitalPattern", "channel": "port2"},
    },
}


def _bench(cfg=CFG):
    return TestBench(parse_config(cfg))


def _sig(name, **spec):
    return {"cards": {"C": {"backend": "simulated"}}, "signals": {name: spec}}


# --- config rules ------------------------------------------------------------

def test_digital_output_without_safe_is_rejected():
    with pytest.raises(ConfigError, match="no 'safe' value"):
        parse_config(_sig("X", card="C", capability="DigitalIO",
                          channel="p0/l0", direction="output"))


def test_digital_io_defaults_to_output_so_needs_safe():
    with pytest.raises(ConfigError, match="no 'safe' value"):
        parse_config(_sig("X", card="C", capability="DigitalIO", channel="p0/l0"))


def test_analog_output_without_safe_is_rejected():
    with pytest.raises(ConfigError, match="no 'safe' value"):
        parse_config(_sig("X", card="C", capability="AnalogOutput", channel="ao0"))


def test_inputs_and_generators_need_no_safe():
    parse_config(_sig("X", card="C", capability="DigitalIO", channel="p0/l0",
                      direction="input"))
    parse_config(_sig("X", card="C", capability="AnalogInput", channel="ai0"))
    parse_config(_sig("X", card="C", capability="WaveformGenerator", channel="0"))


def test_safe_on_an_input_is_rejected_at_start():
    tb = _bench(_sig("X", card="C", capability="DigitalIO", channel="p0/l0",
                     direction="input", safe="low"))
    with pytest.raises(ConfigError, match="cannot have a 'safe' value"):
        tb.start()
    assert tb.started is False


def test_analog_safe_outside_limits_is_rejected_at_start():
    tb = _bench(_sig("X", card="C", capability="AnalogOutput", channel="ao0",
                     limits={"min": 1.0, "max": 5.0}, safe=0.0))
    with pytest.raises(ConfigError, match="safe value invalid"):
        tb.start()


@pytest.mark.parametrize("bad", [2, "maybe", 0.5])
def test_digital_safe_must_be_a_logic_level(bad):
    tb = _bench(_sig("X", card="C", capability="DigitalIO", channel="p0/l0", safe=bad))
    with pytest.raises(ConfigError, match="safe value"):
        tb.start()


@pytest.mark.parametrize("bad", [True, "zero", float("nan")])
def test_analog_safe_must_be_a_finite_number(bad):
    tb = _bench(_sig("X", card="C", capability="AnalogOutput", channel="ao0", safe=bad))
    with pytest.raises(ConfigError):
        tb.start()


# --- safe at start -----------------------------------------------------------

def test_every_output_is_driven_safe_at_start_before_use():
    tb = _bench()
    tb.start()
    try:
        assert tb["RESET_N"].history == [("safe", 0)]
        assert tb["ENABLE"].history == [("safe", 1)]     # active-high safe honoured
        assert tb["ENABLE"].level == 1
        assert tb["DAC"].history == [("safe", 0.5)]
        assert tb["DAC"].value == 0.5
        assert tb["GEN"].history == [{"kind": "stop"}]
        tb["GEN"].assert_stopped()
        assert tb["PAT"].generated == []                 # idle; nothing driven
        # safe drives are not caller writes: DUT write sequences stay clean
        assert tb["RESET_N"].writes == [] and tb["DAC"].writes == []
    finally:
        tb.stop()


# --- safe at stop ------------------------------------------------------------

def test_every_output_is_driven_safe_at_stop_before_release():
    tb = _bench()
    tb.start()
    reset, enable, dac, gen = tb["RESET_N"], tb["ENABLE"], tb["DAC"], tb["GEN"]
    reset.set_high()
    enable.set_low()
    dac.write(4.2)
    gen.generate_sine(1000.0, 1.0)
    tb.stop()

    assert reset.history[-1] == ("safe", 0) and reset.level == 0
    assert enable.history[-1] == ("safe", 1) and enable.level == 1
    assert dac.history[-1] == ("safe", 0.5) and dac.value == 0.5
    gen.assert_stopped()
    for r in (reset, enable, dac, gen):
        assert r.is_open is False


def test_drive_all_safe_returns_outputs_to_safe_while_running():
    tb = _bench()
    tb.start()
    try:
        tb["RESET_N"].set_high()
        tb["DAC"].write(3.3)
        assert tb.drive_all_safe() == {}
        assert tb["RESET_N"].level == 0
        assert tb["DAC"].value == 0.5
        assert tb["RESET_N"].is_open  # still usable afterwards
    finally:
        tb.stop()


def test_drive_all_safe_on_stopped_bench_is_a_noop():
    assert _bench().drive_all_safe() == {}


# --- continuing past failures ------------------------------------------------

def test_safe_despite_a_failing_close():
    tb = _bench()
    tb.start()
    dac, reset = tb["DAC"], tb["RESET_N"]
    dac.write(4.0)
    reset.set_high()

    def broken_close():
        raise RuntimeError("driver close wedged")

    dac._close = broken_close
    tb.stop()  # must not raise

    # Safe was applied BEFORE the failing close, and the others were unaffected.
    assert dac.value == 0.5 and dac.history[-1] == ("safe", 0.5)
    assert reset.level == 0 and reset.is_open is False
    assert dac.is_open is False  # Resource.close clears state even on failure
    assert tb.started is False


def test_one_failing_safe_drive_does_not_stop_the_others():
    tb = _bench()
    tb.start()
    dac, reset, enable = tb["DAC"], tb["RESET_N"], tb["ENABLE"]
    dac.write(4.0)
    reset.set_high()
    enable.set_low()

    def broken_safe():
        raise RuntimeError("card fault")

    dac.drive_safe = broken_safe
    failures = tb.drive_all_safe()
    assert list(failures) == ["DAC"]
    assert reset.level == 0 and enable.level == 1

    tb.stop()  # also tolerates it
    assert reset.is_open is False and enable.is_open is False and dac.is_open is False


def test_failing_safe_drive_at_start_rolls_back(monkeypatch):
    from pxi_hal.backends.simulated.analog_output import SimulatedAnalogOutput

    def broken_safe(self):
        raise RuntimeError("cannot reach safe")

    monkeypatch.setattr(SimulatedAnalogOutput, "drive_safe", broken_safe)
    tb = _bench()
    with pytest.raises(RuntimeError, match="cannot reach safe") as ei:
        tb.start()
    assert any("DAC" in n for n in getattr(ei.value, "__notes__", []))
    assert tb.started is False
