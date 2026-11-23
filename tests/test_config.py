"""T1.3 verification — config loading and validation."""

from __future__ import annotations

import pytest
import yaml

from pxi_hal.config import BenchConfig, load_config, load_config_from_env, parse_config
from pxi_hal.errors import ConfigError

VALID = {
    "cards": {"PXI6509": {"backend": "simulated", "resource": "PXI1Slot2"}},
    "signals": {
        "DUT_RESET": {
            "card": "PXI6509",
            "capability": "DigitalIO",
            "channel": "port0/line3",
            "direction": "output",
            "safe": "low",
        }
    },
}


def test_parse_valid_config():
    cfg = parse_config(VALID)
    assert isinstance(cfg, BenchConfig)
    assert cfg.cards["PXI6509"].backend == "simulated"
    sig = cfg.signals["DUT_RESET"]
    assert sig.card == "PXI6509"
    assert sig.capability == "DigitalIO"
    assert sig.channel == "port0/line3"
    assert sig.options == {"direction": "output", "safe": "low"}  # extras land in options


def test_top_level_must_be_mapping():
    with pytest.raises(ConfigError, match="top level"):
        parse_config(["not", "a", "mapping"])


def test_missing_cards_section():
    with pytest.raises(ConfigError, match="cards"):
        parse_config({"signals": {}})


def test_missing_signals_section():
    with pytest.raises(ConfigError, match="signals"):
        parse_config({"cards": {"C": {"backend": "simulated"}}})


def test_invalid_backend():
    bad = {
        "cards": {"C": {"backend": "pretend"}},
        "signals": {"X": {"card": "C", "capability": "DigitalIO", "channel": "p"}},
    }
    with pytest.raises(ConfigError, match="backend"):
        parse_config(bad)


def test_real_backend_requires_resource():
    bad = {
        "cards": {"C": {"backend": "real"}},
        "signals": {"X": {"card": "C", "capability": "DigitalIO", "channel": "p"}},
    }
    with pytest.raises(ConfigError, match="resource"):
        parse_config(bad)


def test_signal_references_unknown_card():
    bad = {
        "cards": {"C": {"backend": "simulated"}},
        "signals": {"X": {"card": "NOPE", "capability": "DigitalIO", "channel": "p"}},
    }
    with pytest.raises(ConfigError, match="unknown card"):
        parse_config(bad)


def test_signal_missing_required_field():
    bad = {
        "cards": {"C": {"backend": "simulated"}},
        "signals": {"X": {"card": "C", "channel": "p"}},  # no capability
    }
    with pytest.raises(ConfigError, match="capability"):
        parse_config(bad)


def test_load_config_from_file(tmp_path):
    p = tmp_path / "bench.yaml"
    p.write_text(yaml.safe_dump(VALID), encoding="utf-8")
    cfg = load_config(p)
    assert "DUT_RESET" in cfg.signals


def test_load_config_missing_file(tmp_path):
    with pytest.raises(ConfigError, match="not found"):
        load_config(tmp_path / "does_not_exist.yaml")


def test_example_config_is_valid():
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    cfg = load_config(root / "config" / "bench_example.yaml")
    assert "DUT_RESET" in cfg.signals
    assert "STATUS_LED" in cfg.signals


def test_load_config_from_env_missing_var_raises(monkeypatch):
    monkeypatch.delenv("PXI_HAL_BENCH_CONFIG", raising=False)
    with pytest.raises(ConfigError, match="PXI_HAL_BENCH_CONFIG"):
        load_config_from_env()


def test_load_config_from_env_reads_path(monkeypatch, tmp_path):
    cfg_file = tmp_path / "chassis.yaml"
    cfg_file.write_text(yaml.safe_dump(VALID), encoding="utf-8")
    monkeypatch.setenv("PXI_HAL_BENCH_CONFIG", str(cfg_file))
    cfg = load_config_from_env()
    assert "DUT_RESET" in cfg.signals


def test_load_config_from_env_custom_var_name(monkeypatch, tmp_path):
    cfg_file = tmp_path / "chassis.yaml"
    cfg_file.write_text(yaml.safe_dump(VALID), encoding="utf-8")
    monkeypatch.delenv("PXI_HAL_BENCH_CONFIG", raising=False)
    monkeypatch.setenv("MY_CHASSIS_CONFIG", str(cfg_file))
    cfg = load_config_from_env("MY_CHASSIS_CONFIG")
    assert "DUT_RESET" in cfg.signals
