"""pxi_hal — Hardware Abstraction Layer + TestBench for a PXI test bench.

Importing this package never imports any NI driver. NI packages
(nidaqmx / nifgen / pyvisa) are imported lazily, inside the real backend
adapters, only when a card is configured with ``backend: real`` and opened.
This keeps the simulated stack runnable on a machine with no NI software.
"""

from pxi_hal.capabilities.analog_input import AnalogInput
from pxi_hal.capabilities.analog_output import AnalogOutput
from pxi_hal.capabilities.counter import Counter, Edge
from pxi_hal.capabilities.digital_io import DigitalIO, Direction
from pxi_hal.capabilities.digital_pattern import DigitalPattern
from pxi_hal.capabilities.digital_watch import DigitalWatch, WatchChange
from pxi_hal.capabilities.resource import Resource
from pxi_hal.capabilities.scaling import Limits, Scale
from pxi_hal.capabilities.serial_bus import SerialBus, SerialMode
from pxi_hal.capabilities.waveform_generator import Waveform, WaveformGenerator
from pxi_hal.config import BenchConfig, CardSpec, SignalSpec, load_config
from pxi_hal.testbench import TestBench

__all__ = [
    "Resource",
    "TestBench",
    "load_config",
    "BenchConfig",
    "CardSpec",
    "SignalSpec",
    # capabilities
    "DigitalIO",
    "Direction",
    "DigitalPattern",
    "DigitalWatch",
    "WatchChange",
    "AnalogInput",
    "AnalogOutput",
    "Counter",
    "Edge",
    "WaveformGenerator",
    "Waveform",
    "SerialBus",
    "SerialMode",
    "Scale",
    "Limits",
]
__version__ = "0.3.0"
