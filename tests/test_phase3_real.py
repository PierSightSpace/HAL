"""Phase 3 — real backend, exercised on a machine with NO NI software.

We can't open real hardware here, so these tests verify the structural contract:
real adapters construct without any NI driver, fail with a clear error on open()
(never an ImportError at package/build time), and the no-NI-import invariant holds
even when the real backend modules are imported. Actual hardware behavior is
covered by the HW-PENDING smoke tests under tests/hw/ (run on the PXI machine).
"""

from __future__ import annotations

import sys

import pytest

from pxi_hal.backends.real.analog_input import RealAnalogInput
from pxi_hal.backends.real.analog_output import RealAnalogOutput
from pxi_hal.backends.real.digital_io import RealDigitalIO
from pxi_hal.backends.real.digital_pattern import RealDigitalPattern
from pxi_hal.backends.real.waveform_generator import RealWaveformGenerator
from pxi_hal.capabilities.digital_io import DigitalIO
from pxi_hal.config import CardSpec, parse_config
from pxi_hal.errors import ConfigError, LimitError, UnknownCapabilityError
from pxi_hal.factory import get_backend
from pxi_hal.testbench import TestBench

_NI = ("nidaqmx", "nifgen", "pyvisa")


def _real(card="PXI1Slot2"):
    return get_backend(CardSpec("CARD", "real", card))


def test_importing_real_backend_imports_no_ni_driver():
    for name in list(sys.modules):
        if name.split(".")[0] in _NI:
            del sys.modules[name]
    import pxi_hal.backends.real.backend  # noqa: F401
    import pxi_hal.backends.real.digital_io  # noqa: F401
    import pxi_hal.backends.real.digital_pattern  # noqa: F401
    import pxi_hal.backends.real.waveform_generator  # noqa: F401
    import pxi_hal.backends.real.skeletons  # noqa: F401
    leaked = [m for m in _NI if m in sys.modules]
    assert not leaked, f"importing real backend pulled in NI driver(s): {leaked}"


def test_real_adapters_construct_without_ni_driver():
    dio = _real().build("DigitalIO", "port0/line3", direction="output")
    assert isinstance(dio, (RealDigitalIO, DigitalIO))
    assert dio.physical_channel == "PXI1Slot2/port0/line3"
    assert dio.is_open is False  # constructed, not opened

    wg = _real("PXI1Slot3").build("WaveformGenerator", "0")
    assert isinstance(wg, RealWaveformGenerator)


def test_real_digital_io_open_without_ni_raises_clear_error_not_at_build():
    dio = _real().build("DigitalIO", "port0/line0", direction="output")
    # The driver import happens in _open(), so opening (not building) is what
    # fails on this NI-less machine — a clear ModuleNotFoundError, not a crash
    # at import/build time.
    with pytest.raises(ModuleNotFoundError):
        dio.open()
    assert dio.is_open is False  # failed open self-cleaned (F1)


@pytest.mark.parametrize("bad_channel", ["port0/line0:7", "port0/line0,line1", "port0"])
def test_real_digital_io_rejects_multiline_channel(bad_channel):
    # Single-line is enforced at _open() *before* the NI import, so this fails
    # the same way with or without NI software installed.
    dio = _real().build("DigitalIO", bad_channel, direction="output")
    with pytest.raises(ConfigError, match="single static line"):
        dio.open()


def test_real_skeleton_open_raises_not_implemented():
    # Counter is still a skeleton (AnalogOutput is now fully implemented).
    ctr = _real("PXI1Slot4").build("Counter", "ctr0")
    with pytest.raises(NotImplementedError, match="not implemented yet"):
        ctr.open()


def test_real_analog_input_constructs_and_applies_scale_metadata():
    ai = _real("PXI1Slot4").build("AnalogInput", "ai0", scale={"gain": 2.0, "offset": 0.1})
    assert isinstance(ai, RealAnalogInput)
    assert ai.physical_channel == "PXI1Slot4/ai0"
    assert ai.scale.gain == 2.0 and ai.scale.offset == 0.1
    assert ai.is_open is False


@pytest.mark.parametrize("bad_channel", ["ai0:3", "ai0,ai1", "ai", "ao0", "", "ai0 "])
def test_real_analog_input_rejects_non_single_ai_channel(bad_channel):
    # Allowlist (^ai\d+$): ranges, lists, ports, typos, and empty all fail at
    # open() before the NI import — not as a driver crash on hardware.
    ai = _real("PXI1Slot4").build("AnalogInput", bad_channel)
    with pytest.raises(ConfigError, match="single 'aiN'"):
        ai.open()


def test_real_analog_input_open_without_ni_raises_clear_error():
    ai = _real("PXI1Slot4").build("AnalogInput", "ai0")
    with pytest.raises(ModuleNotFoundError):
        ai.open()
    assert ai.is_open is False


def test_real_analog_input_passes_terminal_config_and_range():
    ai = _real("PXI1Slot4").build(
        "AnalogInput", "ai0", terminal_config="rse", input_min=0.0, input_max=5.0
    )
    assert ai.terminal_config == "rse"
    assert ai.input_range == (0.0, 5.0)


def test_real_analog_input_rejects_bad_terminal_config():
    with pytest.raises(ConfigError, match="terminal_config"):
        _real("PXI1Slot4").build("AnalogInput", "ai0", terminal_config="sideways")


class _FakeTask:
    """Stand-in for a DAQmx task so read()'s scaling is testable without NI."""
    def __init__(self, value):
        self._value = value

    def read(self):
        return self._value

    def close(self):
        pass


def test_real_analog_input_read_applies_scale_without_hardware():
    ai = _real("PXI1Slot4").build("AnalogInput", "ai0", scale={"gain": 2.0, "offset": 0.1})
    # Inject a fake task and mark open, bypassing the NI driver entirely.
    ai._task = _FakeTask(2.5)
    ai._is_open = True
    assert ai.read() == 2.0 * 2.5 + 0.1  # raw volts -> engineering units


def test_real_analog_output_constructs_and_applies_limits_metadata():
    ao = _real("PXI1Slot4").build("AnalogOutput", "ao0", limits={"min": 0.0, "max": 5.0})
    assert isinstance(ao, RealAnalogOutput)
    assert ao.physical_channel == "PXI1Slot4/ao0"
    assert ao.limits.min == 0.0 and ao.limits.max == 5.0
    assert ao.is_open is False


@pytest.mark.parametrize("bad_channel", ["ao0:3", "ao0,ao1", "ao", "ai0", "", "ao0 "])
def test_real_analog_output_rejects_non_single_ao_channel(bad_channel):
    # Allowlist (^ao\d+$): ranges, lists, ports, typos, and empty all fail at
    # open() before the NI import — not as a driver crash on hardware.
    ao = _real("PXI1Slot4").build("AnalogOutput", bad_channel)
    with pytest.raises(ConfigError, match="single 'aoN'"):
        ao.open()


def test_real_analog_output_open_without_ni_raises_clear_error():
    ao = _real("PXI1Slot4").build("AnalogOutput", "ao0")
    with pytest.raises(ModuleNotFoundError):
        ao.open()
    assert ao.is_open is False


class _FakeAoTask:
    """Stand-in for a DAQmx AO task so write()'s limit check is testable
    without NI — records what was written like the simulator does."""
    def __init__(self):
        self.writes: list = []

    def write(self, value, auto_start=True):
        self.writes.append(value)

    def close(self):
        pass


def test_real_analog_output_write_applies_limits_without_hardware():
    ao = _real("PXI1Slot4").build("AnalogOutput", "ao0", limits={"min": 0.0, "max": 5.0})
    # Inject a fake task and mark open, bypassing the NI driver entirely.
    task = _FakeAoTask()
    ao._task = task
    ao._is_open = True

    ao.write(3.3)
    assert task.writes == [3.3]

    with pytest.raises(LimitError):
        ao.write(6.0)  # exceeds configured limit, same as the simulator


def test_real_digital_pattern_constructs_without_ni():
    dp = _real("PXI1Slot6").build("DigitalPattern", "port0", num_lines=8)
    assert isinstance(dp, RealDigitalPattern)
    assert dp.physical_channel == "PXI1Slot6/port0"
    assert dp.is_open is False


@pytest.mark.parametrize("bad_channel", ["port0/line0", "port0:1", "port", "ai0", ""])
def test_real_digital_pattern_rejects_non_port_channel(bad_channel):
    # Allowlist (^port\d+$): a line-level channel belongs to DigitalIO, not
    # DigitalPattern; this fails at open() before the NI import.
    dp = _real("PXI1Slot6").build("DigitalPattern", bad_channel)
    with pytest.raises(ConfigError, match="single 'portN'"):
        dp.open()


def test_real_digital_pattern_open_without_ni_raises_clear_error():
    dp = _real("PXI1Slot6").build("DigitalPattern", "port0")
    with pytest.raises(ModuleNotFoundError):
        dp.open()
    assert dp.is_open is False


def test_real_digital_pattern_rejects_oversized_word_without_hardware():
    dp = _real("PXI1Slot6").build("DigitalPattern", "port0", num_lines=4)
    dp._is_open = True  # bypass open() — no NI driver on this machine
    with pytest.raises(ValueError, match="does not fit in 4 lines"):
        dp.write_pattern([16], clock_hz=1000.0)


def test_real_backend_requires_resource():
    backend = get_backend(CardSpec("CARD", "real", None))
    with pytest.raises(ConfigError, match="requires a card 'resource'"):
        backend.build("DigitalIO", "port0/line0")


def test_real_backend_rejects_unknown_option():
    with pytest.raises(ConfigError, match="unknown option"):
        _real().build("DigitalIO", "port0/line0", direciton="output")  # typo


def test_real_backend_rejects_sim_only_option():
    # 'constant' is a simulator convenience, not a hardware option.
    with pytest.raises(ConfigError, match="unknown option"):
        _real("PXI1Slot4").build("AnalogInput", "ai0", constant=3.3)


def test_real_backend_unknown_capability():
    with pytest.raises(UnknownCapabilityError):
        _real().build("Telepathy", "x")


# --- mixed real/simulated bench ----------------------------------------------

_MIXED = {
    "cards": {
        "PXI6509": {"backend": "real", "resource": "PXI1Slot2"},
        "PXI6323": {"backend": "simulated", "resource": "PXI1Slot4"},
    },
    "signals": {
        "DUT_RESET": {"card": "PXI6509", "capability": "DigitalIO",
                      "channel": "port0/line3", "direction": "output",
                      "safe": "low"},
        "VBAT": {"card": "PXI6323", "capability": "AnalogInput", "channel": "ai0"},
    },
}


def test_mixed_bench_constructs_without_ni():
    # Building the bench (parsing + adapter construction) must not need NI.
    tb = TestBench(parse_config(_MIXED))
    assert "DUT_RESET" in tb and "VBAT" in tb  # configured, not yet started


def test_mixed_bench_start_fails_on_real_signal_and_names_it():
    # Starting opens the real 6509 signal first -> driver import fails here.
    # The error must name the offending signal (F3 add_note) and roll back.
    tb = TestBench(parse_config(_MIXED))
    with pytest.raises(Exception) as ei:
        tb.start()
    notes = getattr(ei.value, "__notes__", [])
    assert any("DUT_RESET" in n for n in notes), f"signal not named; notes={notes}"
    assert tb.started is False
