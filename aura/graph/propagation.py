"""Mycorrhizal stress contagion & subgraph risk propagation analytics."""

from __future__ import annotations

from pydantic import BaseModel, Field

from aura.core.models import StressKind
from aura.graph.topology import GraphEdge, GraphNodeState, SpatialBioGraph


class ContagionVector(BaseModel):
    """Active stress propagation pathway between two connected nodes."""

    edge_id: str
    source: str
    target: str
    edge_kind: str
    risk_transfer: float = Field(ge=0.0, le=1.0)
    propagation_delay_sec: float = Field(ge=0.0)


class ContagionReport(BaseModel):
    """Network-wide stress contagion and stressed-subgraph summary."""

    stressed_node_ids: list[str]
    highest_risk_node_id: str | None
    network_resilience_index: float = Field(ge=0.0, le=1.0)
    active_vectors: list[ContagionVector]


def compute_contagion_risk(
    graph: SpatialBioGraph,
    stress_threshold: float = 0.35,
) -> ContagionReport:
    """Propagate stress contagion risk across mycorrhizal & proximity edges.

    Updates `node.contagion_risk` in-place on `graph.nodes` and returns a
    `ContagionReport` detailing active propagation vectors and network resilience.
    """
    incoming_risk: dict[str, list[float]] = {nid: [] for nid in graph.nodes}
    active_vectors: list[ContagionVector] = []

    for edge in graph.edges:
        src = graph.nodes.get(edge.source)
        dst = graph.nodes.get(edge.target)
        if src is None or dst is None:
            continue

        # Source stress driver combines early warning score and OOD anomaly boost
        src_driver = max(src.early_warning_score, 0.7 * src.anomaly_score)
        if src.predicted_stress != StressKind.HEALTHY:
            src_driver = max(src_driver, 0.45)

        transfer = src_driver * edge.conductivity * (1.0 - edge.attenuation)
        transfer = min(1.0, max(0.0, transfer))
        incoming_risk[edge.target].append(transfer)

        if src_driver >= stress_threshold and transfer >= 0.08:
            active_vectors.append(
                ContagionVector(
                    edge_id=edge.edge_id,
                    source=edge.source,
                    target=edge.target,
                    edge_kind=edge.kind,
                    risk_transfer=round(transfer, 4),
                    propagation_delay_sec=edge.propagation_delay_sec,
                )
            )

        # Spatial proximity edges are bidirectional
        if edge.kind == "spatial_proximity":
            dst_driver = max(dst.early_warning_score, 0.7 * dst.anomaly_score)
            rev_transfer = min(
                1.0, max(0.0, dst_driver * edge.conductivity * (1.0 - edge.attenuation))
            )
            incoming_risk[edge.source].append(rev_transfer)

    stressed_ids: list[str] = []
    highest_node: str | None = None
    highest_score = -1.0

    for nid, node in graph.nodes.items():
        # Combine independent incoming risks via noisy-OR: 1 - prod(1 - r_i)
        survival = 1.0
        for r in incoming_risk[nid]:
            survival *= 1.0 - r
        contagion = round(min(1.0, max(0.0, 1.0 - survival)), 4)
        node.contagion_risk = contagion

        composite = max(node.early_warning_score, contagion)
        if composite >= stress_threshold or node.predicted_stress != StressKind.HEALTHY:
            stressed_ids.append(nid)
        if composite > highest_score:
            highest_score = composite
            highest_node = nid

    mean_ews = (
        sum(n.early_warning_score for n in graph.nodes.values()) / max(1, len(graph.nodes))
    )
    resilience = round(max(0.0, min(1.0, 1.0 - mean_ews)), 4)

    active_vectors.sort(key=lambda v: v.risk_transfer, reverse=True)
    return ContagionReport(
        stressed_node_ids=sorted(stressed_ids),
        highest_risk_node_id=highest_node,
        network_resilience_index=resilience,
        active_vectors=active_vectors,
    )


def get_stressed_subgraph(
    graph: SpatialBioGraph,
    ews_threshold: float = 0.35,
) -> tuple[list[GraphNodeState], list[GraphEdge]]:
    """Return stressed nodes and all edges incident to at least one stressed node."""
    stressed_ids = {
        nid
        for nid, n in graph.nodes.items()
        if n.early_warning_score >= ews_threshold
        or n.contagion_risk >= ews_threshold
        or n.predicted_stress != StressKind.HEALTHY
    }
    nodes = [graph.nodes[nid] for nid in sorted(stressed_ids)]
    edges = [
        e for e in graph.edges if e.source in stressed_ids or e.target in stressed_ids
    ]
    return nodes, edges
