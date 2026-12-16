"""Integration tests for Phase 5 remediation, resilience, and report API endpoints."""

from __future__ import annotations

from fastapi.testclient import TestClient

from aura.api.app import create_app


def test_phase5_remediation_resilience_and_ws_endpoints() -> None:
    app = create_app("config/default_network.yaml", window_seconds=10.0)
    client = TestClient(app)

    # Advance to late-stage stress window
    client.post("/api/v1/simulation/step", json={"steps": 8})

    plans = client.get("/api/v1/remediation/plans")
    assert plans.status_code == 200
    assert len(plans.json()["actions"]) >= 1

    dispatch = client.post("/api/v1/remediation/dispatch", json={})
    assert dispatch.status_code == 200
    assert all(a["status"] == "dispatched" for a in dispatch.json()["actions"])

    resilience = client.get("/api/v1/resilience")
    assert resilience.status_code == 200
    assert resilience.json()["active_interventions"] >= 1
    assert resilience.json()["estimated_avoided_carbon_loss_kg_co2e"] > 0.0

    report = client.get("/api/v1/reports/latest")
    assert report.status_code == 200
    assert "AURA Diagnostic & Resilience Report" in report.json()["markdown_body"]

    with client.websocket_connect("/ws/telemetry?interval_sec=0.05&auto_advance=true") as ws:
        frame = ws.receive_json()
        assert frame["resilience"] is not None
        assert frame["remediation_plan"] is not None
