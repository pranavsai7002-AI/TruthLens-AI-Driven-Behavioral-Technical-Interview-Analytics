# TruthLens — Final Production Deployment & Verification Report

**Deployment Date:** 2026-12-12  
**Status:** Live in Production (Frontend + Backend + Database + Auth + Private Storage Connected)

---

## 1. Live URLs & Cloud Services

| Component | Platform | Live Endpoint / Identifier |
|---|---|---|
| **Primary Frontend (Public)** | Vercel | https://truthlens-lovat-gamma.vercel.app |
| **Alternate Frontend Alias** | Vercel | https://truthlens-n-pranav-sai.vercel.app |
| **FastAPI Backend API** | Render (Singapore, Free Plan) | https://truthlens-backend-1ia4.onrender.com |
| **WebSocket Signaling** | Render WSS | `wss://truthlens-backend-1ia4.onrender.com/ws/{room_code}` |
| **GitHub Repository** | GitHub (`master` branch) | https://github.com/N-PRANAV-SAI/TruthLens-AI-Driven-Behavioral-Technical-Interview-Analytics |
| **Database, Auth & Private Storage** | Supabase (`ap-northeast-1`) | Project `TRUTHLENS` (`yxjxuzgmzyefyitrpius`) |

---

## 2. Supabase Database, Auth & Storage Status

*(No secret credentials or keys are included in this report.)*

- **Database Status:** `ACTIVE_HEALTHY` (PostgreSQL `17.12.0.002`)
- **Migrations Applied & Verified:**
  - `database/migrations/001_initial_schema.sql`
  - `database/migrations/002_rls_and_storage.sql` (includes explicit `GRANT` / `REVOKE` role statements for `service_role`, `authenticated`, and `anon`)
- **Tables Verified (all 6 with Row Level Security enabled):**
  1. `public.users`
  2. `public.interview_sessions`
  3. `public.interview_questions`
  4. `public.emotion_analytics`
  5. `public.interview_results`
  6. `public.interview_reports`
- **Policies & Triggers:** 22 RLS policies active across `public` tables and `storage.objects`; auth sync trigger `on_auth_user_created` enabled on `auth.users`.
- **Private Storage Buckets:**
  - `interview-reports` (`public = false`, `10 MB` limit, `application/pdf` only)
  - `profile-assets` (`public = false`, `2 MB` limit, `image/jpeg`, `image/png`, `image/webp` only)
- **Supabase Auth URL Configuration (Updated via Supabase CLI):**
  - `site_url`: `https://truthlens-lovat-gamma.vercel.app`
  - `additional_redirect_urls`: `https://truthlens-lovat-gamma.vercel.app/**`, `https://truthlens-n-pranav-sai.vercel.app/**`

---

## 3. Production Deployment Configuration

### Backend — Render (`truthlens-backend`, `srv-dcef7buq1p3s73ec4bfg`)
- **Runtime:** Python `3.11.9` (`singapore` region, `free` plan)
- **Build Command:** `pip install --no-cache-dir -r requirements.txt`
- **Start Command:** `gunicorn main:app -k uvicorn.workers.UvicornWorker --bind 0.0.0.0:$PORT --workers 1 --timeout 120`
- **Health Check:** `/health` (and readiness endpoint `/api/ready`)
- **Production AI Config:** `MODEL_WEIGHTS_PATH=model/emotion_model_omni_mlx.npz`, `OMP_NUM_THREADS=1`, `OPENBLAS_NUM_THREADS=1`, `ENABLE_DEEPFACE_AUTH=false`
- **Production CORS (`ALLOWED_ORIGINS`):**
  `https://truthlens-lovat-gamma.vercel.app,https://truthlens-n-pranav-sai.vercel.app`
- **Storage Mode:** `TRUTHLENS_STORAGE_MODE=supabase`, `SUPABASE_STORAGE_BUCKET=interview-reports`

### Frontend — Vercel (`truthlens`, `prj_gexqWyiE5Sv69tQ4FwiRczsWJfvM`)
- **Framework Preset:** `create-react-app`
- **Root Directory:** `frontend`
- **Install Command:** `npm install --legacy-peer-deps` (backed by `frontend/.npmrc`)
- **Build Command:** `npm run build` (`frontend/scripts/cra-runner.js` bridges `VITE_*` variables to `REACT_APP_*`)
- **Output Directory:** `build`
- **Deployment Protection:** `ssoProtection: false` (publicly accessible to candidates on any device without a Vercel account)
- **Frontend Environment Variables (Public Config Only):** `VITE_API_BASE_URL`, `REACT_APP_API_BASE_URL`, `VITE_WS_URL`, `REACT_APP_WS_URL`, `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY` (zero `service_role` / `sb_secret_` secrets embedded in bundle)

---

## 4. Security Audit Summary

- **GitHub Repository History:** Clean `master` branch (`https://github.com/N-PRANAV-SAI/TruthLens-AI-Driven-Behavioral-Technical-Interview-Analytics`). Previous legacy commits containing a MongoDB Atlas URI were overwritten with explicit user approval.
- **Secret Scan:** `0` secret hits (`mongodb://`, JWT service keys, `sb_secret_` keys) in source files or built frontend JS bundle (`964,972` bytes).
- **CORS Isolation:** Render `OPTIONS /api/auth/login` preflight returns `200` with `Access-Control-Allow-Origin` for `https://truthlens-lovat-gamma.vercel.app` and `https://truthlens-n-pranav-sai.vercel.app`, and `400` (`Allow-Origin: None`) for `http://localhost:3000`.
- **RBAC & Private Storage:**
  - Candidate accounts receive HTTP `403` on `/analyze`, `/api/sessions/create`, `/api/sessions/{code}/report`, `/api/sessions/{code}/report/pdf`, and `/api/sessions/{code}/report/signed-url`.
  - Candidate browser navigation to `/report/:sessionCode` is redirected back to `/dashboard/candidate`.
  - Direct unauthenticated requests to Supabase Storage `/storage/v1/object/public/interview-reports/...` fail; downloads require authenticated interviewer ownership or short-lived signed URLs (`300s`).
  - Both `sb_secret_*` and legacy `service_role` JWT headers are supported cleanly in `database.py`.

---

## 5. Verification & Test Results

### Local Test Suites
- **Backend (`pytest -v tests/test_production_readiness.py`):** **8 passed in 7.54s**
- **Frontend (`npm test -- --watchAll=false --forceExit`):** **4 passed, 4 total in 7.722s**

### Live Cloud API, WebSocket, AI & Storage Verification (against Render + Supabase)
- `GET /health` → `200 OK` (`database.connected: true, mode: supabase`, `model.ready: true, backend: numpy_cnn_bilstm_se`)
- `GET /api/ready` → `200 OK` (`ready: true`)
- CORS Preflight (`OPTIONS /api/auth/login`) → `200` for both Vercel URLs, `400` for `http://localhost:3000`
- Live Auth (`/api/auth/signup`, `/api/auth/login`) → Passed for `interviewer` and `candidate` roles
- Live Session Lifecycle & Q&A DB Persistence → Passed (`interview_sessions` & `interview_questions` persisted)
- Live WebSocket Signaling (`wss://truthlens-backend-1ia4.onrender.com/ws/{code}`) → Passed (`peer-joined`, SDP `offer` relay, `ping`/`pong`)
- Live CNN-BiLSTM + SE Attention `/analyze` on `frontend/public/candidate1.jpg` → Passed (`happy`, confidence `0.799`, 7-class output; corrupt bytes rejected `400`; candidate rejected `403`)
- Live PDF Report & Private Storage → Passed (`4,830`–`4,900` byte PDF generated, stored in `interview-reports`, downloaded via `/report/pdf` and 300s signed URL; candidate rejected `403`; public bucket URL rejected)

### Live Chrome Browser End-to-End Verification (Desktop `1440x900` & Mobile `375x812`)
- **Routes Audited:** `/`, `/auth`, `/login`, `/signup`, `/dashboard/interviewer`, `/dashboard/candidate`, `/report/{code}`, `/room/{code}`
- **UI & Assets:** `0` console errors, `0` JS page errors, `0` failed requests, `0` broken images, `0` horizontal overflow on desktop or mobile, dark navy theme (`rgb(2, 6, 23)`) preserved.
- **Interactive Flows Verified in Real Headless Chrome:**
  - Interviewer signup → `/dashboard/interviewer` → logout → `/login` → create session (`4CGP6T`) → `/room/4CGP6T`
  - Candidate signup → `/dashboard/candidate` → blocked from `/report/4CGP6T` → join session `4CGP6T` → `/room/4CGP6T`
  - Live AI `/analyze` + PDF save → Interviewer rendered `/report/4CGP6T` in Chrome
  - Temporary E2E accounts/sessions/reports deleted cleanly afterward (`users_cnt: 0`, `sessions_cnt: 0`, `reports_cnt: 0`).
- **Condition Observed During Browser Testing (ISP DNS Note):** On the local Windows ISP connection used during verification, default DNS resolution for `truthlens-lovat-gamma.vercel.app` returned `216.198.79.195` / `64.29.17.195` and timed out on one direct `page.goto` attempt (`10000ms`), while Chrome routed via Vercel's `76.76.21.21` edge (`--host-resolver-rules`) and earlier Chrome probes loaded cleanly at `200 OK`. See Section 7 if your local ISP blocks default `*.vercel.app` A-records.

### Not Yet Tested Across Separate Physical Devices
- **Two-Laptop Cross-Network WebRTC Media:** Real two-laptop peer-to-peer WebRTC media over two separate physical cameras/networks was **not** run in this session (only headless Chrome contexts with fake media streams + live Render WSS signaling were verified).

---

## 6. Known Free-Tier Limitations

1. **Render Free Instance Spin-Down:** Services sleep after 15 minutes of inactivity; the first request after idle can take ~30–60 seconds to wake. The frontend displays `ServerStatusBanner` and retries `/health` gracefully.
2. **Ephemeral Render Local Disk:** Render free disk resets on restart/redeploy; all interview analytics and PDF reports persist permanently in Supabase PostgreSQL and private Supabase Storage (`interview-reports`).
3. **512 MB RAM Ceiling (`ENABLE_DEEPFACE_AUTH=false`):** Face ID biometric signup/login is disabled on the free tier (`503`) to keep memory well under 512 MB; standard email/password authentication via Supabase Auth and NumPy CNN-BiLSTM + SE Attention inference run cleanly within limits.
4. **WebRTC Cross-Network NAT (Optional TURN):** Google STUN servers (`stun.l.google.com:19302`) are configured. Symmetric NATs / strict enterprise firewalls on two-laptop calls may require setting `TURN_SERVER_URL`, `TURN_USERNAME`, and `TURN_CREDENTIAL` in Render environment variables.
5. **Ethical AI Scope Notice:** Emotion predictions represent automated facial-expression estimates across seven classes (`angry`, `disgust`, `fear`, `happy`, `neutral`, `sad`, `surprise`) and do **not** determine honesty, deception, or psychological state.

---

## 7. How to Run a Real Interview Across Two Laptops

1. **Laptop 1 (Interviewer):**
   - Open `https://truthlens-lovat-gamma.vercel.app/signup`.
   - Choose **Interviewer**, create an account (email + password ≥ 6 chars), and enter `/dashboard/interviewer`.
   - Enter the interview role/position and click **Create New Session**. Allow camera/microphone permissions.
   - Copy the generated 6-character **Session Code** shown in the room/URL.
2. **Laptop 2 (Candidate):**
   - Open `https://truthlens-lovat-gamma.vercel.app/signup` (use a second device/network or a separate browser session).
   - Choose **Candidate**, register/sign in, enter your name and the 6-character **Session Code**, and click **Join**. Allow camera/microphone permissions.
3. **Conduct & Complete Interview:**
   - Verify live video/audio WebRTC connection, manage questions/answers, and view live facial-expression analytics on the Interviewer side.
   - End the interview session and save results.
4. **View & Download Report (Interviewer Only):**
   - Open `/report/<SESSION_CODE>` (or click **View Report** / **Download PDF** from `/dashboard/interviewer`).

---

## 8. Remaining Manual Actions Required From You

1. **Rotate / Delete Legacy MongoDB Atlas Credentials (Important):**
   - Even though production uses Supabase PostgreSQL exclusively, log in to **MongoDB Atlas** (`https://cloud.mongodb.com` → **SECURITY → Database Access**) and delete or reset the password of the legacy database user referenced in the earlier repository commits. Review **SECURITY → Network Access** (`0.0.0.0/0`) if no longer required.
2. **Test a Two-Laptop WebRTC Call:**
   - Follow Section 7 on two physical devices. If video fails to connect on restricted mobile/corporate Wi-Fi, add free/metered TURN credentials (`TURN_SERVER_URL`, `TURN_USERNAME`, `TURN_CREDENTIAL`) in Render Dashboard → Environment.
3. **If Your Local Browser Times Out Opening `*.vercel.app`:**
   - Enable **Secure DNS (DNS-over-HTTPS)** in Chrome/Edge (**Settings → Privacy and security → Security → Use secure DNS → Cloudflare `1.1.1.1` or Google `8.8.8.8`**), or attach a custom domain to Vercel (`Project Settings → Domains`).
4. **Optional Security & CI Enhancements:**
   - Enable Vercel 2FA: `https://vercel.com/account/settings/authentication?setup=authenticator`.
   - Connect Vercel Git Integration (`Vercel Dashboard → truthlens → Settings → Git`) if you want future `git push` commits to auto-deploy Vercel automatically in addition to Render.
