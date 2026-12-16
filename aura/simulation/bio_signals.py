"""High-fidelity synthetic plant electrophysiology & sensor-fusion generator."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import numpy as np

from aura.core.models import (
    BioNodeConfig,
    BioSample,
    MycorrhizalLinkConfig,
    NetworkConfig,
    StressKind,
)
from aura.simulation.mycorrhizal import propagate_mycorrhizal_signals
from aura.simulation.scenarios import STRESS_PROFILES, compute_stress_envelope


def _pink_noise(n_samples: int, rng: np.random.Generator) -> np.ndarray:
    """Generate 1/f pink noise via Voss-McCartney spectral shaping."""
    white = rng.standard_normal(n_samples)
    fft_white = np.fft.rfft(white)
    freqs = np.fft.rfftfreq(n_samples)
    # Avoid division by zero at DC
    scale = np.where(freqs > 0, 1.0 / np.sqrt(np.maximum(freqs, 1e-6)), 0.0)
    pink = np.fft.irfft(fft_white * scale, n=n_samples)
    std = np.std(pink)
    return pink / std if std > 1e-12 else pink


def _action_potential_kernel(dt: float, amplitude_mv: float) -> np.ndarray:
    """Generate a realistic plant Action Potential (AP) waveform.

    Plant APs are slower than mammalian neurons (typically 0.5–3.0 s duration):
    rapid Ca2+/Cl- depolarization followed by K+ repolarization and slight
    hyperpolarizing afterpotential.
    """
    duration_sec = 2.2
    t = np.arange(0.0, duration_sec, dt)
    # Fast rise, slower exponential decay, slight undershoot
    rise = 1.0 - np.exp(-t / 0.08)
    decay = np.exp(-t / 0.42)
    undershoot = -0.14 * np.exp(-((t - 0.85) ** 2) / (2 * 0.22**2))
    kernel = amplitude_mv * (rise * decay + undershoot)
    # Normalize peak to exact amplitude_mv
    peak = np.max(kernel)
    if peak > 1e-9:
        kernel = kernel * (amplitude_mv / peak)
    return kernel


def simulate_node_stream(
    node: BioNodeConfig,
    sampling_rate_hz: float,
    duration_seconds: float,
    start_time: datetime,
    rng: np.random.Generator,
) -> tuple[np.ndarray, dict[str, np.ndarray]]:
    """Simulate raw & filtered electrophysiological and auxiliary sensor arrays for one node."""
    dt = 1.0 / sampling_rate_hz
    n_samples = int(round(duration_seconds * sampling_rate_hz))
    elapsed = np.arange(n_samples, dtype=np.float64) * dt

    stress_env = compute_stress_envelope(elapsed, node.stress_scenario)
    healthy_prof = STRESS_PROFILES[StressKind.HEALTHY]
    target_prof = STRESS_PROFILES[node.stress_scenario.kind]

    # 1. Circadian oscillation (slow baseline drift + ultradian ~40s micro-oscillation)
    circadian = 4.5 * np.sin(2.0 * np.pi * elapsed / 86400.0 + 0.4) + 1.4 * np.sin(
        2.0 * np.pi * elapsed / 38.0
    )

    # 2. Variation Potential (VP): slow hydraulic/chemical depolarization shift
    vp_shift = stress_env * target_prof.vp_shift_mv

    # 3. Action Potential (AP) Poisson-modulated spike train
    inst_rate_hz = healthy_prof.ap_rate_hz + stress_env * (
        target_prof.ap_rate_hz - healthy_prof.ap_rate_hz
    )
    spike_probs = inst_rate_hz * dt
    spike_triggers = rng.random(n_samples) < spike_probs

    # Enforce a 1.5s refractory period between action potentials
    refractory_samples = int(1.5 * sampling_rate_hz)
    last_spike = -refractory_samples
    for idx in np.flatnonzero(spike_triggers):
        if idx - last_spike < refractory_samples:
            spike_triggers[idx] = False
        else:
            last_spike = idx

    ap_signal = np.zeros(n_samples, dtype=np.float64)
    spike_active = np.zeros(n_samples, dtype=bool)
    for idx in np.flatnonzero(spike_triggers):
        amp = healthy_prof.ap_amplitude_mv + stress_env[idx] * (
            target_prof.ap_amplitude_mv - healthy_prof.ap_amplitude_mv
        )
        amp *= rng.uniform(0.85, 1.15)
        kernel = _action_potential_kernel(dt, amp)
        end_idx = min(n_samples, idx + len(kernel))
        ap_signal[idx:end_idx] += kernel[: end_idx - idx]
        spike_end = min(n_samples, idx + max(1, int(0.4 * sampling_rate_hz)))
        spike_active[idx:spike_end] = True

    # 4. Clean bio-potential (filtered differential signal)
    bio_clean = node.resting_potential_mv + circadian + vp_shift + ap_signal
    # Add subtle biological 1/f micro-fluctuations
    bio_clean += 0.65 * _pink_noise(n_samples, rng)

    # 5. Raw ADC signal (adds 60Hz/50Hz EMI alias + thermal ADC noise)
    emi_hum = 2.8 * np.sin(2.0 * np.pi * 60.0 * elapsed) + 1.1 * np.sin(
        2.0 * np.pi * 50.0 * elapsed
    )
    thermal_noise = rng.normal(0.0, 0.9, size=n_samples)
    raw_adc = bio_clean + emi_hum + thermal_noise

    # 6. Auxiliary sensor fusion channels
    base_sap = 18.0 + 3.0 * np.sin(2.0 * np.pi * elapsed / 60.0)
    sap_mult = 1.0 + stress_env * (target_prof.sap_flow_multiplier - 1.0)
    sap_flow = np.maximum(0.5, base_sap * sap_mult + rng.normal(0.0, 0.45, size=n_samples))

    base_impedance = 42.0 + 1.5 * np.cos(2.0 * np.pi * elapsed / 90.0)
    imp_mult = 1.0 + stress_env * (target_prof.impedance_multiplier - 1.0)
    impedance = np.maximum(5.0, base_impedance * imp_mult + rng.normal(0.0, 0.8, size=n_samples))

    base_voc = 12.0 + 2.0 * np.sin(2.0 * np.pi * elapsed / 50.0)
    voc = np.maximum(
        1.0,
        base_voc + stress_env * target_prof.voc_spike_ppb + rng.normal(0.0, 1.2, size=n_samples),
    )

    return elapsed, {
        "bio_clean": bio_clean,
        "raw_adc": raw_adc,
        "spike_active": spike_active,
        "sap_flow": sap_flow,
        "impedance": impedance,
        "voc": voc,
        "stress_env": stress_env,
        "vp_shift": vp_shift + ap_signal,
    }


def simulate_network(
    config: NetworkConfig,
    start_time: datetime | None = None,
) -> dict[str, list[BioSample]]:
    """Simulate all nodes in the network, including mycorrhizal signal coupling."""
    if start_time is None:
        start_time = datetime.now(timezone.utc)

    rng = np.random.default_rng(config.random_seed)
    node_arrays: dict[str, dict[str, np.ndarray]] = {}
    elapsed_ref: np.ndarray | None = None

    for node in config.nodes:
        elapsed, arrays = simulate_node_stream(
            node=node,
            sampling_rate_hz=config.sampling_rate_hz,
            duration_seconds=config.duration_seconds,
            start_time=start_time,
            rng=rng,
        )
        elapsed_ref = elapsed
        node_arrays[node.node_id] = arrays

    assert elapsed_ref is not None, "NetworkConfig must contain at least one node."

    # Propagate delayed slow-wave signals across mycorrhizal links
    myco_coupling = propagate_mycorrhizal_signals(
        node_arrays=node_arrays,
        links=config.mycorrhizal_links,
        sampling_rate_hz=config.sampling_rate_hz,
    )

    results: dict[str, list[BioSample]] = {}
    for node in config.nodes:
        arr = node_arrays[node.node_id]
        coupling = myco_coupling[node.node_id]
        samples: list[BioSample] = []

        for i in range(len(elapsed_ref)):
            t_sec = float(elapsed_ref[i])
            stress_val = float(arr["stress_env"][i])
            regime = (
                node.stress_scenario.kind
                if stress_val >= 0.15
                else StressKind.HEALTHY
            )
            samples.append(
                BioSample(
                    timestamp=start_time + timedelta(seconds=t_sec),
                    elapsed_sec=round(t_sec, 4),
                    node_id=node.node_id,
                    bio_potential_mv=round(float(arr["bio_clean"][i] + coupling[i]), 3),
                    raw_adc_mv=round(float(arr["raw_adc"][i] + coupling[i]), 3),
                    action_potential_spike=bool(arr["spike_active"][i]),
                    sap_flow_cm_hr=round(float(arr["sap_flow"][i]), 3),
                    rhizosphere_impedance_kohm=round(float(arr["impedance"][i]), 3),
                    voc_emission_ppb=round(float(arr["voc"][i]), 3),
                    mycorrhizal_coupling_mv=round(float(coupling[i]), 3),
                    ground_truth_stress=regime,
                    stress_intensity=round(stress_val, 4),
                )
            )
        results[node.node_id] = samples

    return results
