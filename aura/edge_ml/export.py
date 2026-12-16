"""TinyML / MCU edge export: int8 quantization, JSON manifest, C header, and latency benchmark."""

from __future__ import annotations

from pathlib import Path
import json
import time
import numpy as np
from pydantic import BaseModel

from aura.dsp.features import FEATURE_NAMES
from aura.edge_ml.classifier import CLASS_LABELS, EdgeStressModel


class EdgeExportReport(BaseModel):
    """Summary of quantized edge deployment artifacts & resource footprint."""

    target_mcu: str
    parameter_count: int
    float32_size_kb: float
    int8_size_kb: float
    compression_ratio: float
    mean_inference_us: float
    manifest_path: str
    c_header_path: str


def _quantize_int8(arr: np.ndarray) -> tuple[np.ndarray, float]:
    """Symmetric per-tensor int8 quantization."""
    max_abs = float(np.max(np.abs(arr)))
    scale = max_abs / 127.0 if max_abs > 1e-12 else 1.0
    q = np.clip(np.round(arr / scale), -127, 127).astype(np.int8)
    return q, scale


def export_edge_bundle(
    model: EdgeStressModel,
    output_dir: Path,
    target_mcu: str = "ESP32-S3 / STM32H7",
) -> EdgeExportReport:
    """Quantize `EdgeStressModel` weights to int8 and export JSON manifest + C header."""
    if not model._is_fitted:
        raise RuntimeError("Cannot export an unfitted EdgeStressModel.")

    output_dir.mkdir(parents=True, exist_ok=True)
    mlp = model.classifier

    total_params = 0
    layers_payload: list[dict] = []
    c_arrays: list[str] = []

    for idx, (w, b) in enumerate(zip(mlp.coefs_, mlp.intercepts_)):
        w_q, w_scale = _quantize_int8(w)
        b_q, b_scale = _quantize_int8(b)
        total_params += int(w.size + b.size)

        layers_payload.append(
            {
                "layer_index": idx,
                "in_features": int(w.shape[0]),
                "out_features": int(w.shape[1]),
                "activation": "relu" if idx < len(mlp.coefs_) - 1 else "softmax",
                "weight_scale": round(w_scale, 8),
                "bias_scale": round(b_scale, 8),
                "weights_int8": w_q.flatten().tolist(),
                "biases_int8": b_q.flatten().tolist(),
            }
        )

        w_vals = ", ".join(str(int(v)) for v in w_q.flatten())
        b_vals = ", ".join(str(int(v)) for v in b_q.flatten())
        c_arrays.append(
            f"static const float AURA_L{idx}_W_SCALE = {w_scale:.8e}f;\n"
            f"static const float AURA_L{idx}_B_SCALE = {b_scale:.8e}f;\n"
            f"static const int8_t AURA_L{idx}_WEIGHTS[{w.size}] = {{ {w_vals} }};\n"
            f"static const int8_t AURA_L{idx}_BIASES[{b.size}] = {{ {b_vals} }};"
        )

    # Benchmark single-sample inference latency
    dummy = np.zeros((1, len(FEATURE_NAMES)), dtype=np.float64)
    n_iters = 500
    t0 = time.perf_counter()
    for _ in range(n_iters):
        _ = mlp.predict_proba(dummy)
    elapsed_us = ((time.perf_counter() - t0) / n_iters) * 1e6

    float32_kb = (total_params * 4) / 1024.0
    int8_kb = (total_params * 1) / 1024.0
    ratio = float32_kb / max(int8_kb, 1e-6)

    manifest = {
        "model_name": "aura-edge-stress-mlp-int8",
        "target_mcu": target_mcu,
        "feature_names": list(FEATURE_NAMES),
        "class_labels": [k.value for k in CLASS_LABELS],
        "scaler": {
            "mean": [round(float(v), 6) for v in model.scaler.mean_],
            "scale": [round(float(v), 6) for v in model.scaler.scale_],
        },
        "layers": layers_payload,
        "footprint": {
            "parameters": total_params,
            "float32_kb": round(float32_kb, 3),
            "int8_kb": round(int8_kb, 3),
            "mean_inference_us": round(elapsed_us, 2),
        },
    }

    manifest_path = output_dir / "edge_manifest.json"
    with manifest_path.open("w", encoding="utf-8") as fh:
        json.dump(manifest, fh, indent=2)

    scaler_mean_str = ", ".join(f"{float(v):.6f}f" for v in model.scaler.mean_)
    scaler_scale_str = ", ".join(f"{float(v):.6f}f" for v in model.scaler.scale_)

    c_header_path = output_dir / "aura_edge_model.h"
    c_header = (
        "#ifndef AURA_EDGE_MODEL_H\n"
        "#define AURA_EDGE_MODEL_H\n\n"
        "#include <stdint.h>\n\n"
        f"#define AURA_NUM_FEATURES {len(FEATURE_NAMES)}\n"
        f"#define AURA_NUM_CLASSES {len(CLASS_LABELS)}\n\n"
        f"static const float AURA_SCALER_MEAN[{len(FEATURE_NAMES)}] = {{ {scaler_mean_str} }};\n"
        f"static const float AURA_SCALER_SCALE[{len(FEATURE_NAMES)}] = {{ {scaler_scale_str} }};\n\n"
        + "\n\n".join(c_arrays)
        + "\n\n#endif // AURA_EDGE_MODEL_H\n"
    )
    c_header_path.write_text(c_header, encoding="utf-8")

    return EdgeExportReport(
        target_mcu=target_mcu,
        parameter_count=total_params,
        float32_size_kb=round(float32_kb, 3),
        int8_size_kb=round(int8_kb, 3),
        compression_ratio=round(ratio, 2),
        mean_inference_us=round(elapsed_us, 2),
        manifest_path=str(manifest_path),
        c_header_path=str(c_header_path),
    )
