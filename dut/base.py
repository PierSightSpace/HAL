"""DUT base class — binds a started TestBench and offers a few reusable helpers.

Deliberately thin. The point is to give your product API a place to live and a
couple of common building blocks; the product-level methods themselves belong in
your subclass (see example_dut.ExampleDUT).
"""

from __future__ import annotations

from pxi_hal.testbench import TestBench


class DUT:
    def __init__(self, bench: TestBench) -> None:
        #: The started TestBench this DUT drives.
        self.bench = bench

    def __getitem__(self, signal_name: str):
        """Shorthand for self.bench[signal_name] — the capability for a signal."""
        return self.bench[signal_name]

    def pulse(self, signal_name: str, *, active_high: bool = True) -> None:
        """Pulse a digital line: drive to its active level, then back.

        active_high=True  -> high then low (positive pulse).
        active_high=False -> low then high (active-low, e.g. a reset line).
        """
        line = self.bench[signal_name]
        line.set_state(active_high)
        line.set_state(not active_high)
