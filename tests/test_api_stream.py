"""Integration tests for FastAPI REST endpoints and WebSocket telemetry stream."""

from __future__ import annotations

from fastapi.testclient import TestClient

from aura.api.app import create_app


def test_rest_endpoints_and_stress_injection() -> None:
    app = create_app("config/default_network.yaml", window_seconds=10.0)
    client = TestClient(app)

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    assert health.json()["node_count"] == 4

    graph_resp = client.get("/api/v1/graph")
    assert graph_resp.status_code == 200
    assert "graph" in graph_resp.json()
    assert "contagion" in graph_resp.json()

    node_resp = client.get("/api/v1/nodes/AURA-NODE-01")
    assert node_resp.status_code == 200
    assert len(node_resp.json()["recent_waveform"]) > 0

    step_resp = client.post("/api/v1/simulation/step", json={"steps": 2})
    assert step_resp.status_code == 200
    assert step_resp.json()["current_step"] == 2

    inj_resp = client.post(
        "/api/v1/simulation/inject",
        json={
            "node_id": "AURA-NODE-03",
            "kind": "thermal",
            "severity": 0.9,
            "onset_sec": 0.0,
        },
    )
    assert inj_resp.status_code == 200
    updated_node = client.get("/api/v1/nodes/AURA-NODE-03").json()
    assert updated_node["graph_state"]["early_warning_score"] > 0.25


def test_websocket_telemetry_stream() -> None:
    app = create_app("config/default_network.yaml", window_seconds=10.0)
    client = TestClient(app)

    with client.websocket_connect("/ws/telemetry?interval_sec=0.05&auto_advance=true") as ws:
        frame1 = ws.receive_json()
        frame2 = ws.receive_json()
        assert frame1["step_index"] == 0
        assert frame2["step_index"] == 1
        assert len(frame1["graph"]["nodes"]) == 4
        assert "AURA-NODE-01" in frame1["latest_waveforms"]
