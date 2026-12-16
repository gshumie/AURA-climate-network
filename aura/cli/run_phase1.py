"""Phase 1 CLI: Bio-Signal Telemetry Simulation & Satellite Fusion Engine."""

from __future__ import annotations

from pathlib import Path
import json
import pandas as pd
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
import typer

from aura.core.config import load_network_config
from aura.core.models import FusedTelemetryFrame
from aura.satellite.fusion import BioSatelliteFusionEngine
from aura.simulation.bio_signals import simulate_network

app = typer.Typer(help="AURA Phase 1: Bio-Signal Simulation & Satellite Fusion CLI")
console = Console()


def _save_waveform_plot(
    bio_df: pd.DataFrame,
    fused_frames: list[FusedTelemetryFrame],
    out_path: Path,
) -> None:
    """Render multi-node electrophysiology & early-warning fusion plot."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    node_ids = sorted(bio_df["node_id"].unique())
    fig, axes = plt.subplots(len(node_ids) + 1, 1, figsize=(12, 2.6 * (len(node_ids) + 1)), sharex=True)
    fig.patch.set_facecolor("#0b1116")

    for idx, node_id in enumerate(node_ids):
        ax = axes[idx]
        ax.set_facecolor("#111921")
        sub = bio_df[bio_df["node_id"] == node_id]
        ax.plot(sub["elapsed_sec"], sub["raw_adc_mv"], color="#334155", linewidth=0.5, alpha=0.6, label="Raw ADC (mV)")
        ax.plot(sub["elapsed_sec"], sub["bio_potential_mv"], color="#38bdf8", linewidth=1.1, label="Bio-Potential (mV)")
        spikes = sub[sub["action_potential_spike"]]
        if not spikes.empty:
            ax.scatter(spikes["elapsed_sec"], spikes["bio_potential_mv"], color="#f43f5e", s=10, zorder=5, label="AP Spike")
        ax.set_ylabel("mV", color="#cbd5e1")
        ax.set_title(f"{node_id} — Electrophysiology", color="#f8fafc", fontsize=10, loc="left")
        ax.tick_params(colors="#94a3b8")
        ax.legend(loc="upper right", fontsize=8, facecolor="#0f172a", labelcolor="#e2e8f0")

    ax_ews = axes[-1]
    ax_ews.set_facecolor("#111921")
    fused_df = pd.DataFrame([f.model_dump() for f in fused_frames])
    for node_id in node_ids:
        sub_f = fused_df[fused_df["node_id"] == node_id]
        ax_ews.plot(sub_f["elapsed_sec"], sub_f["early_warning_score"], marker="o", markersize=3, label=f"{node_id} EWS")
    ax_ews.set_ylabel("Early Warning [0-1]", color="#cbd5e1")
    ax_ews.set_xlabel("Elapsed Time (s)", color="#cbd5e1")
    ax_ews.set_title("Bio-Satellite Early Warning Score (Pre-Visual Stress)", color="#f8fafc", fontsize=10, loc="left")
    ax_ews.set_ylim(-0.05, 1.05)
    ax_ews.tick_params(colors="#94a3b8")
    ax_ews.legend(loc="upper left", fontsize=8, ncol=2, facecolor="#0f172a", labelcolor="#e2e8f0")

    plt.tight_layout()
    plt.savefig(out_path, dpi=150, facecolor=fig.get_facecolor())
    plt.close(fig)


@app.command()
def main(
    config: Path = typer.Option(
        Path("config/default_network.yaml"),
        "--config",
        "-c",
        help="Path to AURA network YAML configuration.",
    ),
    duration: float | None = typer.Option(
        None,
        "--duration",
        "-d",
        help="Override simulation duration in seconds.",
    ),
    window: float = typer.Option(
        10.0,
        "--window",
        "-w",
        help="Fusion aggregation window in seconds.",
    ),
    live_weather: bool = typer.Option(
        False,
        "--live-weather",
        help="Query Open-Meteo live API for node coordinates.",
    ),
    stac_check: bool = typer.Option(
        False,
        "--stac-check",
        help="Query Element84 Earth Search STAC API for Sentinel-2 L2A scenes.",
    ),
    plot: bool = typer.Option(
        True,
        "--plot/--no-plot",
        help="Save waveform & early-warning PNG plot to output directory.",
    ),
    output_dir: Path = typer.Option(
        Path("data"),
        "--output-dir",
        "-o",
        help="Directory for exported telemetry files.",
    ),
) -> None:
    """Run the AURA Phase 1 bio-signal simulation and satellite fusion pipeline."""
    cfg = load_network_config(config)
    if duration is not None:
        cfg.duration_seconds = duration
    if live_weather:
        cfg.use_live_weather = True

    console.print(
        Panel.fit(
            f"[bold cyan]AURA: Cognitive Bio-Synchronous Climate Network[/bold cyan]\n"
            f"Network: [white]{cfg.network_name}[/white] | Sector: [green]{cfg.region.name}[/green]\n"
            f"Nodes: {len(cfg.nodes)} | Mycorrhizal Links: {len(cfg.mycorrhizal_links)} | "
            f"Rate: {cfg.sampling_rate_hz} Hz | Duration: {cfg.duration_seconds}s",
            border_style="cyan",
        )
    )

    # 1. Bio-electrophysiology & mycorrhizal simulation
    bio_streams = simulate_network(cfg)
    total_samples = sum(len(v) for v in bio_streams.values())
    console.print(f"[green]✓[/green] Simulated [bold]{total_samples:,}[/bold] high-frequency bio-telemetry samples.")

    # 2. Bio-Satellite fusion
    fusion_engine = BioSatelliteFusionEngine(cfg)
    if stac_check:
        stac_info = fusion_engine.sentinel.fetch_stac_scene_count(cfg.region.bbox)
        console.print(
            f"[cyan]🛰  Sentinel-2 STAC[/cyan]: {stac_info['scenes_found']} scenes found "
            f"(latest: {stac_info['latest_scene_id']})"
        )

    fused_frames = fusion_engine.fuse_streams(bio_streams, window_seconds=window)
    console.print(f"[green]✓[/green] Generated [bold]{len(fused_frames)}[/bold] fused bio-satellite windows ({window}s).")

    # 3. Export artifacts
    output_dir.mkdir(parents=True, exist_ok=True)
    bio_rows = [s.model_dump(mode="json") for samples in bio_streams.values() for s in samples]
    bio_df = pd.DataFrame(bio_rows)
    bio_csv = output_dir / "bio_samples.csv"
    bio_df.to_csv(bio_csv, index=False)

    fused_jsonl = output_dir / "fused_telemetry.jsonl"
    with fused_jsonl.open("w", encoding="utf-8") as fh:
        for frame in fused_frames:
            fh.write(json.dumps(frame.model_dump(mode="json")) + "\n")

    if plot:
        plot_path = output_dir / "phase1_waveforms.png"
        _save_waveform_plot(bio_df, fused_frames, plot_path)
        console.print(f"[green]✓[/green] Saved waveform plot → [underline]{plot_path}[/underline]")

    # 4. Print latest-window summary table per node
    latest_by_node: dict[str, FusedTelemetryFrame] = {}
    for frame in fused_frames:
        latest_by_node[frame.node_id] = frame

    table = Table(title="Latest Fused Bio-Satellite Node Telemetry", show_lines=True)
    table.add_column("Node ID", style="bold cyan")
    table.add_column("Species", style="dim")
    table.add_column("Mean mV", justify="right")
    table.add_column("AP/min", justify="right")
    table.add_column("Sap cm/h", justify="right")
    table.add_column("Imped kΩ", justify="right")
    table.add_column("VOC ppb", justify="right")
    table.add_column("NDVI", justify="right")
    table.add_column("Divergence", justify="right")
    table.add_column("EWS", justify="right")
    table.add_column("Regime", style="bold")

    for node_id in sorted(latest_by_node):
        f = latest_by_node[node_id]
        regime_color = "green" if f.predicted_regime.value == "healthy" else "bold red"
        table.add_row(
            f.node_id,
            f.species,
            f"{f.mean_bio_potential_mv:.1f}",
            f"{f.spike_rate_per_min:.1f}",
            f"{f.mean_sap_flow_cm_hr:.1f}",
            f"{f.mean_impedance_kohm:.1f}",
            f"{f.mean_voc_ppb:.1f}",
            f"{f.ndvi:.3f}",
            f"{f.bio_satellite_divergence:.2f}",
            f"{f.early_warning_score:.2f}",
            f"[{regime_color}]{f.predicted_regime.value.upper()}[/{regime_color}]",
        )

    console.print(table)
    console.print(
        f"Exports written to [underline]{bio_csv}[/underline] and [underline]{fused_jsonl}[/underline]."
    )


if __name__ == "__main__":
    app()
