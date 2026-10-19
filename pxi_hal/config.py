"""Two-tier bench configuration: a ``cards`` inventory and a ``signals`` map.

```yaml
cards:                       # what hardware exists and how to reach it
  PXI6509:
    backend: simulated       # simulated | real
    resource: PXI1Slot2      # NI resource name (required when backend: real)

signals:                     # logical name -> physical channel + metadata
  DUT_RESET:
    card: PXI6509
    capability: DigitalIO
    channel: port0/line3
    direction: output        # everything past card/capability/channel -> options
```

Validation fails loudly with a message that names the offending card/signal, so a
wiring or typo error surfaces at ``start()`` rather than as a confusing failure
deep in a test.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from pxi_hal.errors import ConfigError

_VALID_BACKENDS = ("simulated", "real")
_SIGNAL_REQUIRED = ("card", "capability", "channel")

# One repo, many chassis: each physical controller sets this env var to the path
# of *its own* config/chassis/<name>.yaml (different slot/resource names per
# chassis), so the same checkout and the same code run unmodified everywhere —
# only the active env var differs per machine.
BENCH_CONFIG_ENV = "PXI_HAL_BENCH_CONFIG"


@dataclass(frozen=True)
class CardSpec:
    name: str
    backend: str
    resource: str | None = None


@dataclass(frozen=True)
class SignalSpec:
    name: str
    card: str
    capability: str
    channel: str
    options: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class BenchConfig:
    cards: dict[str, CardSpec]
    signals: dict[str, SignalSpec]


def load_config(path: str | Path) -> BenchConfig:
    """Load and validate a bench config from a YAML file."""
    path = Path(path)
    if not path.is_file():
        raise ConfigError(f"config file not found: {path}")
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ConfigError(f"invalid YAML in {path}: {exc}") from exc
    return parse_config(raw, source=str(path))


def load_config_from_env(env_var: str = BENCH_CONFIG_ENV) -> BenchConfig:
    """Load the active chassis's bench config from an env var holding its path.

    This is the per-machine selector: each of the N controllers sharing this repo
    sets ``env_var`` (default ``PXI_HAL_BENCH_CONFIG``) to its own
    ``config/chassis/<name>.yaml`` — e.g. in PowerShell,
    ``$env:PXI_HAL_BENCH_CONFIG = "config/chassis/lab-a.yaml"``. No code or
    tracked file needs to change to add, move, or reconfigure a chassis.
    """
    path = os.environ.get(env_var)
    if not path:
        raise ConfigError(
            f"{env_var} is not set; point it at this machine's chassis config, "
            f"e.g. config/chassis/<name>.yaml (see config/chassis/README.md)"
        )
    return load_config(path)


def parse_config(raw: Any, source: str = "<dict>") -> BenchConfig:
    """Validate an already-parsed config mapping. Separated from file loading so
    it can be unit-tested with plain dicts."""
    if not isinstance(raw, dict):
        raise ConfigError(
            f"{source}: top level must be a mapping with 'cards' and 'signals'"
        )
    if "cards" not in raw:
        raise ConfigError(f"{source}: missing required 'cards' section")
    if "signals" not in raw:
        raise ConfigError(f"{source}: missing required 'signals' section")

    cards = _parse_cards(raw["cards"], source)
    signals = _parse_signals(raw["signals"], cards, source)
    return BenchConfig(cards=cards, signals=signals)


def _parse_cards(raw_cards: Any, source: str) -> dict[str, CardSpec]:
    if not isinstance(raw_cards, dict) or not raw_cards:
        raise ConfigError(
            f"{source}: 'cards' must be a non-empty mapping of card name -> spec"
        )
    cards: dict[str, CardSpec] = {}
    for name, spec in raw_cards.items():
        if not isinstance(spec, dict):
            raise ConfigError(f"{source}: card '{name}' must be a mapping")
        backend = spec.get("backend")
        if backend not in _VALID_BACKENDS:
            raise ConfigError(
                f"{source}: card '{name}' has invalid backend {backend!r}; "
                f"expected one of {_VALID_BACKENDS}"
            )
        resource = spec.get("resource")
        if backend == "real" and not resource:
            raise ConfigError(
                f"{source}: card '{name}' uses backend 'real' but has no "
                f"'resource' (e.g. 'PXI1Slot2')"
            )
        if resource is not None and not isinstance(resource, str):
            raise ConfigError(
                f"{source}: card '{name}' has invalid resource {resource!r}; "
                f"expected a string (e.g. 'PXI1Slot2')"
            )
        cards[name] = CardSpec(name=name, backend=backend, resource=resource)
    return cards


def _parse_signals(
    raw_signals: Any, cards: dict[str, CardSpec], source: str
) -> dict[str, SignalSpec]:
    if not isinstance(raw_signals, dict) or not raw_signals:
        raise ConfigError(
            f"{source}: 'signals' must be a non-empty mapping of signal name -> spec"
        )
    signals: dict[str, SignalSpec] = {}
    bindings: dict[tuple[str, str], str] = {}  # (card, channel) -> signal name
    for name, spec in raw_signals.items():
        if not isinstance(spec, dict):
            raise ConfigError(f"{source}: signal '{name}' must be a mapping")
        for required in _SIGNAL_REQUIRED:
            if required not in spec:
                raise ConfigError(
                    f"{source}: signal '{name}' missing required field '{required}'"
                )
        card = spec["card"]
        if card not in cards:
            raise ConfigError(
                f"{source}: signal '{name}' references unknown card '{card}'"
            )

        capability = spec["capability"]
        if not isinstance(capability, str) or not capability.strip():
            raise ConfigError(
                f"{source}: signal '{name}' has invalid capability {capability!r}; "
                f"expected a non-empty string"
            )
        channel = spec["channel"]
        if not isinstance(channel, str) or not channel.strip():
            raise ConfigError(
                f"{source}: signal '{name}' has invalid channel {channel!r}; "
                f"expected a non-empty string (e.g. 'port0/line3', 'ai0')"
            )

        binding = (card, channel)
        if binding in bindings:
            raise ConfigError(
                f"{source}: signals '{bindings[binding]}' and '{name}' both map to "
                f"{card} channel '{channel}'; each physical channel may back only "
                f"one logical signal"
            )
        bindings[binding] = name

        options = {k: v for k, v in spec.items() if k not in _SIGNAL_REQUIRED}
        signals[name] = SignalSpec(
            name=name, card=card, capability=capability, channel=channel, options=options
        )
    return signals
