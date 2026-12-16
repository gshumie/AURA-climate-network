"""Live Open-Meteo meteorological & soil-moisture fetcher with synthetic fallback."""

from __future__ import annotations

from datetime import datetime
import math
import httpx
import numpy as np

from aura.core.models import BioNodeConfig, StressKind, WeatherFrame


def compute_vpd_kpa(temp_c: float, rh_pct: float) -> float:
    """Compute Vapor Pressure Deficit (kPa) via Tetens equation."""
    es = 0.6108 * math.exp((17.27 * temp_c) / (temp_c + 237.3))
    ea = es * (rh_pct / 100.0)
    return max(0.0, round(es - ea, 3))


class WeatherTelemetryFetcher:
    """Fetches local weather and soil moisture from Open-Meteo or generates synthetic context."""

    OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"

    def __init__(self, use_live: bool = False, seed: int = 42) -> None:
        self.use_live = use_live
        self._rng = np.random.default_rng(seed)
        self._cache: dict[tuple[float, float], WeatherFrame] = {}

    def fetch(
        self,
        node: BioNodeConfig,
        timestamp: datetime,
        stress_intensity: float = 0.0,
    ) -> WeatherFrame:
        """Return a WeatherFrame for the node's coordinates."""
        key = (round(node.latitude, 3), round(node.longitude, 3))
        if self.use_live and key not in self._cache:
            live_frame = self._query_open_meteo(node.latitude, node.longitude, timestamp)
            if live_frame is not None:
                self._cache[key] = live_frame

        if self.use_live and key in self._cache:
            cached = self._cache[key]
            return cached.model_copy(update={"timestamp": timestamp})

        return self._synthetic_weather(node, timestamp, stress_intensity)

    def _query_open_meteo(
        self, lat: float, lon: float, timestamp: datetime
    ) -> WeatherFrame | None:
        params = {
            "latitude": lat,
            "longitude": lon,
            "current": "temperature_2m,relative_humidity_2m,shortwave_radiation",
            "hourly": "soil_moisture_0_to_7cm",
            "forecast_days": 1,
        }
        try:
            with httpx.Client(timeout=4.0) as client:
                resp = client.get(self.OPEN_METEO_URL, params=params)
                resp.raise_for_status()
                data = resp.json()
                cur = data["current"]
                temp_c = float(cur["temperature_2m"])
                rh = float(cur["relative_humidity_2m"])
                rad = float(cur.get("shortwave_radiation", 250.0))
                soil_list = data.get("hourly", {}).get("soil_moisture_0_to_7cm", [0.32])
                soil_m = float(soil_list[0]) if soil_list else 0.32
                return WeatherFrame(
                    timestamp=timestamp,
                    latitude=lat,
                    longitude=lon,
                    air_temp_c=round(temp_c, 2),
                    relative_humidity_pct=round(rh, 1),
                    soil_moisture_m3_m3=round(soil_m, 3),
                    solar_radiation_w_m2=round(max(0.0, rad), 1),
                    vpd_kpa=compute_vpd_kpa(temp_c, rh),
                    source="open-meteo-live",
                )
        except Exception:
            return None

    def _synthetic_weather(
        self,
        node: BioNodeConfig,
        timestamp: datetime,
        stress_intensity: float,
    ) -> WeatherFrame:
        temp_c = 17.5 - 0.005 * node.elevation_m + float(self._rng.normal(0.0, 0.3))
        rh = 74.0 + float(self._rng.normal(0.0, 1.5))
        soil_m = 0.34 + float(self._rng.normal(0.0, 0.01))

        if node.stress_scenario.kind == StressKind.DROUGHT:
            rh -= 24.0 * stress_intensity
            soil_m -= 0.18 * stress_intensity
            temp_c += 3.5 * stress_intensity
        elif node.stress_scenario.kind == StressKind.THERMAL:
            temp_c += 11.0 * stress_intensity
            rh -= 28.0 * stress_intensity

        rh = float(np.clip(rh, 12.0, 99.0))
        soil_m = float(np.clip(soil_m, 0.04, 0.60))
        rad = max(0.0, 420.0 + float(self._rng.normal(0.0, 20.0)))

        return WeatherFrame(
            timestamp=timestamp,
            latitude=node.latitude,
            longitude=node.longitude,
            air_temp_c=round(temp_c, 2),
            relative_humidity_pct=round(rh, 1),
            soil_moisture_m3_m3=round(soil_m, 3),
            solar_radiation_w_m2=round(rad, 1),
            vpd_kpa=compute_vpd_kpa(temp_c, rh),
            source="synthetic-fallback",
        )
