# AURA Streamlit Scientific Dashboard

Secondary scientific monitoring and autonomous remediation console for **AURA: Cognitive Bio-Synchronous Climate Network**, connected to the same FastAPI + WebSocket (`/ws/telemetry`) backend as the Next.js 3D Spatial Twin.

## Local Setup & Run

```powershell
# From repository root (using .venv or a dedicated venv)
.\.venv\Scripts\python.exe -m pip install -r streamlit\requirements.txt

# 1. Start the shared FastAPI backend
.\.venv\Scripts\python.exe -m aura.cli.run_phase3 --host 127.0.0.1 --port 8000

# 2. Start Streamlit in a second terminal
cd streamlit
..\.venv\Scripts\streamlit.exe run streamlit_app.py
```

## Streamlit Community Cloud Deployment

1. Connect `https://github.com/gshumie/AURA-climate-network` in Streamlit Community Cloud.
2. Set:
   - **Main file path**: `streamlit/streamlit_app.py` (or **App directory**: `streamlit`, **Entry point**: `streamlit_app.py`)
   - **Requirements file**: `streamlit/requirements.txt`
3. In **App Settings → Secrets**, add:
   ```toml
   AURA_API_URL = "https://<your-backend-host>"
   AURA_WS_URL = "wss://<your-backend-host>/ws/telemetry"
   ```
4. Ensure your FastAPI backend has `AURA_CORS_ORIGINS` set to include both your Vercel URL and your Streamlit Cloud URL (e.g., `https://<your-app>.vercel.app,https://<your-app>.streamlit.app`).
