"""Integration & startup tests for the Streamlit dashboard, REST client, and WebSocket listener."""

from __future__ import annotations

import socket
import sys
import threading
import time
from pathlib import Path

import uvicorn

from aura.api.app import create_app

# Ensure `streamlit/` is importable as `client`
STREAMLIT_DIR = Path(__file__).resolve().parent.parent / "streamlit"
if str(STREAMLIT_DIR) not in sys.path:
    sys.path.insert(0, str(STREAMLIT_DIR))

from client import AuraApiError, AuraRestClient, AuraWebSocketManager  # noqa: E402


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def test_streamlit_rest_and_websocket_against_shared_backend() -> None:
    port = _free_port()
    app = create_app("config/default_network.yaml", window_seconds=10.0)
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error")
    server = uvicorn.Server(config)

    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    # Wait for server startup
    client = AuraRestClient(base_url=f"http://127.0.0.1:{port}", timeout_sec=3.0)
    deadline = time.time() + 10.0
    while time.time() < deadline:
        try:
            h = client.health()
            if h["status"] == "ok":
                break
        except AuraApiError:
            time.sleep(0.1)
    else:
        server.should_exit = True
        raise AssertionError("Uvicorn test server failed to start in time")

    ws_mgr = AuraWebSocketManager(
        ws_url=f"ws://127.0.0.1:{port}/ws/telemetry",
        interval_sec=0.1,
        auto_advance=False,
    )
    try:
        # REST: step, inject stress, dispatch remediation, resilience, report
        step_res = client.simulation_step(2)
        assert step_res["current_step"] == 2

        inj_res = client.inject_stress("AURA-NODE-03", "thermal", severity=0.85, onset_sec=0.0)
        assert inj_res["network_name"] == "AURA-Cascadia-Testbed-01"

        dispatch = client.dispatch_remediation()
        assert len(dispatch["actions"]) >= 1

        resilience = client.get_resilience()
        assert resilience["estimated_avoided_carbon_loss_kg_co2e"] > 0.0

        report = client.get_latest_report()
        assert "AURA Diagnostic & Resilience Report" in report["markdown_body"]

        # WebSocket background listener
        ws_mgr.start()
        ws_deadline = time.time() + 5.0
        frames = []
        while time.time() < ws_deadline and not frames:
            frames.extend(ws_mgr.drain_frames())
            time.sleep(0.1)

        assert len(frames) >= 1
        assert frames[-1]["graph"]["network_name"] == "AURA-Cascadia-Testbed-01"
        assert frames[-1]["resilience"] is not None
    finally:
        ws_mgr.stop()
        server.should_exit = True
        thread.join(timeout=3.0)


def test_streamlit_app_startup_offline_graceful() -> None:
    """Verify streamlit_app.py executes cleanly via Streamlit AppTest even when backend is offline."""
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(STREAMLIT_DIR / "streamlit_app.py"), default_timeout=10.0)
    # Point to an unused port so it tests graceful offline rendering
    unused_port = _free_port()
    at.secrets["AURA_API_URL"] = f"http://127.0.0.1:{unused_port}"
    at.secrets["AURA_WS_URL"] = f"ws://127.0.0.1:{unused_port}/ws/telemetry"
    at.run()
    assert not at.exception
    assert len(at.title) >= 1
