"""Fixtures for DUT-layer tests."""

from __future__ import annotations

import pytest

from dut.example_dut import ExampleDUT


@pytest.fixture
def dut(bench):
    """An ExampleDUT on the started simulated bench (`bench` from tests/conftest.py)."""
    return ExampleDUT(bench)
