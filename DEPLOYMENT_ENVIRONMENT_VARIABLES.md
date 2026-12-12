# TruthLens — Deployment Environment Variables Reference

All placeholder values below are fake examples. Never commit real credentials to GitHub or expose secret keys in frontend code.

---

## Environment Variable Matrix

| Variable Name | Platform | Public or Secret | Purpose | Example Format (Placeholder) |
| :--- | :--- | :--- | :--- | :--- |
| `VITE_API_BASE_URL` | **Vercel** | Public | Base URL of deployed Render FastAPI backend; bridged automatically to `REACT_APP_API_BASE_URL` by `frontend/scripts/cra-runner.js` | `https://truthlens-backend.onrender.com` |
| `REACT_APP_API_BASE_URL` | **Vercel** *(Optional alias)* | Public | Direct CRA alias if not using `VITE_API_BASE_URL` | `https://truthlens-backend.onrender.com` |
| `VITE_WS_URL` | **Vercel** *(Optional)* | Public | Explicit WebSocket signaling origin (`wss://`); derived automatically from `VITE_API_BASE_URL` when omitted | `wss://truthlens-backend.onrender.com` |
| `VITE_SUPABASE_URL` | **Vercel** *(Optional)* | Public | Public Supabase project URL (not required because frontend talks through Render backend) | `https://abcdefghijklmnop.supabase.co` |
| `VITE_SUPABASE_ANON_KEY` | **Vercel** *(Optional)* | Public | Public Supabase `anon` key protected by RLS (never put `service_role` here!) | `sb_publishable_example_anon_key_only` |
| `REACT_APP_TURN_URL` | **Vercel** *(Optional)* | Public | Client fallback TURN URL if not provided by backend `/api/webrtc/config` | `turn:global.relay.metered.ca:80` |
| `REACT_APP_TURN_USERNAME` | **Vercel** *(Optional)* | Public/Client | Client fallback TURN username (prefer setting `TURN_*` on Render `/api/webrtc/config` instead) | `example_turn_user` |
| `REACT_APP_TURN_CREDENTIAL` | **Vercel** *(Optional)* | Client-exposed if set | Client fallback TURN credential (prefer setting on Render `/api/webrtc/config` instead) | `example_turn_credential` |
| `PYTHON_VERSION` | **Render** | Public | Pins Render Python runtime to match tested local environment | `3.11.9` |
| `ENVIRONMENT` | **Render** | Public | Activates strict production CORS & disables local SQLite fallback | `production` |
| `TRUTHLENS_STORAGE_MODE` | **Render** | Public | Forces Supabase PostgreSQL + Auth + Storage persistence (`supabase`) | `supabase` |
| `ALLOWED_ORIGINS` | **Render** | Public | Comma-separated exact Vercel frontend origins allowed by CORS (no trailing slash, no `*`) | `https://truthlens-app.vercel.app` |
| `ALLOWED_ORIGIN_REGEX` | **Render** *(Optional)* | Public | Optional regex for Vercel preview deployment domains | `^https://truthlens-app.*\.vercel\.app$` |
| `SUPABASE_URL` | **Render** | Public/Config | Supabase Project URL (`Project Settings → API → Project URL`) | `https://abcdefghijklmnop.supabase.co` |
| `SUPABASE_ANON_KEY` | **Render** | Public key | Supabase `anon` public key used for GoTrue password/user token calls | `sb_publishable_example_anon_key_only` |
| `SUPABASE_SERVICE_ROLE_KEY` | **Render** | **STRICT SECRET** | Privileged server-only Supabase key for admin signup, RLS-gated server queries & private Storage uploads. **NEVER put in Vercel/frontend.** | `sb_secret_example_service_role_key_do_not_expose` |
| `SUPABASE_STORAGE_BUCKET` | **Render** | Public/Config | Private Storage bucket name for generated interview PDF reports | `interview-reports` |
| `OMP_NUM_THREADS` | **Render** | Public/Config | Caps OpenMP threads to `1` so container stays inside 512 MB RAM | `1` |
| `OPENBLAS_NUM_THREADS` | **Render** | Public/Config | Caps OpenBLAS thread arenas to `1` on shared cloud hypervisors (prevents 512 MB OOM) | `1` |
| `MODEL_WEIGHTS_PATH` | **Render** | Public/Config | Primary trained CNN-BiLSTM + SE Attention weights file | `model/emotion_model_omni_mlx.npz` |
| `MODEL_FALLBACK_WEIGHTS_PATH` | **Render** | Public/Config | Fallback trained CNN-BiLSTM + SE Attention weights file | `model/emotion_model_best_mlx.npz` |
| `ENABLE_DEEPFACE_AUTH` | **Render** | Public/Config | Keeps heavy DeepFace VGG-Face (>1 GB RAM) disabled on 512 MB free tier | `false` |
| `TURN_SERVER_URL` | **Render** *(Optional)* | Config | Comma-separated TURN/TURNS relay URIs served via authenticated `/api/webrtc/config` | `turn:global.relay.metered.ca:80,turns:global.relay.metered.ca:443` |
| `TURN_USERNAME` | **Render** *(Optional)* | Secret/Config | TURN server username served only to authenticated room participants | `example_turn_user` |
| `TURN_CREDENTIAL` | **Render** *(Optional)* | **SECRET** | TURN server password/credential served only to authenticated room participants | `example_turn_password` |
| `SESSION_TTL_HOURS` | **Render** *(Optional)* | Config | Hours before newly created interview session codes expire | `24` |
| `RATE_LIMIT_AUTH_PER_MIN` | **Render** *(Optional)* | Config | Per-IP rate limit on `/api/auth/*` endpoints | `20` |
| `RATE_LIMIT_SESSION_PER_MIN` | **Render** *(Optional)* | Config | Per-IP rate limit on `/api/sessions/create` and `/api/sessions/validate` | `60` |
| `RATE_LIMIT_ANALYZE_PER_MIN` | **Render** *(Optional)* | Config | Per-IP rate limit on `/analyze` frame inference endpoint | `120` |
