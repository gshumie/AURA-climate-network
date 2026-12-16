"""Unit tests for plant electrophysiology & mycorrhizal signal simulation."""

from __future__ import annotations

import numpy as np

from aura.core.config import load_network_config
from aura.core.models import StressKind
from aura.simulation.bio_signals import simulate_network


def test_simulation_generates_expected_sample_counts_and_regimes() -> None:
    cfg = load_network_config("config/default_network.yaml")
    cfg.duration_seconds = 60.0
    streams = simulate_network(cfg)

    expected_samples = int(round(cfg.duration_seconds * cfg.sampling_rate_hz))
    assert set(streams.keys()) == {"AURA-NODE-01", "AURA-NODE-02", "AURA-NODE-03", "AURA-NODE-04"}

    for node_id, samples in streams.items():
        assert len(samples) == expected_samples, f"Unexpected count for {node_id}"

    # Healthy node remains healthy throughout
    healthy_regimes = {s.ground_truth_stress for s in streams["AURA-NODE-03"]}
    assert healthy_regimes == {StressKind.HEALTHY}

    # Pathogen node (onset 45s) transitions to PATHOGEN after onset
    pathogen_late = [s.ground_truth_stress for s in streams["AURA-NODE-02"] if s.elapsed_sec > 52.0]
    assert StressKind.PATHOGEN in pathogen_late


def test_drought_reduces_sap_flow_and_increases_impedance() -> None:
    cfg = load_network_config("config/default_network.yaml")
    cfg.duration_seconds = 70.0
    streams = simulate_network(cfg)

    drought_samples = streams["AURA-NODE-01"]
    early_sap = np.mean([s.sap_flow_cm_hr for s in drought_samples if s.elapsed_sec < 25.0])
    late_sap = np.mean([s.sap_flow_cm_hr for s in drought_samples if s.elapsed_sec > 50.0])
    assert late_sap < early_sap * 0.6

    early_imp = np.mean([s.rhizosphere_impedance_kohm for s in drought_samples if s.elapsed_sec < 25.0])
    late_imp = np.mean([s.rhizosphere_impedance_kohm for s in drought_samples if s.elapsed_sec > 50.0])
    assert late_imp > early_imp * 1.5


def test_mycorrhizal_coupling_propagates_to_linked_healthy_node() -> None:
    cfg = load_network_config("config/default_network.yaml")
    cfg.duration_seconds = 70.0
    streams = simulate_network(cfg)

    # AURA-NODE-01 (drought onset 30s) -> AURA-NODE-03 (healthy)
    node3_coupling = [abs(s.mycorrhizal_coupling_mv) for s in streams["AURA-NODE-03"] if s.elapsed_sec > 45.0]
    assert max(node3_coupling) > 0.5
