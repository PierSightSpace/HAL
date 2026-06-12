"""Backend protocol.

A *backend* knows how to construct capability resources for one card. Both the
simulated and real backends implement :class:`CapabilityBackend`. The factory
(see :mod:`pxi_hal.factory`) picks one backend per card from config
(``backend: simulated | real``) and asks it to ``build`` the capability bound to
each logical signal.

The ``build`` signature is intentionally generic (``capability`` name +
``channel`` string + free-form ``options``) so the same protocol serves every
capability and every card without the base layer knowing card-specific details.
Config parsing (T1.3) and the factory (T1.4) refine how these arguments are
populated; the protocol itself stays stable.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from pxi_hal.capabilities.resource import Resource


class UnknownCapabilityError(KeyError):
    """Raised when a backend is asked to build a capability it does not provide."""


class CapabilityBackend(ABC):
    """Constructs capability resources for a single card.

    Concrete backends (simulated / real) implement :meth:`build`, returning a
    :class:`~pxi_hal.capabilities.resource.Resource` that satisfies the requested
    capability interface. Backends do not open the resource — the TestBench
    manager owns the open/close lifecycle.
    """

    #: Stable identifier for this backend, e.g. ``"simulated"`` or ``"real"``.
    name: str

    @abstractmethod
    def build(self, capability: str, channel: str, **options: Any) -> Resource:
        """Construct (but do not open) the capability for ``channel``.

        Args:
            capability: capability name, e.g. ``"DigitalIO"``, ``"AnalogInput"``.
            channel: card-relative channel string, e.g. ``"port0/line3"``, ``"ai0"``.
            **options: capability-specific settings (scaling, limits, baud, ...).

        Raises:
            UnknownCapabilityError: if this backend does not provide ``capability``.
        """
