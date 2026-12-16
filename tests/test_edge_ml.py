"""Integration tests for EdgeStressModel training, OOD anomaly scoring, and MCU export."""

from __future__ import annotations

from pathlib import Path
import json
import numpy as np

from aura.core.config import load_network_config
from aura.core.models import StressKind
from aura.dsp.features import extract_stream_features
from aura.edge_ml.classifier import (
    EdgeStressModel,
    generate_synthetic_training_windows,
)
from aura.edge_ml.export import export_edge_bundle
from aura.simulation.bio_signals import simulate_network


def test_edge_model_training_inference_and_ood_detection(tmp_path: Path) -> None:
    train_windows = generate_synthetic_training_windows(
        sampling_rate_hz=20.0,
        window_seconds=10.0,
        duration_seconds=80.0,
        seeds=(11, 22, 33),
    )
    model = EdgeStressModel(random_state=42)
    metrics = model.fit(train_windows)

    assert metrics.accuracy >= 0.75
    assert metrics.macro_f1 >= 0.70

    # Evaluate on default network
    cfg = load_network_config("config/default_network.yaml")
    cfg.duration_seconds = 80.0
    streams = simulate_network(cfg)
    eval_windows = extract_stream_features(streams, sampling_rate_hz=20.0, window_seconds=10.0)
    preds = model.predict_windows(eval_windows)
    assert len(preds) == len(eval_windows)

    # Check healthy node stays healthy at the end
    healthy_late = [p for p in preds if p.node_id == "AURA-NODE-03" and p.elapsed_sec >= 55.0]
    assert healthy_late[-1].predicted_stress == StressKind.HEALTHY

    # Inject an extreme OOD feature vector and verify anomaly score spikes
    ood_win = eval_windows[0].model_copy(deep=True)
    for k in ood_win.features:
        ood_win.features[k] = float(ood_win.features[k] * 25.0 + 500.0)
    ood_pred = model.predict_windows([ood_win])[0]
    assert ood_pred.is_ood_anomaly is True
    assert ood_pred.anomaly_score >= 0.65

    # Export quantized int8 bundle
    report = export_edge_bundle(model, output_dir=tmp_path)
    assert report.int8_size_kb < report.float32_size_kb
    assert Path(report.manifest_path).exists()
    assert Path(report.c_header_path).exists()
    manifest = json.loads(Path(report.manifest_path).read_text(encoding="utf-8"))
    assert len(manifest["layers"]) >= 2
