"""Shared exception hierarchy for pxi_hal.

All library errors derive from :class:`PxiHalError`, so callers can catch the
whole family with one ``except``.
"""

from __future__ import annotations


class PxiHalError(Exception):
    """Base class for all pxi_hal errors."""


class ConfigError(PxiHalError):
    """Bench configuration is missing, malformed, or internally inconsistent."""


class DirectionError(PxiHalError):
    """An operation is incompatible with a channel's configured direction."""


class UnknownSignalError(PxiHalError, KeyError):
    """A logical signal name was requested that is not defined in the config."""


class UnknownCapabilityError(PxiHalError, KeyError):
    """A backend was asked to build a capability it does not provide."""


class LimitError(PxiHalError, ValueError):
    """A value violates a configured safety limit (e.g. an analog output range).

    Subclasses ValueError too, so existing ``except ValueError`` handlers still
    catch it while ``except PxiHalError`` also works."""
