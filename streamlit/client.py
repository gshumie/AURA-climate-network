"""REST and background WebSocket client for connecting Streamlit to the shared AURA FastAPI backend."""

from __future__ import annotations

import json
import os
import queue
import threading
import time
from typing import Any

import requests
import websocket


def _derive_ws_url(api_url: str) -> str:
    clean = api_url.rstrip("/")
    if clean.startswith("https://"):
        return f"wss://{clean[len('https://'):]}/ws/telemetry"
    if clean.startswith("http://"):
        return f"ws://{clean[len('http://'):]}/ws/telemetry"
    return "ws://127.0.0.1:8000/ws/telemetry"


def resolve_backend_urls() -> tuple[str, str]:
    """Resolve REST and WebSocket URLs from Streamlit secrets, env vars, or local defaults."""
    api_url: str | None = None
    ws_url: str | None = None

    try:
        import streamlit as st

        if "AURA_API_URL" in st.secrets:
            api_url = str(st.secrets["AURA_API_URL"]).strip()
        if "AURA_WS_URL" in st.secrets:
            ws_url = str(st.secrets["AURA_WS_URL"]).strip()
    except Exception:
        pass

    api_url = (api_url or os.getenv("AURA_API_URL") or "http://127.0.0.1:8000").strip().rstrip("/")
    ws_url = (ws_url or os.getenv("AURA_WS_URL") or _derive_ws_url(api_url)).strip().rstrip("/")
    return api_url, ws_url


class AuraApiError(RuntimeError):
    """Raised when the shared AURA FastAPI backend returns an error or is unreachable."""


class AuraRestClient:
    """Synchronous REST client targeting the exact Phase 3 & Phase 5 FastAPI endpoints."""

    def __init__(self, base_url: str | None = None, timeout_sec: float = 6.0) -> None:
        resolved_api, _ = resolve_backend_urls()
        self.base_url = (base_url or resolved_api).rstrip("/")
        self.timeout_sec = timeout_sec
        self._session = requests.Session()

    def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        url = f"{self.base_url}{path}"
        try:
            resp = self._session.request(
                method,
                url,
                timeout=self.timeout_sec,
                **kwargs,
            )
            resp.raise_for_status()
            return resp.json()
        except requests.RequestException as exc:
            raise AuraApiError(f"{method} {path} failed: {exc}") from exc

    def health(self) -> dict[str, Any]:
        return self._request("GET", "/health")

    def get_graph(self) -> dict[str, Any]:
        return self._request("GET", "/api/v1/graph")

    def get_stressed_subgraph(self, threshold: float = 0.35) -> dict[str, Any]:
        return self._request("GET", "/api/v1/graph/stressed", params={"threshold": threshold})

    def list_nodes(self) -> list[dict[str, Any]]:
        return self._request("GET", "/api/v1/nodes")

    def get_node_detail(self, node_id: str) -> dict[str, Any]:
        return self._request("GET", f"/api/v1/nodes/{node_id}")

    def simulation_status(self) -> dict[str, Any]:
        return self._request("GET", "/api/v1/simulation/status")

    def simulation_step(self, steps: int = 1) -> dict[str, Any]:
        return self._request("POST", "/api/v1/simulation/step", json={"steps": steps})

    def simulation_play(self) -> dict[str, Any]:
        return self._request("POST", "/api/v1/simulation/play")

    def simulation_pause(self) -> dict[str, Any]:
        return self._request("POST", "/api/v1/simulation/pause")

    def simulation_reset(self) -> dict[str, Any]:
        return self._request("POST", "/api/v1/simulation/reset")

    def inject_stress(
        self,
        node_id: str,
        kind: str,
        severity: float = 0.8,
        onset_sec: float = 0.0,
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            "/api/v1/simulation/inject",
            json={
                "node_id": node_id,
                "kind": kind,
                "severity": severity,
                "onset_sec": onset_sec,
            },
        )

    def get_remediation_plans(self) -> dict[str, Any]:
        return self._request("GET", "/api/v1/remediation/plans")

    def dispatch_remediation(self, target_node_ids: list[str] | None = None) -> dict[str, Any]:
        return self._request(
            "POST",
            "/api/v1/remediation/dispatch",
            json={"target_node_ids": target_node_ids},
        )

    def get_resilience(self) -> dict[str, Any]:
        return self._request("GET", "/api/v1/resilience")

    def get_latest_report(self) -> dict[str, Any]:
        return self._request("GET", "/api/v1/reports/latest")


class AuraWebSocketManager:
    """Thread-safe background WebSocket subscriber for `/ws/telemetry`.

    Connects with `auto_advance=false` by default so Streamlit observes shared
    `AuraRuntimeEngine` state without double-stepping alongside the Next.js twin.
    """

    def __init__(
        self,
        ws_url: str | None = None,
        interval_sec: float = 1.0,
        auto_advance: bool = False,
        reconnect_delay_sec: float = 3.0,
    ) -> None:
        _, resolved_ws = resolve_backend_urls()
        base_ws = (ws_url or resolved_ws).rstrip("/")
        sep = "&" if "?" in base_ws else "?"
        adv = "true" if auto_advance else "false"
        self.url = f"{base_ws}{sep}interval_sec={interval_sec}&auto_advance={adv}"
        self.reconnect_delay_sec = reconnect_delay_sec

        self._queue: queue.Queue[dict[str, Any]] = queue.Queue(maxsize=32)
        self._stop_event = threading.Event()
        self._lock = threading.Lock()
        self._ws_app: websocket.WebSocketApp | None = None
        self._thread: threading.Thread | None = None

        self.status: str = "disconnected"
        self.last_error: str | None = None
        self.last_message_time: float | None = None

    def start(self) -> None:
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._run_loop,
                name="aura-ws-listener",
                daemon=True,
            )
            self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        with self._lock:
            if self._ws_app is not None:
                try:
                    self._ws_app.close()
                except Exception:
                    pass
                self._ws_app = None
        self.status = "disconnected"

    def _run_loop(self) -> None:
        while not self._stop_event.is_set():
            self.status = "connecting"

            def on_open(_ws: websocket.WebSocketApp) -> None:
                self.status = "connected"
                self.last_error = None

            def on_message(_ws: websocket.WebSocketApp, message: str) -> None:
                try:
                    payload = json.loads(message)
                    self.last_message_time = time.time()
                    if self._queue.full():
                        try:
                            self._queue.get_nowait()
                        except queue.Empty:
                            pass
                    self._queue.put_nowait(payload)
                except Exception as exc:
                    self.last_error = str(exc)

            def on_error(_ws: websocket.WebSocketApp, error: Any) -> None:
                self.last_error = str(error)
                self.status = "reconnecting"

            def on_close(_ws: websocket.WebSocketApp, _code: Any, _msg: Any) -> None:
                if not self._stop_event.is_set():
                    self.status = "reconnecting"

            ws_app = websocket.WebSocketApp(
                self.url,
                on_open=on_open,
                on_message=on_message,
                on_error=on_error,
                on_close=on_close,
            )
            with self._lock:
                self._ws_app = ws_app

            ws_app.run_forever(ping_interval=20, ping_timeout=10)

            if not self._stop_event.is_set():
                self.status = "reconnecting"
                self._stop_event.wait(self.reconnect_delay_sec)

    def drain_frames(self) -> list[dict[str, Any]]:
        """Non-blocking drain of all queued telemetry frames."""
        frames: list[dict[str, Any]] = []
        while True:
            try:
                frames.append(self._queue.get_nowait())
            except queue.Empty:
                break
        return frames

    def is_stale(self, max_age_sec: float = 10.0) -> bool:
        if self.last_message_time is None:
            return True
        return (time.time() - self.last_message_time) > max_age_sec
