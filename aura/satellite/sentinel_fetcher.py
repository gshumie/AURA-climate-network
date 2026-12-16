"""Sentinel-2 / Landsat-9 multi-spectral telemetry fetcher & physics-coupled EO simulator."""

from __future__ import annotations

from datetime import datetime
import httpx
import numpy as np

from aura.core.models import BioNodeConfig, SatelliteFrame, StressKind


class SentinelTelemetryFetcher:
    """Provides multi-spectral EO frames (NDVI, EVI, NDWI, LST) for AURA bio-nodes.

    Supports live STAC metadata discovery (Earth Search AWS Sentinel-2 L2A) and
    physics-coupled synthetic spectral generation that models optical lag relative
    to rapid electrophysiological stress.
    """

    STAC_SEARCH_URL = "https://earth-search.aws.element84.com/v1/search"

    def __init__(self, seed: int = 42) -> None:
        self._rng = np.random.default_rng(seed)

    def fetch_stac_scene_count(
        self,
        bbox: tuple[float, float, float, float],
        max_cloud_cover: float = 20.0,
    ) -> dict[str, int | str]:
        """Query public Element84 Earth Search STAC API for recent Sentinel-2 L2A scenes."""
        payload = {
            "collections": ["sentinel-2-l2a"],
            "bbox": list(bbox),
            "limit": 5,
            "query": {"eo:cloud_cover": {"lt": max_cloud_cover}},
        }
        try:
            with httpx.Client(timeout=5.0) as client:
                resp = client.post(self.STAC_SEARCH_URL, json=payload)
                resp.raise_for_status()
                data = resp.json()
                features = data.get("features", [])
                latest_id = features[0]["id"] if features else "none"
                return {"scenes_found": len(features), "latest_scene_id": latest_id}
        except Exception as exc:
            return {"scenes_found": 0, "latest_scene_id": f"offline ({type(exc).__name__})"}

    def generate_frame(
        self,
        node: BioNodeConfig,
        timestamp: datetime,
        elapsed_sec: float,
        stress_intensity: float,
    ) -> SatelliteFrame:
        """Generate a Sentinel-2-aligned spectral frame for a node at `elapsed_sec`.

        Optical indices (NDVI/EVI) respond with significant lag compared to
        bio-electrical spikes, whereas NDWI and LST show subtle early shifts under
        drought or thermal stress.
        """
        # Healthy temperate conifer baseline
        base_ndvi = 0.78 + float(self._rng.normal(0.0, 0.008))
        base_evi = 0.56 + float(self._rng.normal(0.0, 0.008))
        base_ndwi = 0.34 + float(self._rng.normal(0.0, 0.01))
        base_lst = 18.5 - 0.004 * node.elevation_m + float(self._rng.normal(0.0, 0.25))

        # Optical lag factor: chlorophyll degradation lags acute bio-potential stress
        optical_lag = min(1.0, elapsed_sec / 3600.0) * 0.25
        kind = node.stress_scenario.kind

        ndvi_drop = 0.0
        ndwi_drop = 0.0
        lst_delta = 0.0

        if kind == StressKind.DROUGHT:
            ndvi_drop = 0.08 * stress_intensity * optical_lag
            ndwi_drop = 0.14 * stress_intensity * (0.35 + optical_lag)
            lst_delta = 2.8 * stress_intensity
        elif kind == StressKind.PATHOGEN:
            ndvi_drop = 0.12 * stress_intensity * optical_lag
            ndwi_drop = 0.06 * stress_intensity * optical_lag
            lst_delta = 1.2 * stress_intensity
        elif kind == StressKind.TOXIN:
            ndvi_drop = 0.15 * stress_intensity * optical_lag
            ndwi_drop = 0.10 * stress_intensity * optical_lag
            lst_delta = 0.9 * stress_intensity
        elif kind == StressKind.THERMAL:
            ndvi_drop = 0.05 * stress_intensity * optical_lag
            ndwi_drop = 0.11 * stress_intensity * (0.4 + optical_lag)
            lst_delta = 6.5 * stress_intensity

        ndvi = float(np.clip(base_ndvi - ndvi_drop, -1.0, 1.0))
        evi = float(np.clip(base_evi - ndvi_drop * 0.85, -1.0, 1.5))
        ndwi = float(np.clip(base_ndwi - ndwi_drop, -1.0, 1.0))
        lst = round(base_lst + lst_delta, 2)

        return SatelliteFrame(
            timestamp=timestamp,
            source="Sentinel-2-L2A",
            node_id=node.node_id,
            ndvi=round(ndvi, 4),
            evi=round(evi, 4),
            ndwi=round(ndwi, 4),
            lst_celsius=lst,
            cloud_cover_pct=round(float(np.clip(self._rng.normal(7.0, 2.0), 0.0, 100.0)), 1),
        )
