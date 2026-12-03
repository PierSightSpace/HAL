"""Simulated backend — builds scriptable in-memory capabilities.

Maps a capability name to its simulated implementation. Each builder declares the
options it understands and calls :func:`_check_options`, so a misspelled or
unsupported option fails loudly (a typo'd 'direciton' errors rather than being
silently ignored) — the pattern every capability follows.
"""

from __future__ import annotations

from typing import Any, Callable

from pxi_hal.backends.base import CapabilityBackend
from pxi_hal.backends.simulated.analog_input import SimulatedAnalogInput
from pxi_hal.backends.simulated.analog_output import SimulatedAnalogOutput
from pxi_hal.backends.simulated.counter import SimulatedCounter
from pxi_hal.backends.simulated.digital_io import SimulatedDigitalIO
from pxi_hal.backends.simulated.digital_pattern import SimulatedDigitalPattern
from pxi_hal.backends.simulated.digital_watch import SimulatedDigitalWatch
from pxi_hal.backends.simulated.serial_bus import SimulatedSerialBus
from pxi_hal.backends.simulated.waveform_generator import SimulatedWaveformGenerator
from pxi_hal.capabilities.resource import Resource
from pxi_hal.config import CardSpec
from pxi_hal.errors import ConfigError, UnknownCapabilityError


def _check_options(capability: str, channel: str, options: dict, allowed: set[str]) -> None:
    """Reject option keys the capability doesn't understand, so a typo'd option
    (e.g. 'direciton') fails loudly instead of being silently ignored. Every
    capability builder declares its allowed options and calls this first."""
    unknown = set(options) - allowed
    if unknown:
        raise ConfigError(
            f"capability {capability!r} on channel {channel!r}: unknown "
            f"option(s) {sorted(unknown)}; allowed: {sorted(allowed)}"
        )


def _build_digital_io(channel: str, **options: Any) -> Resource:
    _check_options("DigitalIO", channel, options, {"direction", "initial", "safe"})
    return SimulatedDigitalIO(
        channel=channel,
        direction=options.get("direction", "output"),
        initial=options.get("initial", 0),
        safe=options.get("safe"),
    )


def _build_waveform_generator(channel: str, **options: Any) -> Resource:
    _check_options("WaveformGenerator", channel, options, set())
    return SimulatedWaveformGenerator(channel=channel)


def _build_analog_input(channel: str, **options: Any) -> Resource:
    _check_options("AnalogInput", channel, options,
                   {"scale", "limits", "constant",
                    "terminal_config", "input_min", "input_max"})
    return SimulatedAnalogInput(
        channel=channel,
        scale=options.get("scale"),
        limits=options.get("limits"),
        constant=options.get("constant", 0.0),
        terminal_config=options.get("terminal_config", "default"),
        input_min=options.get("input_min", -10.0),
        input_max=options.get("input_max", 10.0),
    )


def _build_analog_output(channel: str, **options: Any) -> Resource:
    _check_options("AnalogOutput", channel, options, {"scale", "limits", "safe"})
    return SimulatedAnalogOutput(
        channel=channel, scale=options.get("scale"), limits=options.get("limits"),
        safe=options.get("safe"),
    )


def _build_counter(channel: str, **options: Any) -> Resource:
    _check_options("Counter", channel, options, {"edge", "mode"})
    return SimulatedCounter(
        channel=channel,
        edge=options.get("edge", "rising"),
        mode=options.get("mode", "count"),
    )


def _build_serial_bus(channel: str, **options: Any) -> Resource:
    _check_options("SerialBus", channel, options,
                   {"baud", "mode", "data_bits", "stop_bits", "parity",
                    "encoding", "loopback"})
    return SimulatedSerialBus(
        port=channel,
        baud=options.get("baud", 9600),
        mode=options.get("mode", "rs232"),
        data_bits=options.get("data_bits", 8),
        stop_bits=options.get("stop_bits", 1),
        parity=options.get("parity", "none"),
        encoding=options.get("encoding", "ascii"),
        loopback=options.get("loopback", False),
    )


def _build_digital_pattern(channel: str, **options: Any) -> Resource:
    _check_options("DigitalPattern", channel, options, {"num_lines"})
    return SimulatedDigitalPattern(channel=channel, num_lines=options.get("num_lines", 8))


def _build_digital_watch(channel: str, **options: Any) -> Resource:
    _check_options("DigitalWatch", channel, options, {"initial"})
    return SimulatedDigitalWatch(channel=channel, initial=options.get("initial", 0))


# capability name -> builder(channel, **options) -> Resource
_BUILDERS: dict[str, Callable[..., Resource]] = {
    "DigitalIO": _build_digital_io,
    "WaveformGenerator": _build_waveform_generator,
    "AnalogInput": _build_analog_input,
    "AnalogOutput": _build_analog_output,
    "Counter": _build_counter,
    "SerialBus": _build_serial_bus,
    "DigitalPattern": _build_digital_pattern,
    "DigitalWatch": _build_digital_watch,
}


class SimulatedBackend(CapabilityBackend):
    name = "simulated"

    def __init__(self, card: CardSpec | None = None) -> None:
        self.card = card

    def build(self, capability: str, channel: str, **options: Any) -> Resource:
        builder = _BUILDERS.get(capability)
        if builder is None:
            raise UnknownCapabilityError(
                f"simulated backend has no capability {capability!r} "
                f"(available: {sorted(_BUILDERS)})"
            )
        return builder(channel, **options)
