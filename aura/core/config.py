"""YAML configuration loader for AURA networks."""

from __future__ import annotations

from pathlib import Path
import yaml

from aura.core.models import NetworkConfig


def load_network_config(path: str | Path) -> NetworkConfig:
    """Load and validate an AURA network configuration from a YAML file."""
    config_path = Path(path)
    if not config_path.exists():
        raise FileNotFoundError(f"Network config not found: {config_path}")
    with config_path.open("r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh)
    return NetworkConfig.model_validate(raw)
