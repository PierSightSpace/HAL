"""Skeleton real adapters — not yet implemented.

Phase 3 fully implements DigitalIO (PXI-6509) and WaveformGenerator (PXI-5412).
The remaining four capabilities are skeletons: they construct fine (so a mixed
real/simulated bench builds on a machine with no NI software), but raise a clear
NotImplementedError when opened, naming the capability/resource/channel. Each
graduates into its own module (like real/digital_io.py) when implemented against
its card. NI drivers are never imported here.
"""

from __future__ import annotations

from typing import Sequence

from pxi_hal.capabilities.analog_input import AnalogInput
from pxi_hal.capabilities.analog_output import AnalogOutput
from pxi_hal.capabilities.counter import Counter
from pxi_hal.capabilities.digital_pattern import DigitalPattern
from pxi_hal.capabilities.serial_bus import SerialBus


def _todo(capability: str, resource: str, channel) -> NotImplementedError:
    return NotImplementedError(
        f"real {capability} adapter is not implemented yet; Phase 3 implements "
        f"DigitalIO (PXI-6509) and WaveformGenerator (PXI-5412) first "
        f"(resource={resource!r}, channel={channel!r})"
    )


class RealAnalogInput(AnalogInput):
    def __init__(self, *, resource, channel, scale=None, limits=None):
        super().__init__(channel=channel, scale=scale, limits=limits)
        self._resource = resource

    def _open(self):
        raise _todo("AnalogInput", self._resource, self.channel)

    def _close(self):
        pass

    def read(self) -> float:
        raise _todo("AnalogInput", self._resource, self.channel)

    def read_many(self, count: int) -> list[float]:
        raise _todo("AnalogInput", self._resource, self.channel)


class RealAnalogOutput(AnalogOutput):
    def __init__(self, *, resource, channel, scale=None, limits=None):
        super().__init__(channel=channel, scale=scale, limits=limits)
        self._resource = resource

    def _open(self):
        raise _todo("AnalogOutput", self._resource, self.channel)

    def _close(self):
        pass

    def write(self, value: float) -> None:
        raise _todo("AnalogOutput", self._resource, self.channel)

    def write_many(self, values: Sequence[float], sample_rate: float | None = None) -> None:
        raise _todo("AnalogOutput", self._resource, self.channel)


class RealCounter(Counter):
    def __init__(self, *, resource, channel, edge="rising", mode="count"):
        super().__init__(channel=channel, edge=edge, mode=mode)
        self._resource = resource

    def _open(self):
        raise _todo("Counter", self._resource, self.channel)

    def _close(self):
        pass

    def count_edges(self) -> int:
        raise _todo("Counter", self._resource, self.channel)

    def measure_frequency(self) -> float:
        raise _todo("Counter", self._resource, self.channel)

    def reset(self) -> None:
        raise _todo("Counter", self._resource, self.channel)


class RealSerialBus(SerialBus):
    def __init__(self, *, resource, channel, baud=9600, mode="rs232",
                 data_bits=8, stop_bits=1, parity="none", encoding="ascii"):
        # On a real 8431, the VISA resource name (card resource) is the address.
        super().__init__(port=resource, baud=baud, mode=mode, data_bits=data_bits,
                         stop_bits=stop_bits, parity=parity, encoding=encoding)
        self._resource = resource
        self._visa_channel = channel

    def _open(self):
        raise _todo("SerialBus", self._resource, self._visa_channel)

    def _close(self):
        pass

    def write(self, data) -> int:
        raise _todo("SerialBus", self._resource, self._visa_channel)

    def read(self, num_bytes: int = -1) -> bytes:
        raise _todo("SerialBus", self._resource, self._visa_channel)

    def query(self, command) -> bytes:
        raise _todo("SerialBus", self._resource, self._visa_channel)


class RealDigitalPattern(DigitalPattern):
    def __init__(self, *, resource, channel, num_lines=8):
        super().__init__(channel=channel, num_lines=num_lines)
        self._resource = resource

    def _open(self):
        raise _todo("DigitalPattern", self._resource, self.channel)

    def _close(self):
        pass

    def write_pattern(self, samples: Sequence[int], clock_hz: float) -> None:
        raise _todo("DigitalPattern", self._resource, self.channel)

    def acquire_pattern(self, num_samples: int, clock_hz: float) -> list[int]:
        raise _todo("DigitalPattern", self._resource, self.channel)
