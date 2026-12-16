"""Unit tests for Sentinel-2 / weather fetchers and Bio-Satellite Fusion Engine."""

from __future__ import annotations

from aura.core.config import load_network_config
from aura.core.models import StressKind
from aura.satellite.fusion import BioSatelliteFusionEngine
from aura.satellite.weather_fetcher import compute_vpd_kpa
from aura.simulation.bio_signals import simulate_network


def test_vpd_calculation_is_physically_valid() -> None:
    # At 20C, 50% RH: es ~ 2.338 kPa -> VPD ~ 1.169 kPa
    vpd = compute_vpd_kpa(20.0, 50.0)
    assert 1.1 < vpd < 1.25
    assert compute_vpd_kpa(20.0, 100.0) == 0.0


def test_fusion_engine_detects_pre_visual_divergence() -> None:
    cfg = load_network_config("config/default_network.yaml")
    cfg.duration_seconds = 80.0
    streams = simulate_network(cfg)

    engine = BioSatelliteFusionEngine(cfg)
    fused = engine.fuse_streams(streams, window_seconds=10.0)
    assert len(fused) == 4 * 8  # 4 nodes * 8 windows

    late_pathogen = [
        f for f in fused if f.node_id == "AURA-NODE-02" and f.elapsed_sec >= 60.0
    ]
    assert late_pathogen
    last_frame = late_pathogen[-1]
    assert last_frame.predicted_regime == StressKind.PATHOGEN
    # NDVI remains relatively high (optical lag) while early warning score spikes
    assert last_frame.ndvi > 0.65
    assert last_frame.early_warning_score > 0.40
    assert last_frame.bio_satellite_divergence > 0.35

    healthy_late = [
        f for f in fused if f.node_id == "AURA-NODE-03" and f.elapsed_sec >= 60.0
    ]
    assert last_frame.early_warning_score > healthy_late[-1].early_warning_score + 0.20
