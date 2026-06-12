"""pxi_hal — Hardware Abstraction Layer + TestBench for a PXI test bench.

Importing this package never imports any NI driver. NI packages
(nidaqmx / nifgen / pyvisa) are imported lazily, inside the real backend
adapters, only when a card is configured with ``backend: real`` and opened.
This keeps the simulated stack runnable on a machine with no NI software.
"""

from pxi_hal.capabilities.resource import Resource

__all__ = ["Resource"]
__version__ = "0.1.0"
