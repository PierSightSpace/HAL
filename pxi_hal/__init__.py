"""pxi_hal — Hardware Abstraction Layer + TestBench for a PXI test bench.

Importing this package never imports any NI driver. NI packages
(nidaqmx / nifgen / pyvisa) are imported lazily, inside the real backend
adapters, only when a card is configured with ``backend: real`` and opened.
This keeps the simulated stack runnable on a machine with no NI software.
"""

from pxi_hal.capabilities.digital_io import DigitalIO, Direction
from pxi_hal.capabilities.resource import Resource
from pxi_hal.config import BenchConfig, CardSpec, SignalSpec, load_config
from pxi_hal.testbench import TestBench

__all__ = [
    "Resource",
    "DigitalIO",
    "Direction",
    "TestBench",
    "load_config",
    "BenchConfig",
    "CardSpec",
    "SignalSpec",
]
__version__ = "0.1.0"
