"""Real backend — dispatches to NI driver adapters.

NI drivers (nidaqmx / nifgen / pyvisa) are imported lazily inside each adapter's
``_open()`` — never at module scope — so importing this module (and constructing
adapters) stays safe on a machine with no NI software. The driver only loads when
a real card is actually opened by TestBench.start().

Status: DigitalIO (PXI-6509), WaveformGenerator (PXI-5412), AnalogInput
(PXI-6323), AnalogOutput (PXI-6323/PXI-6739), and DigitalPattern (PXI-6537) are
fully implemented; the remaining two (Counter, SerialBus) are skeletons that
raise NotImplementedError on open() until validated on hardware.
"""

from __future__ import annotations

from typing import Any

from pxi_hal.backends.base import CapabilityBackend
from pxi_hal.backends.real.analog_input import RealAnalogInput
from pxi_hal.backends.real.analog_output import RealAnalogOutput
from pxi_hal.backends.real.digital_io import RealDigitalIO
from pxi_hal.backends.real.digital_pattern import RealDigitalPattern
from pxi_hal.backends.real.digital_watch import RealDigitalWatch
from pxi_hal.backends.real.skeletons import RealCounter, RealSerialBus
from pxi_hal.backends.real.waveform_generator import RealWaveformGenerator
from pxi_hal.capabilities.resource import Resource
from pxi_hal.config import CardSpec
from pxi_hal.errors import ConfigError, UnknownCapabilityError

# Canonical per-capability config options accepted by the REAL adapters. The
# simulated backend accepts these plus test-only conveniences (constant, loopback).
_HARDWARE_OPTIONS: dict[str, set[str]] = {
    "DigitalIO": {"direction", "safe"},
    "WaveformGenerator": set(),
    "AnalogInput": {"scale", "limits", "terminal_config", "input_min", "input_max"},
    "AnalogOutput": {"scale", "limits", "safe"},
    "Counter": {"edge", "mode"},
    "SerialBus": {"baud", "mode", "data_bits", "stop_bits", "parity", "encoding"},
    "DigitalPattern": {"num_lines"},
    "DigitalWatch": set(),
}

_ADAPTERS: dict[str, type[Resource]] = {
    "DigitalIO": RealDigitalIO,
    "WaveformGenerator": RealWaveformGenerator,
    "AnalogInput": RealAnalogInput,
    "AnalogOutput": RealAnalogOutput,
    "Counter": RealCounter,
    "SerialBus": RealSerialBus,
    "DigitalPattern": RealDigitalPattern,
    "DigitalWatch": RealDigitalWatch,
}


class RealBackend(CapabilityBackend):
    name = "real"

    def __init__(self, card: CardSpec | None = None) -> None:
        self.card = card

    def build(self, capability: str, channel: str, **options: Any) -> Resource:
        adapter = _ADAPTERS.get(capability)
        if adapter is None:
            raise UnknownCapabilityError(
                f"real backend has no capability {capability!r} "
                f"(available: {sorted(_ADAPTERS)})"
            )
        allowed = _HARDWARE_OPTIONS.get(capability, set())
        unknown = set(options) - allowed
        if unknown:
            raise ConfigError(
                f"capability {capability!r} on channel {channel!r}: unknown "
                f"option(s) {sorted(unknown)}; allowed: {sorted(allowed)}"
            )
        resource = self.card.resource if self.card else None
        if not resource:
            raise ConfigError(
                f"real backend requires a card 'resource' name to build "
                f"{capability!r} on channel {channel!r}"
            )
        return adapter(resource=resource, channel=channel, **options)
