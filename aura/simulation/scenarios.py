"""Botanical stress scenario profiles and temporal intensity envelopes."""

from __future__ import annotations

from dataclasses import dataclass
import numpy as np

from aura.core.models import StressKind, StressScenarioConfig


@dataclass(frozen=True)
class StressPhysiologyProfile:
    """Biophysical response signature for each stress regime."""

    ap_rate_hz: float           # Mean action potential firing rate at peak stress
    ap_amplitude_mv: float      # Peak AP depolarization amplitude (mV)
    vp_shift_mv: float          # Sustained variation potential depolarization shift (mV)
    sap_flow_multiplier: float  # Multiplier on baseline sap flow at peak stress
    impedance_multiplier: float # Multiplier on rhizosphere impedance at peak stress
    voc_spike_ppb: float        # Added VOC emission (ppb) at peak stress


STRESS_PROFILES: dict[StressKind, StressPhysiologyProfile] = {
    StressKind.HEALTHY: StressPhysiologyProfile(
        ap_rate_hz=0.015,
        ap_amplitude_mv=22.0,
        vp_shift_mv=0.0,
        sap_flow_multiplier=1.0,
        impedance_multiplier=1.0,
        voc_spike_ppb=2.0,
    ),
    StressKind.DROUGHT: StressPhysiologyProfile(
        ap_rate_hz=0.14,
        ap_amplitude_mv=38.0,
        vp_shift_mv=14.0,
        sap_flow_multiplier=0.28,   # Stomatal closure reduces sap flux
        impedance_multiplier=2.45,  # Dry rhizosphere increases impedance
        voc_spike_ppb=35.0,
    ),
    StressKind.PATHOGEN: StressPhysiologyProfile(
        ap_rate_hz=0.32,            # Rapid burst firing from jasmonate/calcium waves
        ap_amplitude_mv=58.0,
        vp_shift_mv=24.0,
        sap_flow_multiplier=0.72,
        impedance_multiplier=1.35,
        voc_spike_ppb=185.0,        # Strong GLV / terpenoid defense plume
    ),
    StressKind.TOXIN: StressPhysiologyProfile(
        ap_rate_hz=0.22,
        ap_amplitude_mv=46.0,
        vp_shift_mv=32.0,           # Severe membrane depolarization / metabolic collapse
        sap_flow_multiplier=0.45,
        impedance_multiplier=1.80,
        voc_spike_ppb=95.0,
    ),
    StressKind.THERMAL: StressPhysiologyProfile(
        ap_rate_hz=0.26,
        ap_amplitude_mv=48.0,
        vp_shift_mv=18.0,
        sap_flow_multiplier=1.35,   # Initial transpirational surge before cavitation
        impedance_multiplier=1.55,
        voc_spike_ppb=140.0,        # Isoprene heat-shock emission
    ),
}


def compute_stress_envelope(
    elapsed_sec: np.ndarray,
    scenario: StressScenarioConfig,
) -> np.ndarray:
    """Compute a smooth [0..1] stress intensity curve over time.

    Uses a logistic ramp-up after `onset_sec` so transitions are physiologically
    plausible rather than instantaneous step functions.
    """
    if scenario.kind == StressKind.HEALTHY or scenario.severity <= 0.0:
        return np.zeros_like(elapsed_sec, dtype=np.float64)

    # Smooth logistic onset with ~8 second rise time
    tau = 2.5
    raw = 1.0 / (1.0 + np.exp(-(elapsed_sec - scenario.onset_sec - 4.0) / tau))
    # Zero out strictly before onset_sec
    mask = elapsed_sec >= scenario.onset_sec
    envelope = np.where(mask, raw * scenario.severity, 0.0)
    return np.clip(envelope, 0.0, 1.0)
