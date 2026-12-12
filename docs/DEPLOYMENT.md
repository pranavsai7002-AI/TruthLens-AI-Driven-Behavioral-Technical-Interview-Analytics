# TruthLens Production Deployment Guide

TruthLens is deployed across four free-tier cloud services with zero paid add-ons:

| Layer | Service | Region / Settings |
|---|---|---|
| **Frontend** | Vercel | `frontend/`, Framework: `create-react-app`, Build: `npm run build`, Output: `build`, Install: `npm install --legacy-peer-deps` |
| **Backend** | Render Web Service | Root dir, Python `3.11.9`, Singapore region, Free plan, `gunicorn main:app -k uvicorn.workers.UvicornWorker --bind 0.0.0.0:$PORT --workers 1 --timeout 120`, Health check: `/health` |
| **Database, Auth & Storage** | Supabase | `ap-northeast-1`, PostgreSQL 17, RLS enabled on 6 tables, private Storage buckets (`interview-reports`, `profile-assets`) |
| **Source** | GitHub | `master` branch (`render.yaml` Blueprint ready) |

For full verified live deployment evidence, see [../TRUTHLENS_FINAL_DEPLOYMENT_REPORT.md](../TRUTHLENS_FINAL_DEPLOYMENT_REPORT.md).

---

## 1. Environment Variables (Placeholders Only)

### Backend — Render (`truthlens-backend`)
| Variable | Public/Secret | Value / Format |
|---|---|---|
| `PYTHON_VERSION` | Public | `3.11.9` |
| `ENVIRONMENT` | Public | `production` |
| `TRUTHLENS_STORAGE_MODE` | Public | `supabase` |
| `OMP_NUM_THREADS` / `OPENBLAS_NUM_THREADS` | Public | `1` |
| `MODEL_WEIGHTS_PATH` | Public | `model/emotion_model_omni_mlx.npz` |
| `ENABLE_DEEPFACE_AUTH` | Public | `false` (keeps RAM <512 MB) |
| `SUPABASE_URL` | Public | `https://<project-ref>.supabase.co` |
| `SUPABASE_ANON_KEY` | Public | `<supabase-anon-or-publishable-key>` |
| `SUPABASE_SERVICE_ROLE_KEY` | **Secret** | `<supabase-service-role-or-secret-key>` *(Backend only!)* |
| `SUPABASE_STORAGE_BUCKET` | Public | `interview-reports` |
| `ALLOWED_ORIGINS` | Public | `https://<your-frontend>.vercel.app` |
| `TURN_SERVER_URL` / `TURN_USERNAME` / `TURN_CREDENTIAL` | **Secret** | Optional TURN credentials for strict NAT networks |

### Frontend — Vercel (`frontend/`)
| Variable | Public/Secret | Value / Format |
|---|---|---|
| `VITE_API_BASE_URL` | Public | `https://<your-backend>.onrender.com` |
| `REACT_APP_API_BASE_URL` | Public | `https://<your-backend>.onrender.com` |
| `VITE_WS_URL` / `REACT_APP_WS_URL` | Public | `wss://<your-backend>.onrender.com` |
| `VITE_SUPABASE_URL` | Public | `https://<project-ref>.supabase.co` |
| `VITE_SUPABASE_ANON_KEY` | Public | `<supabase-anon-or-publishable-key>` |

> Never put `SUPABASE_SERVICE_ROLE_KEY` or database passwords in `frontend/` or any `VITE_*` / `REACT_APP_*` variable.

---

## 2. Database Setup Order (Supabase)

1. Create a Supabase project on the Free tier.
2. Execute SQL migrations in order (`Supabase SQL Editor` or `supabase db query --remote=<ref>`):
   1. `database/migrations/001_initial_schema.sql`
   2. `database/migrations/002_rls_and_storage.sql`
3. Configure **Authentication → URL Configuration** (`Site URL` and `Redirect URLs`) to match the deployed Vercel URL (`https://<your-frontend>.vercel.app/**`).

---

## 3. Operational & Free-Tier Considerations

- **Cold Starts**: Render Free web services spin down after 15 minutes of inactivity (~30–60s first request wake-up). `api.js` and `ServerStatusBanner.jsx` automatically surface status and retry.
- **Public Access on Vercel**: Ensure Vercel Deployment Protection (`SSO Authentication`) is disabled for production so external candidates can open the app without a Vercel login.
- **ISP Routing Note for `*.vercel.app`**: Some regional ISPs intermittently throttle or blackhole specific shared `*.vercel.app` A-records (`64.29.17.*` / `216.198.79.*`). Enabling browser **Secure DNS (DNS-over-HTTPS, e.g., Cloudflare `1.1.1.1`)** or binding a custom domain resolves this cleanly.
- **Two-Laptop WebRTC NAT**: Google STUN (`stun.l.google.com:19302`) works across most residential Wi-Fi networks; enterprise/symmetric NATs require setting `TURN_SERVER_URL`, `TURN_USERNAME`, and `TURN_CREDENTIAL` on Render.
