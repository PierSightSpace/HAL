"""T1.4 verification — backend factory and the no-NI-import invariant."""

from __future__ import annotations

import sys

import pytest

from pxi_hal.capabilities.digital_io import DigitalIO
from pxi_hal.config import CardSpec
from pxi_hal.errors import ConfigError, UnknownCapabilityError
from pxi_hal.factory import get_backend

_NI = ("nidaqmx", "nifgen", "pyvisa")


def test_simulated_backend_builds_digital_io():
    backend = get_backend(CardSpec("PXI6509", "simulated"))
    res = backend.build("DigitalIO", "port0/line3", direction="output")
    assert isinstance(res, DigitalIO)
    assert res.channel == "port0/line3"


def test_selecting_simulated_imports_no_ni_driver():
    for name in list(sys.modules):
        if name.split(".")[0] in _NI:
            del sys.modules[name]
    backend = get_backend(CardSpec("PXI6509", "simulated"))
    backend.build("DigitalIO", "port0/line0", direction="input")
    leaked = [m for m in _NI if m in sys.modules]
    assert not leaked, f"simulated path imported NI driver(s): {leaked}"


def test_unknown_capability_raises():
    backend = get_backend(CardSpec("C", "simulated"))
    with pytest.raises(UnknownCapabilityError):
        backend.build("Telepathy", "x")


def test_unknown_backend_raises():
    with pytest.raises(ConfigError, match="unknown backend"):
        get_backend(CardSpec("C", "quantum"))


def test_real_backend_builds_adapter_without_ni():
    # Phase 3: real backend builds real adapters; the NI driver loads lazily on
    # open(), not at build(), so construction works on this NI-less machine.
    backend = get_backend(CardSpec("C", "real", "PXI1Slot9"))
    adapter = backend.build("DigitalIO", "port0/line0", direction="output")
    assert adapter.is_open is False
    assert adapter.physical_channel == "PXI1Slot9/port0/line0"
