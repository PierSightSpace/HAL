"""TestBench — owns the lifecycle of the whole bench.

``start()`` builds a backend per card, then builds and opens the capability for
every logical signal, in config order. ``stop()`` closes everything in reverse
order and is tolerant of individual close failures (one wedged resource cannot
block the rest from shutting down). ``bench["LOGICAL_NAME"]`` returns the
capability bound to that signal.

Use as a context manager to guarantee shutdown even if a test body raises:

    with TestBench("config/bench_example.yaml") as bench:
        bench["DUT_RESET"].set_high()
"""

from __future__ import annotations

from pathlib import Path

from pxi_hal.capabilities.resource import Resource
from pxi_hal.config import BenchConfig, load_config
from pxi_hal.errors import UnknownSignalError
from pxi_hal.factory import get_backend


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
        try:
            for sig_name, sig in self._config.signals.items():
                resource = backends[sig.card].build(
                    sig.capability, sig.channel, **sig.options
                )
                resources[sig_name] = resource
                resource.open()
                opened.append(resource)
        except Exception:
            for resource in reversed(opened):
                try:
                    resource.close()
                except Exception:
                    pass  # rollback is best-effort; don't mask the original error
            raise

        self._resources = resources
        self._started = True

    def stop(self) -> None:
        """Tear the whole bench down in reverse order. Tolerant of individual
        close failures. Idempotent."""
        for resource in reversed(list(self._resources.values())):
            try:
                resource.close()
            except Exception:
                pass  # one resource failing to close must not block the others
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
        return logical_name in self._resources

    def __enter__(self) -> "TestBench":
        self.start()
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        self.stop()
        return False
