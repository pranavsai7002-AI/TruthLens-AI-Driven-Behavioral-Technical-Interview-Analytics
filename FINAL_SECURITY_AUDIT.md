# TruthLens — Final Security Audit Report

**Audit Date:** 2026-12-12  
**Scope:** Full repository source code, `.env*` files, Git status, Supabase SQL/RLS/Storage policies, FastAPI backend endpoints, WebSocket signaling, and React frontend bundle.

---

## 1. Credential & Git History Audit

### Findings on Previously Exposed MongoDB URI
- **Current Source Code:** Scanned all Python, JS/JSX, SQL, YAML, Markdown, Shell, and example config files across the workspace (excluding `node_modules` and `build`).
  - **Result:** `0` occurrences of the old MongoDB host, username, or password remain in any file (`database.py` and `dev/test_db.py` were both migrated away from MongoDB).
- **Environment Files:** Only `.env.example` and `frontend/.env.example` exist in the repository; both contain placeholder text only. Real `.env` and `.env.*` files are excluded via `.gitignore` and `frontend/.gitignore`.
- **Git History:** Checked `.git` presence in the project workspace — **this folder is not currently a Git repository** (`fatal: not a git repository`). No local `.git` history containing the old credential exists in this directory.
  - **Important Check for Your Remote GitHub Repository:** If the original upstream GitHub repo (`TruthLens-AI-Driven-Behavioral-Technical-Interview-Analytics`) previously had commits containing the MongoDB Atlas URI before you downloaded this ZIP archive, those historical commits still exist on GitHub's commit history!
  - **Do NOT blindly rewrite public Git history without coordination:** Rewriting Git history (`git filter-repo` + force push) invalidates collaborators' local clones and open PRs. Because we replaced MongoDB with Supabase, **rotating the MongoDB Atlas credential itself immediately neutralizes the old secret** without needing destructive Git history rewrites (and if you initialize a fresh Git repo from this cleaned directory per the guide, your new repo starts with zero exposed secrets!).

### Action Required: Rotate Previously Exposed MongoDB Credentials
Even though TruthLens now uses **Supabase PostgreSQL**, you should immediately revoke the old MongoDB Atlas database user/password in case that cluster holds any legacy data:
1. Log into **MongoDB Atlas** ([cloud.mongodb.com](https://cloud.mongodb.com)).
2. Go to **SECURITY → Database Access** in the left sidebar.
3. Locate the legacy database user previously referenced in the original code → click **Edit → Edit Password** (generate a brand-new random password) or **Delete** the user if the cluster is no longer needed.
4. Review **SECURITY → Network Access** and remove `0.0.0.0/0` if it was left open.

---

## 2. Frontend Secret Exposure Audit

- Searched `frontend/src/` and `frontend/public/` for `SUPABASE_SERVICE_ROLE_KEY`, `service_role`, database URIs, or hardcoded credentials: **0 matches**.
- `frontend/src/config/env.js` uses only public endpoint configuration (`VITE_API_BASE_URL` / `REACT_APP_API_BASE_URL` and optional `VITE_WS_URL` / `VITE_SUPABASE_ANON_KEY`).
- Built production JS bundle (`frontend/build/`) contains only `VITE_API_BASE_URL` and never includes any Supabase secret.

---

## 3. Authentication, Authorization & RLS Audit

1. **Server-Side Token Verification:** Every protected route (`get_current_user` / `require_interviewer` in `main.py`) verifies the `Bearer` JWT against Supabase Auth (`/auth/v1/user`) and looks up the authoritative user profile and role in `public.users`.
2. **Role Spoofing Prevention:**
   - Removed client-side role override from `frontend/src/context/AuthContext.jsx`.
   - `login_user` and `verify_access_token` always return the role stored in PostgreSQL `public.users`, never a role supplied by the client login form.
   - `002_rls_and_storage.sql` policy `"users_update_own_profile"` prevents authenticated users from altering their own `role` column directly via PostgREST.
3. **Interviewer & Candidate Isolation:**
   - **Row Level Security (`002_rls_and_storage.sql`)** is enabled on all 6 tables: `users`, `interview_sessions`, `interview_questions`, `emotion_analytics`, `interview_results`, and `interview_reports`.
   - `emotion_analytics`, `interview_results`, and `interview_reports` enforce `public.is_session_interviewer(session_id)` — **candidates cannot query analytics or reports**, and **interviewer A cannot query interviewer B's records**.
   - FastAPI backend routes (`/api/sessions/{code}/report`, `/api/sessions/{code}/report/pdf`, `/api/sessions/{code}/report/signed-url`, `/analyze`, `/api/sessions/{code}/results`) additionally enforce `user["role"] == "interviewer"` and `session["interviewer_id"] == user["id"]`.
   - `/api/sessions/validate` checks session expiration (`expires_at`), status (`expired` / `completed`), and prevents a second candidate from claiming a session already bound to another candidate (`403`).
   - React route `/report/:sessionCode` in `frontend/src/App.jsx` is restricted via `<ProtectedRoute role="interviewer">`.

---

## 4. Storage, Network, Rate Limiting & Input Validation Audit

1. **Private Storage Buckets:** `interview-reports` (`public = FALSE`, `10 MB` limit, `application/pdf` MIME restriction) and `profile-assets` (`public = FALSE`, `2 MB` limit, image MIME types) are private. Downloads require authenticated interviewer ownership checks (`GET /api/sessions/{code}/report/pdf`) or short-lived 300-second signed URLs (`GET /api/sessions/{code}/report/signed-url`).
2. **Upload & Frame Validation:** `/analyze` enforces a `5 MB` max upload size (`413`), rejects empty payloads (`400`), validates OpenCV decoding and minimum frame dimensions (`400`), and returns `503` if model weights are missing rather than fabricating scores. PDF uploads verify `%PDF-` magic header and `<= 10 MB` size.
3. **CORS:** Wildcard `*` is stripped in `ENVIRONMENT=production`; only origins explicitly listed in `ALLOWED_ORIGINS` (plus optional `ALLOWED_ORIGIN_REGEX`) are permitted.
4. **Rate Limiting:** Sliding-window per-IP rate limits protect `/api/auth/*` (`20/min`), `/api/sessions/validate` (`30/min`), and `/analyze` (`120/min`). *(Note: rate limiter is in-memory per process, which fits Render `--workers 1`.)*
5. **WebSocket Signaling Security:** `/ws/{room_code}` enforces a 15-second initial auth timeout (`4408`), validates the Supabase JWT (`4401`), and checks room ownership/participation (`4403`) before joining `RoomManager`.
6. **Error Handling:** Global exception handlers in `main.py` log stack traces server-side and return sanitized error JSON to clients without leaking credentials or internal paths.
