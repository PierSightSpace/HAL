"""DUT base class — binds a started TestBench and offers a few reusable helpers.

Deliberately thin. The point is to give your product API a place to live and a
couple of common building blocks; the product-level methods themselves belong in
your subclass (see example_dut.ExampleDUT).

IMPORTANT — DUT methods must call ONLY the capability *interface* (set_high/
set_low/set_state/read/write/generate_*/stop/query/in_limits/limits/...). They must
NOT call the simulator's test-only helpers (set_next_read, set_next_response,
assert_sequence, assert_wrote, .last, .writes, .history). Those exist only on the
simulated backend — calling them from DUT code AttributeErrors on real hardware.
Scripting and assertions belong in tests, not in the DUT layer.
"""

from __future__ import annotations

import time

from pxi_hal.testbench import TestBench


class DUTError(Exception):
    """Base class for DUT-level faults (device/measurement conditions).

    Distinct from AssertionError (a test failure): a DUTError means the *device*
    did something out of spec, which production code may legitimately catch."""


class DUT:
    def __init__(self, bench: TestBench) -> None:
        #: The started TestBench this DUT drives.
        self.bench = bench

    def __getitem__(self, signal_name: str):
        """Shorthand for self.bench[signal_name] — the capability for a signal."""
        return self.bench[signal_name]

    def pulse(self, signal_name: str, *, active_high: bool = True,
              settle: float | None = None) -> None:
        """Pulse a digital line: drive to its active level, then back.

        active_high=True  -> high then low (positive pulse).
        active_high=False -> low then high (active-low, e.g. a reset line).

        ``settle`` (seconds) holds the active level before releasing. Leave it
        None in sim (instant); on real hardware set it to at least the DUT's
        minimum pulse width, or a zero-width pulse may be filtered/ignored.
        """
        line = self.bench[signal_name]
        line.set_state(active_high)
        if settle:
            time.sleep(settle)
        line.set_state(not active_high)
