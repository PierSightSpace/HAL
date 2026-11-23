"""Bridge wire protocol: constants, error type, signal table, value checks.

Pure functions and data only — no sockets, no hardware. See
``docs/bridge-protocol.md`` for the contract this implements.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from typing import Any

from pxi_hal.capabilities.digital_io import Direction, coerce_level
from pxi_hal.capabilities.scaling import Limits, Scale
from pxi_hal.config import BenchConfig, SignalSpec

#: Bump on any incompatible change to requests, replies or semantics, and tell
#: the ``hil`` client owners. Additive reply fields do not require a bump.
PROTOCOL_VERSION = 1

#: Every ``error`` value a failure reply may carry.
ERROR_REASONS = frozenset({
    "bad_request",    # malformed JSON / missing or mistyped field / unknown op
    "not_armed",      # session op while no session is armed
    "wrong_session",  # session id doesn't match the armed one (or its connection)
    "busy",           # arm while another session is armed
    "unknown_signal", # signal name not exposed by this chassis
    "not_output",     # set on an input signal
    "limit",          # value outside the signal's configured limits
    "hardware",       # a driver call failed
    "lease_expired",  # session op on a session that lapsed
})

#: Capabilities exposed through the bridge (scalar set/get). Others in the chassis
#: config (WaveformGenerator, DigitalPattern, Counter, SerialBus) are not exposed,
#: but are still driven to their safe state by the service.
EXPOSED_CAPABILITIES = ("AnalogOutput", "DigitalIO", "AnalogInput")

#: Upper bound on a request line, bytes (incl. newline). Longer -> bad_request + close.
MAX_LINE_BYTES = 64 * 1024

#: Upper bound on an ``arm`` tag's length, characters.
MAX_TAG_CHARS = 256


class BridgeError(Exception):
    """A request failed with one of :data:`ERROR_REASONS`."""

    def __init__(self, reason: str, detail: str = "", **extra: Any) -> None:
        assert reason in ERROR_REASONS, reason
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail
        self.extra = extra


@dataclass(frozen=True)
class SignalInfo:
    """What the bridge knows about one exposed signal."""

    name: str
    capability: str
    direction: str            # "output" | "input"
    units: str
    limits: dict | None       # {"min", "max"} (either may be null) or null
    safe: Any                 # safe value for outputs; null for inputs
    card: str
    channel: str

    @property
    def is_output(self) -> bool:
        return self.direction == "output"

    def describe(self) -> dict:
        """The ``hello`` entry for this signal."""
        return {
            "capability": self.capability,
            "direction": self.direction,
            "units": self.units,
            "limits": self.limits,
            "safe": self.safe,
            "card": self.card,
            "channel": self.channel,
        }


def _limits_dict(raw: Any) -> dict | None:
    lim = Limits.coerce(raw)
    return None if lim is None else {"min": lim.min, "max": lim.max}


def signal_info(spec: SignalSpec) -> SignalInfo | None:
    """Bridge view of a configured signal, or None if it isn't exposed."""
    opts = spec.options
    cap = spec.capability
    if cap == "AnalogOutput":
        return SignalInfo(spec.name, cap, "output", "V", _limits_dict(opts.get("limits")),
                          float(opts["safe"]), spec.card, spec.channel)
    if cap == "AnalogInput":
        # Scaled inputs read in engineering units the config doesn't name.
        units = "V" if Scale.coerce(opts.get("scale")) == Scale() else "scaled"
        return SignalInfo(spec.name, cap, "input", units, _limits_dict(opts.get("limits")),
                          None, spec.card, spec.channel)
    if cap == "DigitalIO":
        direction = Direction.coerce(opts.get("direction", "output")).value
        safe = None
        if direction == "output":
            safe = coerce_level(opts["safe"])
        return SignalInfo(spec.name, cap, direction, "logic", {"min": 0, "max": 1},
                          safe, spec.card, spec.channel)
    return None


def build_signal_table(config: BenchConfig) -> dict[str, SignalInfo]:
    """Exposed signals, in config order."""
    table = {}
    for name, spec in config.signals.items():
        info = signal_info(spec)
        if info is not None:
            table[name] = info
    return table


def coerce_set_value(info: SignalInfo, value: Any) -> bool | float:
    """Check one ``set`` value against the signal's type and limits.

    Returns the value to write (bool for a digital line, float for analog).
    Raises BridgeError(``bad_request``) for a wrong type and
    BridgeError(``limit``) for an out-of-range value. Never touches hardware."""
    if info.capability == "DigitalIO":
        # JSON true/false or 0/1 only. Anything else is a type error, not a limit.
        if isinstance(value, bool):
            return value
        if isinstance(value, int) and value in (0, 1):
            return bool(value)
        raise BridgeError("bad_request",
                          f"signal {info.name!r} is a digital line; value must be "
                          f"true/false or 0/1, got {value!r}", signal=info.name)
    if info.capability == "AnalogOutput":
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise BridgeError("bad_request",
                              f"signal {info.name!r} needs a number, got {value!r}",
                              signal=info.name)
        v = float(value)
        if not math.isfinite(v):
            raise BridgeError("bad_request", f"signal {info.name!r}: value not finite",
                              signal=info.name)
        lim = info.limits
        if lim is not None and ((lim["min"] is not None and v < lim["min"])
                                or (lim["max"] is not None and v > lim["max"])):
            raise BridgeError("limit",
                              f"signal {info.name!r}: {v} outside limits "
                              f"[{lim['min']}, {lim['max']}]", signal=info.name)
        return v
    raise BridgeError("not_output", f"signal {info.name!r} cannot be set",
                      signal=info.name)


def _reject_constant(name: str):
    raise ValueError(f"non-finite number {name} is not allowed")


def decode_request(line: bytes) -> dict:
    """Parse one request line into a dict. Raises BridgeError(bad_request)."""
    try:
        text = line.decode("utf-8")
    except UnicodeDecodeError:
        raise BridgeError("bad_request", "request is not valid UTF-8") from None
    try:
        obj = json.loads(text, parse_constant=_reject_constant)
    except ValueError as exc:
        raise BridgeError("bad_request", f"invalid JSON: {exc}") from None
    if not isinstance(obj, dict):
        raise BridgeError("bad_request", "request must be a JSON object")
    return obj


def _finite_or_none(obj: Any) -> Any:
    if isinstance(obj, float) and not math.isfinite(obj):
        return None
    if isinstance(obj, dict):
        return {k: _finite_or_none(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_finite_or_none(v) for v in obj]
    return obj


def encode_reply(reply: dict) -> bytes:
    """One reply -> one UTF-8 JSON line. Non-finite floats become null."""
    return (json.dumps(_finite_or_none(reply), separators=(",", ":"), allow_nan=False,
                       default=str) + "\n").encode("utf-8")
