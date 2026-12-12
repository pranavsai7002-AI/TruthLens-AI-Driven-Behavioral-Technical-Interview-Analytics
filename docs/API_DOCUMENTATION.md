# TruthLens REST API & WebSocket Reference

All routes are served by FastAPI (`main.py`). In production, CORS allows only explicit origins configured in `ALLOWED_ORIGINS` (plus optional `ALLOWED_ORIGIN_REGEX`).

---

## 1. Health & Readiness

| Method | Path | Auth | Description |
|---|---|---|---|
| `GET` | `/` | Public | Service identity (`TruthLens API`) and health link. |
| `GET` | `/health` | Public | Returns service health (`healthy` / `degraded`), database connection status (`supabase` / `local`), AI model readiness, weights file, 7 classes, and active room count. Render health check target. |
| `GET` | `/api/ready` | Public | Returns `{ "ready": bool, "model": ..., "database": ... }` indicating whether CNN-BiLSTM weights are loaded. |

---

## 2. Authentication (Supabase Auth + PostgreSQL Profile)

Rate-limited per IP via `RATE_LIMIT_AUTH_PER_MIN` (default `20/min`).

| Method | Path | Auth | Description |
|---|---|---|---|
| `POST` | `/api/auth/signup` | Public | Registers user in Supabase Auth (`/auth/v1/admin/users`), syncs `public.users` (`role`: `interviewer` or `candidate`), and returns profile + JWT `token` + `refreshToken`. |
| `POST` | `/api/auth/login` | Public | Authenticates via Supabase GoTrue password grant (`/auth/v1/token`) and returns authoritative database role + tokens. |
| `POST` | `/api/auth/refresh` | Public | Exchanges `refreshToken` for refreshed JWTs and user profile. |
| `POST` | `/api/auth/logout` | Optional Bearer | Revokes session / logs out via Supabase GoTrue when Bearer token is provided. |
| `GET` | `/api/auth/me` | Bearer | Verifies JWT server-side and returns the authenticated user profile. |
| `POST` | `/api/auth/face-signup` / `face-login` | Public | Returns `503` on free tier (`ENABLE_DEEPFACE_AUTH=false`); prompts email/password auth. |

---

## 3. Interview Sessions, Questions & Analytics

Protected by `get_current_user` (any authenticated user) or `require_interviewer` (must have `role === "interviewer"` in `public.users`).

| Method | Path | Role | Description |
|---|---|---|---|
| `POST` | `/api/sessions/create` | Interviewer | Creates a session with a unique 6-character code (`TTL`: `SESSION_TTL_HOURS`, default `24h`) and seeds initial prompts. Rate-limited (`60/min`). |
| `POST` | `/api/sessions/validate` | Authenticated | Validates session code, checks expiration (`410`) / completed lock, binds candidate on join, and prevents session hijacking by other candidates (`403`). Rate-limited (`30/min`). |
| `GET` | `/api/sessions` | Authenticated | Lists sessions owned by the interviewer (or joined by the candidate). Candidates receive session metadata without private interviewer analytics. |
| `GET` | `/api/sessions/{code}` | Participant | Returns session details for owner interviewer or assigned candidate (`403` otherwise). |
| `GET` | `/api/sessions/{code}/questions` | Participant | Lists ordered questions (`behavioral`, `technical`, `system_design`, `custom`) and saved answers. |
| `POST` | `/api/sessions/{code}/questions` | Interviewer | Appends a custom question to `interview_questions`. |
| `PATCH` | `/api/sessions/{code}/questions/{question_id}/answer` | Participant | Updates `candidate_answer` for a question. |
| `POST` | `/analyze` | Interviewer | Multipart JPEG/PNG upload (`<= 5 MB`, rate-limited `120/min`). Runs `CNN-BiLSTM + SE Attention`, appends row to `emotion_analytics` when `persist=true` and `face_detected=true`, and returns 7-class probabilities, metrics, and ethical disclaimer. |
| `POST` | `/api/sessions/{code}/results` | Interviewer | Persists final technical/communication scores, feedback, emotion timeline, marks session `completed`, generates in-memory PDF via `pdf.py`, uploads to private `interview-reports` bucket, and writes metadata to `interview_reports`. |
| `GET` | `/api/sessions/{code}/report` | Interviewer | Returns full analytics JSON + `reportPath` (`403` for candidates or other interviewers). |
| `POST` | `/api/sessions/{code}/report/generate` | Interviewer | Re-generates PDF report in Supabase Storage and returns a `300s` signed URL. |
| `GET` | `/api/sessions/{code}/report/signed-url` | Interviewer | Returns a fresh `300s` private signed URL for the latest PDF (`403` for candidates). |
| `GET` | `/api/sessions/{code}/report/pdf` | Interviewer | Streams PDF bytes (`application/pdf`) directly from private Supabase Storage with `Content-Disposition: attachment` (`403` for candidates). |
| `GET` | `/generate-report` | Interviewer | Backwards-compatible PDF endpoint (delegates to stored report when `session_code` is provided). |

---

## 4. WebRTC ICE & WebSocket Signaling

### `GET /api/webrtc/config` (Authenticated)
Returns Google STUN servers plus optional TURN entry when `TURN_SERVER_URL` is configured on Render (`{ "iceServers": [...], "turnConfigured": bool }`).

### `WS /ws/{room_code}`
1. **Connect & Authenticate**: Server accepts the WebSocket and waits up to **15 seconds** for initial JSON `{ "token": "<supabase_jwt>", "name": "<display_name>" }` (or `?token=` query param).
   - Timeout → closes with **`4408`**.
   - Invalid/expired JWT → closes with **`4401`**.
   - Not the owning interviewer or authorized candidate → closes with **`4403`**.
2. **Room Events**:
   - Server sends `{"type": "peer-joined", "role": "...", "name": "..."}` to both peers once joined, and `{"type": "peer-left", "role": "..."}` on disconnect.
3. **Client Messages Supported**:
   - `{"type": "ping"}` → server replies `{"type": "pong"}`.
   - `{"type": "offer" | "answer" | "ice-candidate", ...}` → relayed strictly to the opposite role in the room.
   - `{"type": "chat" | "question-sync" | "answer-sync", ...}` → broadcast to the other peer in the room.
