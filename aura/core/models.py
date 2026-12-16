"""Domain schemas for AURA bio-electrophysiology and satellite fusion."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field


class StressKind(str, Enum):
    """Supported botanical stress regimes for simulation and classification."""

    HEALTHY = "healthy"
    DROUGHT = "drought"
    PATHOGEN = "pathogen"
    TOXIN = "toxin"
    THERMAL = "thermal"


class StressScenarioConfig(BaseModel):
    """Configuration for a synthetic stress event injected into a bio-node."""

    kind: StressKind = StressKind.HEALTHY
    onset_sec: float = Field(default=0.0, ge=0.0)
    severity: float = Field(default=0.0, ge=0.0, le=1.0)


class BioNodeConfig(BaseModel):
    """Static metadata and electrophysiology baseline for a physical/virtual plant node."""

    node_id: str
    species: str
    latitude: float = Field(ge=-90.0, le=90.0)
    longitude: float = Field(ge=-180.0, le=180.0)
    elevation_m: float = 0.0
    resting_potential_mv: float = Field(
        default=-130.0,
        description="Baseline intracellular/extracellular differential resting potential in mV.",
    )
    stress_scenario: StressScenarioConfig = Field(default_factory=StressScenarioConfig)


class MycorrhizalLinkConfig(BaseModel):
    """Directed/undirected fungal hyphal coupling between two root-zone nodes."""

    source: str
    target: str
    coupling_strength: float = Field(default=0.3, ge=0.0, le=1.0)
    propagation_delay_sec: float = Field(default=4.0, ge=0.0)


class RegionConfig(BaseModel):
    """Geographic bounding box and biome metadata."""

    name: str
    bbox: tuple[float, float, float, float]  # (min_lon, min_lat, max_lon, max_lat)
    biome: str = "temperate_coniferous"


class NetworkConfig(BaseModel):
    """Top-level simulation and fusion configuration."""

    network_name: str = "AURA-Testbed"
    sampling_rate_hz: float = Field(default=20.0, gt=0.0, le=500.0)
    duration_seconds: float = Field(default=120.0, gt=0.0)
    random_seed: int = 42
    use_live_weather: bool = False
    region: RegionConfig
    nodes: list[BioNodeConfig]
    mycorrhizal_links: list[MycorrhizalLinkConfig] = Field(default_factory=list)


class BioSample(BaseModel):
    """Single high-frequency multi-sensor sample from an AURA edge bio-node."""

    timestamp: datetime
    elapsed_sec: float
    node_id: str
    bio_potential_mv: float = Field(description="Filtered differential phytovoltage (mV)")
    raw_adc_mv: float = Field(description="Raw unfiltered ADC signal including 50/60Hz & pink noise (mV)")
    action_potential_spike: bool = Field(description="True when a spike depolarization event is active")
    sap_flow_cm_hr: float = Field(ge=0.0, description="Granier-style sap flux velocity (cm/hr)")
    rhizosphere_impedance_kohm: float = Field(gt=0.0, description="Root-soil bio-impedance (kOhm)")
    voc_emission_ppb: float = Field(ge=0.0, description="Biogenic volatile organic compound flux (ppb)")
    mycorrhizal_coupling_mv: float = Field(
        default=0.0,
        description="Induced slow-wave potential arriving via fungal network links (mV)",
    )
    ground_truth_stress: StressKind = StressKind.HEALTHY
    stress_intensity: float = Field(default=0.0, ge=0.0, le=1.0)


class SatelliteFrame(BaseModel):
    """Multi-spectral satellite observation for a node or sector."""

    timestamp: datetime
    source: Literal["Sentinel-2-L2A", "Landsat-9-OLI", "AURA-Synthetic-EO"]
    node_id: str
    ndvi: float = Field(ge=-1.0, le=1.0, description="Normalized Difference Vegetation Index")
    evi: float = Field(ge=-1.0, le=1.5, description="Enhanced Vegetation Index")
    ndwi: float = Field(ge=-1.0, le=1.0, description="Normalized Difference Water Index (canopy moisture)")
    lst_celsius: float = Field(description="Land Surface Temperature (C)")
    cloud_cover_pct: float = Field(default=5.0, ge=0.0, le=100.0)


class WeatherFrame(BaseModel):
    """Local meteorological & soil moisture context."""

    timestamp: datetime
    latitude: float
    longitude: float
    air_temp_c: float
    relative_humidity_pct: float = Field(ge=0.0, le=100.0)
    soil_moisture_m3_m3: float = Field(ge=0.0, le=1.0)
    solar_radiation_w_m2: float = Field(ge=0.0)
    vpd_kpa: float = Field(ge=0.0, description="Vapor Pressure Deficit (kPa)")
    source: Literal["open-meteo-live", "synthetic-fallback"] = "synthetic-fallback"


class FusedTelemetryFrame(BaseModel):
    """Windowed fusion output aligning edge bio-telemetry with orbital & weather context."""

    window_start: datetime
    window_end: datetime
    elapsed_sec: float
    node_id: str
    species: str
    mean_bio_potential_mv: float
    peak_to_peak_mv: float
    spike_count: int
    spike_rate_per_min: float
    mean_sap_flow_cm_hr: float
    mean_impedance_kohm: float
    mean_voc_ppb: float
    ndvi: float
    ndwi: float
    lst_celsius: float
    vpd_kpa: float
    soil_moisture_m3_m3: float
    bio_satellite_divergence: float = Field(
        ge=0.0,
        le=1.0,
        description="Normalized divergence between fast electrophysiological stress and lagging optical NDVI.",
    )
    early_warning_score: float = Field(
        ge=0.0,
        le=1.0,
        description="Composite pre-visual biospheric stress index [0..1].",
    )
    predicted_regime: StressKind
