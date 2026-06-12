"""Real backend — dispatches to NI driver adapters.

The capability adapters (NI-DAQmx / NI-FGEN / NI-VISA) are implemented in Phase 3.
NI drivers are imported lazily inside each adapter's ``_open()`` — never at module
scope here — so importing this module stays safe on a machine with no NI software.
"""

from __future__ import annotations

from typing import Any

from pxi_hal.backends.base import CapabilityBackend
from pxi_hal.capabilities.resource import Resource
from pxi_hal.config import CardSpec


class RealBackend(CapabilityBackend):
    name = "real"

    def __init__(self, card: CardSpec | None = None) -> None:
        self.card = card

    def build(self, capability: str, channel: str, **options: Any) -> Resource:
        raise NotImplementedError(
            "real backend adapters are implemented in Phase 3 "
            f"(requested {capability!r} on channel {channel!r})"
        )
