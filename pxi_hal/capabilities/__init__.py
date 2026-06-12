"""Capability interfaces — the hardware-independent contract.

Code above the backend layer (TestBench, DUT API, tests) depends only on these
abstract capabilities, never on a concrete card or driver.
"""

from pxi_hal.capabilities.resource import Resource

__all__ = ["Resource"]
