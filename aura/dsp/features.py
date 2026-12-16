"""Spectral, time-frequency (Wavelet), and cross-modal physiological feature extraction."""

from __future__ import annotations

from typing import Sequence
import numpy as np
import pywt
from pydantic import BaseModel
from scipy import signal, stats

from aura.core.models import BioSample, StressKind
from aura.dsp.filters import BioSignalDSPProcessor, DSPConfig


FEATURE_NAMES: tuple[str, ...] = (
    # Time-domain electrophysiology
    "ap_rms_mv",
    "ap_ptp_mv",
    "ap_spike_rate_per_min",
    "ap_burst_count",
    "ap_kurtosis",
    "ap_skewness",
    "vp_mean_mv",
    "vp_slope_mv_per_sec",
    # Frequency-domain (Welch PSD)
    "psd_low_power",       # 0.05 - 0.5 Hz (slow waves / VP)
    "psd_mid_power",       # 0.5 - 2.0 Hz (AP main band)
    "psd_high_power",      # 2.0 - 5.0 Hz (fast bursts)
    "psd_low_high_ratio",
    "spectral_entropy",
    "dominant_freq_hz",
    # Time-frequency (Discrete Wavelet Transform: db4)
    "dwt_approx_energy",
    "dwt_detail_l1_energy",
    "dwt_detail_l2_energy",
    "dwt_detail_l3_energy",
    # Cross-modal physiological & rhizosphere coupling
    "sap_flow_mean",
    "sap_flow_std",
    "impedance_mean",
    "impedance_slope",
    "voc_mean",
    "voc_max",
    "sap_impedance_ratio",
    "voc_sap_ratio",
)


class BioFeatureWindow(BaseModel):
    """Extracted feature vector + metadata for a single node window."""

    node_id: str
    elapsed_sec: float
    ground_truth_stress: StressKind
    stress_intensity: float
    features: dict[str, float]

    def to_vector(self) -> np.ndarray:
        """Return ordered float64 feature vector matching `FEATURE_NAMES`."""
        return np.array([self.features[name] for name in FEATURE_NAMES], dtype=np.float64)


def _compute_spectral_features(
    detrended_mv: np.ndarray,
    sampling_rate_hz: float,
) -> dict[str, float]:
    nperseg = min(len(detrended_mv), max(16, int(round(4.0 * sampling_rate_hz))))
    freqs, psd = signal.welch(
        detrended_mv,
        fs=sampling_rate_hz,
        nperseg=nperseg,
        scaling="density",
    )
    psd = np.maximum(psd, 1e-15)

    def _band_power(f_low: float, f_high: float) -> float:
        mask = (freqs >= f_low) & (freqs < f_high)
        if not np.any(mask):
            return 0.0
        return float(np.trapezoid(psd[mask], freqs[mask]))

    low_p = _band_power(0.05, 0.5)
    mid_p = _band_power(0.5, 2.0)
    high_p = _band_power(2.0, min(5.0, 0.5 * sampling_rate_hz))

    psd_norm = psd / np.sum(psd)
    spec_entropy = float(-np.sum(psd_norm * np.log2(psd_norm + 1e-15)) / np.log2(len(psd_norm) + 1e-15))
    dom_freq = float(freqs[int(np.argmax(psd))])

    return {
        "psd_low_power": low_p,
        "psd_mid_power": mid_p,
        "psd_high_power": high_p,
        "psd_low_high_ratio": float(low_p / (high_p + 1e-6)),
        "spectral_entropy": float(np.clip(spec_entropy, 0.0, 1.0)),
        "dominant_freq_hz": dom_freq,
    }


def _compute_wavelet_features(ap_band_mv: np.ndarray) -> dict[str, float]:
    """Compute 3-level Daubechies-4 (db4) DWT sub-band log-energies."""
    if len(ap_band_mv) < 16:
        return {
            "dwt_approx_energy": 0.0,
            "dwt_detail_l1_energy": 0.0,
            "dwt_detail_l2_energy": 0.0,
            "dwt_detail_l3_energy": 0.0,
        }
    max_lvl = min(3, pywt.dwt_max_level(len(ap_band_mv), pywt.Wavelet("db4").dec_len))
    coeffs = pywt.wavedec(ap_band_mv, wavelet="db4", level=max(1, max_lvl))
    # coeffs = [cA_n, cD_n, ..., cD_1]
    c_a = coeffs[0]
    details = list(reversed(coeffs[1:]))  # [cD_1, cD_2, cD_3]

    def _log_energy(arr: np.ndarray) -> float:
        return float(np.log1p(np.mean(arr**2)))

    return {
        "dwt_approx_energy": _log_energy(c_a),
        "dwt_detail_l1_energy": _log_energy(details[0]) if len(details) > 0 else 0.0,
        "dwt_detail_l2_energy": _log_energy(details[1]) if len(details) > 1 else 0.0,
        "dwt_detail_l3_energy": _log_energy(details[2]) if len(details) > 2 else 0.0,
    }


def extract_window_features(
    samples: Sequence[BioSample],
    processor: BioSignalDSPProcessor | None = None,
    sampling_rate_hz: float = 20.0,
) -> BioFeatureWindow:
    """Extract DSP, spectral, wavelet, and cross-modal features from one window of `BioSample`s."""
    if not samples:
        raise ValueError("Cannot extract features from an empty sample window.")

    proc = processor or BioSignalDSPProcessor(DSPConfig(sampling_rate_hz=sampling_rate_hz))
    raw_arr = np.array([s.raw_adc_mv for s in samples], dtype=np.float64)
    filtered = proc.process_batch(raw_arr)

    ap = filtered.ap_band_mv
    vp = filtered.vp_trend_mv
    win_sec = max(1.0 / sampling_rate_hz, samples[-1].elapsed_sec - samples[0].elapsed_sec + (1.0 / sampling_rate_hz))

    # Time-domain electrophysiology
    ap_rms = float(np.sqrt(np.mean(ap**2)))
    ap_ptp = float(np.ptp(ap))
    spike_rate = float(len(filtered.spike_indices) * (60.0 / win_sec))
    ap_kurt = float(stats.kurtosis(ap, fisher=True, bias=False)) if len(ap) > 3 and np.std(ap) > 1e-9 else 0.0
    ap_skew = float(stats.skew(ap, bias=False)) if len(ap) > 2 and np.std(ap) > 1e-9 else 0.0

    t_axis = np.array([s.elapsed_sec for s in samples], dtype=np.float64)
    vp_slope = float(np.polyfit(t_axis - t_axis[0], vp, 1)[0]) if len(vp) >= 2 else 0.0

    # Spectral & Wavelet
    spec_feats = _compute_spectral_features(filtered.detrended_mv, sampling_rate_hz)
    dwt_feats = _compute_wavelet_features(ap)

    # Cross-modal physiological channels
    sap = np.array([s.sap_flow_cm_hr for s in samples], dtype=np.float64)
    imp = np.array([s.rhizosphere_impedance_kohm for s in samples], dtype=np.float64)
    voc = np.array([s.voc_emission_ppb for s in samples], dtype=np.float64)

    sap_mean = float(np.mean(sap))
    imp_mean = float(np.mean(imp))
    voc_mean = float(np.mean(voc))
    imp_slope = float(np.polyfit(t_axis - t_axis[0], imp, 1)[0]) if len(imp) >= 2 else 0.0

    features: dict[str, float] = {
        "ap_rms_mv": ap_rms,
        "ap_ptp_mv": ap_ptp,
        "ap_spike_rate_per_min": spike_rate,
        "ap_burst_count": float(filtered.burst_count),
        "ap_kurtosis": ap_kurt,
        "ap_skewness": ap_skew,
        "vp_mean_mv": float(np.mean(vp)),
        "vp_slope_mv_per_sec": vp_slope,
        **spec_feats,
        **dwt_feats,
        "sap_flow_mean": sap_mean,
        "sap_flow_std": float(np.std(sap)),
        "impedance_mean": imp_mean,
        "impedance_slope": imp_slope,
        "voc_mean": voc_mean,
        "voc_max": float(np.max(voc)),
        "sap_impedance_ratio": float(sap_mean / (imp_mean + 1e-6)),
        "voc_sap_ratio": float(voc_mean / (sap_mean + 1e-6)),
    }

    # Dominant ground-truth label in window
    stress_vals = [s.stress_intensity for s in samples]
    # Pick last sample's stress regime if intensity >= 0.15 else HEALTHY
    mid_idx = len(samples) // 2
    gt_regime = samples[-1].ground_truth_stress
    if float(np.mean(stress_vals)) < 0.15:
        gt_regime = StressKind.HEALTHY

    return BioFeatureWindow(
        node_id=samples[0].node_id,
        elapsed_sec=round(float(np.mean(t_axis)), 2),
        ground_truth_stress=gt_regime,
        stress_intensity=round(float(np.mean(stress_vals)), 4),
        features=features,
    )


def extract_stream_features(
    bio_streams: dict[str, list[BioSample]],
    sampling_rate_hz: float = 20.0,
    window_seconds: float = 10.0,
    step_seconds: float | None = None,
) -> list[BioFeatureWindow]:
    """Slide a window across all node streams and extract `BioFeatureWindow` records."""
    step_sec = step_seconds if step_seconds is not None else window_seconds
    win_samples = max(4, int(round(window_seconds * sampling_rate_hz)))
    step_samples = max(1, int(round(step_sec * sampling_rate_hz)))
    processor = BioSignalDSPProcessor(DSPConfig(sampling_rate_hz=sampling_rate_hz))

    windows: list[BioFeatureWindow] = []
    for node_id in sorted(bio_streams):
        samples = bio_streams[node_id]
        for start in range(0, len(samples) - win_samples + 1, step_samples):
            chunk = samples[start : start + win_samples]
            windows.append(
                extract_window_features(
                    chunk,
                    processor=processor,
                    sampling_rate_hz=sampling_rate_hz,
                )
            )
    windows.sort(key=lambda w: (w.elapsed_sec, w.node_id))
    return windows
