"""Simulated backend — builds scriptable in-memory capabilities.

Maps a capability name to its simulated implementation. New capabilities are
registered in :data:`_BUILDERS` as they are added (Phase 2).
"""

from __future__ import annotations

from typing import Any, Callable

from pxi_hal.backends.base import CapabilityBackend
from pxi_hal.backends.simulated.digital_io import SimulatedDigitalIO
from pxi_hal.capabilities.resource import Resource
from pxi_hal.config import CardSpec
from pxi_hal.errors import UnknownCapabilityError


def _build_digital_io(channel: str, **options: Any) -> Resource:
    return SimulatedDigitalIO(
        channel=channel, direction=options.get("direction", "output")
    )


# capability name -> builder(channel, **options) -> Resource
_BUILDERS: dict[str, Callable[..., Resource]] = {
    "DigitalIO": _build_digital_io,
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
