"""Pydantic models for autonomous remediation routing and ecosystem resilience metrics."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from pydantic import BaseModel, Field

from aura.core.models import StressKind


class ActuatorStatus(str, Enum):
    """Lifecycle states for simulated autonomous field actuators."""

    PENDING = "pending"
    DISPATCHED = "dispatched"
    ACTIVE = "active"
    COMPLETED = "completed"
    ABORTED = "aborted"


class InterventionProtocol(str, Enum):
    """Targeted ecological remediation protocols."""

    MICRO_IRRIGATION_MULCH = "micro_irrigation_and_mulch"
    BIO_FUNGICIDE_QUARANTINE = "bio_fungicide_and_mycorrhizal_quarantine"
    CHELATING_BIOREMEDIATION = "chelating_soil_bioremediation"
    THERMAL_MISTING_CANOPY_COOLING = "thermal_misting_canopy_cooling"
    OOD_DIAGNOSTIC_SAMPLING = "ood_diagnostic_sampling"


class RemediationAction(BaseModel):
    """Single node-level autonomous intervention task."""

    action_id: str
    node_id: str
    stress_kind: StressKind
    protocol: InterventionProtocol
    description: str
    priority_score: float = Field(ge=0.0, le=1.0)
    status: ActuatorStatus = ActuatorStatus.PENDING
    estimated_cost_usd: float = Field(ge=0.0)
    expected_stress_reduction: float = Field(ge=0.0, le=1.0)
    containment_lead_time_min: float = Field(ge=0.0)
    ticks_remaining: int = Field(default=3, ge=0)
    is_mother_tree_hub: bool = False


class DispatchRoutePlan(BaseModel):
    """Ordered multi-node remediation dispatch route across the spatial graph."""

    generated_at: datetime
    network_name: str
    route_node_order: list[str]
    actions: list[RemediationAction]
    total_estimated_cost_usd: float = Field(ge=0.0)
    mean_expected_stress_reduction: float = Field(ge=0.0, le=1.0)
    estimated_total_lead_time_min: float = Field(ge=0.0)


class CarbonBiodiversityMetrics(BaseModel):
    """Quantitative natural-capital & ecosystem resilience ledger."""

    timestamp: datetime
    network_name: str
    biodiversity_resilience_index: float = Field(ge=0.0, le=1.0)
    mycorrhizal_connectivity_score: float = Field(ge=0.0, le=1.0)
    mother_tree_preservation_score: float = Field(ge=0.0, le=1.0)
    contagion_containment_score: float = Field(ge=0.0, le=1.0)
    estimated_avoided_carbon_loss_kg_co2e: float = Field(ge=0.0)
    estimated_avoided_carbon_loss_tco2e: float = Field(ge=0.0)
    active_interventions: int = Field(ge=0)
    completed_interventions: int = Field(ge=0)
    intervention_roi_kg_co2e_per_usd: float = Field(ge=0.0)


class DiagnosticReport(BaseModel):
    """Structured incident & resilience diagnostic report."""

    report_id: str
    generated_at: datetime
    network_name: str
    region_name: str
    resilience_metrics: CarbonBiodiversityMetrics
    dispatch_plan: DispatchRoutePlan
    executive_summary: str
    markdown_body: str
