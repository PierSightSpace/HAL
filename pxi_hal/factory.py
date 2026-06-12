"""Backend factory — selects a backend per card from config.

The ``real`` backend is imported lazily so that selecting ``simulated`` (the
development default) never imports the real backend module or any NI driver.
"""

from __future__ import annotations

from pxi_hal.backends.base import CapabilityBackend
from pxi_hal.config import CardSpec
from pxi_hal.errors import ConfigError


def get_backend(card: CardSpec) -> CapabilityBackend:
    """Construct the backend for one card, honoring ``card.backend``."""
    if card.backend == "simulated":
        from pxi_hal.backends.simulated.backend import SimulatedBackend

        return SimulatedBackend(card)
    if card.backend == "real":
        from pxi_hal.backends.real.backend import RealBackend

        return RealBackend(card)
    raise ConfigError(f"card '{card.name}': unknown backend {card.backend!r}")
