# AIDSO (AI Data Science OS)

AIDSO is a secure, end-to-end automated machine learning (AutoML) platform that turns raw CSV datasets into reproducible classification and regression projects. It provides automated exploratory data analysis (EDA), feature engineering and imputation, sandboxed multi-model training with Optuna hyperparameter optimization, global and local SHAP model explainability, downloadable production pipelines, data drift monitoring (PSI), and an AI assistant grounded in training evidence.

---

## How It Works

1. **Sign up or sign in** from the landing page.
2. **Dashboard** — check existing projects, open the project agent (Agent / Ask), or download a project's champion model (`.pkl`).
3. **New project** — give it a name, a CSV dataset, the column to predict and a goal in your own words.
4. The upload goes to a private quarantine and is validated in the isolated sandbox. Only then is the project created and **handed to the agent automatically** (`POST /api/projects` with `goal`; `auto_agent=false` opts out).
5. The agent inspects the dataset and **engineers features** in one step: drops empty, constant and identifier-like columns, power-transforms skewed numbers (Yeo-Johnson), TF-IDF for free text, one-hot for categories, scaling for the rest.
6. It **trains the task's model family**. With missing values it trains with `imputation_method=Auto`: the sandbox screens Median, Mean and KNN on validation data with a fixed probe model and trains with the best (the best combination of preprocessing, imputation, model and hyperparameters).
7. It **verifies** the leaderboard, feature importance and search, then **registers** the champion as an immutable model version.
8. **Download** the champion from the dashboard, or any registered version from the Model Registry; versions stay downloadable after later retraining.

> Antivirus scanning is not active yet (local development uses `AIDSO_MALWARE_SCANNER=development`; a deployment without ClamAV can use `bypass`). Uploads still go through quarantine, type checks and sandboxed CSV validation before they are promoted to storage and handed to the agent.

## Key Features

### 1. Isolated Zero-Trust Compute Sandbox
- **No In-Host Execution**: All untrusted computation—CSV parsing, profiling, missing value imputation, feature transformations, model training/HPO, inference, SHAP calculations, and drift monitoring—runs inside single-use, disposable Docker containers (`aidso-sandbox:local`).
- **Strict Hardening**: Containers run non-root (`user: 65532`), with all Linux capabilities dropped (`--cap-drop=ALL`), `no-new-privileges`, network disabled (`--network=none`), a read-only root filesystem, and transient in-memory tmpfs workspaces (`noexec,nosuid,nodev`).
- **Cryptographic Wire Protocol**: Jobs communicate over stdin/stdout with ephemeral HMAC-SHA256 signatures, single-use credentials, and request digests.
- **Zero Credential Leakage**: Database URLs, AWS credentials, Redis URLs, and Gemini API keys remain strictly in the trusted host broker and never enter the execution container.

### 2. Secure Upload Pipeline & Quarantine Architecture
- **Authenticated Reservation Flow**: Users request an upload reservation generating a scoped, expiring quarantine destination.
- **Signed Storage POST**: Direct browser-to-S3 uploads enforce exact quarantine keys, MIME types, 1–50 MiB bounds, and 15-minute expiry.
- **Antivirus Scanning**: Uploads pass through ClamAV virus scanning (`zINSTREAM` protocol) and magic-byte checks before processing. (An operator-controlled bypass `AIDSO_MALWARE_SCANNER=bypass` is available for environments without a running ClamAV daemon).
- **Atomic Promotion**: Only the exact scanned in-memory bytes are published to permanent `datasets/` storage; unapproved or malicious files never leave quarantine.

### 3. Automated EDA & Feature Engineering
- **Exploratory Data Analysis**: Automatically detects data types (numerical, categorical, datetime, text), missingness, skew, distribution histograms, and correlation matrices.
- **Missing Value Imputation**: Supports Mean, Median, Mode, and K-Nearest Neighbors (KNN) imputation, preserving targets.
- **Feature Transformations**: Log transforms, standardization, and one-hot encoding with automatic correlation comparison against targets.

### 4. AutoML Model Search & Champion Selection
- **Model Registry** (`backend/services/registry.py`): `GET/POST /api/projects/{id}/registry`, `GET /api/projects/{id}/registry/{version}/download`. Each version stores the model file under its own key plus the imputation (and screening results), preprocessing plan, family and best parameters.
- **Task-Specific Model Families** (`backend/services/model_search.py`): each task has its own five-model lineup instead of one generic list.

  | Task | Models | Adapts to the data |
  |---|---|---|
  | Classification | Logistic Regression, Random Forest, Extra Trees, XGBoost, LightGBM | Imbalanced target → class weighting (and minority up-weighting for binary XGBoost) joins the search |
  | Regression | Ridge Regression, Random Forest, Gradient Boosting, XGBoost, LightGBM | Target outliers → robust losses (absolute error, pseudo-Huber, Huber) join the search |

  Training can also run a subset of the family (Training page, `POST /api/projects/{id}/train?models=XGBoost&models=LightGBM`, or an agent goal such as "retrain only the boosted models"). `GET /api/projects/{id}/models` returns the lineup. Adding a task is one more entry in `FAMILIES`.
- **Hyperparameter Optimization**: Uses Optuna (`TPESampler`) to optimize hyperparameters per candidate model over validation splits.
- **Strict Leakage Prevention**: Champion selection evaluates validation metrics (Weighted F1 for classification, MSE for regression). Held-out test metrics are kept independent.
- **Complete Pipeline Export**: Downloadable `.pkl` artifacts contain end-to-end scikit-learn `Pipeline` objects bundling preprocessing and estimators, ready to accept raw feature rows.

### 5. Interpretability & Monitoring
- **Local & Global SHAP**: Computes global feature importance and row-level local SHAP explanations (TreeExplainer and Permutation SHAP).
- **Data Drift Detection**: Evaluates baseline vs. production dataset distributions using Population Stability Index (PSI) to alert on feature drift.
- **Interactive Inference**: Real-time single-row prediction and probability scoring directly in the web UI.

### 6. Project Agent (LangGraph)
The agent page has two modes, both built on LangGraph in `backend/services/agent/`.

**Agent (autonomous runs)** — give it a goal ("Build the best model", "Audit this project", "Try to improve the model", "Retrain only the tree-based models") and it works on its own: `observe → decide → gate → act → observe … → finish`.
- `observe` re-reads the project and works out which tools are usable now (class balance is classification-only, the leaderboard needs trained models, drift needs a monitoring report, and so on).
- `decide` picks the next step from the goal, the dataset traits and every earlier result. Gemini decides when `GEMINI_API_KEY` is set (`AIDSO_AGENT_MODEL`, `AIDSO_AGENT_FALLBACK_MODEL` override the models); otherwise a rule-based policy drives the same loop.
- `act` really executes, through the same routes as the UI: change a feature's preprocessing, start training (whole family or a subset), wait for the job, switch the champion. Every change is written to the project timeline.
- `gate` pauses for approval before each change when the run is started in **Ask before changes** mode; **Autonomous** is the default.
- "Improve" goals keep the better result: if the new run scores worse than where it started, the agent retrains with the original setup.
- Failures are diagnosed (for example a missing training worker or a failed job) and the run ends with a report: Outcome, What I did, Findings, Recommendations.
- Runs execute in the background on the API server and survive leaving the page; a server restart marks in-flight runs as failed.
- API: `POST /api/projects/{id}/agent/runs` (`{goal, mode: auto|review}`), `GET .../agent/runs`, `GET .../agent/runs/{run_id}`, `POST .../agent/runs/{run_id}/decision` (`{approve}`), `POST .../agent/runs/{run_id}/cancel`.

**Ask (chat)** — answers questions by calling the same read tools, with `inspect → plan → tools` rounds; it never changes the project, and requests to train or switch champion come back as cards you confirm. API: `POST /api/projects/{id}/agent`, `POST .../agent/stream` (NDJSON), `GET .../agent/tools`.

Tests (no Docker, worker or API key needed): `python -m unittest tests.test_agent`, `tests.test_agent_runs`, `tests.test_model_families` — run each file separately.

### 7. Grounded AI Assistant (Gemini)
- The original single-shot chat endpoint (`POST /api/projects/{id}/chat`) is still available, powered by Google Gemini (with graceful local fallback summaries if unconfigured).
- Contextually grounded with real project evidence: EDA metrics, candidate model results, HPO trial histories, selection rationale, and timeline events.
- Strict system prompt demarcation prevents prompt injection from untrusted dataset contents.

---

## Frontend & Design

- **Public landing page** — `frontend/src/pages/LandingPage.jsx` (React, route `/` when signed out and `/landing`).
  - After *north.cloud*: large uppercase grotesk headlines that rise in on load over halftone line art, mono text and labels, hairline blueprint cells with corner marks, and a pinned "From upload to model" section on a steel-grey band: thick textured slabs (contours, lines, grid, dots, particles) stacked in 3D, the active one lit in the brand gradient, beside ruled accordion rows with diamond markers.
  - After *sereinwealth.com*: serif italic accent words, a floating glass pill nav (it turns pale with dark text over light sections), a statement whose words light up as you scroll, a gradient panel that widens as it scrolls in, and a glass card carousel with a progress line.
  - Nav links scroll within the page (the app uses a HashRouter, so plain `#section` links would open a route). One way in: every button goes to the login page, which has Sign in / Create account tabs. The theme toggle is an icon only.
- **Logged-in app**, after north.cloud only: a glass header with a breadcrumb (`ADS / Projects / <project>`), a sidebar of numbered, ruled links under the project name in uppercase, a dashboard with an uppercase headline, a stat row of large numbers in hairline cells and the projects as ruled rows with diamond markers (open, ask, download per row), and a project overview built the same way (status line, uppercase name, stat cells, champion rows, recent milestones). The other project pages (Agent, Timeline, Dataset, EDA, Feature engineering, Training, Explainability, Knowledge card, Registry, Monitoring, Profile, System status) share the same treatment through `#main-content` styles in `index.css`: uppercase page titles with diamond labels, flat hairline cells instead of rounded cards, gradient pill actions, theme-aware tags and chart colours (`--chart-*` tokens, so charts read in both dark and light mode).
- **Colour and type** (`frontend/src/index.css`): gradients between primary `#2C6CBC` and secondary `#71C3F7`, glass panels, near-black ground in dark mode, pale sky in light mode, steel grey `#B3BFCC` for north-style bands. Type: Inter Tight (uppercase display), Instrument Serif (italic accent words and the scroll statement), JetBrains Mono (all body text and labels). Motion respects `prefers-reduced-motion`.
- `frontend/public/landing.html` and `frontend/public/assets/` hold an earlier static landing page built with the `design-taste-frontend` skill; it is no longer linked from the app.

## Project Status

**Done and tested**
- End-to-end flow: sign up → create project (name, CSV, target, goal) → quarantine + sandbox validation → automatic agent run → feature engineering → imputation screening → task-family training → verification → registration → download. Verified in a real run through the worker and Docker sandbox.
- LangGraph autonomous agent (Agent tab) and project chatbot (Ask tab); review mode with approvals; cancel; failure diagnosis; run reports.
- Task-specific model families (five models each for classification and regression) with data-aware search spaces and model subsets.
- Model registry with immutable, downloadable versions.
- Numbers written as text are read as numbers: a column whose every real value is numeric, with blanks or placeholders such as `?`, `NA` or `-` for missing entries (Telco's `TotalCharges`, Auto MPG's `horsepower`), is converted on load (`coerce_numeric_text` in `services/preprocessing.py`) and inside the saved pipeline, so it is imputed rather than dropped and a downloaded model accepts such raw rows.
- Each training result records the sandbox's library versions (Python, scikit-learn, XGBoost, LightGBM, pandas, NumPy, SciPy); registered versions keep them and the Registry page shows a matching `pip install` line, because loading a pickle with other versions (XGBoost especially) can silently change its predictions.
- Dashboard with real project data, agent status, Ask and model download per project.

**In progress**
- Responsive layouts (tablet and phone): the redesign targets desktop first.

**Known issues**
- Antivirus scanning is not active (development/bypass mode).
- `tests.test_workflows.test_gemini_local_file_and_production_environment_precedence` fails on the committed code (it uses a `local-` key that `services/gemini.py` rejects); not caused by recent changes.

## Architecture Overview

```
┌────────────────────────────────────────────────────────┐
│                   React Web Frontend                   │
│         (Vite, Tailwind CSS, Responsive UI)            │
└───────────────────────────┬────────────────────────────┘
                            │ HTTP / REST / Cookies
                            ▼
┌────────────────────────────────────────────────────────┐
│              FastAPI Backend (Trusted Broker)          │
│    - Auth & Project Management                         │
│    - Quarantine & ClamAV Stream Inspection             │
│    - Staging Datasets & Discarding Sensitive Env       │
└──────────────┬──────────────────────────┬──────────────┘
               │                          │
      Database Queue (PostgreSQL)         │ Docker CLI (stdin/stdout pipe)
               │                          ▼
               ▼                ┌───────────────────────────────┐
┌──────────────────────────────┐│   aidso-sandbox Container     │
│   Background Worker Loop     ││  - Non-root, network: none    │
│ (worker.py / worker/web.py)  ││  - Read-only root + tmpfs     │
│                              ││  - Optuna HPO & ML Training   │
└──────────────┬───────────────┘│  - SHAP Explanations & Drift  │
               │                └───────────────────────────────┘
               ▼
   (Calls Sandbox Broker)
```

---

## Getting Started

### Prerequisites
- **Python**: 3.11 or 3.12
- **Node.js**: 20+ (Node 22 recommended)
- **Docker**: Docker Desktop (with Linux containers)

### Quickstart (Local Development)

1. **Clone and install dependencies**:
   ```powershell
   git clone https://github.com/your-username/ai-data-science-os.git
   cd ai-data-science-os

   # Backend dependencies
   python -m pip install -r backend/requirements.txt

   # Frontend dependencies
   cd frontend
   npm ci
   cd ..
   ```

2. **Build the Sandbox Image**:
   ```powershell
   docker build -f backend/Dockerfile.sandbox -t aidso-sandbox:local backend
   ```

3. **Launch the stack**:
   ```powershell
   ./scripts/start-local.ps1
   ```
   Open **http://127.0.0.1:5176** in your browser.
   * A demo account is automatically seeded in local mode: `dummy_user` / `password123`.

Alternatively, start services in separate terminals:
```powershell
# Terminal 1: Backend API
cd backend
python -m uvicorn main:app --host 127.0.0.1 --port 8002 --reload

# Terminal 2: Training Worker
cd backend
python worker/worker.py

# Terminal 3: Frontend Dev Server
cd frontend
$env:AIDSO_BACKEND_URL = 'http://127.0.0.1:8002'
npm run dev -- --port 5176
```

---

## Docker Compose Setup

Run the full local stack including PostgreSQL, MinIO (S3-compatible storage), ClamAV malware scanning, and isolated sandboxing:

```sh
# 1. Build the execution sandbox image
docker build -f backend/Dockerfile.sandbox -t aidso-sandbox:local backend

# 2. Run Compose with Sandbox and Upload Security overlays
docker compose -f docker-compose.yml -f compose.sandbox.yml -f compose.uploads.yml up --build
```

Access:
- Frontend: `http://localhost:8081`
- Backend API: `http://localhost:8000/docs`
- MinIO Console: `http://localhost:9001` (user: `minioadmin` / password: `minioadmin`)

---

## Configuration & Environment Variables

Key settings in `backend/.env` (see [`backend/.env.example`](backend/.env.example) for defaults):

| Variable | Description | Default |
| :--- | :--- | :--- |
| `DATABASE_URL` | PostgreSQL or SQLite database connection string | `sqlite:///./tmp/aidso_database.db` |
| `ENVIRONMENT` | Environment (`local`, `development`, `production`) | `local` |
| `AIDSO_SANDBOX_IMAGE` | Docker sandbox image tag | `aidso-sandbox:local` |
| `AIDSO_SANDBOX_CPUS` | Maximum CPU cores allocated per sandbox container | `1` |
| `AIDSO_SANDBOX_MEMORY_MB`| Memory limit in MB per container | `1536` |
| `AIDSO_SANDBOX_CONCURRENCY`| Maximum simultaneous container runs | `1` |
| `AIDSO_TRAINING_RATE_LIMIT` | Training requests (train, agent runs, projects that start the agent) per client IP per minute; `0` disables | `2` |
| `AIDSO_TRUSTED_PROXY_HOPS` | Proxies you control in front of the API that append `X-Forwarded-For` (used to find the client IP) | `0` |
| `AIDSO_SANDBOX_BACKEND` | `docker` (`docker run` on a Docker host) or `kubernetes` (one pod per operation) | `docker` |
| `AIDSO_SANDBOX_NAMESPACE` | Namespace for sandbox pods (Kubernetes backend) | the pod's own namespace |
| `AIDSO_SANDBOX_POD_START_TIMEOUT` | Seconds a sandbox pod may take to start (Kubernetes backend) | `90` |
| `AIDSO_SANDBOX_RUNTIME_CLASS` | Optional RuntimeClass for sandbox pods, e.g. `gvisor` (Kubernetes backend) | `""` |
| `AIDSO_MALWARE_SCANNER` | Scanner mode (`clamav`, `development`, `bypass`) | `clamav` |
| `CLAMAV_HOST` / `CLAMAV_PORT` | ClamAV daemon connection details | `127.0.0.1` / `3310` |
| `GEMINI_API_KEY` | Optional Google Gemini API key for assistant chat | `""` |
| `S3_ENDPOINT_URL` | S3 / MinIO endpoint | `""` |
| `S3_BUCKET_NAME` | Storage bucket name | `aidso-datasets` |

---

## Testing & Verification

Run the comprehensive test suites:

```powershell
# Backend tests (from backend/). Run each file on its own: every test module binds its own
# disposable database at import, so running them in one process makes them interfere.
cd backend
$env:PYTHONPATH = (Resolve-Path ../.runtime/python).Path
Get-ChildItem tests/test_*.py | ForEach-Object { python -m unittest "tests.$($_.BaseName)" }

# Frontend lint & production build (from frontend/)
cd frontend
npm run lint
npm run build
```

* `test_agent`, `test_agent_runs` and `test_model_families` need neither Docker nor a Gemini key (the worker and sandbox are simulated, or training runs in-process). `test_workflows` needs Docker and the `aidso-sandbox:local` image.
* Current results: every file passes except one pre-existing failure in `test_workflows` (see Project Status).
* After changing anything under `backend/sandbox`, `backend/services` or `backend/pipeline`, rebuild the sandbox image (`docker build -f backend/Dockerfile.sandbox -t aidso-sandbox:local backend`); real training otherwise runs the old code.
* Real agent runs need the training worker (`python worker/worker.py` or `python worker/web.py`); without it the agent reports that the job is still queued.
* Landing page checks (from the repo root): `node .agents/skills/design-taste-frontend/scripts/copy-lint.mjs frontend/public/landing.html --kind software`, then `consistency.mjs` and `gate.mjs` from the same folder.
* For end-to-end validation, run `python scripts/e2e_workflows.py`.
* For in-depth security documentation and test checklists, refer to:
  * [`SANDBOXING.md`](SANDBOXING.md): Docker execution sandbox isolation boundaries and HMAC verification.
  * [`UPLOAD_SECURITY.md`](UPLOAD_SECURITY.md): Quarantine flow, S3 CORS/lifecycle policies, and ClamAV scanning.
  * [`WORKER_HOSTING.md`](WORKER_HOSTING.md): Web supervisor (`python worker/web.py`) with `/health` and `/ready` endpoints for hosted deployment.
  * [`VERIFICATION.md`](VERIFICATION.md): Audit logs and verification history.

---

## Deployment

**Kubernetes:** the whole stack (API, worker, frontend, gateway, Redis, ClamAV, and for local clusters PostgreSQL and MinIO) deploys with `kubectl apply -k deploy/k8s/overlays/local` or `.../production`. Training workers start as jobs arrive, from 0 up to 50 at once (KEDA), and training requests are limited to 2 per client IP per minute. On Kubernetes the sandbox runs each operation as its own short-lived, offline pod in a locked-down `aidso-sandbox` namespace instead of using a Docker socket. See [`deploy/k8s/README.md`](deploy/k8s/README.md).

Refer to [`DEPLOYMENT.md`](DEPLOYMENT.md) for production guidelines on Render or Railway:
- **API Service**: Run `uvicorn main:app --host 0.0.0.0 --port $PORT`.
- **Worker Service**: Run `python worker/worker.py` (or `python worker/web.py` for cloud platforms requiring a bound HTTP port).
- **Frontend**: Deploy static assets from `frontend/dist` on Vercel, Netlify, or Render Static Sites.
- **Storage & DB**: Managed PostgreSQL and AWS S3 with bucket lifecycle rules (`deploy/s3-quarantine-lifecycle.json`).
