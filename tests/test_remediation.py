"""Unit tests for autonomous remediation routing, actuator lifecycle, and resilience ledger."""

from __future__ import annotations

from pathlib import Path

from aura.api.state import AuraRuntimeEngine
from aura.remediation.models import ActuatorStatus
from aura.remediation.resilience import (
    build_diagnostic_report,
    compute_resilience_metrics,
    export_resilience_report,
)


def test_remediation_dispatch_lifecycle_and_resilience_export(tmp_path: Path) -> None:
    engine = AuraRuntimeEngine.from_config_path("config/default_network.yaml", window_seconds=10.0)
    engine.step(steps=engine.total_steps - 1, loop=False)

    graph, contagion = engine.get_graph_snapshot()
    plan = engine.remediation.recommend_plan(graph, contagion)
    assert len(plan.actions) >= 2
    assert plan.total_estimated_cost_usd > 0.0

    # Dispatch all and advance ticks until completion
    dispatched = engine.dispatch_remediation()
    assert all(a.status == ActuatorStatus.DISPATCHED for a in dispatched.actions)

    engine.remediation.advance_actuators()
    assert all(a.status == ActuatorStatus.ACTIVE for a in engine.remediation.active_actions)

    engine.remediation.advance_actuators()
    engine.remediation.advance_actuators()
    assert engine.remediation.completed_count >= 2
    assert all(a.status == ActuatorStatus.COMPLETED for a in engine.remediation.active_actions)

    metrics = compute_resilience_metrics(
        graph,
        contagion,
        dispatched,
        active_actions_list=engine.remediation.active_actions,
        completed_count=engine.remediation.completed_count,
    )
    assert 0.0 <= metrics.biodiversity_resilience_index <= 1.0
    assert metrics.estimated_avoided_carbon_loss_kg_co2e > 0.0

    report = build_diagnostic_report(graph, contagion, dispatched, metrics)
    json_p, md_p = export_resilience_report(report, output_dir=tmp_path)
    assert json_p.exists()
    assert md_p.exists()
