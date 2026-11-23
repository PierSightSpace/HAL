"""Invariant: importing pxi_hal (and the real backend package) must NOT import any
NI driver. This keeps the simulated stack runnable on a machine with no NI
software. Real drivers are imported lazily, inside adapter _open() methods only.
"""

from __future__ import annotations

import sys

_NI_MODULES = ("nidaqmx", "nifgen", "pyvisa")


def test_importing_pxi_hal_pulls_in_no_ni_driver():
    # Drop any NI modules a prior test may have imported, then import fresh.
    for name in list(sys.modules):
        if name.split(".")[0] in _NI_MODULES:
            del sys.modules[name]

    import pxi_hal  # noqa: F401
    import pxi_hal.backends.real  # noqa: F401  (must be safe even with no NI sw)
    import pxi_hal.bridge.cli  # noqa: F401  (bridge service: protocol/core/server)
    import pxi_hal.bridge.latency  # noqa: F401

    leaked = [m for m in _NI_MODULES if m in sys.modules]
    assert not leaked, f"NI driver(s) imported at import time: {leaked}"
