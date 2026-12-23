# solPredict Web Research Dashboard

Local read-only research dashboard for **AI/ML Integrated Solar Tracking and Weather Monitoring System Using IoT**.

All website code, tests, lockfiles, and disposable caches live strictly inside `web/`. The existing ML source (`src/solar_ml/`), datasets, models, reports, and configurations remain unmodified and read-only.

## Architecture

- **Backend (`web/backend/`)**: FastAPI, Uvicorn, Pydantic v2, pandas, NumPy, plus pinned existing ML libraries (`solar_ml`, `pvlib`, `scikit-learn`, `xgboost-cpu`, `joblib`).
  - Fingerprint-cached read-only adapters for reports, prepared datasets, model metadata/binaries, and a disposable SQLite index for the 2.1M-row Open-Meteo sweep stored under `web/.cache/`.
  - Cached equivalents of `solar_ml.forecasting.forecast` and `solar_ml.controller.recommend` verified for exact parity (`1e-9` tolerance) against core calls.
  - Strict JSON serialization (`allow_nan=False`), explicit error envelopes, path traversal prevention, and loopback CORS defaults.
- **Frontend (`web/frontend/`)**: React 18, TypeScript, Vite, Tailwind CSS, Lucide React, React Router, TanStack Query, lazy-loaded Plotly.js (`react-plotly.js`), and lazy-loaded React Three Fiber + Drei with accessible 2D SVG fallback.

## Routes

- `/` — Overview scorecards, base replay comparison, GHI nowcast RMSE, pipeline diagram, capability status
- `/weather` — Separate Folsom (measured) & Open-Meteo (modeled) weather history, forecast comparisons, empirical 90% coverage, live nowcast inference
- `/power` — Surrogate angle sweep lookup, test parity scatter, feature importance, measured plant/orientation native-unit diagnostics, and hypothetical what-if inference
- `/tracking` — Interactive 3D/2D single-axis tracker simulator (`−60°` East to `+60°` West), robust calibrated vs uncalibrated demo modes, candidate score curves, provenance audit, and separate static untimed example
- `/energy` — Replay comparison across `0.5×`, `1.0×`, `2.0×` motor multipliers, cumulative energy, paired daily deltas vs astronomical, sensitivity reruns, and accounting reconciliation (`net = gross − motor`)
- `/evaluation` — Regression metrics across forecast, intervals, measured, power surrogate, and trusted 17-model metadata registry
- `/datasets` — Provenance cards, raw vs prepared counts, missingness summary, and bounded cursor-paginated record browser
- `/about` — Methodology, honest experiment limitations, citations, and absent radar/hardware disclosure

## Quick Start

### 1. Backend Setup & Run (Python 3.12)

From repository root:

```bash
python3.12 -m venv web/backend/.venv
source web/backend/.venv/bin/activate
python -m pip install -r web/backend/requirements.txt

PYTHONDONTWRITEBYTECODE=1 \
  PYTHONPATH="$PWD/src:$PWD/web/backend" \
  SOLAR_PROJECT_ROOT="$PWD" \
  python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Interactive OpenAPI docs are served locally at `http://127.0.0.1:8000/docs`.

Optional environment variables:

- `SOLAR_PROJECT_ROOT` — root directory of the repository (default: auto-detected)
- `SOLAR_ARTIFACTS_DIR` — override `artifacts/` path
- `SOLAR_REPORTS_DIR` — override `reports/` path
- `SOLAR_CONFIG_PATH` — override `config/default.json` path
- `SOLAR_ALLOWED_ORIGINS` — comma-separated CORS allowlist (default: `http://localhost:5173,http://127.0.0.1:5173`)

### 2. Frontend Setup & Run (Node ≥ 20)

In a separate terminal:

```bash
cd web/frontend
npm ci
npm run dev -- --host 127.0.0.1
```

Open `http://127.0.0.1:5173` in your browser. To point at a different backend URL, copy `.env.example` to `.env` and edit `VITE_API_BASE_URL`.

## Verification Commands

### Backend Tests (offline)

```bash
PYTHONDONTWRITEBYTECODE=1 \
  PYTHONPATH="$PWD/src:$PWD/web/backend" \
  SOLAR_PROJECT_ROOT="$PWD" \
  web/backend/.venv/bin/pytest -o cache_dir=web/backend/.pytest_cache -v web/backend/tests
```

### Frontend Checks

```bash
cd web/frontend
npm run typecheck
npm run lint
npm run build
```

## Limitations & Safety

- No live actuator commands, hardware telemetry, or campus radar feed exist (`radar_available=false`, `hardware_available=false`).
- Energy savings figures represent offline simulation replay on 12 representative UTC test days (1,087 windows, 271.75 h) with an assumed 100 W panel and constant weather (20 °C, 1 m/s wind).
- Never expose this local development API to untrusted public networks.
