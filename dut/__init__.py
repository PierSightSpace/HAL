"""DUT layer — product-level device APIs built on top of the HAL/TestBench.

This is *your* layer: subclass `DUT` and add methods that speak your product's
language (power_on, assert_reset, read_sensor, ...), each delegating to logical
signals via `self[name]`. Wiring lives in bench config, not here, so a wiring
change never touches your DUT code or tests.

`example_dut.ExampleDUT` is a template to copy/replace, not production code.
"""

from dut.base import DUT

__all__ = ["DUT"]
