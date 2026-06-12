"""SerialBus — UART / RS-232 / RS-485 serial communication (e.g. NI PXI-8431).

Backed on real hardware by NI-VISA. Byte-oriented: callers pass/receive bytes;
helpers accept str (encoded with the configured ``encoding``). ``query`` writes a
command and reads the response.
"""

from __future__ import annotations

from abc import abstractmethod
from enum import Enum


from pxi_hal.capabilities.resource import Resource


class SerialMode(Enum):
    RS232 = "rs232"
    RS485 = "rs485"

    @classmethod
    def coerce(cls, value: "SerialMode | str") -> "SerialMode":
        if isinstance(value, cls):
            return value
        try:
            return cls(str(value).lower())
        except ValueError:
            raise ValueError(
                f"invalid serial mode {value!r}; expected 'rs232' or 'rs485'"
            ) from None


def to_bytes(data: "bytes | str", encoding: str = "ascii") -> bytes:
    return data if isinstance(data, bytes) else str(data).encode(encoding)


class SerialBus(Resource):
    def __init__(self, *, port: str | None = None, baud: int = 9600,
                 mode: "SerialMode | str" = SerialMode.RS232,
                 data_bits: int = 8, stop_bits: int = 1, parity: str = "none",
                 encoding: str = "ascii") -> None:
        super().__init__()
        self._port = port
        self._baud = int(baud)
        self._mode = SerialMode.coerce(mode)
        self._data_bits = int(data_bits)
        self._stop_bits = int(stop_bits)
        self._parity = str(parity)
        self._encoding = encoding

    @property
    def port(self) -> str | None:
        return self._port

    @property
    def baud(self) -> int:
        return self._baud

    @property
    def mode(self) -> SerialMode:
        return self._mode

    @property
    def encoding(self) -> str:
        return self._encoding

    @abstractmethod
    def write(self, data: "bytes | str") -> int:
        """Write bytes; return the number of bytes written."""

    @abstractmethod
    def read(self, num_bytes: int = -1) -> bytes:
        """Read up to ``num_bytes`` (or all available if -1)."""

    @abstractmethod
    def query(self, command: "bytes | str") -> bytes:
        """Write ``command`` then read and return the response."""
