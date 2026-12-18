# AURA: Cognitive Bio-Synchronous Climate Network

**AURA** is an IoT-AI biospheric intelligence platform that fuses **plant electrophysiology & mycorrhizal network signals** with **multi-spectral Earth Observation (Sentinel-2 / Landsat)**, **TinyML edge inference**, **spatial contagion graph analytics**, and **autonomous remediation routing** to detect and contain botanical stress *before* visual symptoms appear from space.

---

## Architecture Overview

1. **Bio-Electrophysiology & Mycorrhizal Simulation (`aura/simulation/`)**:
   - Synthesizes circadian/ultradian baselines, Poisson-modulated plant Action Potentials (APs) with refractory periods, slow Variation Potentials (VPs), Granier-style sap flow (`cm/hr`), rhizosphere bio-impedance (`kΩ`), biogenic VOC emissions (`ppb`), `1/f` pink noise, `50/60 Hz` EMI hum, and delayed slow-wave coupling across fungal mycorrhizal links.
2. **Satellite & Meteorological Fusion (`aura/satellite/`)**:
   - Models Sentinel-2 L2A spectral indices (`NDVI`, `EVI`, `NDWI`, `LST`) with optical lag, computes Vapor Pressure Deficit (VPD), and fuses high-frequency bio-telemetry with orbital/weather context to quantify `bio_satellite_divergence` and `early_warning_score`.
3. **DSP & TinyML Edge Engine (`aura/dsp/`, `aura/edge_ml/`)**:
   - Nyquist-aware notch/bandpass IIR filters (batch zero-phase & stateful causal streaming), Welch PSD spectral features, 3-level `db4` Discrete Wavelet Transform (`PyWavelets`) energies, compact `(32, 16)` MLP stress classifier + `IsolationForest` out-of-distribution (OOD) anomaly detector, and `int8` quantized MCU export (`edge_manifest.json` & `aura_edge_model.h`).
4. **Spatial Graph & Core FastAPI/WebSocket Backend (`aura/graph/`, `aura/api/`)**:
   - Models Haversine spatial proximity + mycorrhizal hyphal edges, Mother Tree hub centrality, and noisy-OR stress contagion propagation.
   - Exposes REST endpoints (`/health`, `/api/v1/graph`, `/api/v1/nodes/{node_id}`, `/api/v1/simulation/*`, `/api/v1/remediation/*`, `/api/v1/resilience`, `/api/v1/reports/latest`) and real-time `WS /ws/telemetry`.
5. **3D Spatial Twin & Autonomous Remediation (`frontend/`, `aura/remediation/`)**:
   - Next.js 15 + TypeScript + Tailwind CSS + Three.js interactive 3D Spatial Twin (with automatic 2.5D SVG fallback if WebGL is unavailable), live phytovoltage waveforms, DSP/Edge ML inspector, stress scenario injector, and an Autonomous Remediation & Natural Capital Ledger estimating `BiodiversityResilienceIndex` and avoided `kg CO2e` loss.

---

## Repository Structure

```text
├── aura/
│   ├── core/            # Pydantic schemas & YAML network config loader
│   ├── simulation/      # Electrophysiology, stress scenarios, mycorrhizal coupling
│   ├── satellite/       # Sentinel-2 EO, Open-Meteo weather, bio-satellite fusion
│   ├── dsp/             # Batch/streaming IIR filters, Welch PSD & PyWavelets features
│   ├── edge_ml/         # Compact MLP + IsolationForest OOD detector, int8 MCU export
│   ├── graph/           # Spatial/mycorrhizal topology, Mother Tree hubs, contagion risk
│   ├── remediation/     # Autonomous dispatch router, actuator state machine, carbon ledger
│   ├── api/             # FastAPI REST & WebSocket telemetry server
│   └── cli/             # Phase 1, 2, 3, and 5 CLI runners
├── config/              # Network topology & biome presets (default_network.yaml)
├── docs/                # Competition pitch & live demo script (COMPETITION_PITCH.md)
├── frontend/            # Next.js 15 + Three.js 3D Spatial Twin dashboard
└── tests/               # Pytest unit & integration suite
```

---

## Environment Configuration (`.env` vs `.venv`)

- **`.venv/` (Python Virtual Environment)**: Contains installed Python packages (`fastapi`, `scikit-learn`, `PyWavelets`, etc.). It is machine-specific and gitignored—recreate it locally with `python -m venv .venv`.
- **`.env` & `frontend/.env.local` (Environment Variables)**: Hold runtime overrides and deployment URLs. They are **intentionally gitignored** (absent on fresh clones) so local settings or secrets are never committed.
- **Templates Provided**: Copy the tracked templates when needed:
  ```powershell
  # Backend (optional — defaults work out of the box)
  copy .env.example .env

  # Frontend
  copy frontend\.env.example frontend\.env.local
  ```
- **Hosted Environments**:
  - **FastAPI Backend Host** (Render/Fly.io/Railway): Configure `AURA_CORS_ORIGINS` (e.g. `https://<your-vercel-app>.vercel.app`), `AURA_CONFIG_PATH`, and `AURA_USE_LIVE_WEATHER` in the host's Environment Variables dashboard.
  - **Vercel Frontend**: Set `NEXT_PUBLIC_AURA_API_URL=https://<your-backend-host>` and `NEXT_PUBLIC_AURA_WS_URL=wss://<your-backend-host>/ws/telemetry` in Vercel Project Settings.

---

## Local Setup & Run Commands

### 1. Python Backend (`.venv`)
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pip install --no-deps -e .
```

Run the FastAPI + WebSocket server (Phase 3 + Phase 5 endpoints):
```powershell
.\.venv\Scripts\python.exe -m aura.cli.run_phase3 --host 127.0.0.1 --port 8000
```

Run standalone CLI pipelines:
```powershell
# Phase 1: Bio-signal simulation & Sentinel-2/weather fusion
.\.venv\Scripts\python.exe -m aura.cli.run_phase1 --config config/default_network.yaml

# Phase 2: DSP filtering, Wavelet/FFT features, Edge ML & int8 MCU export
.\.venv\Scripts\python.exe -m aura.cli.run_phase2 --config config/default_network.yaml

# Phase 5: Autonomous remediation routing & carbon/biodiversity report export
.\.venv\Scripts\python.exe -m aura.cli.run_phase5 --config config/default_network.yaml
```

### 2. Next.js 3D Spatial Twin (`frontend/`)
```powershell
cd frontend
cp .env.example .env.local   # Configure NEXT_PUBLIC_AURA_API_URL / NEXT_PUBLIC_AURA_WS_URL
npm install
npm run dev
```
Open `http://127.0.0.1:3000` while the FastAPI backend is running on `http://127.0.0.1:8000`.

### 3. Streamlit Scientific Console (`streamlit/`)
```powershell
.\.venv\Scripts\python.exe -m pip install -r streamlit\requirements.txt
cd streamlit
..\.venv\Scripts\streamlit.exe run streamlit_app.py
```
Connects to the **same** FastAPI backend (`http://127.0.0.1:8000` / `ws://127.0.0.1:8000/ws/telemetry`) so stress injection, simulation stepping, and remediation dispatch stay synchronized across both dashboards.

---

## Offline/Simulated Mode vs. Live APIs & Hosting

- **Deterministic Offline Mode (Default)**: All simulation, satellite optical-lag modeling, weather/VPD context, Edge ML inference, and actuator lifecycles run locally with zero external API keys required.
- **Optional Live APIs**: Pass `--live-weather` (Open-Meteo) or `--stac-check` (Element84 Earth Search Sentinel-2 L2A STAC) to `aura.cli.run_phase1` to query live orbital/meteorological data with automatic offline fallback.
- **Full-Stack Deployment (Vercel Frontend + FastAPI/WebSocket Backend)**:
  1. **Deploy the Backend** (`aura/api/app.py`) using the root [`Dockerfile`](Dockerfile) or [`Procfile`](Procfile) on Render, Railway, Fly.io, or any container host:
     - **Docker**:
       ```bash
       docker build -t aura-backend .
       docker run -p 8000:8000 -e PORT=8000 -e AURA_CORS_ORIGINS=https://<your-vercel-app>.vercel.app aura-backend
       ```
     - **Render / PaaS Start Command**:
       ```bash
       uvicorn aura.api.app:app --host 0.0.0.0 --port ${PORT:-8000}
       ```
     - **Backend Environment Variables**:
       - `AURA_CORS_ORIGINS=https://<your-vercel-app>.vercel.app,https://<your-streamlit-app>.streamlit.app` (or `*` for open testing)
       - `AURA_CONFIG_PATH=config/default_network.yaml`
       - `AURA_USE_LIVE_WEATHER=false`
  2. **Deploy the Next.js Frontend on Vercel**:
     - Import `https://github.com/gshumie/AURA-climate-network` in Vercel.
     - Set **Root Directory** to `frontend`.
     - Framework Preset: **Next.js** (uses `npm run build`).
     - Set **Environment Variables**:
       - `NEXT_PUBLIC_AURA_API_URL=https://<your-backend-host>`
       - `NEXT_PUBLIC_AURA_WS_URL=wss://<your-backend-host>/ws/telemetry`
     - If the backend is cold-starting or temporarily unreachable, the dashboard displays its connection state (`connecting` / `rest-fallback` / `offline`) and reconnects automatically.
  3. **Deploy the Streamlit Console on Streamlit Community Cloud**:
     - App directory / entry point: `streamlit/streamlit_app.py`
     - Dependencies: `streamlit/requirements.txt`
     - **App Settings → Secrets** (see [`streamlit/.streamlit/secrets.toml.example`](streamlit/.streamlit/secrets.toml.example)):
       ```toml
       AURA_API_URL = "https://<your-backend-host>"
       AURA_WS_URL = "wss://<your-backend-host>/ws/telemetry"
       ```

---

## Verification Commands

```powershell
# Backend unit & integration tests
.\.venv\Scripts\pytest.exe -v

# Phase 5 end-to-end remediation & resilience report
.\.venv\Scripts\python.exe -m aura.cli.run_phase5 --config config/default_network.yaml

# Frontend TypeScript check & production build
cd frontend
npm run typecheck
npm run build
```

See [docs/COMPETITION_PITCH.md](docs/COMPETITION_PITCH.md) for the competition pitch brief and 3-minute live demo script.
