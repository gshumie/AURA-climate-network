"""Runtime state engine managing simulation timeline, DSP, Edge ML, and spatial graph."""

from __future__ import annotations

from datetime import datetime, timezone
import threading

from aura.core.config import load_network_config
from aura.core.models import (
    BioSample,
    FusedTelemetryFrame,
    NetworkConfig,
    StressScenarioConfig,
)
from aura.dsp.features import BioFeatureWindow, extract_stream_features
from aura.edge_ml.classifier import (
    EdgePrediction,
    EdgeStressModel,
    generate_synthetic_training_windows,
)
from aura.graph.propagation import ContagionReport, compute_contagion_risk
from aura.graph.topology import SpatialBioGraph
from aura.remediation.engine import AutonomousRemediationEngine
from aura.remediation.models import (
    CarbonBiodiversityMetrics,
    DiagnosticReport,
    DispatchRoutePlan,
)
from aura.remediation.resilience import (
    build_diagnostic_report,
    compute_resilience_metrics,
)
from aura.satellite.fusion import BioSatelliteFusionEngine
from aura.simulation.bio_signals import simulate_network
from aura.api.schemas import (
    NodeDetailResponse,
    SimulationStatus,
    StressInjectionRequest,
    TelemetryStreamFrame,
    WaveformPoint,
)


class AuraRuntimeEngine:
    """Thread-safe state container for the AURA FastAPI & WebSocket server."""

    def __init__(
        self,
        config: NetworkConfig,
        window_seconds: float = 10.0,
    ) -> None:
        self._lock = threading.RLock()
        self.config = config
        self.window_seconds = window_seconds
        self.is_playing = True
        self.playback_speed = 1.0
        self.current_step = 0

        # Train Edge ML model once on startup
        train_windows = generate_synthetic_training_windows(
            sampling_rate_hz=config.sampling_rate_hz,
            window_seconds=window_seconds,
            duration_seconds=80.0,
            seeds=(101, 202),
        )
        self.edge_model = EdgeStressModel(random_state=config.random_seed)
        self.edge_model.fit(train_windows)

        self.graph = SpatialBioGraph.from_network_config(config)
        self.remediation = AutonomousRemediationEngine()
        self._bio_streams: dict[str, list[BioSample]] = {}
        self._fused_by_step: list[dict[str, FusedTelemetryFrame]] = []
        self._features_by_step: list[dict[str, BioFeatureWindow]] = []
        self._preds_by_step: list[dict[str, EdgePrediction]] = []
        self._contagion: ContagionReport = compute_contagion_risk(self.graph)

        self._rebuild_simulation()

    @classmethod
    def from_config_path(
        cls,
        config_path: str = "config/default_network.yaml",
        window_seconds: float = 10.0,
    ) -> AuraRuntimeEngine:
        cfg = load_network_config(config_path)
        return cls(config=cfg, window_seconds=window_seconds)

    def _rebuild_simulation(self) -> None:
        """Run bio-simulation, fusion, DSP features, and Edge ML across the configured duration."""
        self._bio_streams = simulate_network(self.config)
        fusion_engine = BioSatelliteFusionEngine(self.config)
        fused_all = fusion_engine.fuse_streams(
            self._bio_streams, window_seconds=self.window_seconds
        )
        feat_all = extract_stream_features(
            self._bio_streams,
            sampling_rate_hz=self.config.sampling_rate_hz,
            window_seconds=self.window_seconds,
            step_seconds=self.window_seconds,
        )
        preds_all = self.edge_model.predict_windows(feat_all)

        # Group by chronological window index
        fused_by_node: dict[str, list[FusedTelemetryFrame]] = {}
        for f in fused_all:
            fused_by_node.setdefault(f.node_id, []).append(f)

        feat_by_node: dict[str, list[BioFeatureWindow]] = {}
        for fw in feat_all:
            feat_by_node.setdefault(fw.node_id, []).append(fw)

        pred_by_node: dict[str, list[EdgePrediction]] = {}
        for p in preds_all:
            pred_by_node.setdefault(p.node_id, []).append(p)

        n_steps = min(
            len(v) for v in fused_by_node.values()
        ) if fused_by_node else 0

        self._fused_by_step = []
        self._features_by_step = []
        self._preds_by_step = []

        for idx in range(n_steps):
            self._fused_by_step.append(
                {nid: frames[idx] for nid, frames in fused_by_node.items()}
            )
            self._features_by_step.append(
                {nid: fws[idx] for nid, fws in feat_by_node.items() if idx < len(fws)}
            )
            self._preds_by_step.append(
                {nid: ps[idx] for nid, ps in pred_by_node.items() if idx < len(ps)}
            )

        self.current_step = 0
        self._apply_step(0)

    def _apply_step(self, step_idx: int) -> None:
        if not self._fused_by_step:
            self._contagion = compute_contagion_risk(self.graph)
            return
        idx = max(0, min(step_idx, len(self._fused_by_step) - 1))
        self.current_step = idx
        self.graph.update_from_telemetry(
            self._fused_by_step[idx],
            self._preds_by_step[idx] if idx < len(self._preds_by_step) else None,
        )
        self._contagion = compute_contagion_risk(self.graph)

    @property
    def total_steps(self) -> int:
        return len(self._fused_by_step)

    def step(self, steps: int = 1, loop: bool = True) -> SimulationStatus:
        with self._lock:
            if self.total_steps > 0:
                nxt = self.current_step + steps
                if loop:
                    nxt = nxt % self.total_steps
                else:
                    nxt = min(nxt, self.total_steps - 1)
                self._apply_step(nxt)
            self.remediation.advance_actuators()
            return self.get_status()

    def reset(self) -> SimulationStatus:
        with self._lock:
            self._apply_step(0)
            return self.get_status()

    def set_playing(self, playing: bool) -> SimulationStatus:
        with self._lock:
            self.is_playing = playing
            return self.get_status()

    def inject_stress(self, req: StressInjectionRequest) -> SimulationStatus:
        with self._lock:
            target = next(
                (n for n in self.config.nodes if n.node_id == req.node_id), None
            )
            if target is None:
                raise KeyError(f"Unknown node_id: {req.node_id}")
            target.stress_scenario = StressScenarioConfig(
                kind=req.kind,
                onset_sec=req.onset_sec,
                severity=req.severity,
            )
            self._rebuild_simulation()
            # Advance to late-stage window if onset_sec == 0 so effect is visible immediately
            if self.total_steps > 1 and req.onset_sec <= self.window_seconds:
                self._apply_step(min(2, self.total_steps - 1))
            return self.get_status()

    def get_status(self) -> SimulationStatus:
        with self._lock:
            elapsed = 0.0
            if self._fused_by_step:
                sample_frame = next(iter(self._fused_by_step[self.current_step].values()))
                elapsed = sample_frame.elapsed_sec
            return SimulationStatus(
                network_name=self.config.network_name,
                current_step=self.current_step,
                total_steps=self.total_steps,
                elapsed_sec=elapsed,
                is_playing=self.is_playing,
                playback_speed=self.playback_speed,
                contagion=self._contagion,
            )

    def get_graph_snapshot(self) -> tuple[SpatialBioGraph, ContagionReport]:
        with self._lock:
            return self.graph.model_copy(deep=True), self._contagion.model_copy(deep=True)

    def _window_waveform(self, node_id: str, step_idx: int, max_points: int = 80) -> list[WaveformPoint]:
        samples = self._bio_streams.get(node_id, [])
        if not samples:
            return []
        per_win = max(1, int(round(self.window_seconds * self.config.sampling_rate_hz)))
        start = step_idx * per_win
        chunk = samples[start : start + per_win]
        if len(chunk) > max_points:
            stride = max(1, len(chunk) // max_points)
            chunk = chunk[::stride]
        return [
            WaveformPoint(
                elapsed_sec=s.elapsed_sec,
                bio_potential_mv=s.bio_potential_mv,
                raw_adc_mv=s.raw_adc_mv,
                action_potential_spike=s.action_potential_spike,
            )
            for s in chunk
        ]

    def get_node_detail(self, node_id: str) -> NodeDetailResponse:
        with self._lock:
            if node_id not in self.graph.nodes:
                raise KeyError(f"Unknown node_id: {node_id}")
            idx = self.current_step
            fused = (
                self._fused_by_step[idx].get(node_id)
                if idx < len(self._fused_by_step)
                else None
            )
            pred = (
                self._preds_by_step[idx].get(node_id)
                if idx < len(self._preds_by_step)
                else None
            )
            feat = (
                self._features_by_step[idx].get(node_id)
                if idx < len(self._features_by_step)
                else None
            )
            return NodeDetailResponse(
                node_id=node_id,
                graph_state=self.graph.nodes[node_id].model_dump(mode="json"),
                latest_fused=fused,
                latest_prediction=pred,
                latest_features=feat,
                recent_waveform=self._window_waveform(node_id, idx),
            )

    def get_remediation_plan(self) -> DispatchRoutePlan:
        with self._lock:
            return self.remediation.recommend_plan(self.graph, self._contagion)

    def dispatch_remediation(
        self, target_node_ids: list[str] | None = None
    ) -> DispatchRoutePlan:
        with self._lock:
            return self.remediation.dispatch_plan(
                self.graph, self._contagion, target_node_ids=target_node_ids
            )

    def get_resilience_metrics(self) -> CarbonBiodiversityMetrics:
        with self._lock:
            plan = self.remediation.recommend_plan(self.graph, self._contagion)
            return compute_resilience_metrics(
                graph=self.graph,
                contagion=self._contagion,
                plan=plan,
                active_actions_list=self.remediation.active_actions,
                completed_count=self.remediation.completed_count,
            )

    def get_latest_report(self) -> DiagnosticReport:
        with self._lock:
            plan = self.remediation.recommend_plan(self.graph, self._contagion)
            metrics = compute_resilience_metrics(
                graph=self.graph,
                contagion=self._contagion,
                plan=plan,
                active_actions_list=self.remediation.active_actions,
                completed_count=self.remediation.completed_count,
            )
            return build_diagnostic_report(self.graph, self._contagion, plan, metrics)

    def build_ws_frame(self) -> TelemetryStreamFrame:
        with self._lock:
            idx = self.current_step
            elapsed = 0.0
            if self._fused_by_step:
                elapsed = next(iter(self._fused_by_step[idx].values())).elapsed_sec
            waveforms = {
                nid: self._window_waveform(nid, idx, max_points=60)
                for nid in self.graph.nodes
            }
            plan = self.remediation.recommend_plan(self.graph, self._contagion)
            resilience = compute_resilience_metrics(
                graph=self.graph,
                contagion=self._contagion,
                plan=plan,
                active_actions_list=self.remediation.active_actions,
                completed_count=self.remediation.completed_count,
            )
            return TelemetryStreamFrame(
                timestamp=datetime.now(timezone.utc),
                step_index=idx,
                total_steps=self.total_steps,
                elapsed_sec=elapsed,
                graph=self.graph.model_copy(deep=True),
                contagion=self._contagion.model_copy(deep=True),
                latest_waveforms=waveforms,
                resilience=resilience,
                remediation_plan=plan,
            )
