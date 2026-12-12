# TruthLens — Updated Production Deployment Guide

> **Note:** This file mirrors [`DEPLOYMENT_GUIDE.md`](DEPLOYMENT_GUIDE.md) and serves as the canonical Phase 2 deployment reference alongside [`FINAL_DEPLOYMENT_CHECKLIST.md`](FINAL_DEPLOYMENT_CHECKLIST.md), [`DEPLOYMENT_ENVIRONMENT_VARIABLES.md`](DEPLOYMENT_ENVIRONMENT_VARIABLES.md), and [`FINAL_SECURITY_AUDIT.md`](FINAL_SECURITY_AUDIT.md).

## Architecture Overview
- **Frontend:** Vercel (`frontend/`, Create React App + Tailwind CSS, `VITE_API_BASE_URL` bridged by `frontend/scripts/cra-runner.js`)
- **Backend:** Render (`main.py`, FastAPI + Gunicorn/Uvicorn `--workers 1`, `/health` check)
- **AI Engine:** `ai_engine/numpy_cnn_lstm.py` + `ai_engine/predictor.py` running trained **CNN-BiLSTM + Squeeze-Excitation + Temporal Attention** weights (`model/emotion_model_omni_mlx.npz`, 78 float32 arrays, 7 classes) with `OMP_NUM_THREADS=1` & `OPENBLAS_NUM_THREADS=1` (~95 MB observed working set on Windows; well under Render's 512 MB RAM ceiling)
- **Database, Auth & Storage:** Supabase PostgreSQL (`001_initial_schema.sql`, `002_rls_and_storage.sql`), Supabase GoTrue Auth, and private `interview-reports` Storage bucket

---

## Step-by-Step Deployment Order

### 1. GitHub (Source Control)
1. Open terminal in the **inner** directory containing `main.py` and `frontend/`.
2. Initialize Git if needed: `git init`
3. Verify `.gitignore` excludes `.env`, `.env.*`, `data/`, `*.db`, `*.pdf`, `frontend/build/`, `frontend/node_modules/`.
4. Verify no `.env` files exist locally with real keys (`git status`).
5. Push to your GitHub repo:
   ```bash
   git add .
   git commit -m "Production deployment setup: Vercel + Render + Supabase"
   git branch -M main
   git remote add origin https://github.com/<USERNAME>/<REPO>.git
   git push -u origin main
   ```

### 2. Supabase (Database, Auth, Storage)
1. **Create Project:** [supabase.com](https://supabase.com) → **New project** → select region near Render.
2. **Execute Migration 001:** **SQL Editor → + New query** → paste [`database/migrations/001_initial_schema.sql`](database/migrations/001_initial_schema.sql) → **Run**.
3. **Execute Migration 002:** **SQL Editor → + New query** → paste [`database/migrations/002_rls_and_storage.sql`](database/migrations/002_rls_and_storage.sql) → **Run**.
4. **Verify Auth:** **Authentication → Providers → Email** → ensure **Enable Email provider** is ON.
5. **Verify Storage:** **Storage → Buckets** → confirm `interview-reports` and `profile-assets` exist with **Public = OFF**.
6. **Copy Credentials:** **Project Settings → API**:
   - `Project URL` → Render `SUPABASE_URL`
   - `anon public` → Render `SUPABASE_ANON_KEY`
   - `service_role secret` → Render `SUPABASE_SERVICE_ROLE_KEY` *(backend-only; NEVER in Vercel)*

### 3. Render (Backend + AI Inference + WebSocket Signaling)
1. **Create Web Service:** [render.com](https://render.com) → **New + → Web Service** → connect your GitHub repo.
2. **Service Configuration:**
   - **Root Directory:** blank (if `main.py` is at repo root)
   - **Runtime:** Python 3 (`PYTHON_VERSION=3.11.9`)
   - **Plan:** Free (512 MB RAM)
   - **Build Command:** `pip install --no-cache-dir -r requirements.txt`
   - **Start Command:** `gunicorn main:app -k uvicorn.workers.UvicornWorker --bind 0.0.0.0:$PORT --workers 1 --timeout 120`
   - **Health Check Path:** `/health`
3. **Set Environment Variables** (exact table in [`DEPLOYMENT_ENVIRONMENT_VARIABLES.md`](DEPLOYMENT_ENVIRONMENT_VARIABLES.md)):
   - `PYTHON_VERSION=3.11.9`, `ENVIRONMENT=production`, `TRUTHLENS_STORAGE_MODE=supabase`
   - `OMP_NUM_THREADS=1`, `OPENBLAS_NUM_THREADS=1`
   - `MODEL_WEIGHTS_PATH=model/emotion_model_omni_mlx.npz`, `ENABLE_DEEPFACE_AUTH=false`
   - `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_STORAGE_BUCKET=interview-reports`
   - `ALLOWED_ORIGINS=http://localhost:3000` *(temporary until Step 5)*
4. **Verify Health:** Open `https://<your-render-service>.onrender.com/health` → confirm `"status": "healthy"`, `"database": {"connected": true, "mode": "supabase"}`, `"model": {"ready": true}`.

### 4. Vercel (Frontend)
1. **Import Project:** [vercel.com](https://vercel.com) → **Add New… → Project** → select your GitHub repo.
2. **Build Settings:**
   - **Root Directory:** `frontend`
   - **Framework Preset:** `Create React App`
   - **Install Command:** `npm install --legacy-peer-deps`
   - **Build Command:** `npm run build`
   - **Output Directory:** `build`
3. **Environment Variables:**
   - `VITE_API_BASE_URL` = `https://<your-render-service>.onrender.com` *(no trailing slash)*
4. **Deploy:** Click **Deploy** and note your Vercel URL `https://<your-app>.vercel.app`.

### 5. Final Connection & Live Testing
1. **Lock Down CORS on Render:** In **Render Dashboard → Environment**, update `ALLOWED_ORIGINS` to `https://<your-app>.vercel.app` and save.
2. **Update Supabase Auth URL:** In **Supabase → Authentication → URL Configuration**, set **Site URL** to `https://<your-app>.vercel.app`.
3. **Run Two-Laptop Verification:**
   - Interviewer signup/login → create session → copy 6-char code.
   - Candidate signup/login on second laptop/network → enter code → join room.
   - Verify live WebRTC audio/video, live CNN-BiLSTM predictions every 3s, question/answer sync, End Session → PDF stored in Supabase Storage `interview-reports` → authenticated PDF download.
   - Verify Candidate receives `403` / redirect on interviewer report routes.

---

## Known Free-Tier Limitations
1. **Render 15-minute Idle Sleep:** Cold start takes ~30–50 seconds (`ServerStatusBanner` + Axios retry handle this gracefully).
2. **Render 512 MB RAM Limit:** Face ID (`ENABLE_DEEPFACE_AUTH`) stays `false` on free tier because VGG-Face + TensorFlow exceeds 512 MB RAM; Email/Password Supabase Auth is used instead.
3. **Cross-Network WebRTC behind Symmetric NAT / Firewalls:** STUN-only works on standard home/office networks; strict corporate/carrier NATs require setting `TURN_SERVER_URL`, `TURN_USERNAME`, and `TURN_CREDENTIAL` on Render.
4. **Render Ephemeral Filesystem & In-Memory Rooms:** All persistent records & PDFs live in Supabase; WebRTC signaling rooms are in-memory (`--workers 1`), so `useWebRTC.js` automatically reconnects signaling with backoff if the backend restarts.
