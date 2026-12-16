# AURA: Cognitive Bio-Synchronous Climate Network
### Competition Pitch & Technical Architecture Brief

---

## 1. The Problem: The Optical Blind Spot in Ecosystem Crisis Response
Current forest and agricultural monitoring relies on **satellite optical indices (NDVI, EVI)** or sparse weather stations. By the time chlorophyll degradation becomes visible from space, drought cavitation, bark-beetle/fungal pathogen outbreaks, or soil toxin collapse have already crossed irreversible tipping points—costing billions in timber, crop yield, and sequestered carbon.

## 2. The AURA Breakthrough: Listening to Plants Before They Turn Brown
Plants are living bio-electrochemical networks. Days to weeks before visible chlorosis appears, stressed plants fire **Action Potentials (APs)**, shift **Variation Potentials (VPs)**, alter **sap flow**, increase **rhizosphere bio-impedance**, and emit **biogenic VOCs**—while transmitting warning waves across underground **common mycorrhizal networks (CMNs)**.

**AURA** fuses:
1. **High-Frequency Bio-Electrophysiology** (AP/VP waveforms, sap velocity, root impedance, VOCs)
2. **TinyML Edge Intelligence** (1.44 KB `int8` quantized neural network + `IsolationForest` OOD detector running in ~311 µs/window)
3. **Orbital Earth Observation** (Sentinel-2 L2A NDVI/NDWI/LST + Open-Meteo VPD) to quantify **Bio-Satellite Divergence**
4. **Spatial Mycorrhizal Graph Analytics** (noisy-OR contagion propagation & Mother Tree hub identification)
5. **Autonomous Remediation Routing** (prioritized micro-irrigation, bio-fungicide quarantine, chelating bioremediation, and a Carbon/Biodiversity Resilience Ledger)

---

## 3. Five-Phase System Architecture
| Phase | Layer | Key Capabilities & Files |
|---|---|---|
| **Phase 1** | **Bio-Signal & EO Fusion** | Circadian/ultradian baseline, Poisson AP spike trains, VP drift, 50/60Hz & 1/f pink noise, mycorrhizal coupling, Sentinel-2 lag model, Open-Meteo VPD (`aura/simulation/`, `aura/satellite/`). |
| **Phase 2** | **Edge ML & DSP Engine** | Nyquist-aware notch/bandpass IIR filters (batch & streaming), Welch PSD + `PyWavelets` (`db4`) DWT features, `(32, 16)` MLP + `IsolationForest` OOD detector, `int8` JSON & C-header (`ESP32-S3 / STM32H7`) export (`aura/dsp/`, `aura/edge_ml/`). |
| **Phase 3** | **Spatial Graph & Core API** | Haversine + mycorrhizal topology, Mother Tree centrality, noisy-OR contagion risk, FastAPI REST & `WS /ws/telemetry` (`aura/graph/`, `aura/api/`). |
| **Phase 4** | **3D Spatial Twin** | Next.js 15 + Three.js WebGL 3D Spatial Twin (with 2.5D fallback), live phytovoltage waveforms, DSP/Edge ML inspector, stress scenario injector (`frontend/`). |
| **Phase 5** | **Autonomous Remediation** | Priority dispatch routing, simulated actuator state machine (`PENDING → DISPATCHED → ACTIVE → COMPLETED`), `BiodiversityResilienceIndex`, avoided `kg CO2e` ledger, JSON/Markdown reports (`aura/remediation/`). |

---

## 4. Technical Differentiators for Judges
- **Pre-Visual Detection**: Quantifies `bio_satellite_divergence` when phytovoltage & VOCs spike while Sentinel-2 `NDVI > 0.75`.
- **True Edge Readiness**: 1,477 parameters quantized to **1.44 KB `int8`** (`aura_edge_model.h`), deployable on sub-\$5 microcontrollers.
- **Out-of-Distribution (OOD) Safety**: `IsolationForest` anomaly scoring flags novel/unseen environmental shocks instead of silently misclassifying.
- **Mother-Tree-Aware Routing**: Contagion propagation prioritizes high-centrality relay hubs to maximize avoided biomass loss per dollar (`kg CO2e / USD`).

---

## 5. Live 3-Minute Demo Script
1. **Start Backend & 3D Twin**: Launch `python -m aura.cli.run_phase3` and `npm run dev` in `frontend/`.
2. **Show 3D Spatial Twin**: Orbit the Olympic Temperate Rainforest testbed; point out the cyan `★ MOTHER` ring on `AURA-NODE-01` and animated contagion pulses along mycorrhizal links.
3. **Inspect Pre-Visual Divergence**: Click `AURA-NODE-02` (`PATHOGEN`); show `100%` stress probability and `170+ ppb` VOC while `Sentinel NDVI` is still `~0.78`.
4. **Inject Live Stress**: Select `AURA-NODE-03` (`HEALTHY`), inject `THERMAL` at `90%`, and watch the 3D sphere, contagion vectors, and `Early Warning` update in real time.
5. **Dispatch Autonomous Remediation**: Click **Dispatch Autonomous Route** in the bottom ledger to route interventions, compute avoided `kg CO2e`, and open the **Diagnostic Report**.
