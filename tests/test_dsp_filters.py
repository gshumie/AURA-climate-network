"""Unit tests for batch and streaming DSP filters."""

from __future__ import annotations

import numpy as np

from aura.dsp.filters import BioSignalDSPProcessor, DSPConfig


def test_batch_dsp_separates_vp_and_ap_bands() -> None:
    fs = 20.0
    t = np.arange(0.0, 40.0, 1.0 / fs)
    # Slow VP drift (0.04 Hz) + fast AP-band oscillation (1.5 Hz) + 50 Hz EMI
    vp_true = 12.0 * np.sin(2.0 * np.pi * 0.04 * t)
    ap_true = 18.0 * np.sin(2.0 * np.pi * 1.5 * t)
    raw = -130.0 + vp_true + ap_true + 3.0 * np.sin(2.0 * np.pi * 50.0 * t)

    proc = BioSignalDSPProcessor(DSPConfig(sampling_rate_hz=fs, mains_freq_hz=50.0))
    out = proc.process_batch(raw)

    assert len(out.ap_band_mv) == len(raw)
    assert len(out.vp_trend_mv) == len(raw)
    # VP trend should preserve low-frequency drift and suppress 1.5 Hz
    assert np.std(out.vp_trend_mv) > 4.0
    # AP band should have zero-mean and capture the 1.5 Hz energy
    assert abs(np.mean(out.ap_band_mv)) < 1.0
    assert np.std(out.ap_band_mv) > 8.0


def test_streaming_chunk_processor_maintains_state() -> None:
    fs = 20.0
    t = np.arange(0.0, 30.0, 1.0 / fs)
    raw = -130.0 + 15.0 * np.sin(2.0 * np.pi * 1.2 * t)

    proc = BioSignalDSPProcessor(DSPConfig(sampling_rate_hz=fs))
    chunks = np.array_split(raw, 6)
    outputs = [proc.process_chunk_streaming(c) for c in chunks]

    total_len = sum(len(o.ap_band_mv) for o in outputs)
    assert total_len == len(raw)
    # After warm-up, AP band should show oscillatory amplitude
    assert np.ptp(outputs[-1].ap_band_mv) > 10.0
