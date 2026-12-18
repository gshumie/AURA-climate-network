"""AURA: Cognitive Bio-Synchronous Climate Network — Streamlit Scientific Dashboard.

Connects to the shared FastAPI REST & WebSocket (`/ws/telemetry`) backend
without duplicating simulation state.
"""

from __future__ import annotations

import json
import time
from typing import Any

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from client import AuraApiError, AuraRestClient, AuraWebSocketManager, resolve_backend_urls

STRESS_COLORS: dict[str, str] = {
    "healthy": "#10b981",
    "drought": "#f59e0b",
    "pathogen": "#f43f5e",
    "toxin": "#a855f7",
    "thermal": "#fb923c",
}

st.set_page_config(
    page_title="AURA | Scientific Telemetry & Resilience Console",
    page_icon="🌿",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    .block-container { padding-top: 1.2rem; padding-bottom: 1.5rem; }
    [data-testid="stMetricValue"] { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_resource
def get_ws_manager(ws_url: str) -> AuraWebSocketManager:
    mgr = AuraWebSocketManager(ws_url=ws_url, interval_sec=1.0, auto_advance=False)
    mgr.start()
    return mgr


def _init_session_state() -> None:
    if "history" not in st.session_state:
        st.session_state.history = []
    if "latest_frame" not in st.session_state:
        st.session_state.latest_frame = None
    if "latest_report" not in st.session_state:
        st.session_state.latest_report = None


def _record_history(frame: dict[str, Any]) -> None:
    graph = frame.get("graph", {})
    nodes = list(graph.get("nodes", {}).values())
    resilience = frame.get("resilience") or {}
    contagion = frame.get("contagion") or {}
    mean_ews = (
        sum(n.get("early_warning_score", 0.0) for n in nodes) / max(1, len(nodes))
    )
    entry = {
        "step_index": frame.get("step_index", 0),
        "elapsed_sec": frame.get("elapsed_sec", 0.0),
        "resilience_index": resilience.get(
            "biodiversity_resilience_index",
            contagion.get("network_resilience_index", 0.0),
        ),
        "avoided_kg_co2e": resilience.get("estimated_avoided_carbon_loss_kg_co2e", 0.0),
        "mean_ews": round(mean_ews, 4),
        "stressed_nodes": len(contagion.get("stressed_node_ids", [])),
    }
    hist: list[dict[str, Any]] = st.session_state.history
    if not hist or hist[-1]["step_index"] != entry["step_index"] or hist[-1]["stressed_nodes"] != entry["stressed_nodes"]:
        hist.append(entry)
        if len(hist) > 120:
            st.session_state.history = hist[-120:]


def _build_topology_figure(graph: dict[str, Any], contagion: dict[str, Any]) -> go.Figure:
    nodes: dict[str, dict[str, Any]] = graph.get("nodes", {})
    edges: list[dict[str, Any]] = graph.get("edges", [])

    fig = go.Figure()

    # Draw edges
    for edge in edges:
        src = nodes.get(edge["source"])
        dst = nodes.get(edge["target"])
        if not src or not dst:
            continue
        is_myco = edge.get("kind") == "mycorrhizal"
        fig.add_trace(
            go.Scatter3d(
                x=[src["longitude"], dst["longitude"]],
                y=[src["latitude"], dst["latitude"]],
                z=[src["elevation_m"], dst["elevation_m"]],
                mode="lines",
                line=dict(
                    color="#2dd4bf" if is_myco else "#64748b",
                    width=5 if is_myco else 2,
                ),
                opacity=0.85 if is_myco else 0.45,
                hoverinfo="text",
                text=f"{edge['source']} → {edge['target']} ({edge['kind']}, cond={edge['conductivity']})",
                showlegend=False,
            )
        )

    # Draw nodes
    stressed_set = set(contagion.get("stressed_node_ids", []))
    node_list = [nodes[nid] for nid in sorted(nodes)]
    if node_list:
        fig.add_trace(
            go.Scatter3d(
                x=[n["longitude"] for n in node_list],
                y=[n["latitude"] for n in node_list],
                z=[n["elevation_m"] for n in node_list],
                mode="markers+text",
                text=[
                    f"{n['node_id']} ★" if n.get("is_mother_tree") else n["node_id"]
                    for n in node_list
                ],
                textposition="top center",
                marker=dict(
                    size=[11 + n.get("centrality_score", 0.0) * 10 for n in node_list],
                    color=[
                        STRESS_COLORS.get(n.get("predicted_stress", "healthy"), "#10b981")
                        for n in node_list
                    ],
                    symbol=[
                        "diamond" if n.get("is_mother_tree") else "circle"
                        for n in node_list
                    ],
                    line=dict(
                        color=[
                            "#ffffff" if n["node_id"] in stressed_set else "#0f172a"
                            for n in node_list
                        ],
                        width=2,
                    ),
                ),
                hovertext=[
                    (
                        f"<b>{n['node_id']}</b> ({n['species']})<br>"
                        f"Stress: {n['predicted_stress'].upper()}<br>"
                        f"EWS: {n['early_warning_score']:.2f} | Contagion: {n['contagion_risk']:.2f}<br>"
                        f"OOD: {n['anomaly_score']:.2f} | NDVI: {n['ndvi']:.3f}"
                    )
                    for n in node_list
                ],
                hoverinfo="text",
                showlegend=False,
            )
        )

    fig.update_layout(
        template="plotly_dark",
        paper_bgcolor="#070d14",
        plot_bgcolor="#070d14",
        margin=dict(l=0, r=0, t=10, b=0),
        height=430,
        scene=dict(
            xaxis_title="Longitude",
            yaxis_title="Latitude",
            zaxis_title="Elevation (m)",
            bgcolor="#070d14",
        ),
    )
    return fig


def _build_waveform_figure(points: list[dict[str, Any]], node_id: str) -> go.Figure:
    fig = go.Figure()
    if not points:
        fig.update_layout(
            template="plotly_dark",
            height=260,
            title=f"No waveform samples for {node_id}",
        )
        return fig

    t = [p["elapsed_sec"] for p in points]
    raw = [p["raw_adc_mv"] for p in points]
    bio = [p["bio_potential_mv"] for p in points]
    spikes = [p for p in points if p.get("action_potential_spike")]

    fig.add_trace(
        go.Scatter(
            x=t,
            y=raw,
            mode="lines",
            name="Raw ADC (mV)",
            line=dict(color="#475569", width=1),
        )
    )
    fig.add_trace(
        go.Scatter(
            x=t,
            y=bio,
            mode="lines",
            name="Filtered Bio-Potential (mV)",
            line=dict(color="#38bdf8", width=2),
        )
    )
    if spikes:
        fig.add_trace(
            go.Scatter(
                x=[s["elapsed_sec"] for s in spikes],
                y=[s["bio_potential_mv"] for s in spikes],
                mode="markers",
                name="AP Spike",
                marker=dict(color="#f43f5e", size=8),
            )
        )

    fig.update_layout(
        template="plotly_dark",
        paper_bgcolor="#070d14",
        plot_bgcolor="#0b1116",
        height=270,
        margin=dict(l=10, r=10, t=32, b=10),
        title=f"Phytovoltage & Action Potential Waveform — {node_id}",
        xaxis_title="Elapsed Time (s)",
        yaxis_title="mV",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0),
    )
    return fig


def main() -> None:
    _init_session_state()
    api_url, ws_url = resolve_backend_urls()
    client = AuraRestClient(base_url=api_url, timeout_sec=6.0)
    ws_mgr = get_ws_manager(ws_url)

    # Drain any new WebSocket frames into session state
    new_frames = ws_mgr.drain_frames()
    for frm in new_frames:
        st.session_state.latest_frame = frm
        _record_history(frm)

    # Sidebar: Connection status & simulation controls
    with st.sidebar:
        st.markdown("## 🌿 AURA Control Console")
        st.caption(f"REST: `{api_url}`")
        st.caption(f"WS: `{ws_mgr.url.split('?')[0]}`")

        health_data: dict[str, Any] | None = None
        rest_error: str | None = None
        try:
            health_data = client.health()
        except AuraApiError as exc:
            rest_error = str(exc)

        if health_data:
            st.success(f"REST Online • {health_data['network_name']}")
        else:
            st.error("REST Offline / Unreachable")
            if rest_error:
                st.caption(rest_error)

        ws_state = ws_mgr.status
        stale_flag = ws_mgr.is_stale(10.0)
        if ws_state == "connected" and not stale_flag:
            st.info("WebSocket: CONNECTED (Live)")
        elif ws_state == "connected" and stale_flag:
            st.warning("WebSocket: CONNECTED (Awaiting frame)")
        else:
            st.warning(f"WebSocket: {ws_state.upper()}")

        auto_refresh = st.checkbox("Auto-refresh live stream", value=True)
        refresh_sec = st.slider("Refresh cadence (s)", 1.0, 5.0, 1.5, 0.5)

        st.divider()
        st.markdown("### Simulation Controls")
        c1, c2 = st.columns(2)
        if c1.button("▶ Play", use_container_width=True, disabled=health_data is None):
            try:
                client.simulation_play()
                st.rerun()
            except AuraApiError as exc:
                st.error(str(exc))
        if c2.button("⏸ Pause", use_container_width=True, disabled=health_data is None):
            try:
                client.simulation_pause()
                st.rerun()
            except AuraApiError as exc:
                st.error(str(exc))

        c3, c4 = st.columns(2)
        if c3.button("⏭ Step +1", use_container_width=True, disabled=health_data is None):
            try:
                client.simulation_step(1)
                st.rerun()
            except AuraApiError as exc:
                st.error(str(exc))
        if c4.button("↺ Reset", use_container_width=True, disabled=health_data is None):
            try:
                client.simulation_reset()
                st.session_state.history = []
                st.rerun()
            except AuraApiError as exc:
                st.error(str(exc))

    # Header
    st.title("AURA: Cognitive Bio-Synchronous Climate Network")
    st.caption(
        "Scientific Monitoring & Autonomous Remediation Console — synchronized with the shared FastAPI & Next.js 3D Spatial Twin backend."
    )

    if health_data is None:
        st.warning(
            "Waiting for the shared FastAPI backend. Start it locally with "
            "`python -m aura.cli.run_phase3 --host 127.0.0.1 --port 8000` "
            "or configure `AURA_API_URL` in Streamlit Secrets."
        )
        return

    # Fetch authoritative snapshot via REST (or combine with latest WS frame)
    try:
        graph_resp = client.get_graph()
        sim_status = client.simulation_status()
        resilience = client.get_resilience()
        remediation_plan = client.get_remediation_plans()
    except AuraApiError as exc:
        st.error(f"Failed to fetch backend state: {exc}")
        return

    graph = graph_resp["graph"]
    contagion = graph_resp["contagion"]
    nodes_dict: dict[str, dict[str, Any]] = graph.get("nodes", {})
    node_ids = sorted(nodes_dict.keys())

    # Record REST snapshot into session history if WS hasn't already recorded this step
    _record_history(
        {
            "step_index": sim_status["current_step"],
            "elapsed_sec": sim_status["elapsed_sec"],
            "graph": graph,
            "contagion": contagion,
            "resilience": resilience,
        }
    )

    # Top KPI Strip
    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric(
        "Simulation Step",
        f"{sim_status['current_step'] + 1} / {max(1, sim_status['total_steps'])}",
        f"{sim_status['elapsed_sec']:.0f}s elapsed",
    )
    k2.metric(
        "Biodiversity Resilience",
        f"{resilience['biodiversity_resilience_index'] * 100:.1f}%",
        f"Mother Pres: {resilience['mother_tree_preservation_score'] * 100:.0f}%",
    )
    k3.metric(
        "Avoided Carbon Loss",
        f"{resilience['estimated_avoided_carbon_loss_kg_co2e']:.0f} kg CO₂e",
        f"{resilience['estimated_avoided_carbon_loss_tco2e']:.3f} tCO₂e",
    )
    k4.metric(
        "Stressed Nodes",
        f"{len(contagion['stressed_node_ids'])} / {len(node_ids)}",
        f"Highest: {contagion.get('highest_risk_node_id') or 'None'}",
    )
    k5.metric(
        "Intervention ROI",
        f"{resilience['intervention_roi_kg_co2e_per_usd']:.2f} kg/$",
        f"Active: {resilience['active_interventions']} | Done: {resilience['completed_interventions']}",
    )

    # Tabs for clean scientific organization
    tab_topo, tab_telem, tab_remed, tab_hist, tab_report = st.tabs(
        [
            "🌐 Network Topology & Stress",
            "⚡ Live Telemetry & Edge ML",
            "🛡️ Remediation & Resilience",
            "📈 Session Analytics",
            "📄 Diagnostic Report",
        ]
    )

    with tab_topo:
        col_map, col_inj = st.columns([2.2, 1.0])
        with col_map:
            st.plotly_chart(
                _build_topology_figure(graph, contagion),
                use_container_width=True,
            )
        with col_inj:
            st.subheader("Stress Scenario Injector")
            with st.form("stress_inject_form"):
                target_node = st.selectbox("Target Bio-Node", node_ids)
                stress_kind = st.selectbox(
                    "Stress Regime",
                    ["healthy", "drought", "pathogen", "toxin", "thermal"],
                    index=2,
                )
                severity = st.slider("Severity", 0.0, 1.0, 0.85, 0.05)
                onset_sec = st.number_input("Onset (sec)", min_value=0.0, value=0.0, step=5.0)
                submitted = st.form_submit_button("Inject Stress", use_container_width=True)
                if submitted:
                    try:
                        client.inject_stress(
                            node_id=target_node,
                            kind=stress_kind,
                            severity=float(severity),
                            onset_sec=float(onset_sec),
                        )
                        st.success(f"Injected {stress_kind.upper()} on {target_node}")
                        st.rerun()
                    except AuraApiError as exc:
                        st.error(str(exc))

            st.markdown("#### Active Contagion Vectors")
            vectors = contagion.get("active_vectors", [])
            if vectors:
                st.dataframe(pd.DataFrame(vectors), use_container_width=True, hide_index=True)
            else:
                st.caption("No active mycorrhizal contagion vectors above threshold.")

        st.subheader("Bio-Node Status Matrix")
        node_rows = [nodes_dict[nid] for nid in node_ids]
        df_nodes = pd.DataFrame(node_rows)[
            [
                "node_id",
                "species",
                "is_mother_tree",
                "predicted_stress",
                "early_warning_score",
                "contagion_risk",
                "anomaly_score",
                "sap_flow_cm_hr",
                "impedance_kohm",
                "voc_ppb",
                "ndvi",
            ]
        ]
        st.dataframe(df_nodes, use_container_width=True, hide_index=True)

    with tab_telem:
        selected_nid = st.selectbox("Inspect Bio-Node", node_ids, key="inspect_node_select")
        try:
            detail = client.get_node_detail(selected_nid)
        except AuraApiError as exc:
            st.error(str(exc))
            detail = None

        if detail:
            ws_waveforms = (
                (st.session_state.latest_frame or {}).get("latest_waveforms", {}).get(selected_nid)
            )
            waveform_pts = ws_waveforms or detail.get("recent_waveform", [])
            st.plotly_chart(
                _build_waveform_figure(waveform_pts, selected_nid),
                use_container_width=True,
            )

            c_ml, c_dsp = st.columns(2)
            with c_ml:
                st.markdown("#### Edge ML Classification & OOD")
                pred = detail.get("latest_prediction")
                if pred:
                    st.write(
                        f"**Predicted:** `{pred['predicted_stress'].upper()}` | "
                        f"**Confidence:** `{pred['confidence']:.2%}` | "
                        f"**OOD Score:** `{pred['anomaly_score']:.3f}`"
                    )
                    probs = pred.get("class_probabilities", {})
                    fig_prob = go.Figure(
                        go.Bar(
                            x=list(probs.keys()),
                            y=list(probs.values()),
                            marker_color=[STRESS_COLORS.get(k, "#38bdf8") for k in probs],
                        )
                    )
                    fig_prob.update_layout(
                        template="plotly_dark",
                        height=230,
                        margin=dict(l=10, r=10, t=20, b=10),
                        yaxis_range=[0, 1],
                    )
                    st.plotly_chart(fig_prob, use_container_width=True)
            with c_dsp:
                st.markdown("#### DSP, Wavelet & Bio-Satellite Fusion")
                fused = detail.get("latest_fused") or {}
                feats = (detail.get("latest_features") or {}).get("features", {})
                metrics_df = pd.DataFrame(
                    [
                        ("AP Spike Rate (/min)", fused.get("spike_rate_per_min", 0.0)),
                        ("Dominant Freq (Hz)", feats.get("dominant_freq_hz", 0.0)),
                        ("Spectral Entropy", feats.get("spectral_entropy", 0.0)),
                        ("DWT L1 Energy", feats.get("dwt_detail_l1_energy", 0.0)),
                        ("Bio-Satellite Divergence", fused.get("bio_satellite_divergence", 0.0)),
                        ("Sentinel NDVI", fused.get("ndvi", 0.0)),
                        ("Land Surface Temp (°C)", fused.get("lst_celsius", 0.0)),
                        ("Vapor Pressure Deficit (kPa)", fused.get("vpd_kpa", 0.0)),
                    ],
                    columns=["Metric", "Value"],
                )
                st.dataframe(metrics_df, use_container_width=True, hide_index=True)

    with tab_remed:
        st.subheader("Autonomous Remediation Dispatch")
        actions = remediation_plan.get("actions", [])
        route_order = remediation_plan.get("route_node_order", [])
        st.write(
            f"**Priority Route:** `{' → '.join(route_order) if route_order else 'All nodes healthy'}` | "
            f"**Total Cost:** `${remediation_plan.get('total_estimated_cost_usd', 0.0):.0f}` | "
            f"**Mean Expected Stress Reduction:** `{remediation_plan.get('mean_expected_stress_reduction', 0.0):.0%}`"
        )

        col_d1, col_d2 = st.columns([2, 1])
        with col_d1:
            selected_targets = st.multiselect(
                "Target Nodes (leave empty to dispatch full priority route)",
                options=route_order,
                default=[],
            )
        with col_d2:
            st.write("")
            if st.button("🚀 Dispatch Remediation", use_container_width=True):
                try:
                    targets = selected_targets if selected_targets else None
                    client.dispatch_remediation(target_node_ids=targets)
                    st.success("Remediation dispatched to AuraRuntimeEngine.")
                    st.rerun()
                except AuraApiError as exc:
                    st.error(str(exc))

        if actions:
            st.dataframe(
                pd.DataFrame(actions)[
                    [
                        "node_id",
                        "stress_kind",
                        "protocol",
                        "status",
                        "priority_score",
                        "estimated_cost_usd",
                        "expected_stress_reduction",
                        "containment_lead_time_min",
                        "ticks_remaining",
                    ]
                ],
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.info("No stressed nodes currently require remediation.")

    with tab_hist:
        st.subheader("Session Telemetry & Resilience Trajectory")
        hist = st.session_state.history
        if len(hist) >= 2:
            df_hist = pd.DataFrame(hist)
            fig_hist = go.Figure()
            fig_hist.add_trace(
                go.Scatter(
                    x=df_hist["elapsed_sec"],
                    y=df_hist["resilience_index"],
                    mode="lines+markers",
                    name="Biodiversity Resilience Index",
                    line=dict(color="#10b981", width=2),
                )
            )
            fig_hist.add_trace(
                go.Scatter(
                    x=df_hist["elapsed_sec"],
                    y=df_hist["mean_ews"],
                    mode="lines+markers",
                    name="Mean Early Warning Score",
                    line=dict(color="#f59e0b", width=2),
                )
            )
            fig_hist.update_layout(
                template="plotly_dark",
                height=320,
                xaxis_title="Simulation Elapsed (s)",
                yaxis_range=[0, 1.05],
            )
            st.plotly_chart(fig_hist, use_container_width=True)
            st.dataframe(df_hist, use_container_width=True, hide_index=True)
        else:
            st.info("Step or play the simulation to accumulate session trajectory metrics.")

    with tab_report:
        st.subheader("Incident & Resilience Diagnostic Report")
        if st.button("🔄 Refresh Latest Report"):
            try:
                st.session_state.latest_report = client.get_latest_report()
            except AuraApiError as exc:
                st.error(str(exc))

        report = st.session_state.latest_report
        if report is None:
            try:
                report = client.get_latest_report()
                st.session_state.latest_report = report
            except AuraApiError as exc:
                st.error(str(exc))

        if report:
            st.markdown(report["markdown_body"])
            dl1, dl2 = st.columns(2)
            dl1.download_button(
                "⬇ Download Markdown Report",
                data=report["markdown_body"],
                file_name=f"{report['report_id']}.md",
                mime="text/markdown",
                use_container_width=True,
            )
            dl2.download_button(
                "⬇ Download JSON Report",
                data=json.dumps(report, indent=2),
                file_name=f"{report['report_id']}.json",
                mime="application/json",
                use_container_width=True,
            )

    if auto_refresh and sim_status.get("is_playing"):
        time.sleep(refresh_sec)
        st.rerun()


if __name__ == "__main__":
    main()
