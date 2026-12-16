"""Mycorrhizal fungal network signal propagation across root-zone nodes."""

from __future__ import annotations

import numpy as np
from scipy.ndimage import gaussian_filter1d

from aura.core.models import MycorrhizalLinkConfig


def propagate_mycorrhizal_signals(
    node_arrays: dict[str, dict[str, np.ndarray]],
    links: list[MycorrhizalLinkConfig],
    sampling_rate_hz: float,
) -> dict[str, np.ndarray]:
    """Propagate attenuated, low-pass-filtered bio-electrical waves across fungal links.

    Biological basis: Common mycorrhizal networks (CMNs) transmit slow calcium/glutamate
    and electrical warning potentials between neighboring trees with seconds-to-minutes
    latency and high-frequency attenuation.
    """
    n_samples = len(next(iter(node_arrays.values()))["vp_shift"])
    coupling_map: dict[str, np.ndarray] = {
        node_id: np.zeros(n_samples, dtype=np.float64) for node_id in node_arrays
    }

    for link in links:
        if link.source not in node_arrays or link.target not in node_arrays:
            continue

        src_wave = node_arrays[link.source]["vp_shift"]
        # Low-pass filter represents hyphal cable dispersion
        sigma_samples = max(1.0, 0.8 * sampling_rate_hz)
        dispersed = gaussian_filter1d(src_wave, sigma=sigma_samples)

        delay_samples = int(round(link.propagation_delay_sec * sampling_rate_hz))
        delayed = np.zeros(n_samples, dtype=np.float64)
        if delay_samples < n_samples:
            delayed[delay_samples:] = dispersed[: n_samples - delay_samples]

        coupling_map[link.target] += link.coupling_strength * delayed

    return coupling_map
