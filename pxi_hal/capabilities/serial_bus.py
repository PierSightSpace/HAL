"""SerialBus — UART / RS-232 / RS-485 serial communication (e.g. NI PXI-8431).

Backed on real hardware by NI-VISA. Byte-oriented: callers pass/receive bytes;
helpers accept str (encoded with the configured ``encoding``). ``query`` writes a
command and reads the response.
"""

from __future__ import annotations

from abc import abstractmethod
from enum import Enum


from pxi_hal.capabilities.resource import Resource
from pxi_hal.errors import ConfigError

_DATA_BITS = (5, 6, 7, 8)
_STOP_BITS = (1, 2)
_PARITY = ("none", "even", "odd", "mark", "space")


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
            raise ConfigError(
                f"invalid serial mode {value!r}; expected 'rs232' or 'rs485'"
            ) from None


def to_bytes(data: "bytes | str", encoding: str = "ascii") -> bytes:
    return data if isinstance(data, bytes) else str(data).encode(encoding)


def _validate(name, value, ok, expected):
    if not ok(value):
        raise ConfigError(f"invalid {name} {value!r}; expected {expected}")
    return value


class SerialBus(Resource):
    def __init__(self, *, port: str | None = None, baud: int = 9600,
                 mode: "SerialMode | str" = SerialMode.RS232,
                 data_bits: int = 8, stop_bits: int = 1, parity: str = "none",
                 encoding: str = "ascii") -> None:
        super().__init__()
        self._port = port
        self._baud = _validate("baud", int(baud), lambda b: b > 0, "a positive integer")
        self._mode = SerialMode.coerce(mode)
        self._data_bits = _validate("data_bits", int(data_bits),
                                    lambda v: v in _DATA_BITS, f"one of {_DATA_BITS}")
        self._stop_bits = _validate("stop_bits", int(stop_bits),
                                    lambda v: v in _STOP_BITS, f"one of {_STOP_BITS}")
        self._parity = _validate("parity", str(parity).lower(),
                                 lambda p: p in _PARITY, f"one of {_PARITY}")
        self._encoding = encoding

    @property
    def port(self) -> str | None:
        return self._port

    @property
    def channel(self) -> str | None:
        # Alias for uniformity: every capability exposes .channel.
        return self._port

    @property
    def baud(self) -> int:
        return self._baud

    @property
    def mode(self) -> SerialMode:
        return self._mode

    @property
    def data_bits(self) -> int:
        return self._data_bits

    @property
    def stop_bits(self) -> int:
        return self._stop_bits

    @property
    def parity(self) -> str:
        return self._parity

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
