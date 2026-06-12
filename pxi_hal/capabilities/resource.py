"""Resource lifecycle abstraction.

Every capability is a :class:`Resource` — something that must be brought online
before use and torn down afterward. This single abstraction generalizes the three
distinct NI lifecycle paradigms used across the bench:

- **NI-DAQmx** *tasks*      (PXI-6509, 6537, 6323, 6739)
- **NI-FGEN** *sessions*    (PXI-5412)
- **NI-VISA** *resources*   (PXI-8431)

The TestBench manager owns every resource: it ``open()``\\ s them all at
``start()`` and ``close()``\\ s them all at ``stop()``. Subclasses implement the
private ``_open()`` / ``_close()`` hooks; the public ``open()`` / ``close()`` add
idempotency and safe-teardown guarantees so callers never double-open a task or
leak a session.
"""

from __future__ import annotations

from abc import ABC, abstractmethod


class Resource(ABC):
    """Base class for anything with an open/close hardware lifecycle.

    Subclasses implement :meth:`_open` and :meth:`_close`. Callers use
    :meth:`open` / :meth:`close` (idempotent) or the context-manager form, which
    guarantees ``close`` runs even if the ``with`` body raises.
    """

    def __init__(self) -> None:
        self._is_open = False

    @property
    def is_open(self) -> bool:
        """Whether the underlying resource is currently open."""
        return self._is_open

    def open(self) -> None:
        """Bring the resource online. Idempotent — a second call is a no-op."""
        if self._is_open:
            return
        self._open()
        self._is_open = True

    def close(self) -> None:
        """Tear the resource down. Idempotent, and clears state even if the
        driver-level close raises, so a failed close cannot wedge the bench."""
        if not self._is_open:
            return
        try:
            self._close()
        finally:
            self._is_open = False

    def _require_open(self) -> None:
        """Guard for capability operations: raise if the resource isn't open.

        Lets backends fail loudly on use-before-``start()`` instead of silently
        misbehaving — the same mistake would raise on real hardware too."""
        if not self._is_open:
            raise RuntimeError(
                f"{type(self).__name__} is not open; start the TestBench first"
            )

    @abstractmethod
    def _open(self) -> None:
        """Acquire the driver task/session/resource. Implemented by subclasses."""

    @abstractmethod
    def _close(self) -> None:
        """Release the driver task/session/resource. Implemented by subclasses."""

    def __enter__(self) -> "Resource":
        self.open()
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        self.close()
        return False  # never suppress exceptions from the with-body
