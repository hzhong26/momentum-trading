"""Load a YAML config and reject settings that break the plan's rules."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = PROJECT_ROOT / "config"

VALID_PERIODS = {"dev", "final"}
VALID_FREQUENCIES = {"daily", "monthly"}
VALID_MEMBERSHIP = {"historical", "today"}


class ConfigError(ValueError):
    """Raised when a config file breaks one of the plan's rules."""


def load_config(path: str | Path = CONFIG_DIR / "baseline.yaml") -> dict[str, Any]:
    """Read a config file and check it before anything uses it."""
    with open(path, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    validate(cfg)
    return cfg


def validate(cfg: dict[str, Any]) -> None:
    if cfg.get("period") not in VALID_PERIODS:
        raise ConfigError(f"period must be one of {sorted(VALID_PERIODS)}, got {cfg.get('period')!r}")

    d = cfg["dates"]
    order = ["download_start", "dev_start", "tuning_train_end", "dev_end", "final_start", "final_end"]
    for earlier, later in zip(order, order[1:]):
        if not d[earlier] < d[later]:
            raise ConfigError(f"dates.{earlier} ({d[earlier]}) must be before dates.{later} ({d[later]})")

    if cfg["universe"]["membership"] not in VALID_MEMBERSHIP:
        raise ConfigError(f"universe.membership must be one of {sorted(VALID_MEMBERSHIP)}")

    for name in ("strategy_a", "strategy_b"):
        freq = cfg[name]["check_frequency"]
        if freq not in VALID_FREQUENCIES:
            raise ConfigError(f"{name}.check_frequency must be one of {sorted(VALID_FREQUENCIES)}, got {freq!r}")

    a = cfg["strategy_a"]
    if not a["short_window"] < a["long_window"]:
        raise ConfigError("strategy_a.short_window must be shorter than long_window")

    b = cfg["strategy_b"]
    if not b["skip_days"] < b["lookback_days"]:
        raise ConfigError("strategy_b.skip_days must be smaller than lookback_days")
    if not 0 < b["entry_pct"] <= b["exit_pct"] < 0.5:
        raise ConfigError("strategy_b needs 0 < entry_pct <= exit_pct < 0.5 (exit band can't be narrower than entry)")

    if cfg["execution"]["trade_lag_days"] < 1:
        raise ConfigError("execution.trade_lag_days must be at least 1: trading on the signal's own close is look-ahead")

    if cfg["costs"]["scenario"] not in cfg["costs"]["scenarios"]:
        raise ConfigError(f"costs.scenario {cfg['costs']['scenario']!r} is not defined in costs.scenarios")


def period_range(cfg: dict[str, Any]) -> tuple[date, date]:
    """Start and end dates of the results period this config is allowed to produce.

    This is the period guard: a 'dev' config can never produce results after dev_end.
    """
    d = cfg["dates"]
    if cfg["period"] == "dev":
        return d["dev_start"], d["dev_end"]
    return d["final_start"], d["final_end"]
