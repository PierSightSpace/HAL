"""Backends — concrete implementations of the capability interfaces.

Two backends exist:

- :mod:`pxi_hal.backends.simulated` — pure-Python, scriptable; no NI software.
- :mod:`pxi_hal.backends.real` — thin adapters over NI-DAQmx / NI-FGEN / NI-VISA.

The factory selects one per card from config. The simulated package is always
importable; the real package lazy-imports its drivers so this import is safe on a
machine without NI software.
"""

from pxi_hal.backends.base import CapabilityBackend

__all__ = ["CapabilityBackend"]
