"""Autonomous remediation protocol selector, router, and actuator state machine."""

from __future__ import annotations

from datetime import datetime, timezone
import uuid

from aura.core.models import StressKind
from aura.graph.propagation import ContagionReport
from aura.graph.topology import SpatialBioGraph
from aura.remediation.models import (
    ActuatorStatus,
    DispatchRoutePlan,
    InterventionProtocol,
    RemediationAction,
)


_PROTOCOL_CATALOG: dict[StressKind, tuple[InterventionProtocol, str, float, float, float]] = {
    # (protocol, description, base_cost_usd, expected_reduction, lead_time_min)
    StressKind.DROUGHT: (
        InterventionProtocol.MICRO_IRRIGATION_MULCH,
        "Targeted root-zone micro-irrigation pulse & organic moisture-retention mulching",
        42.0,
        0.78,
        12.0,
    ),
    StressKind.PATHOGEN: (
        InterventionProtocol.BIO_FUNGICIDE_QUARANTINE,
        "Localized bio-fungicide/pheromone misting & mycorrhizal relay quarantine",
        68.0,
        0.82,
        18.0,
    ),
    StressKind.TOXIN: (
        InterventionProtocol.CHELATING_BIOREMEDIATION,
        "Rhizosphere chelating bio-amendment & targeted subsurface drainage routing",
        85.0,
        0.74,
        25.0,
    ),
    StressKind.THERMAL: (
        InterventionProtocol.THERMAL_MISTING_CANOPY_COOLING,
        "Evaporative canopy micro-misting & thermal stress mitigation",
        54.0,
        0.71,
        10.0,
    ),
}


class AutonomousRemediationEngine:
    """Plans, prioritizes, and simulates field actuator dispatch across the bio-graph."""

    def __init__(self, cooldown_ticks: int = 2) -> None:
        self.cooldown_ticks = cooldown_ticks
        self._active_actions: dict[str, RemediationAction] = {}
        self._completed_count = 0
        self._last_completed_tick: dict[str, int] = {}
        self._tick_counter = 0

    def recommend_plan(
        self,
        graph: SpatialBioGraph,
        contagion: ContagionReport,
        ews_threshold: float = 0.30,
    ) -> DispatchRoutePlan:
        """Generate a prioritized remediation route for all stressed or OOD nodes."""
        candidates: list[RemediationAction] = []

        for nid, node in graph.nodes.items():
            is_stressed = (
                node.predicted_stress != StressKind.HEALTHY
                or node.early_warning_score >= ews_threshold
                or node.is_ood_anomaly
            )
            if not is_stressed:
                continue

            if node.is_ood_anomaly and node.predicted_stress == StressKind.HEALTHY:
                protocol = InterventionProtocol.OOD_DIAGNOSTIC_SAMPLING
                desc = "Autonomous drone/probe bio-assay & spectral calibration for novel OOD signature"
                cost, reduction, lead = 55.0, 0.65, 15.0
            else:
                kind = (
                    node.predicted_stress
                    if node.predicted_stress in _PROTOCOL_CATALOG
                    else StressKind.DROUGHT
                )
                protocol, desc, cost, reduction, lead = _PROTOCOL_CATALOG[kind]

            # Priority boosts mother trees, high contagion risk, and high EWS
            hub_boost = 0.20 if node.is_mother_tree else 0.0
            priority = min(
                1.0,
                0.45 * node.early_warning_score
                + 0.35 * node.contagion_risk
                + hub_boost
                + 0.15 * node.centrality_score,
            )

            existing = self._active_actions.get(nid)
            status = existing.status if existing else ActuatorStatus.PENDING
            ticks_rem = existing.ticks_remaining if existing else 3

            candidates.append(
                RemediationAction(
                    action_id=existing.action_id if existing else f"REM-{nid}-{uuid.uuid4().hex[:6].upper()}",
                    node_id=nid,
                    stress_kind=node.predicted_stress,
                    protocol=protocol,
                    description=desc,
                    priority_score=round(priority, 4),
                    status=status,
                    estimated_cost_usd=cost,
                    expected_stress_reduction=reduction,
                    containment_lead_time_min=lead,
                    ticks_remaining=ticks_rem,
                    is_mother_tree_hub=node.is_mother_tree,
                )
            )

        candidates.sort(key=lambda a: a.priority_score, reverse=True)
        route_order = [a.node_id for a in candidates]
        total_cost = round(sum(a.estimated_cost_usd for a in candidates), 2)
        mean_red = (
            round(sum(a.expected_stress_reduction for a in candidates) / len(candidates), 4)
            if candidates
            else 0.0
        )
        total_lead = round(sum(a.containment_lead_time_min for a in candidates), 1)

        return DispatchRoutePlan(
            generated_at=datetime.now(timezone.utc),
            network_name=graph.network_name,
            route_node_order=route_order,
            actions=candidates,
            total_estimated_cost_usd=total_cost,
            mean_expected_stress_reduction=mean_red,
            estimated_total_lead_time_min=total_lead,
        )

    def dispatch_plan(
        self,
        graph: SpatialBioGraph,
        contagion: ContagionReport,
        target_node_ids: list[str] | None = None,
    ) -> DispatchRoutePlan:
        """Dispatch recommended actions into the simulated actuator queue."""
        plan = self.recommend_plan(graph, contagion)
        dispatched_actions: list[RemediationAction] = []

        for action in plan.actions:
            if target_node_ids is not None and action.node_id not in target_node_ids:
                continue
            last_done = self._last_completed_tick.get(action.node_id, -999)
            if self._tick_counter - last_done < self.cooldown_ticks:
                dispatched_actions.append(action)
                continue

            existing = self._active_actions.get(action.node_id)
            if existing is None or existing.status in (
                ActuatorStatus.COMPLETED,
                ActuatorStatus.ABORTED,
                ActuatorStatus.PENDING,
            ):
                action.status = ActuatorStatus.DISPATCHED
                action.ticks_remaining = 3
                self._active_actions[action.node_id] = action
            dispatched_actions.append(self._active_actions[action.node_id])

        plan.actions = dispatched_actions
        plan.route_node_order = [a.node_id for a in dispatched_actions]
        return plan

    def advance_actuators(self) -> list[RemediationAction]:
        """Advance active actuator lifecycles on each simulation tick."""
        self._tick_counter += 1
        updated: list[RemediationAction] = []
        for nid, action in list(self._active_actions.items()):
            if action.status == ActuatorStatus.DISPATCHED:
                action.status = ActuatorStatus.ACTIVE
                action.ticks_remaining = max(1, action.ticks_remaining - 1)
            elif action.status == ActuatorStatus.ACTIVE:
                action.ticks_remaining = max(0, action.ticks_remaining - 1)
                if action.ticks_remaining == 0:
                    action.status = ActuatorStatus.COMPLETED
                    self._completed_count += 1
                    self._last_completed_tick[nid] = self._tick_counter
            updated.append(action)
        return updated

    def abort_action(self, node_id: str) -> RemediationAction | None:
        """Safety-abort an active or dispatched remediation task."""
        action = self._active_actions.get(node_id)
        if action and action.status in (ActuatorStatus.DISPATCHED, ActuatorStatus.ACTIVE):
            action.status = ActuatorStatus.ABORTED
            action.ticks_remaining = 0
        return action

    @property
    def active_actions(self) -> list[RemediationAction]:
        return list(self._active_actions.values())

    @property
    def completed_count(self) -> int:
        return self._completed_count
