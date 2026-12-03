"""DigitalWatch: change detection on static input lines (simulated backend; tests/hw for the card)."""

import pytest

from pxi_hal.backends.simulated.backend import SimulatedBackend
from pxi_hal.capabilities.digital_watch import parse_lines
from pxi_hal.errors import ConfigError


def test_lines_are_single_and_listed_once():
    assert parse_lines(" Port2/Line7 ,port5/line7") == ("port2/line7", "port5/line7")
    for bad in ("port2/line0:7", "port2", "port2/line7,port2/line7", ""):
        with pytest.raises(ConfigError):
            parse_lines(bad)


def test_a_change_reaches_every_listener_with_all_levels():
    watch = SimulatedBackend().build("DigitalWatch", "port2/line7,port5/line7", initial=0)
    seen = []
    watch.subscribe(seen.append)
    with watch:
        assert watch.levels() == {"port2/line7": 0, "port5/line7": 0}
        watch.inject({"port5/line7": 1})
        watch.inject({"port5/line7": 1})              # no change: nothing published
        watch.inject({"port2/line7": "high", "port5/line7": 0})
    assert [c.seq for c in seen] == [1, 2]
    assert seen[0].changed == {"port5/line7": 1}
    assert seen[1].changed == {"port2/line7": 1, "port5/line7": 0}
    assert seen[1].levels == {"port2/line7": 1, "port5/line7": 0}


def test_a_failing_listener_does_not_stop_the_watch():
    watch = SimulatedBackend().build("DigitalWatch", "port0/line0")
    seen = []
    watch.subscribe(lambda change: 1 / 0)
    watch.subscribe(seen.append)
    with watch:
        watch.inject({"port0/line0": 1})
    assert len(seen) == 1


def test_unknown_option_and_unwatched_line_are_refused():
    with pytest.raises(ConfigError):
        SimulatedBackend().build("DigitalWatch", "port0/line0", direction="input")
    watch = SimulatedBackend().build("DigitalWatch", "port0/line0")
    with watch, pytest.raises(ConfigError):
        watch.inject({"port0/line1": 1})
