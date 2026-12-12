# Contributing to TruthLens

Thank you for your interest in contributing to **TruthLens**! Please follow these guidelines to keep the codebase clean, secure, and production-ready.

---

## 1. Local Development Workflow

1. Fork or branch from `master`:
   ```bash
   git checkout -b feat/your-feature-name
   ```
2. Set up the backend and frontend locally using `.env.example` and `frontend/.env.example` (never commit `.env`, `.env.local`, or secret keys).
3. Keep production dependencies lightweight in `requirements.txt` so the backend stays compatible with Render's 512 MB free-tier memory ceiling (`requirements-full-ml.txt` is reserved for local ML training / Apple MLX / DeepFace workflows).

---

## 2. Verification Requirements Before Opening a PR

Run all existing verification checks before pushing:

```bash
# Backend unit & integration tests
pytest -v tests/test_production_readiness.py

# Frontend unit & routing tests
cd frontend
npm test -- --watchAll=false --forceExit

# Frontend production build check
VITE_API_BASE_URL=http://127.0.0.1:8000 npm run build
```

---

## 3. Code Quality, Security & Ethics Standards

- **No Secrets in Git**: Never commit API keys, `SUPABASE_SERVICE_ROLE_KEY`, database passwords, or tokens.
- **Preserve Auth & RLS**: Do not bypass server-side token validation, role checks (`interviewer` vs `candidate`), or Row Level Security policies.
- **AI Honesty & Ethical Framing**:
  - Do not replace real CNN-BiLSTM predictions with random or fabricated placeholder values.
  - Never describe TruthLens facial-expression outputs as lie detection, honesty measurement, or proof of psychological state.
- **UI Consistency**: Preserve the dark navy (`#020617` / `slate-950`) and electric cyan/neon styling and verify desktop + mobile responsiveness (`npm run build` cleanly compiles with zero errors).
