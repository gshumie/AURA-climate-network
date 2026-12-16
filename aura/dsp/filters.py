"""Configurable zero-phase and causal streaming DSP filters for phytovoltage signals.

Handles:
- Mains hum notch filtering (50 Hz / 60 Hz + harmonics, adapted safely to Nyquist).
- Bandpass isolation of fast Action Potentials (APs) vs. slow Variation Potentials (VPs).
- Baseline detrending / 1/f pink-noise suppression.
- Refractory-aware spike & burst detection.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import numpy as np
from scipy import signal


@dataclass(frozen=True)
class DSPConfig:
    """Configuration for the AURA electrophysiological DSP pipeline."""

    sampling_rate_hz: float = 20.0
    mains_freq_hz: float = 60.0
    notch_q: float = 30.0
    ap_lowcut_hz: float = 0.25
    ap_highcut_hz: float = 4.5
    vp_cutoff_hz: float = 0.15
    filter_order: int = 3
    spike_threshold_uv_or_mv: float = 12.0  # mV above local baseline
    refractory_sec: float = 1.2


@dataclass
class FilteredBioSignals:
    """Output of the DSP pipeline for a contiguous or streamed window."""

    raw_mv: np.ndarray
    notched_mv: np.ndarray
    detrended_mv: np.ndarray
    ap_band_mv: np.ndarray
    vp_trend_mv: np.ndarray
    spike_indices: np.ndarray
    burst_count: int


def _design_notch_sos(
    sampling_rate_hz: float,
    mains_freq_hz: float,
    q_factor: float,
) -> list[np.ndarray]:
    """Design SOS notch filters for mains fundamental + harmonics below Nyquist.

    When `sampling_rate_hz` is below 2 * mains_freq_hz (e.g., 20 Hz ADC),
    compute the aliased frequency in [0, fs/2] so aliased EMI hum is still attenuated.
    """
    nyq = 0.5 * sampling_rate_hz
    sos_list: list[np.ndarray] = []

    for harmonic in (1, 2):
        target = mains_freq_hz * harmonic
        # Fold frequency into [0, fs/2] if aliased
        folded = abs(target - sampling_rate_hz * round(target / sampling_rate_hz))
        if 0.05 < folded < nyq - 0.05:
            b, a = signal.iirnotch(w0=folded, Q=q_factor, fs=sampling_rate_hz)
            sos_list.append(signal.tf2sos(b, a))
    return sos_list


def _design_bandpass_sos(
    lowcut_hz: float,
    highcut_hz: float,
    sampling_rate_hz: float,
    order: int = 3,
) -> np.ndarray:
    nyq = 0.5 * sampling_rate_hz
    low = max(1e-4, min(lowcut_hz / nyq, 0.95))
    high = max(low + 0.02, min(highcut_hz / nyq, 0.98))
    return signal.butter(order, [low, high], btype="bandpass", output="sos")


def _design_lowpass_sos(
    cutoff_hz: float,
    sampling_rate_hz: float,
    order: int = 2,
) -> np.ndarray:
    nyq = 0.5 * sampling_rate_hz
    wn = max(1e-4, min(cutoff_hz / nyq, 0.95))
    return signal.butter(order, wn, btype="lowpass", output="sos")


def detect_ap_spikes(
    ap_signal: np.ndarray,
    sampling_rate_hz: float,
    threshold_mv: float = 12.0,
    refractory_sec: float = 1.2,
) -> tuple[np.ndarray, int]:
    """Detect Action Potential peaks with refractory period and burst grouping."""
    if len(ap_signal) < 3:
        return np.array([], dtype=np.int64), 0

    distance = max(1, int(round(refractory_sec * sampling_rate_hz)))
    peaks, _ = signal.find_peaks(
        ap_signal,
        height=threshold_mv,
        distance=distance,
        prominence=threshold_mv * 0.45,
    )
    if len(peaks) == 0:
        return peaks, 0

    # Group spikes occurring within 8 seconds of each other into bursts
    burst_gap_samples = int(round(8.0 * sampling_rate_hz))
    burst_count = 1
    for i in range(1, len(peaks)):
        if peaks[i] - peaks[i - 1] > burst_gap_samples:
            burst_count += 1
    return peaks, burst_count


class BioSignalDSPProcessor:
    """Batch (zero-phase) and causal streaming DSP processor for phytovoltage."""

    def __init__(self, config: DSPConfig | None = None) -> None:
        self.config = config or DSPConfig()
        self._notch_sos = _design_notch_sos(
            self.config.sampling_rate_hz,
            self.config.mains_freq_hz,
            self.config.notch_q,
        )
        self._ap_sos = _design_bandpass_sos(
            self.config.ap_lowcut_hz,
            self.config.ap_highcut_hz,
            self.config.sampling_rate_hz,
            self.config.filter_order,
        )
        self._vp_sos = _design_lowpass_sos(
            self.config.vp_cutoff_hz,
            self.config.sampling_rate_hz,
            order=2,
        )
        self.reset_state()

    def reset_state(self) -> None:
        """Reset causal IIR filter states for a new streaming session."""
        self._notch_zi = [signal.sosfilt_zi(sos) for sos in self._notch_sos]
        self._ap_zi = signal.sosfilt_zi(self._ap_sos)
        self._vp_zi = signal.sosfilt_zi(self._vp_sos)
        self._initialized = False

    def process_batch(self, raw_mv: np.ndarray) -> FilteredBioSignals:
        """Zero-phase offline/windowed filtering using `sosfiltfilt`."""
        x = np.asarray(raw_mv, dtype=np.float64)
        if len(x) < 12:
            return FilteredBioSignals(
                raw_mv=x,
                notched_mv=x.copy(),
                detrended_mv=x - np.mean(x) if len(x) else x.copy(),
                ap_band_mv=np.zeros_like(x),
                vp_trend_mv=x.copy(),
                spike_indices=np.array([], dtype=np.int64),
                burst_count=0,
            )

        notched = x.copy()
        for sos in self._notch_sos:
            notched = signal.sosfiltfilt(sos, notched)

        # Slow Variation Potential (VP) + circadian baseline
        vp_trend = signal.sosfiltfilt(self._vp_sos, notched)

        # Detrended signal (suppresses ultra-slow drift & 1/f baseline wander)
        detrended = signal.detrend(notched, type="linear")

        # Action Potential (AP) bandpass
        ap_band = signal.sosfiltfilt(self._ap_sos, notched)

        spikes, bursts = detect_ap_spikes(
            ap_band,
            sampling_rate_hz=self.config.sampling_rate_hz,
            threshold_mv=self.config.spike_threshold_uv_or_mv,
            refractory_sec=self.config.refractory_sec,
        )

        return FilteredBioSignals(
            raw_mv=x,
            notched_mv=notched,
            detrended_mv=detrended,
            ap_band_mv=ap_band,
            vp_trend_mv=vp_trend,
            spike_indices=spikes,
            burst_count=bursts,
        )

    def process_chunk_streaming(self, chunk_mv: np.ndarray) -> FilteredBioSignals:
        """Causal stateful filtering for real-time edge streaming chunks."""
        x = np.asarray(chunk_mv, dtype=np.float64)
        if len(x) == 0:
            return self.process_batch(x)

        if not self._initialized:
            first = x[0]
            self._notch_zi = [signal.sosfilt_zi(sos) * first for sos in self._notch_sos]
            self._ap_zi = signal.sosfilt_zi(self._ap_sos) * 0.0
            self._vp_zi = signal.sosfilt_zi(self._vp_sos) * first
            self._initialized = True

        notched = x.copy()
        for idx, sos in enumerate(self._notch_sos):
            notched, self._notch_zi[idx] = signal.sosfilt(sos, notched, zi=self._notch_zi[idx])

        vp_trend, self._vp_zi = signal.sosfilt(self._vp_sos, notched, zi=self._vp_zi)
        detrended = notched - vp_trend
        ap_band, self._ap_zi = signal.sosfilt(self._ap_sos, detrended, zi=self._ap_zi)

        spikes, bursts = detect_ap_spikes(
            ap_band,
            sampling_rate_hz=self.config.sampling_rate_hz,
            threshold_mv=self.config.spike_threshold_uv_or_mv,
            refractory_sec=self.config.refractory_sec,
        )

        return FilteredBioSignals(
            raw_mv=x,
            notched_mv=notched,
            detrended_mv=detrended,
            ap_band_mv=ap_band,
            vp_trend_mv=vp_trend,
            spike_indices=spikes,
            burst_count=bursts,
        )
