"""Unit tests for spectral (Welch/FFT) and PyWavelets feature extraction."""

from __future__ import annotations

import numpy as np

from aura.core.config import load_network_config
from aura.dsp.features import FEATURE_NAMES, extract_stream_features
from aura.simulation.bio_signals import simulate_network


def test_extract_stream_features_produces_finite_ordered_vectors() -> None:
    cfg = load_network_config("config/default_network.yaml")
    cfg.duration_seconds = 40.0
    streams = simulate_network(cfg)

    windows = extract_stream_features(
        streams,
        sampling_rate_hz=cfg.sampling_rate_hz,
        window_seconds=10.0,
    )
    assert len(windows) == 4 * 4  # 4 nodes * 4 windows

    for win in windows:
        vec = win.to_vector()
        assert vec.shape == (len(FEATURE_NAMES),)
        assert np.all(np.isfinite(vec))
        assert 0.0 <= win.features["spectral_entropy"] <= 1.0
        assert win.features["dwt_detail_l1_energy"] >= 0.0
