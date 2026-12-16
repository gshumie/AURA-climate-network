"""Pydantic request/response and WebSocket stream schemas for AURA Core API."""

from __future__ import annotations

from datetime import datetime
from pydantic import BaseModel, Field

from aura.core.models import FusedTelemetryFrame, StressKind
from aura.dsp.features import BioFeatureWindow
from aura.edge_ml.classifier import EdgePrediction
from aura.graph.propagation import ContagionReport
from aura.graph.topology import SpatialBioGraph
from aura.remediation.models import (
    CarbonBiodiversityMetrics,
    DiagnosticReport,
    DispatchRoutePlan,
)


class HealthResponse(BaseModel):
    status: str = "ok"
    network_name: str
    node_count: int
    edge_count: int
    current_step: int
    total_steps: int
    is_playing: bool


class SimulationStatus(BaseModel):
    network_name: str
    current_step: int
    total_steps: int
    elapsed_sec: float
    is_playing: bool
    playback_speed: float
    contagion: ContagionReport


class StressInjectionRequest(BaseModel):
    node_id: str
    kind: StressKind
    severity: float = Field(default=0.8, ge=0.0, le=1.0)
    onset_sec: float = Field(default=0.0, ge=0.0)


class StepRequest(BaseModel):
    steps: int = Field(default=1, ge=1, le=50)


class WaveformPoint(BaseModel):
    elapsed_sec: float
    bio_potential_mv: float
    raw_adc_mv: float
    action_potential_spike: bool


class NodeDetailResponse(BaseModel):
    node_id: str
    graph_state: dict
    latest_fused: FusedTelemetryFrame | None = None
    latest_prediction: EdgePrediction | None = None
    latest_features: BioFeatureWindow | None = None
    recent_waveform: list[WaveformPoint] = Field(default_factory=list)


class DispatchRequest(BaseModel):
    target_node_ids: list[str] | None = None


class TelemetryStreamFrame(BaseModel):
    """WebSocket payload pushed on each tick of `WS /ws/telemetry`."""

    timestamp: datetime
    step_index: int
    total_steps: int
    elapsed_sec: float
    graph: SpatialBioGraph
    contagion: ContagionReport
    latest_waveforms: dict[str, list[WaveformPoint]]
    resilience: CarbonBiodiversityMetrics | None = None
    remediation_plan: DispatchRoutePlan | None = None
