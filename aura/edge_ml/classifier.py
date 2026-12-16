"""Compact Edge ML stress classifier and out-of-distribution anomaly detector."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence
import numpy as np
from pydantic import BaseModel, Field
from sklearn.ensemble import IsolationForest
from sklearn.metrics import accuracy_score, f1_score
from sklearn.neural_network import MLPClassifier
from sklearn.preprocessing import StandardScaler

from aura.core.models import (
    BioNodeConfig,
    NetworkConfig,
    RegionConfig,
    StressKind,
    StressScenarioConfig,
)
from aura.dsp.features import BioFeatureWindow, FEATURE_NAMES, extract_stream_features
from aura.simulation.bio_signals import simulate_network


CLASS_LABELS: tuple[StressKind, ...] = (
    StressKind.HEALTHY,
    StressKind.DROUGHT,
    StressKind.PATHOGEN,
    StressKind.TOXIN,
    StressKind.THERMAL,
)


class EdgePrediction(BaseModel):
    """Per-window Edge ML classification and OOD anomaly output."""

    node_id: str
    elapsed_sec: float
    ground_truth_stress: StressKind
    predicted_stress: StressKind
    confidence: float = Field(ge=0.0, le=1.0)
    pre_visual_stress_prob: float = Field(ge=0.0, le=1.0)
    class_probabilities: dict[str, float]
    anomaly_score: float = Field(ge=0.0, le=1.0)
    is_ood_anomaly: bool


@dataclass(frozen=True)
class EdgeTrainingMetrics:
    """Training & evaluation summary for `EdgeStressModel`."""

    train_samples: int
    eval_samples: int
    accuracy: float
    macro_f1: float


def generate_synthetic_training_windows(
    sampling_rate_hz: float = 20.0,
    window_seconds: float = 10.0,
    duration_seconds: float = 90.0,
    seeds: Sequence[int] = (101, 202, 303),
) -> list[BioFeatureWindow]:
    """Generate diverse labeled feature windows across all 5 stress regimes."""
    all_windows: list[BioFeatureWindow] = []
    for seed in seeds:
        nodes = [
            BioNodeConfig(
                node_id=f"TRAIN-{kind.value.upper()}-{seed}",
                species="Pseudotsuga menziesii",
                latitude=47.8,
                longitude=-123.88,
                resting_potential_mv=-132.0,
                stress_scenario=StressScenarioConfig(
                    kind=kind,
                    onset_sec=15.0 if kind != StressKind.HEALTHY else 0.0,
                    severity=0.75 if kind != StressKind.HEALTHY else 0.0,
                ),
            )
            for kind in CLASS_LABELS
        ]
        cfg = NetworkConfig(
            network_name=f"AURA-Train-{seed}",
            sampling_rate_hz=sampling_rate_hz,
            duration_seconds=duration_seconds,
            random_seed=seed,
            region=RegionConfig(
                name="Training Sector",
                bbox=(-123.95, 47.75, -123.80, 47.88),
            ),
            nodes=nodes,
            mycorrhizal_links=[],
        )
        streams = simulate_network(cfg)
        windows = extract_stream_features(
            streams,
            sampling_rate_hz=sampling_rate_hz,
            window_seconds=window_seconds,
            step_seconds=window_seconds,
        )
        all_windows.extend(windows)
    return all_windows


class EdgeStressModel:
    """Compact (32, 16) MLP classifier + IsolationForest OOD anomaly detector."""

    def __init__(self, random_state: int = 42, ood_threshold: float = 0.65) -> None:
        self.random_state = random_state
        self.ood_threshold = ood_threshold
        self.scaler = StandardScaler()
        self.classifier = MLPClassifier(
            hidden_layer_sizes=(32, 16),
            activation="relu",
            alpha=1e-2,
            learning_rate_init=0.005,
            max_iter=600,
            early_stopping=False,
            random_state=random_state,
        )
        self.anomaly_detector = IsolationForest(
            n_estimators=64,
            contamination=0.05,
            random_state=random_state,
        )
        self._label_to_idx = {k: i for i, k in enumerate(CLASS_LABELS)}
        self._is_fitted = False

    def fit(self, windows: Sequence[BioFeatureWindow]) -> EdgeTrainingMetrics:
        """Fit scaler, compact MLP classifier, and IsolationForest OOD detector."""
        if len(windows) < 10:
            raise ValueError("Need at least 10 feature windows to fit EdgeStressModel.")

        x = np.vstack([w.to_vector() for w in windows])
        y = np.array([self._label_to_idx[w.ground_truth_stress] for w in windows], dtype=np.int64)

        # Deterministic 80/20 split for internal evaluation metrics
        rng = np.random.default_rng(self.random_state)
        perm = rng.permutation(len(windows))
        split = max(1, int(0.8 * len(windows)))
        tr_idx, ev_idx = perm[:split], perm[split:]
        if len(ev_idx) == 0:
            ev_idx = tr_idx

        x_tr = self.scaler.fit_transform(x[tr_idx])
        self.classifier.fit(x_tr, y[tr_idx])
        self.anomaly_detector.fit(x_tr)

        x_ev = self.scaler.transform(x[ev_idx])
        y_pred = self.classifier.predict(x_ev)
        acc = float(accuracy_score(y[ev_idx], y_pred))
        macro_f1 = float(f1_score(y[ev_idx], y_pred, average="macro", zero_division=0))

        # Refit on full dataset for deployment
        x_all = self.scaler.fit_transform(x)
        self.classifier.fit(x_all, y)
        self.anomaly_detector.fit(x_all)
        self._is_fitted = True

        return EdgeTrainingMetrics(
            train_samples=len(tr_idx),
            eval_samples=len(ev_idx),
            accuracy=round(acc, 4),
            macro_f1=round(macro_f1, 4),
        )

    def predict_windows(self, windows: Sequence[BioFeatureWindow]) -> list[EdgePrediction]:
        """Run inference + OOD anomaly scoring on extracted feature windows."""
        if not self._is_fitted:
            raise RuntimeError("EdgeStressModel must be fitted before calling predict_windows().")
        if not windows:
            return []

        x = np.vstack([w.to_vector() for w in windows])
        x_scaled = self.scaler.transform(x)

        probs_raw = self.classifier.predict_proba(x_scaled)
        # Map classifier.classes_ indices back to full CLASS_LABELS order
        full_probs = np.zeros((len(windows), len(CLASS_LABELS)), dtype=np.float64)
        for col_idx, cls_id in enumerate(self.classifier.classes_):
            full_probs[:, int(cls_id)] = probs_raw[:, col_idx]

        # IsolationForest decision_function: positive = inlier, negative = outlier
        raw_df = self.anomaly_detector.decision_function(x_scaled)
        # Map to [0..1] where > 0.65 indicates strong OOD anomaly
        anomaly_scores = np.clip(0.5 - raw_df * 1.8, 0.0, 1.0)

        predictions: list[EdgePrediction] = []
        healthy_idx = self._label_to_idx[StressKind.HEALTHY]

        for i, win in enumerate(windows):
            p_vec = full_probs[i]
            best_idx = int(np.argmax(p_vec))
            pred_kind = CLASS_LABELS[best_idx]
            conf = float(p_vec[best_idx])
            stress_prob = float(np.clip(1.0 - p_vec[healthy_idx], 0.0, 1.0))
            anom = float(anomaly_scores[i])

            predictions.append(
                EdgePrediction(
                    node_id=win.node_id,
                    elapsed_sec=win.elapsed_sec,
                    ground_truth_stress=win.ground_truth_stress,
                    predicted_stress=pred_kind,
                    confidence=round(conf, 4),
                    pre_visual_stress_prob=round(stress_prob, 4),
                    class_probabilities={
                        CLASS_LABELS[j].value: round(float(p_vec[j]), 4)
                        for j in range(len(CLASS_LABELS))
                    },
                    anomaly_score=round(anom, 4),
                    is_ood_anomaly=anom >= self.ood_threshold,
                )
            )
        return predictions
