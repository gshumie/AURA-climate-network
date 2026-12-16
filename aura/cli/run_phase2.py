"""Phase 2 CLI: DSP Filtering, Wavelet/FFT Feature Extraction, Edge ML & MCU Export."""

from __future__ import annotations

from pathlib import Path
import json
import numpy as np
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
import typer

from aura.core.config import load_network_config
from aura.dsp.features import extract_stream_features
from aura.dsp.filters import BioSignalDSPProcessor, DSPConfig
from aura.edge_ml.classifier import (
    EdgePrediction,
    EdgeStressModel,
    generate_synthetic_training_windows,
)
from aura.edge_ml.export import export_edge_bundle
from aura.simulation.bio_signals import simulate_network

app = typer.Typer(help="AURA Phase 2: Edge ML & Signal Processing Engine CLI")
console = Console()


def _save_dsp_diagnostic_plot(
    raw_mv: np.ndarray,
    ap_band_mv: np.ndarray,
    vp_trend_mv: np.ndarray,
    spike_indices: np.ndarray,
    sampling_rate_hz: float,
    node_id: str,
    out_path: Path,
) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    t = np.arange(len(raw_mv)) / sampling_rate_hz
    fig, axes = plt.subplots(3, 1, figsize=(12, 7.5), sharex=True)
    fig.patch.set_facecolor("#0b1116")

    panels = [
        (raw_mv, "#94a3b8", f"{node_id} — Raw ADC Signal (with 50/60Hz & 1/f noise)", "mV"),
        (vp_trend_mv, "#f59e0b", "Variation Potential (VP) Slow-Wave Trend (< 0.15 Hz)", "mV"),
        (ap_band_mv, "#38bdf8", "Action Potential (AP) Bandpass (0.25–4.5 Hz) + Detected Spikes", "mV"),
    ]
    for idx, (arr, color, title, ylabel) in enumerate(panels):
        ax = axes[idx]
        ax.set_facecolor("#111921")
        ax.plot(t, arr, color=color, linewidth=1.0)
        if idx == 2 and len(spike_indices) > 0:
            ax.scatter(t[spike_indices], arr[spike_indices], color="#f43f5e", s=22, zorder=5, label="AP Spike")
            ax.legend(loc="upper right", fontsize=8, facecolor="#0f172a", labelcolor="#e2e8f0")
        ax.set_ylabel(ylabel, color="#cbd5e1")
        ax.set_title(title, color="#f8fafc", fontsize=10, loc="left")
        ax.tick_params(colors="#94a3b8")

    axes[-1].set_xlabel("Elapsed Time (s)", color="#cbd5e1")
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
        help="Feature extraction window in seconds.",
    ),
    plot: bool = typer.Option(
        True,
        "--plot/--no-plot",
        help="Save DSP decomposition diagnostic plot to output directory.",
    ),
    output_dir: Path = typer.Option(
        Path("data"),
        "--output-dir",
        "-o",
        help="Directory for Phase 2 predictions and edge export artifacts.",
    ),
) -> None:
    """Run DSP filtering, spectral/wavelet feature extraction, Edge ML & MCU export."""
    cfg = load_network_config(config)
    if duration is not None:
        cfg.duration_seconds = duration

    console.print(
        Panel.fit(
            f"[bold cyan]AURA Phase 2: Edge ML & Signal Processing Engine[/bold cyan]\n"
            f"Network: [white]{cfg.network_name}[/white] | Rate: {cfg.sampling_rate_hz} Hz | Window: {window}s",
            border_style="cyan",
        )
    )

    # 1. Train compact Edge ML model on synthetic multi-seed dataset
    train_windows = generate_synthetic_training_windows(
        sampling_rate_hz=cfg.sampling_rate_hz,
        window_seconds=window,
    )
    model = EdgeStressModel(random_state=cfg.random_seed)
    metrics = model.fit(train_windows)
    console.print(
        f"[green]✓[/green] Trained compact Edge MLP (32,16) + IsolationForest on "
        f"[bold]{metrics.train_samples}[/bold] windows | Eval Acc: [bold]{metrics.accuracy:.2%}[/bold] | "
        f"Macro-F1: [bold]{metrics.macro_f1:.3f}[/bold]"
    )

    # 2. Simulate target network and extract DSP + Wavelet + Spectral features
    bio_streams = simulate_network(cfg)
    eval_windows = extract_stream_features(
        bio_streams,
        sampling_rate_hz=cfg.sampling_rate_hz,
        window_seconds=window,
        step_seconds=window,
    )
    predictions = model.predict_windows(eval_windows)
    console.print(f"[green]✓[/green] Extracted & classified [bold]{len(predictions)}[/bold] network windows.")

    # 3. Export predictions, edge manifest, and C header
    output_dir.mkdir(parents=True, exist_ok=True)
    preds_path = output_dir / "edge_predictions.jsonl"
    with preds_path.open("w", encoding="utf-8") as fh:
        for pred in predictions:
            fh.write(json.dumps(pred.model_dump(mode="json")) + "\n")

    export_report = export_edge_bundle(model, output_dir=output_dir / "edge_export")
    console.print(
        f"[green]✓[/green] Exported quantized TinyML bundle ([bold]{export_report.target_mcu}[/bold]): "
        f"{export_report.parameter_count} params | {export_report.int8_size_kb:.2f} KB int8 "
        f"({export_report.compression_ratio}x) | {export_report.mean_inference_us:.1f} µs/window"
    )

    # 4. Optional DSP decomposition plot for AURA-NODE-02 (pathogen burst showcase)
    if plot:
        target_node = "AURA-NODE-02" if "AURA-NODE-02" in bio_streams else sorted(bio_streams)[0]
        raw_arr = np.array([s.raw_adc_mv for s in bio_streams[target_node]], dtype=np.float64)
        dsp = BioSignalDSPProcessor(DSPConfig(sampling_rate_hz=cfg.sampling_rate_hz))
        filtered = dsp.process_batch(raw_arr)
        plot_path = output_dir / "phase2_dsp_decomposition.png"
        _save_dsp_diagnostic_plot(
            raw_mv=filtered.raw_mv,
            ap_band_mv=filtered.ap_band_mv,
            vp_trend_mv=filtered.vp_trend_mv,
            spike_indices=filtered.spike_indices,
            sampling_rate_hz=cfg.sampling_rate_hz,
            node_id=target_node,
            out_path=plot_path,
        )
        console.print(f"[green]✓[/green] Saved DSP diagnostic plot → [underline]{plot_path}[/underline]")

    # 5. Summary table for latest window per node
    latest: dict[str, EdgePrediction] = {}
    for p in predictions:
        latest[p.node_id] = p

    table = Table(title="Latest Edge ML Predictions & OOD Anomaly Scores", show_lines=True)
    table.add_column("Node ID", style="bold cyan")
    table.add_column("Ground Truth", style="dim")
    table.add_column("Predicted", style="bold")
    table.add_column("Confidence", justify="right")
    table.add_column("Stress Prob", justify="right")
    table.add_column("OOD Score", justify="right")
    table.add_column("OOD Flag", justify="center")

    for node_id in sorted(latest):
        p = latest[node_id]
        color = "green" if p.predicted_stress.value == "healthy" else "bold red"
        table.add_row(
            p.node_id,
            p.ground_truth_stress.value.upper(),
            f"[{color}]{p.predicted_stress.value.upper()}[/{color}]",
            f"{p.confidence:.2%}",
            f"{p.pre_visual_stress_prob:.2%}",
            f"{p.anomaly_score:.3f}",
            "[bold yellow]ANOMALY[/bold yellow]" if p.is_ood_anomaly else "OK",
        )
    console.print(table)
    console.print(
        f"Artifacts: [underline]{preds_path}[/underline], "
        f"[underline]{export_report.manifest_path}[/underline], "
        f"[underline]{export_report.c_header_path}[/underline]"
    )


if __name__ == "__main__":
    app()
