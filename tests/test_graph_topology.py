"""Unit tests for spatial & mycorrhizal graph topology and contagion propagation."""

from __future__ import annotations

from aura.core.config import load_network_config
from aura.core.models import StressKind
from aura.graph.propagation import compute_contagion_risk, get_stressed_subgraph
from aura.graph.topology import SpatialBioGraph, haversine_meters
from aura.satellite.fusion import BioSatelliteFusionEngine
from aura.simulation.bio_signals import simulate_network


def test_haversine_and_graph_construction() -> None:
    cfg = load_network_config("config/default_network.yaml")
    graph = SpatialBioGraph.from_network_config(cfg)

    assert len(graph.nodes) == 4
    # 3 mycorrhizal links + spatial proximity links between remaining pairs
    myco_edges = [e for e in graph.edges if e.kind == "mycorrhizal"]
    assert len(myco_edges) == 3
    assert any(n.is_mother_tree for n in graph.nodes.values())
    assert all(n.in_satellite_bbox for n in graph.nodes.values())

    d = haversine_meters(47.8021, -123.8842, 47.8035, -123.8819)
    assert 150.0 < d < 350.0


def test_contagion_propagation_and_stressed_subgraph() -> None:
    cfg = load_network_config("config/default_network.yaml")
    cfg.duration_seconds = 80.0
    streams = simulate_network(cfg)
    fused = BioSatelliteFusionEngine(cfg).fuse_streams(streams, window_seconds=10.0)

    latest = {f.node_id: f for f in fused}
    graph = SpatialBioGraph.from_network_config(cfg)
    graph.update_from_telemetry(latest)

    report = compute_contagion_risk(graph, stress_threshold=0.35)
    assert len(report.active_vectors) >= 1
    assert 0.0 <= report.network_resilience_index <= 1.0
    # AURA-NODE-03 (healthy) receives mycorrhizal contagion from AURA-NODE-01 (drought)
    assert graph.nodes["AURA-NODE-03"].contagion_risk > 0.05

    stressed_nodes, stressed_edges = get_stressed_subgraph(graph, ews_threshold=0.35)
    assert len(stressed_nodes) >= 2
    assert len(stressed_edges) >= 1
    assert any(n.predicted_stress != StressKind.HEALTHY for n in stressed_nodes)
