"""FastAPI application exposing AURA spatial graph, simulation controls, and WebSocket stream."""

from __future__ import annotations

import asyncio
import os
from pathlib import Path
from fastapi import FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from aura.api.schemas import (
    DispatchRequest,
    HealthResponse,
    NodeDetailResponse,
    SimulationStatus,
    StepRequest,
    StressInjectionRequest,
)
from aura.api.state import AuraRuntimeEngine
from aura.graph.propagation import get_stressed_subgraph
from aura.remediation.models import (
    CarbonBiodiversityMetrics,
    DiagnosticReport,
    DispatchRoutePlan,
)


def create_app(
    config_path: str | Path | None = None,
    window_seconds: float | None = None,
) -> FastAPI:
    """Create and configure the AURA FastAPI application."""
    resolved_config = config_path or os.getenv("AURA_CONFIG_PATH", "config/default_network.yaml")
    resolved_window = (
        window_seconds
        if window_seconds is not None
        else float(os.getenv("AURA_WINDOW_SECONDS", "10.0"))
    )
    cors_raw = os.getenv("AURA_CORS_ORIGINS", "*").strip()
    cors_origins = ["*"] if cors_raw == "*" else [o.strip() for o in cors_raw.split(",") if o.strip()]

    engine = AuraRuntimeEngine.from_config_path(
        config_path=str(resolved_config),
        window_seconds=resolved_window,
    )

    fastapi_app = FastAPI(
        title="AURA Cognitive Bio-Synchronous Climate Network API",
        version="0.3.0",
        description="Spatial mycorrhizal graph, Edge ML, and bio-satellite WebSocket telemetry.",
    )
    fastapi_app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    fastapi_app.state.engine = engine

    @fastapi_app.get("/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        graph, _ = engine.get_graph_snapshot()
        return HealthResponse(
            status="ok",
            network_name=graph.network_name,
            node_count=len(graph.nodes),
            edge_count=len(graph.edges),
            current_step=engine.current_step,
            total_steps=engine.total_steps,
            is_playing=engine.is_playing,
        )

    @fastapi_app.get("/api/v1/graph")
    def get_graph() -> dict:
        graph, contagion = engine.get_graph_snapshot()
        return {
            "graph": graph.model_dump(mode="json"),
            "contagion": contagion.model_dump(mode="json"),
        }

    @fastapi_app.get("/api/v1/graph/stressed")
    def get_stressed(
        threshold: float = Query(default=0.35, ge=0.0, le=1.0),
    ) -> dict:
        graph, _ = engine.get_graph_snapshot()
        nodes, edges = get_stressed_subgraph(graph, ews_threshold=threshold)
        return {
            "threshold": threshold,
            "nodes": [n.model_dump(mode="json") for n in nodes],
            "edges": [e.model_dump(mode="json") for e in edges],
        }

    @fastapi_app.get("/api/v1/nodes")
    def list_nodes() -> list[dict]:
        graph, _ = engine.get_graph_snapshot()
        return [graph.nodes[nid].model_dump(mode="json") for nid in sorted(graph.nodes)]

    @fastapi_app.get("/api/v1/nodes/{node_id}", response_model=NodeDetailResponse)
    def get_node(node_id: str) -> NodeDetailResponse:
        try:
            return engine.get_node_detail(node_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @fastapi_app.get("/api/v1/simulation/status", response_model=SimulationStatus)
    def sim_status() -> SimulationStatus:
        return engine.get_status()

    @fastapi_app.post("/api/v1/simulation/step", response_model=SimulationStatus)
    def sim_step(req: StepRequest | None = None) -> SimulationStatus:
        steps = req.steps if req is not None else 1
        return engine.step(steps=steps)

    @fastapi_app.post("/api/v1/simulation/play", response_model=SimulationStatus)
    def sim_play() -> SimulationStatus:
        return engine.set_playing(True)

    @fastapi_app.post("/api/v1/simulation/pause", response_model=SimulationStatus)
    def sim_pause() -> SimulationStatus:
        return engine.set_playing(False)

    @fastapi_app.post("/api/v1/simulation/reset", response_model=SimulationStatus)
    def sim_reset() -> SimulationStatus:
        return engine.reset()

    @fastapi_app.post("/api/v1/simulation/inject", response_model=SimulationStatus)
    def sim_inject(req: StressInjectionRequest) -> SimulationStatus:
        try:
            return engine.inject_stress(req)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @fastapi_app.get("/api/v1/remediation/plans", response_model=DispatchRoutePlan)
    def get_remediation_plans() -> DispatchRoutePlan:
        return engine.get_remediation_plan()

    @fastapi_app.post("/api/v1/remediation/dispatch", response_model=DispatchRoutePlan)
    def dispatch_remediation(req: DispatchRequest | None = None) -> DispatchRoutePlan:
        targets = req.target_node_ids if req is not None else None
        return engine.dispatch_remediation(target_node_ids=targets)

    @fastapi_app.get("/api/v1/resilience", response_model=CarbonBiodiversityMetrics)
    def get_resilience() -> CarbonBiodiversityMetrics:
        return engine.get_resilience_metrics()

    @fastapi_app.get("/api/v1/reports/latest", response_model=DiagnosticReport)
    def get_latest_report() -> DiagnosticReport:
        return engine.get_latest_report()

    @fastapi_app.websocket("/ws/telemetry")
    async def ws_telemetry(
        websocket: WebSocket,
        interval_sec: float = Query(default=0.8, ge=0.05, le=10.0),
        auto_advance: bool = Query(default=True),
    ) -> None:
        await websocket.accept()
        try:
            while True:
                frame = engine.build_ws_frame()
                await websocket.send_json(frame.model_dump(mode="json"))
                if auto_advance and engine.is_playing:
                    engine.step(steps=1, loop=True)
                await asyncio.sleep(interval_sec)
        except WebSocketDisconnect:
            return

    return fastapi_app


app = create_app()
