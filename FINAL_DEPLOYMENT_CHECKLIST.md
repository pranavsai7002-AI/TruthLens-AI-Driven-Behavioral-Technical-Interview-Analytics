# TruthLens — Final Production Deployment Checklist

Use this checklist in order before declaring your public TruthLens deployment live.

---

## 1. Pre-Push Repository & Security Check
- [ ] Confirmed terminal is in the inner project folder containing `main.py`, `requirements.txt`, `database/`, `model/`, and `frontend/`.
- [ ] Confirmed NO `.env` or `.env.local` file containing real keys exists inside the folder to be pushed.
- [ ] Confirmed `model/emotion_model_omni_mlx.npz` and `model/emotion_model_best_mlx.npz` exist (`4.6 MB` each).
- [ ] Confirmed legacy MongoDB Atlas database user/password previously present in the original repo has been rotated/revoked in MongoDB Atlas.
- [ ] Pushed repository cleanly to GitHub (`git status` showed zero secret files).

## 2. Supabase Database, Auth & Storage Setup
- [ ] Created new Supabase project (free tier).
- [ ] Executed [`database/migrations/001_initial_schema.sql`](database/migrations/001_initial_schema.sql) in **SQL Editor**.
- [ ] Executed [`database/migrations/002_rls_and_storage.sql`](database/migrations/002_rls_and_storage.sql) in **SQL Editor**.
- [ ] Verified all 6 tables exist under **Database → Tables**:
  - `users`, `interview_sessions`, `interview_questions`, `emotion_analytics`, `interview_results`, `interview_reports`.
- [ ] Verified Row Level Security (RLS) is **Enabled** on all 6 tables.
- [ ] Verified **Storage → Buckets** shows `interview-reports` and `profile-assets` both set to **Private (`Public = OFF`)**.
- [ ] Verified **Authentication → Providers → Email** is **Enabled**.
- [ ] Copied `SUPABASE_URL`, `SUPABASE_ANON_KEY`, and `SUPABASE_SERVICE_ROLE_KEY` from **Project Settings → API**.

## 3. Render Backend Deployment
- [ ] Created Web Service connected to GitHub repo (`Plan = Free`, `Runtime = Python 3`).
- [ ] Verified **Build Command**: `pip install --no-cache-dir -r requirements.txt`
- [ ] Verified **Start Command**: `gunicorn main:app -k uvicorn.workers.UvicornWorker --bind 0.0.0.0:$PORT --workers 1 --timeout 120`
- [ ] Verified **Health Check Path**: `/health`
- [ ] Configured all required backend environment variables (`PYTHON_VERSION=3.11.9`, `ENVIRONMENT=production`, `TRUTHLENS_STORAGE_MODE=supabase`, `OMP_NUM_THREADS=1`, `OPENBLAS_NUM_THREADS=1`, `MODEL_WEIGHTS_PATH=model/emotion_model_omni_mlx.npz`, `ENABLE_DEEPFACE_AUTH=false`, `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_STORAGE_BUCKET=interview-reports`).
- [ ] Opened `https://<your-render-backend>.onrender.com/health` and confirmed:
  - `"status": "healthy"`
  - `"database": {"connected": true, "mode": "supabase"}`
  - `"model": {"ready": true, "backend": "numpy_cnn_bilstm_se"}`

## 4. Vercel Frontend Deployment
- [ ] Imported GitHub repository into Vercel.
- [ ] Set **Root Directory** to `frontend`.
- [ ] Set **Framework Preset** to `Create React App`.
- [ ] Set **Install Command** to `npm install --legacy-peer-deps`, **Build Command** to `npm run build`, **Output Directory** to `build`.
- [ ] Set `VITE_API_BASE_URL` = `https://<your-render-backend>.onrender.com` *(no trailing slash)*.
- [ ] Verified `SUPABASE_SERVICE_ROLE_KEY` is **NOT** added anywhere in Vercel.
- [ ] Deployed and verified `/login` refresh works without a 404.

## 5. Final Wiring & Live End-to-End Verification
- [ ] Set `ALLOWED_ORIGINS` on Render to your exact Vercel URL (`https://<your-app>.vercel.app`, no trailing slash).
- [ ] Updated **Site URL** in Supabase **Authentication → URL Configuration** to `https://<your-app>.vercel.app`.
- [ ] Tested Interviewer signup/login on Laptop 1 and confirmed row in Supabase `users` table.
- [ ] Tested Session creation and verified row in Supabase `interview_sessions` & `interview_questions`.
- [ ] Tested Candidate signup/login & joining session on Laptop 2 (separate browser/network).
- [ ] Tested two-laptop WebRTC video/audio, live chat, question/answer sync, and 3-second CNN-BiLSTM emotion predictions.
- [ ] *(If cross-network WebRTC stalls at "Waiting..." behind corporate/mobile NAT)* Configured free TURN credentials (`TURN_SERVER_URL`, `TURN_USERNAME`, `TURN_CREDENTIAL`) on Render and retested.
- [ ] Ended interview as Interviewer → verified `interview_results`, `emotion_analytics`, and `interview_reports` rows in Supabase.
- [ ] Verified PDF report exists in Supabase **Storage → `interview-reports`** and downloads properly from `/report/<CODE>`.
- [ ] Confirmed Candidate **cannot** open `/report/<CODE>` and a second Interviewer **cannot** view the first Interviewer's sessions.
