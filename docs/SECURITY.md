# TruthLens Security Architecture

TruthLens protects interview data, user identities, and candidate analytics through defense-in-depth across the React frontend, FastAPI backend, and Supabase PostgreSQL + Storage layers.

---

## 1. Authentication & Role Integrity

- **Supabase Auth Verification**: Passwords are never handled or hashed by custom tables in production. Signups and logins authenticate via Supabase GoTrue (`/auth/v1/admin/users`, `/auth/v1/token`), and every protected API/WebSocket request validates the `Bearer` JWT server-side via `/auth/v1/user` (`database.verify_access_token`).
- **Authoritative Server-Side Roles**: Supported roles are `interviewer` and `candidate`.
  - Login and token verification always resolve `role` from PostgreSQL `public.users`, ignoring any client-supplied role hint.
  - Database RLS policy `users_update_own_profile` prevents authenticated users from escalating or mutating their own `role` column via PostgREST.

---

## 2. Row Level Security (RLS) & Access Isolation

Defined in `database/migrations/001_initial_schema.sql` and `database/migrations/002_rls_and_storage.sql`, RLS is enabled (`relrowsecurity = true`) on all **6 public tables** with **22 active policies**:

| Table | Interviewer Access | Candidate Access | Anonymous (`anon`) |
|---|---|---|---|
| `public.users` | Own profile only (`auth.uid() = id`) | Own profile only (`auth.uid() = id`) | Revoked |
| `public.interview_sessions` | Own sessions only (`interviewer_id = auth.uid()`) | Sessions joined (`candidate_id = auth.uid()`) | Revoked |
| `public.interview_questions` | Read/Write/Delete for own sessions | Read & update answers for joined sessions | Revoked |
| `public.emotion_analytics` | Own sessions only (`is_session_interviewer`) | **Denied** (RLS + API `403`) | Revoked |
| `public.interview_results` | Own sessions only (`is_session_interviewer`) | **Denied** (RLS + API `403`) | Revoked |
| `public.interview_reports` | Own sessions only (`is_session_interviewer`) | **Denied** (RLS + API `403`) | Revoked |

Cross-table helper functions `public.is_session_interviewer(UUID)` and `public.is_session_participant(UUID)` use `SECURITY DEFINER` with `SET search_path = public` to prevent recursive RLS checks.

---

## 3. Private Storage & Report Access

- **Private Buckets**:
  - `interview-reports`: `public = FALSE`, `10 MB` file cap, MIME type restricted to `application/pdf`.
  - `profile-assets`: `public = FALSE`, `2 MB` file cap, MIME types restricted to `image/jpeg`, `image/png`, `image/webp`.
- **Upload Validation (`database.py`)**: Verifies `%PDF-` magic bytes and size `<= 10 MB` before uploading to `<interviewer_uuid>/<session_code>/<filename>.pdf`.
- **Authorized Retrieval**: Unauthenticated requests to `/storage/v1/object/public/interview-reports/...` fail. Authorized interviewers retrieve reports strictly via authenticated `GET /api/sessions/{code}/report/pdf` or short-lived **300-second** signed URLs (`GET /api/sessions/{code}/report/signed-url`).

---

## 4. Network, Transport & Application Hardening

- **CORS (`main.py`)**: In `ENVIRONMENT=production`, wildcard `*` origins are stripped automatically; only exact domains in `ALLOWED_ORIGINS` (and optional `ALLOWED_ORIGIN_REGEX`) receive `Access-Control-Allow-Origin`.
- **Rate Limiting**: Per-IP sliding-window limits protect `/api/auth/*` (`20/min`), `/api/sessions/validate` (`30/min`), `/api/sessions/create` (`60/min`), and `/analyze` (`120/min`).
- **Session Anti-Hijack & Expiry**: Session codes expire after `SESSION_TTL_HOURS` (`410 Gone`). Once claimed by a candidate, attempts by a different candidate account to validate the same code fail with `403 Forbidden`.
- **Frontend Security Headers (`frontend/vercel.json`)**: Enforces `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, and scoped `Permissions-Policy: camera=(self), microphone=(self), display-capture=(self)`.
- **Secret Hygiene**: `SUPABASE_SERVICE_ROLE_KEY` stays strictly on Render backend (`SupabaseAdapter` supports both `sb_secret_*` and legacy 3-part `service_role` JWTs). Zero secrets exist in `frontend/` bundles, `.env.example` templates, or Git history.
