# TruthLens — Complete Beginner-Friendly Production Deployment Guide
**Stack:** GitHub (Source) → Supabase (PostgreSQL, Auth, Private Storage) → Render (FastAPI + Gunicorn/Uvicorn + CNN-BiLSTM AI) → Vercel (Create React App Frontend)

---

## Verified Repository Facts
- **Project Root Folder to Upload:** Upload the **inner** folder containing `main.py`, `requirements.txt`, `render.yaml`, `Procfile`, `model/`, `database/`, and `frontend/` (do **not** upload a double-nested parent directory).
- **Backend:** **FastAPI** (`main.py`) served via **Gunicorn + UvicornWorker** (`--workers 1`). Not Flask.
- **Frontend:** **Create React App** (`frontend/`, `react-scripts` 5.0.1). Not Vite. `frontend/scripts/cra-runner.js` bridges `VITE_API_BASE_URL` into `REACT_APP_API_BASE_URL` automatically during `npm run build`.
- **AI Engine:** `ai_engine/numpy_cnn_lstm.py` executes the exact 78-array trained **CNN-BiLSTM + Squeeze-Excitation + Temporal Attention** weights (`model/emotion_model_omni_mlx.npz`) with pure NumPy + OpenBLAS (`OMP_NUM_THREADS=1`, `OPENBLAS_NUM_THREADS=1`).

---

## A. GitHub Setup (Step-by-Step)

1. **Locate the right folder:**
   Open your terminal inside the inner project folder that directly contains `main.py`, `requirements.txt`, and `frontend/`:
   ```bash
   cd TruthLens-AI-Driven-Behavioral-Technical-Interview-Analytics-master
   ```
   *(Verify by checking `ls` / `dir`: you should see `main.py` and `frontend/` right there, NOT another `TruthLens-...` folder.)*
2. **Initialize Git (if `.git` does not exist):**
   ```bash
   git init
   ```
3. **Verify secrets are NOT tracked before staging:**
   Ensure no `.env` or `.env.local` file exists with real keys (`.gitignore` already ignores `.env`, `.env.*`, `data/`, `*.db`, `*.pdf`, `frontend/node_modules/`, and `frontend/build/` while keeping `.env.example`).
   ```bash
   git status
   ```
   Confirm `model/emotion_model_omni_mlx.npz`, `model/emotion_model_best_mlx.npz`, and `model/emotion_model_best.keras` **are** included, and **no** `.env` file appears.
4. **Commit and connect to your GitHub repository:**
   - On GitHub.com, click **New repository** (e.g., `truthlens-production`), leave it empty (no README/gitignore).
   - Run:
     ```bash
     git add .
     git status   # Double-check there are no .env or secret files listed
     git commit -m "Prepare TruthLens for production deployment"
     git branch -M main
     git remote add origin https://github.com/<YOUR_GITHUB_USERNAME>/<YOUR_REPO_NAME>.git
     git push -u origin main
     ```

---

## B. Supabase Setup (Database, Auth & Private Storage)

1. **Create a Supabase project:**
   - Go to [supabase.com](https://supabase.com) → **Dashboard** → **New project**.
   - Select your Organization, enter Project Name (`truthlens`), set a strong Database Password (save it in a password manager), pick a Region close to your Render region (e.g. Oregon / Ohio / Frankfurt / Singapore), and click **Create new project**.
2. **Run Migration `001_initial_schema.sql`:**
   - Left sidebar → **SQL Editor** → **+ New query**.
   - Copy the entire contents of `database/migrations/001_initial_schema.sql` and paste into the editor.
   - Click **Run** (bottom-right). Confirm `Success. No rows returned`.
3. **Run Migration `002_rls_and_storage.sql`:**
   - Click **+ New query** again.
   - Copy the entire contents of `database/migrations/002_rls_and_storage.sql` and paste into the editor.
   - Click **Run**. Confirm `Success`.
   - Open **Database → Tables** in the left sidebar and verify all 6 tables exist: `users`, `interview_sessions`, `interview_questions`, `emotion_analytics`, `interview_results`, `interview_reports`.
4. **Verify Storage Buckets:**
   - Left sidebar → **Storage → Buckets**.
   - Confirm **`interview-reports`** and **`profile-assets`** appear and **Public** is toggled **OFF** (Private) on both.
5. **Configure Authentication:**
   - Left sidebar → **Authentication → Providers → Email**: ensure **Enable Email provider** is ON. (The backend creates confirmed accounts via Supabase Admin API, so signups work immediately without SMTP delays.)
   - Left sidebar → **Authentication → URL Configuration**: leave **Site URL** as default for now; update it to your Vercel URL in Step E.
6. **Copy Your Project Credentials:**
   - Left sidebar → **Project Settings** (gear icon at bottom-left) → **API**:
     - **Project URL** (`https://<ref>.supabase.co`) → used as `SUPABASE_URL` on **Render** (and optional `VITE_SUPABASE_URL` on Vercel).
     - **Project API keys → `anon` `public`** → used as `SUPABASE_ANON_KEY` on **Render** (public client key).
     - **Project API keys → `service_role` `secret`** (click Reveal) → used **ONLY** as `SUPABASE_SERVICE_ROLE_KEY` on **Render** (bypasses RLS strictly on the backend after Python role/ownership checks; **never** put this in `frontend/` or Vercel).

---

## C. Render Setup (FastAPI Backend + AI Inference)

1. **Connect GitHub & Create Web Service:**
   - Log into [render.com](https://render.com) → **New +** → **Web Service**.
   - Connect your GitHub account and select your TruthLens repository.
2. **Configure Service Settings:**
   - **Name**: `truthlens-backend`
   - **Region**: Same or closest region to your Supabase project.
   - **Branch**: `main`
   - **Root Directory**: *(leave blank if `main.py` and `requirements.txt` are at repo root)*.
   - **Language / Runtime**: `Python 3`
   - **Instance Type**: `Free` (`512 MB RAM`, `0.1 CPU`)
   - **Build Command**:
     ```bash
     pip install --no-cache-dir -r requirements.txt
     ```
   - **Start Command**:
     ```bash
     gunicorn main:app -k uvicorn.workers.UvicornWorker --bind 0.0.0.0:$PORT --workers 1 --timeout 120
     ```
   - **Health Check Path** *(under Advanced)*: `/health`
3. **Add Environment Variables** (click **Environment Variables → Add Environment Variable**):
   - `PYTHON_VERSION` = `3.11.9`
   - `ENVIRONMENT` = `production`
   - `TRUTHLENS_STORAGE_MODE` = `supabase`
   - `OMP_NUM_THREADS` = `1`
   - `OPENBLAS_NUM_THREADS` = `1`
   - `MODEL_WEIGHTS_PATH` = `model/emotion_model_omni_mlx.npz`
   - `ENABLE_DEEPFACE_AUTH` = `false`
   - `SUPABASE_STORAGE_BUCKET` = `interview-reports`
   - `SUPABASE_URL` = *(paste Supabase Project URL)*
   - `SUPABASE_ANON_KEY` = *(paste Supabase `anon` key)*
   - `SUPABASE_SERVICE_ROLE_KEY` = *(paste Supabase `service_role` key)*
   - `ALLOWED_ORIGINS` = `http://localhost:3000` *(temporary — update with your Vercel URL in Step E)*
   - *(Optional cross-network WebRTC TURN)*: `TURN_SERVER_URL`, `TURN_USERNAME`, `TURN_CREDENTIAL`
4. **Deploy & Verify `/health`:**
   - Click **Create Web Service**.
   - Wait for the build logs to finish (`Your service is live`).
   - Copy your Render URL (e.g. `https://truthlens-backend.onrender.com`).
   - Open `https://truthlens-backend.onrender.com/health` in your browser.
   - Confirm:
     ```json
     {
       "status": "healthy",
       "environment": "production",
       "database": { "connected": true, "mode": "supabase" },
       "model": {
         "ready": true,
         "architecture": "CNN-BiLSTM + SE Attention + Temporal Attention",
         "backend": "numpy_cnn_bilstm_se",
         "weights_file": "emotion_model_omni_mlx.npz"
       }
     }
     ```

---

## D. Vercel Setup (React Frontend)

1. **Import Repository:**
   - Log into [vercel.com](https://vercel.com) → **Add New…** → **Project** → **Import** your TruthLens GitHub repository.
2. **Configure Build & Root Directory:**
   - **Root Directory**: Click **Edit** → choose **`frontend`** → Continue.
   - **Framework Preset**: Select **`Create React App`**.
   - **Build and Output Settings** (expand if collapsed):
     - **Build Command**: `npm run build`
     - **Output Directory**: `build`
     - **Install Command**: `npm install --legacy-peer-deps`
3. **Add Environment Variables** (expand **Environment Variables**):
   - **Key**: `VITE_API_BASE_URL`
   - **Value**: `https://truthlens-backend.onrender.com` *(your exact Render URL, **no** trailing slash)*
   - *(Optional TURN fallback if not set on Render)*: `REACT_APP_TURN_URL`, `REACT_APP_TURN_USERNAME`, `REACT_APP_TURN_CREDENTIAL`
4. **Deploy & Verify:**
   - Click **Deploy**.
   - Once complete, copy your public Vercel URL (e.g. `https://truthlens-app.vercel.app`).
   - Visit `https://truthlens-app.vercel.app/login` and press **F5 / Refresh** to confirm SPA routing via `frontend/vercel.json` works cleanly without a 404.

---

## E. Final Connection & Two-Laptop End-to-End Test

1. **Update Render CORS (`ALLOWED_ORIGINS`):**
   - Go to **Render Dashboard → `truthlens-backend` → Environment**.
   - Edit **`ALLOWED_ORIGINS`** and replace with your exact Vercel domain (no trailing slash):
     ```text
     https://truthlens-app.vercel.app
     ```
   - *(Optional for Vercel preview branch URLs)*: add `ALLOWED_ORIGIN_REGEX` = `^https://truthlens-app.*\.vercel\.app$`
   - Click **Save Changes** (Render automatically restarts the service).
2. **Update Supabase Site URL:**
   - Go to **Supabase Dashboard → Authentication → URL Configuration**.
   - Set **Site URL** to `https://truthlens-app.vercel.app` and click **Save**.
3. **Verify API, Auth, Database & PDF Pipeline:**
   - On **Laptop 1 (Interviewer)**:
     1. Open `https://truthlens-app.vercel.app/signup`, choose **Interviewer**, create an account. (Check **Supabase → Table Editor → `users`** to confirm row saved.)
     2. Click **Create New Session** → copy the 6-character code (e.g., `XK1R9P`). (Check **`interview_sessions`** & **`interview_questions`** tables in Supabase.)
   - On **Laptop 2 (Candidate, separate browser/network)**:
     1. Open `https://truthlens-app.vercel.app/signup`, choose **Candidate**, create an account.
     2. Enter your name + session code `XK1R9P` → click **Join Interview Room** → allow Camera & Microphone.
   - **Live Two-Laptop Check:**
     1. Confirm audio & video appear on both laptops and **Signaling Ready** is green.
     2. Confirm Laptop 1's **CNN-BiLSTM Neural Feed** updates every 3 seconds with estimated expressions (and check **`emotion_analytics`** rows in Supabase).
     3. Advance a question on Laptop 1 and verify Laptop 2's prompt updates; optionally type & save answer notes on Laptop 2.
     4. On Laptop 1, click **End Session**, enter scores & feedback, and click **Save & View Report**.
     5. Confirm `/report/XK1R9P` loads, **`interview_results`** & **`interview_reports`** tables have new rows, **Supabase Storage → `interview-reports`** contains the PDF, and **Download PDF Report** downloads the file.
   - **Security Check:**
     1. On Laptop 2 (Candidate), try visiting `https://truthlens-app.vercel.app/report/XK1R9P` — confirm redirect to `/dashboard/candidate`.
     2. Register a second Interviewer account and confirm they **cannot** see Laptop 1's sessions or reports.
