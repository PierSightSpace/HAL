"""TestBench — owns the lifecycle of the whole bench.

``start()`` builds a backend per card, then builds and opens the capability for
every logical signal, in config order. ``stop()`` closes everything in reverse
order and is tolerant of individual close failures (one wedged resource cannot
block the rest from shutting down). ``bench["LOGICAL_NAME"]`` returns the
capability bound to that signal.

Use as a context manager to guarantee shutdown even if a test body raises:

    with TestBench("config/bench_example.yaml") as bench:
        bench["DUT_RESET"].set_high()

On a real controller, build from the active chassis's config instead of a fixed
path — see ``config/chassis/README.md`` for the one env var that selects it per
machine, with no code change required:

    from pxi_hal.config import load_config_from_env
    with TestBench(load_config_from_env()) as bench:
        bench["DUT_RESET"].set_high()
"""

from __future__ import annotations

import logging
from pathlib import Path

from pxi_hal.capabilities.resource import Resource
from pxi_hal.config import BenchConfig, load_config
from pxi_hal.errors import UnknownSignalError
from pxi_hal.factory import get_backend

_log = logging.getLogger(__name__)


class TestBench:
    # Not a pytest test class despite the "Test" prefix — stop collection warnings.
    __test__ = False

    def __init__(self, config: str | Path | BenchConfig) -> None:
        self._config = config if isinstance(config, BenchConfig) else load_config(config)
        self._resources: dict[str, Resource] = {}
        self._started = False

    @property
    def started(self) -> bool:
        return self._started

    def start(self) -> None:
        """Bring the whole bench online. Idempotent. If any resource fails to
        build or open, everything already opened is rolled back so a partial
        start never leaks open driver handles."""
        if self._started:
            return

        backends = {name: get_backend(card) for name, card in self._config.cards.items()}
        opened: list[Resource] = []
        resources: dict[str, Resource] = {}
        current: str | None = None
        try:
            for sig_name, sig in self._config.signals.items():
                current = sig_name
                resource = backends[sig.card].build(
                    sig.capability, sig.channel, **sig.options
                )
                resources[sig_name] = resource
                resource.open()
                opened.append(resource)
        except Exception as exc:
            for resource in reversed(opened):
                try:
                    resource.close()
                except Exception:
                    pass  # rollback is best-effort; don't mask the original error
            # Stamp the offending signal onto the error while preserving its
            # type, so any bring-up failure (unknown capability, bad direction,
            # unknown option) tells the user exactly which signal to look at.
            sig = self._config.signals[current]
            exc.add_note(
                f"while bringing up signal {current!r} "
                f"(capability={sig.capability!r}, channel={sig.channel!r})"
            )
            raise

        self._resources = resources
        self._started = True

    def stop(self) -> None:
        """Tear the whole bench down in reverse order. Tolerant of individual
        close failures. Idempotent."""
        for name, resource in reversed(list(self._resources.items())):
            try:
                resource.close()
            except Exception:
                # One resource failing to close must not block the others — but
                # don't swallow it silently: a failed driver close may mean a
                # handle is still live, and the operator needs to know.
                _log.exception("error closing resource %r during TestBench.stop()", name)
        self._resources = {}
        self._started = False

    def __getitem__(self, logical_name: str) -> Resource:
        if not self._started:
            raise RuntimeError("TestBench not started; call start() first")
        try:
            return self._resources[logical_name]
        except KeyError:
            raise UnknownSignalError(logical_name) from None

    def __contains__(self, logical_name: str) -> bool:
        # Membership = "is this signal configured?" — answerable before start()
        # and stable across stop(). Indexing (__getitem__) is what requires the
        # bench to be started; membership and usability are deliberately distinct.
        return logical_name in self._config.signals

    def __enter__(self) -> "TestBench":
        self.start()
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        self.stop()
        return False
