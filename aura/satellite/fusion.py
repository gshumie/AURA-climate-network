"""Bio-Satellite Fusion Engine aligning high-frequency electrophysiology with EO & weather."""

from __future__ import annotations

import numpy as np

from aura.core.models import (
    BioNodeConfig,
    BioSample,
    FusedTelemetryFrame,
    NetworkConfig,
    StressKind,
)
from aura.satellite.sentinel_fetcher import SentinelTelemetryFetcher
from aura.satellite.weather_fetcher import WeatherTelemetryFetcher


def _classify_regime_heuristic(
    spike_rate_per_min: float,
    mean_sap_flow: float,
    mean_impedance: float,
    mean_voc: float,
    lst_celsius: float,
) -> StressKind:
    """Lightweight pre-visual rule-based classifier (upgraded to Wavelet+TinyML in Phase 2)."""
    if spike_rate_per_min < 2.0 and mean_voc < 25.0 and mean_impedance < 58.0:
        return StressKind.HEALTHY
    if mean_voc >= 115.0:
        return StressKind.PATHOGEN
    if lst_celsius >= 23.0 and mean_voc >= 60.0:
        return StressKind.THERMAL
    if mean_impedance >= 72.0 and mean_sap_flow <= 9.5:
        return StressKind.DROUGHT
    if mean_voc >= 55.0 and mean_impedance >= 55.0:
        return StressKind.TOXIN
    if mean_impedance >= 65.0 and mean_sap_flow <= 12.0:
        return StressKind.DROUGHT
    return StressKind.HEALTHY


class BioSatelliteFusionEngine:
    """Fuses windowed bio-electrophysiology streams with Sentinel-2 & meteorological frames."""

    def __init__(self, config: NetworkConfig) -> None:
        self.config = config
        self.sentinel = SentinelTelemetryFetcher(seed=config.random_seed)
        self.weather = WeatherTelemetryFetcher(
            use_live=config.use_live_weather,
            seed=config.random_seed,
        )
        self._node_map: dict[str, BioNodeConfig] = {
            n.node_id: n for n in config.nodes
        }

    def fuse_streams(
        self,
        bio_streams: dict[str, list[BioSample]],
        window_seconds: float = 10.0,
    ) -> list[FusedTelemetryFrame]:
        """Aggregate `bio_streams` into `window_seconds` fused telemetry frames."""
        fused_frames: list[FusedTelemetryFrame] = []
        samples_per_win = max(1, int(round(window_seconds * self.config.sampling_rate_hz)))

        for node_id, samples in bio_streams.items():
            node = self._node_map[node_id]
            for start in range(0, len(samples), samples_per_win):
                chunk = samples[start : start + samples_per_win]
                if not chunk:
                    continue

                win_start = chunk[0].timestamp
                win_end = chunk[-1].timestamp
                elapsed_mid = float(np.mean([s.elapsed_sec for s in chunk]))
                mean_stress = float(np.mean([s.stress_intensity for s in chunk]))

                potentials = np.array([s.bio_potential_mv for s in chunk], dtype=np.float64)
                sap_vals = np.array([s.sap_flow_cm_hr for s in chunk], dtype=np.float64)
                imp_vals = np.array([s.rhizosphere_impedance_kohm for s in chunk], dtype=np.float64)
                voc_vals = np.array([s.voc_emission_ppb for s in chunk], dtype=np.float64)

                # Count rising-edge action potential events in window
                spike_flags = [s.action_potential_spike for s in chunk]
                spike_count = sum(
                    1
                    for i, flag in enumerate(spike_flags)
                    if flag and (i == 0 or not spike_flags[i - 1])
                )
                actual_win_sec = max(1.0, chunk[-1].elapsed_sec - chunk[0].elapsed_sec + (1.0 / self.config.sampling_rate_hz))
                spike_rate_per_min = spike_count * (60.0 / actual_win_sec)

                sat = self.sentinel.generate_frame(
                    node=node,
                    timestamp=win_end,
                    elapsed_sec=elapsed_mid,
                    stress_intensity=mean_stress,
                )
                wx = self.weather.fetch(
                    node=node,
                    timestamp=win_end,
                    stress_intensity=mean_stress,
                )

                # Fast bio-stress score vs. optical NDVI health
                bio_stress_score = float(
                    np.clip(
                        0.40 * min(1.0, spike_rate_per_min / 15.0)
                        + 0.30 * min(1.0, max(0.0, (float(np.mean(voc_vals)) - 15.0) / 140.0))
                        + 0.30 * min(1.0, max(0.0, (float(np.mean(imp_vals)) - 45.0) / 55.0)),
                        0.0,
                        1.0,
                    )
                )
                optical_health = float(np.clip((sat.ndvi - 0.2) / 0.6, 0.0, 1.0))
                divergence = float(np.clip(bio_stress_score * optical_health, 0.0, 1.0))

                early_warning = float(
                    np.clip(
                        0.65 * bio_stress_score
                        + 0.20 * divergence
                        + 0.15 * min(1.0, wx.vpd_kpa / 2.5),
                        0.0,
                        1.0,
                    )
                )

                predicted = _classify_regime_heuristic(
                    spike_rate_per_min=spike_rate_per_min,
                    mean_sap_flow=float(np.mean(sap_vals)),
                    mean_impedance=float(np.mean(imp_vals)),
                    mean_voc=float(np.mean(voc_vals)),
                    lst_celsius=sat.lst_celsius,
                )

                fused_frames.append(
                    FusedTelemetryFrame(
                        window_start=win_start,
                        window_end=win_end,
                        elapsed_sec=round(elapsed_mid, 2),
                        node_id=node_id,
                        species=node.species,
                        mean_bio_potential_mv=round(float(np.mean(potentials)), 3),
                        peak_to_peak_mv=round(float(np.ptp(potentials)), 3),
                        spike_count=spike_count,
                        spike_rate_per_min=round(spike_rate_per_min, 2),
                        mean_sap_flow_cm_hr=round(float(np.mean(sap_vals)), 3),
                        mean_impedance_kohm=round(float(np.mean(imp_vals)), 3),
                        mean_voc_ppb=round(float(np.mean(voc_vals)), 3),
                        ndvi=sat.ndvi,
                        ndwi=sat.ndwi,
                        lst_celsius=sat.lst_celsius,
                        vpd_kpa=wx.vpd_kpa,
                        soil_moisture_m3_m3=wx.soil_moisture_m3_m3,
                        bio_satellite_divergence=round(divergence, 4),
                        early_warning_score=round(early_warning, 4),
                        predicted_regime=predicted,
                    )
                )

        fused_frames.sort(key=lambda f: (f.elapsed_sec, f.node_id))
        return fused_frames
