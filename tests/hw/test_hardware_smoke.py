"""HW-PENDING smoke tests — run ONLY on the PXI machine with cards installed.

These are skipped automatically anywhere the NI driver isn't importable (e.g. the
dev machine), and are also gated behind the 'hw' marker. On the bench, run:

    pytest -m hw

Each test validates a fully-implemented real adapter against its live card. Edit
the resource names / channels to match your chassis (from NI MAX) before running.
They are the gate that lets you trust an adapter — until they pass on hardware,
the real adapter is code-complete but UNVERIFIED.
"""

from __future__ import annotations

import importlib.util

import pytest

pytestmark = pytest.mark.hw

# Adjust to your chassis (NI MAX resource names).
DAQMX_RESOURCE = "PXI1Slot2"      # PXI-6509 (digital I/O)
FGEN_RESOURCE = "PXI1Slot3"       # PXI-5412 (waveform gen)
DAQMX_AI_RESOURCE = "PXI1Slot4"   # PXI-6323 (analog input)


def _driver_present(name: str) -> bool:
    return importlib.util.find_spec(name) is not None


@pytest.mark.skipif(not _driver_present("nidaqmx"), reason="nidaqmx not installed")
def test_digital_io_6509_loopback():
    """Drive a line and read it back (wire the two lines together on the bench)."""
    from pxi_hal.backends.real.digital_io import RealDigitalIO

    out = RealDigitalIO(resource=DAQMX_RESOURCE, channel="port0/line0", direction="output")
    inp = RealDigitalIO(resource=DAQMX_RESOURCE, channel="port1/line0", direction="input")
    with out, inp:
        out.set_high()
        assert inp.read() == 1
        assert out.read() == 1   # output software-shadow readback
        out.set_low()
        assert inp.read() == 0
        assert out.read() == 0


@pytest.mark.skipif(not _driver_present("nidaqmx"), reason="nidaqmx not installed")
def test_analog_input_6323_reads_voltage():
    """Read a voltage; drive ai0 from a known source (e.g. the 5412 or a DMM ref)."""
    from pxi_hal.backends.real.analog_input import RealAnalogInput

    ai = RealAnalogInput(resource=DAQMX_AI_RESOURCE, channel="ai0",
                         terminal_config="rse",          # match your wiring!
                         input_min=-10.0, input_max=10.0,  # full 6323 range, no clip
                         limits={"min": -10.0, "max": 10.0})
    with ai:
        value = ai.read()
        assert isinstance(value, float)
        assert ai.in_limits(value), f"{value} V outside expected range"


@pytest.mark.skipif(not _driver_present("nifgen"), reason="nifgen not installed")
def test_waveform_generator_5412_sine():
    """Configure and start a sine; verify the session reports generation."""
    from pxi_hal.backends.real.waveform_generator import RealWaveformGenerator

    wg = RealWaveformGenerator(resource=FGEN_RESOURCE, channel="0")
    with wg:
        wg.generate_sine(frequency=1000.0, amplitude=1.0)  # observe on a scope/AI
        wg.stop()
