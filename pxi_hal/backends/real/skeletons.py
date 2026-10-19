"""Skeleton real adapters — not yet implemented.

Implemented so far: DigitalIO (PXI-6509), WaveformGenerator (PXI-5412),
AnalogInput (PXI-6323), AnalogOutput (PXI-6323/PXI-6739), and DigitalPattern
(PXI-6537) — each in its own module. The capabilities here are still
skeletons: they construct fine (so a mixed real/simulated bench builds on a
machine with no NI software), but raise a clear NotImplementedError when
opened, naming the capability/resource/channel. Each graduates into its own
module (like real/digital_io.py) when implemented against its card. NI drivers
are never imported here.
"""

from __future__ import annotations

from pxi_hal.capabilities.counter import Counter
from pxi_hal.capabilities.serial_bus import SerialBus


def _todo(capability: str, resource: str, channel) -> NotImplementedError:
    return NotImplementedError(
        f"real {capability} adapter is not implemented yet "
        f"(resource={resource!r}, channel={channel!r})"
    )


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
