"""Shared pytest fixtures."""

from __future__ import annotations

from pathlib import Path

import pytest

from pxi_hal.testbench import TestBench

_REPO_ROOT = Path(__file__).resolve().parents[1]
_EXAMPLE_CONFIG = _REPO_ROOT / "config" / "bench_example.yaml"


@pytest.fixture
def bench():
    """A started TestBench from the example config (simulated), torn down after.

    Runs entirely on the simulated backend — no NI hardware or software needed.
    """
    tb = TestBench(_EXAMPLE_CONFIG)
    tb.start()
    try:
        yield tb
    finally:
        tb.stop()
