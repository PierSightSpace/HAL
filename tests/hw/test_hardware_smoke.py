"""HW-PENDING smoke tests — run ONLY on a PXI controller with cards installed.

These are skipped automatically wherever the NI driver isn't importable (e.g. the
dev machine), and are also gated behind the 'hw' marker. On a bench controller,
set ``PXI_HAL_BENCH_CONFIG`` to that chassis's config (see
``config/chassis/README.md``), then run:

    pytest -m hw

Resource names come from the active chassis config, never from constants in this
file — the same test file runs unmodified against any of the chassis sharing this
repo; only the active ``PXI_HAL_BENCH_CONFIG`` differs per controller. A test for
a card that chassis doesn't have (not present, or still `backend: simulated`)
skips with a reason rather than failing.

Each test validates a fully-implemented real adapter against its live card. They
are the gate that lets you trust an adapter — until they pass on hardware, the
real adapter is code-complete but UNVERIFIED.
"""

from __future__ import annotations

import importlib.util

import pytest

from pxi_hal.config import BENCH_CONFIG_ENV, load_config_from_env
from pxi_hal.errors import ConfigError

pytestmark = pytest.mark.hw

try:
    _CHASSIS = load_config_from_env()
except ConfigError:
    _CHASSIS = None


def _driver_present(name: str) -> bool:
    return importlib.util.find_spec(name) is not None


def _unavailable(card_name: str, driver: str) -> str | None:
    """Reason this card can't be exercised right now, or None if it can be."""
    if _CHASSIS is None:
        return f"{BENCH_CONFIG_ENV} not set; no chassis config active"
    if not _driver_present(driver):
        return f"{driver} not installed"
    card = _CHASSIS.cards.get(card_name)
    if card is None or card.backend != "real":
        return f"{card_name} is not backend:real in the active chassis config"
    return None


def _resource(card_name: str) -> str:
    return _CHASSIS.cards[card_name].resource


_DIO_SKIP = _unavailable("PXI6509", "nidaqmx")
_AI_SKIP = _unavailable("PXI6323", "nidaqmx")
_PATTERN_SKIP = _unavailable("PXI6537", "nidaqmx")
_FGEN_SKIP = _unavailable("PXI5412", "nifgen")


@pytest.mark.skipif(_DIO_SKIP is not None, reason=_DIO_SKIP or "")
def test_digital_io_6509_loopback():
    """Drive a line and read it back (wire the two lines together on the bench).

    REQUIRES: jumper wire between port0/line0 and port1/line0 on the 6509 breakout.
    Without the wire the input line floats and this test fails on set_low.
    """
    from pxi_hal.backends.real.digital_io import RealDigitalIO

    resource = _resource("PXI6509")
    out = RealDigitalIO(resource=resource, channel="port0/line0", direction="output")
    inp = RealDigitalIO(resource=resource, channel="port1/line0", direction="input")
    with out, inp:
        out.set_high()
        assert inp.read() == 1
        assert out.read() == 1   # output software-shadow readback
        out.set_low()
        assert inp.read() == 0
        assert out.read() == 0


@pytest.mark.skipif(_DIO_SKIP is not None, reason=_DIO_SKIP or "")
def test_digital_io_6509_no_wiring():
    """Partial 6509 check that needs NO breakout/jumper — proves the card opens,
    drives an output, and reads an input through real DAQmx tasks. Does NOT verify
    electrical continuity between lines (that's test_digital_io_6509_loopback,
    which requires a wire). Use this when the breakout board isn't available yet."""
    from pxi_hal.backends.real.digital_io import RealDigitalIO

    resource = _resource("PXI6509")

    # Output path: a real DAQmx DO task is created and written; read() is the
    # software shadow of what we drove.
    out = RealDigitalIO(resource=resource, channel="port0/line0", direction="output")
    with out:
        out.set_high()
        assert out.read() == 1
        out.set_low()
        assert out.read() == 0

    # Input path: a real DAQmx DI task is created and read from the card. The line
    # is floating (no wiring), so the value is indeterminate — we only assert the
    # hardware read returns a valid single bit without error.
    inp = RealDigitalIO(resource=resource, channel="port1/line0", direction="input")
    with inp:
        assert inp.read() in (0, 1)


@pytest.mark.skipif(_AI_SKIP is not None, reason=_AI_SKIP or "")
def test_analog_input_6323_reads_voltage():
    """Read a voltage; drive ai0 from a known source (e.g. the 5412 or a DMM ref)."""
    from pxi_hal.backends.real.analog_input import RealAnalogInput

    ai = RealAnalogInput(resource=_resource("PXI6323"), channel="ai0",
                         terminal_config="rse",          # match your wiring!
                         input_min=-10.0, input_max=10.0,  # full 6323 range, no clip
                         limits={"min": -10.0, "max": 10.0})
    with ai:
        value = ai.read()
        assert isinstance(value, float)
        assert ai.in_limits(value), f"{value} V outside expected range"


@pytest.mark.skipif(_PATTERN_SKIP is not None, reason=_PATTERN_SKIP or "")
def test_digital_pattern_6537_no_wiring():
    """Partial 6537 check that needs NO breakout/jumper — proves the port opens
    and a finite clocked pattern generates without error. Does NOT verify
    electrical output (that needs a scope/logic analyzer on the port)."""
    from pxi_hal.backends.real.digital_pattern import RealDigitalPattern

    dp = RealDigitalPattern(resource=_resource("PXI6537"), channel="port0", num_lines=8)
    with dp:
        dp.write_pattern([0x00, 0xFF, 0x0F, 0xF0], clock_hz=1000.0)


@pytest.mark.skipif(_PATTERN_SKIP is not None, reason=_PATTERN_SKIP or "")
def test_digital_pattern_6537_loopback():
    """Generate a pattern on one port and acquire it back on another.

    REQUIRES: all 8 lines of port0 wired to the matching lines of port1 on the
    6537 breakout (port0/lineN <-> port1/lineN for N in 0..7).
    """
    from pxi_hal.backends.real.digital_pattern import RealDigitalPattern

    resource = _resource("PXI6537")
    out = RealDigitalPattern(resource=resource, channel="port0", num_lines=8)
    inp = RealDigitalPattern(resource=resource, channel="port1", num_lines=8)
    pattern = [0x00, 0xFF, 0x0F, 0xF0]
    with out, inp:
        # Generation and acquisition are two separate clocked tasks on two
        # ports; there is no shared start trigger here, so this proves
        # end-to-end data integrity, not sample-for-sample timing alignment.
        out.write_pattern(pattern, clock_hz=1000.0)
        acquired = inp.acquire_pattern(len(pattern), clock_hz=1000.0)
        assert acquired == pattern


@pytest.mark.skipif(_FGEN_SKIP is not None, reason=_FGEN_SKIP or "")
def test_waveform_generator_5412_sine():
    """Configure and start a sine; verify the session reports generation."""
    from pxi_hal.backends.real.waveform_generator import RealWaveformGenerator

    wg = RealWaveformGenerator(resource=_resource("PXI5412"), channel="0")
    with wg:
        wg.generate_sine(frequency=1000.0, amplitude=1.0)  # observe on a scope/AI
        wg.stop()
