"""Carbon & Biodiversity Resilience Ledger and diagnostic report exporter."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import json
import uuid

from aura.graph.propagation import ContagionReport
from aura.graph.topology import SpatialBioGraph
from aura.remediation.models import (
    ActuatorStatus,
    CarbonBiodiversityMetrics,
    DiagnosticReport,
    DispatchRoutePlan,
)


def compute_resilience_metrics(
    graph: SpatialBioGraph,
    contagion: ContagionReport,
    plan: DispatchRoutePlan,
    active_actions_list: list | None = None,
    completed_count: int = 0,
) -> CarbonBiodiversityMetrics:
    """Compute quantitative BiodiversityResilienceIndex and avoided carbon loss."""
    n_nodes = max(1, len(graph.nodes))
    myco_edges = [e for e in graph.edges if e.kind == "mycorrhizal"]
    connectivity = min(1.0, len(myco_edges) / max(1.0, n_nodes * 0.85))

    mother_nodes = [n for n in graph.nodes.values() if n.is_mother_tree]
    if mother_nodes:
        mother_pres = sum(1.0 - n.early_warning_score for n in mother_nodes) / len(mother_nodes)
    else:
        mother_pres = contagion.network_resilience_index

    mean_contagion = sum(n.contagion_risk for n in graph.nodes.values()) / n_nodes
    containment = max(0.0, min(1.0, 1.0 - mean_contagion))

    bri = (
        0.45 * contagion.network_resilience_index
        + 0.25 * mother_pres
        + 0.15 * connectivity
        + 0.15 * containment
    )
    bri = round(max(0.0, min(1.0, bri)), 4)

    # Estimate avoided biomass carbon loss: ~420 kg CO2e/tree/horizon * expected stress reduction
    avoided_kg = 0.0
    for action in plan.actions:
        hub_mult = 1.6 if action.is_mother_tree_hub else 1.0
        avoided_kg += 420.0 * action.expected_stress_reduction * hub_mult
    avoided_kg += completed_count * 380.0
    avoided_kg = round(avoided_kg, 2)
    avoided_t = round(avoided_kg / 1000.0, 4)

    actions_pool = active_actions_list if active_actions_list is not None else plan.actions
    active_cnt = sum(
        1
        for a in actions_pool
        if a.status in (ActuatorStatus.DISPATCHED, ActuatorStatus.ACTIVE)
    )

    total_cost = max(1.0, plan.total_estimated_cost_usd)
    roi = round(avoided_kg / total_cost, 2) if avoided_kg > 0 else 0.0

    return CarbonBiodiversityMetrics(
        timestamp=datetime.now(timezone.utc),
        network_name=graph.network_name,
        biodiversity_resilience_index=bri,
        mycorrhizal_connectivity_score=round(connectivity, 4),
        mother_tree_preservation_score=round(max(0.0, min(1.0, mother_pres)), 4),
        contagion_containment_score=round(containment, 4),
        estimated_avoided_carbon_loss_kg_co2e=avoided_kg,
        estimated_avoided_carbon_loss_tco2e=avoided_t,
        active_interventions=active_cnt,
        completed_interventions=completed_count,
        intervention_roi_kg_co2e_per_usd=roi,
    )


def build_diagnostic_report(
    graph: SpatialBioGraph,
    contagion: ContagionReport,
    plan: DispatchRoutePlan,
    metrics: CarbonBiodiversityMetrics,
) -> DiagnosticReport:
    """Create a structured JSON + Markdown diagnostic report."""
    report_id = f"AURA-RPT-{uuid.uuid4().hex[:8].upper()}"
    stressed_count = len(contagion.stressed_node_ids)
    exec_summary = (
        f"Sector '{graph.region_name}' ({len(graph.nodes)} bio-nodes, {len(graph.edges)} graph links) "
        f"reports Biodiversity Resilience Index {metrics.biodiversity_resilience_index:.1%}. "
        f"{stressed_count} stressed node(s) detected; {len(plan.actions)} autonomous intervention(s) "
        f"routed with {metrics.estimated_avoided_carbon_loss_kg_co2e:.1f} kg CO2e avoided loss."
    )

    lines = [
        f"# AURA Diagnostic & Resilience Report ({report_id})",
        "",
        f"- **Network**: `{graph.network_name}` ({graph.biome})",
        f"- **Region**: {graph.region_name}",
        f"- **Biodiversity Resilience Index**: **{metrics.biodiversity_resilience_index:.2%}**",
        f"- **Estimated Avoided Carbon Loss**: **{metrics.estimated_avoided_carbon_loss_kg_co2e:.1f} kg CO2e** ({metrics.estimated_avoided_carbon_loss_tco2e:.3f} tCO2e)",
        f"- **Intervention ROI**: {metrics.intervention_roi_kg_co2e_per_usd:.2f} kg CO2e / USD",
        "",
        "## Autonomous Remediation Route",
        f"Priority sequence: `{' -> '.join(plan.route_node_order) if plan.route_node_order else 'None (all nodes healthy)'}`",
        "",
    ]
    for act in plan.actions:
        lines.append(
            f"- **{act.node_id}** ({act.stress_kind.value.upper()}, status=`{act.status.value}`, "
            f"priority={act.priority_score:.2f}): {act.description} "
            f"[Cost: ${act.estimated_cost_usd:.0f}, Lead: {act.containment_lead_time_min:.0f}m]"
        )

    return DiagnosticReport(
        report_id=report_id,
        generated_at=datetime.now(timezone.utc),
        network_name=graph.network_name,
        region_name=graph.region_name,
        resilience_metrics=metrics,
        dispatch_plan=plan,
        executive_summary=exec_summary,
        markdown_body="\n".join(lines),
    )


def export_resilience_report(
    report: DiagnosticReport,
    output_dir: Path,
) -> tuple[Path, Path]:
    """Write diagnostic report as both JSON and Markdown files."""
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "resilience_report.json"
    md_path = output_dir / "resilience_report.md"

    json_path.write_text(
        json.dumps(report.model_dump(mode="json"), indent=2),
        encoding="utf-8",
    )
    md_path.write_text(report.markdown_body, encoding="utf-8")
    return json_path, md_path
