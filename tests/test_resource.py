"""T0.2 verification — the Resource lifecycle ABC."""

from __future__ import annotations

import pytest

from pxi_hal.capabilities.resource import Resource


class _Recorder(Resource):
    """Concrete Resource that records lifecycle calls, for testing the base."""

    def __init__(self, fail_on_close: bool = False) -> None:
        super().__init__()
        self.events: list[str] = []
        self._fail_on_close = fail_on_close

    def _open(self) -> None:
        self.events.append("open")

    def _close(self) -> None:
        self.events.append("close")
        if self._fail_on_close:
            raise RuntimeError("driver close failed")


def test_cannot_instantiate_abstract_resource():
    with pytest.raises(TypeError):
        Resource()  # type: ignore[abstract]


def test_open_close_state_transitions():
    r = _Recorder()
    assert r.is_open is False
    r.open()
    assert r.is_open is True
    r.close()
    assert r.is_open is False
    assert r.events == ["open", "close"]


def test_open_and_close_are_idempotent():
    r = _Recorder()
    r.open()
    r.open()  # no-op
    r.close()
    r.close()  # no-op
    assert r.events == ["open", "close"]


def test_context_manager_opens_and_closes():
    r = _Recorder()
    with r as handle:
        assert handle is r
        assert r.is_open is True
    assert r.is_open is False
    assert r.events == ["open", "close"]


def test_context_manager_closes_on_exception_and_does_not_suppress():
    r = _Recorder()
    with pytest.raises(ValueError):
        with r:
            assert r.is_open is True
            raise ValueError("body blew up")
    assert r.is_open is False
    assert r.events == ["open", "close"]


def test_close_clears_state_even_if_driver_close_raises():
    # A failing driver-level close must not leave the resource wedged "open".
    r = _Recorder(fail_on_close=True)
    r.open()
    with pytest.raises(RuntimeError):
        r.close()
    assert r.is_open is False
