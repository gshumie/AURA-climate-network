"""Typed spatial & mycorrhizal graph topology for AURA bio-nodes."""

from __future__ import annotations

import math
from typing import Literal
from pydantic import BaseModel, Field

from aura.core.models import (
    FusedTelemetryFrame,
    NetworkConfig,
    StressKind,
)
from aura.edge_ml.classifier import EdgePrediction


def haversine_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute great-circle distance in meters between two WGS84 coordinates."""
    r_earth = 6_371_000.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlam = math.radians(lon2 - lon1)
    a = (
        math.sin(dphi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2.0) ** 2
    )
    return 2.0 * r_earth * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))


def point_in_bbox(
    lat: float,
    lon: float,
    bbox: tuple[float, float, float, float],
) -> bool:
    """Check if (lon, lat) falls inside (min_lon, min_lat, max_lon, max_lat)."""
    min_lon, min_lat, max_lon, max_lat = bbox
    return (min_lon <= lon <= max_lon) and (min_lat <= lat <= max_lat)


class GraphNodeState(BaseModel):
    """Spatial graph node combining static biome metadata and live telemetry state."""

    node_id: str
    species: str
    biome: str
    latitude: float
    longitude: float
    elevation_m: float
    in_satellite_bbox: bool = True
    predicted_stress: StressKind = StressKind.HEALTHY
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    early_warning_score: float = Field(default=0.0, ge=0.0, le=1.0)
    bio_satellite_divergence: float = Field(default=0.0, ge=0.0, le=1.0)
    anomaly_score: float = Field(default=0.0, ge=0.0, le=1.0)
    is_ood_anomaly: bool = False
    contagion_risk: float = Field(default=0.0, ge=0.0, le=1.0)
    centrality_score: float = Field(default=0.0, ge=0.0, le=1.0)
    is_mother_tree: bool = False
    mean_bio_potential_mv: float = -130.0
    spike_rate_per_min: float = 0.0
    sap_flow_cm_hr: float = 18.0
    impedance_kohm: float = 42.0
    voc_ppb: float = 12.0
    ndvi: float = 0.78


class GraphEdge(BaseModel):
    """Typed edge connecting two bio-nodes (mycorrhizal hyphal link or spatial proximity)."""

    edge_id: str
    source: str
    target: str
    kind: Literal["mycorrhizal", "spatial_proximity"]
    length_m: float = Field(ge=0.0)
    conductivity: float = Field(ge=0.0, le=1.0)
    propagation_delay_sec: float = Field(default=0.0, ge=0.0)
    attenuation: float = Field(default=0.2, ge=0.0, le=1.0)


class SpatialBioGraph(BaseModel):
    """Ecosystem spatial graph with mycorrhizal links, proximity edges, and hub metrics."""

    network_name: str
    region_name: str
    biome: str
    satellite_bbox: tuple[float, float, float, float]
    nodes: dict[str, GraphNodeState]
    edges: list[GraphEdge]

    @classmethod
    def from_network_config(
        cls,
        config: NetworkConfig,
        proximity_threshold_m: float = 650.0,
    ) -> SpatialBioGraph:
        """Construct the spatial graph from `NetworkConfig` and compute hub centrality."""
        nodes: dict[str, GraphNodeState] = {}
        for n in config.nodes:
            nodes[n.node_id] = GraphNodeState(
                node_id=n.node_id,
                species=n.species,
                biome=config.region.biome,
                latitude=n.latitude,
                longitude=n.longitude,
                elevation_m=n.elevation_m,
                in_satellite_bbox=point_in_bbox(
                    n.latitude, n.longitude, config.region.bbox
                ),
                mean_bio_potential_mv=n.resting_potential_mv,
            )

        edges: list[GraphEdge] = []
        myco_pairs: set[tuple[str, str]] = set()

        for idx, link in enumerate(config.mycorrhizal_links):
            if link.source not in nodes or link.target not in nodes:
                continue
            s_node, t_node = nodes[link.source], nodes[link.target]
            dist_m = haversine_meters(
                s_node.latitude, s_node.longitude, t_node.latitude, t_node.longitude
            )
            # Attenuation increases gently with physical distance
            attenuation = min(0.85, 0.15 + (dist_m / 2000.0))
            edges.append(
                GraphEdge(
                    edge_id=f"myco-{idx + 1}",
                    source=link.source,
                    target=link.target,
                    kind="mycorrhizal",
                    length_m=round(dist_m, 2),
                    conductivity=round(link.coupling_strength, 4),
                    propagation_delay_sec=round(link.propagation_delay_sec, 2),
                    attenuation=round(attenuation, 4),
                )
            )
            myco_pairs.add((link.source, link.target))
            myco_pairs.add((link.target, link.source))

        # Add spatial proximity edges for nearby nodes not directly linked by mycorrhizae
        node_ids = sorted(nodes.keys())
        prox_idx = 0
        for i, src_id in enumerate(node_ids):
            for dst_id in node_ids[i + 1 :]:
                if (src_id, dst_id) in myco_pairs:
                    continue
                s_node, t_node = nodes[src_id], nodes[dst_id]
                dist_m = haversine_meters(
                    s_node.latitude, s_node.longitude, t_node.latitude, t_node.longitude
                )
                if dist_m <= proximity_threshold_m:
                    prox_idx += 1
                    cond = max(0.05, 0.25 * (1.0 - dist_m / proximity_threshold_m))
                    edges.append(
                        GraphEdge(
                            edge_id=f"prox-{prox_idx}",
                            source=src_id,
                            target=dst_id,
                            kind="spatial_proximity",
                            length_m=round(dist_m, 2),
                            conductivity=round(cond, 4),
                            propagation_delay_sec=round(dist_m / 40.0, 2),
                            attenuation=0.65,
                        )
                    )

        graph = cls(
            network_name=config.network_name,
            region_name=config.region.name,
            biome=config.region.biome,
            satellite_bbox=config.region.bbox,
            nodes=nodes,
            edges=edges,
        )
        graph.recompute_centrality()
        return graph

    def recompute_centrality(self) -> None:
        """Identify hub / 'mother tree' relay nodes via weighted mycorrhizal degree centrality."""
        if not self.nodes:
            return
        scores: dict[str, float] = {nid: 0.0 for nid in self.nodes}
        for edge in self.edges:
            weight = edge.conductivity * (1.2 if edge.kind == "mycorrhizal" else 0.4)
            if edge.source in scores:
                scores[edge.source] += weight
            if edge.target in scores:
                scores[edge.target] += weight

        max_score = max(scores.values()) if scores else 1.0
        norm = max(max_score, 1e-6)
        top_node = max(scores, key=lambda k: scores[k])

        for nid, val in scores.items():
            self.nodes[nid].centrality_score = round(min(1.0, val / norm), 4)
            self.nodes[nid].is_mother_tree = nid == top_node and val > 0.0

    def update_from_telemetry(
        self,
        fused_frames: dict[str, FusedTelemetryFrame],
        edge_predictions: dict[str, EdgePrediction] | None = None,
    ) -> None:
        """Update node states with the latest fused bio-satellite and Edge ML outputs."""
        for nid, frame in fused_frames.items():
            if nid not in self.nodes:
                continue
            node = self.nodes[nid]
            node.early_warning_score = frame.early_warning_score
            node.bio_satellite_divergence = frame.bio_satellite_divergence
            node.mean_bio_potential_mv = frame.mean_bio_potential_mv
            node.spike_rate_per_min = frame.spike_rate_per_min
            node.sap_flow_cm_hr = frame.mean_sap_flow_cm_hr
            node.impedance_kohm = frame.mean_impedance_kohm
            node.voc_ppb = frame.mean_voc_ppb
            node.ndvi = frame.ndvi
            node.predicted_stress = frame.predicted_regime

            if edge_predictions and nid in edge_predictions:
                pred = edge_predictions[nid]
                node.predicted_stress = pred.predicted_stress
                node.confidence = pred.confidence
                node.anomaly_score = pred.anomaly_score
                node.is_ood_anomaly = pred.is_ood_anomaly

    def subgraph_for_bbox(
        self, bbox: tuple[float, float, float, float]
    ) -> SpatialBioGraph:
        """Return a filtered subgraph containing only nodes inside `bbox`."""
        kept_ids = {
            nid
            for nid, n in self.nodes.items()
            if point_in_bbox(n.latitude, n.longitude, bbox)
        }
        kept_nodes = {nid: self.nodes[nid].model_copy() for nid in kept_ids}
        kept_edges = [
            e.model_copy()
            for e in self.edges
            if e.source in kept_ids and e.target in kept_ids
        ]
        return SpatialBioGraph(
            network_name=self.network_name,
            region_name=self.region_name,
            biome=self.biome,
            satellite_bbox=bbox,
            nodes=kept_nodes,
            edges=kept_edges,
        )
