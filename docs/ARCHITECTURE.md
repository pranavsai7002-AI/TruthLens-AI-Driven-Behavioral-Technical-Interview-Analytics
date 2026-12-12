# TruthLens System Architecture

This document details the production engineering design, runtime boundaries, and real-time communication flows of **TruthLens** as implemented in the codebase.

---

## 1. Architectural Overview

TruthLens separates real-time media transport from low-frequency AI inference and privileged persistence:

![TruthLens Production System Architecture](images/truthlens-architecture.png)

1. **Client Layer (Two Browsers)**: Interviewers and candidates connect via a React 19 Single Page Application served by Vercel. Media streams flow directly peer-to-peer over WebRTC (`DTLS/SRTP`) without transiting Render or Supabase Storage.
2. **Signaling & Inference Layer (FastAPI on Render)**: A single-worker Gunicorn + Uvicorn ASGI process coordinates WebRTC room signaling over WebSockets (`/ws/{room_code}`), enforces role-based access control, evaluates candidate video frames in memory using the pure-NumPy CNN-BiLSTM + SE Attention engine (`ai_engine/`), and builds PDF reports in memory (`pdf.py`).
3. **Persistence Layer (Supabase Cloud)**: User authentication (`GoTrue`), relational interview records (`PostgreSQL` with Row Level Security), and confidential PDF reports (`Storage` private buckets) are accessed exclusively over HTTPS via `database.py` (`SupabaseAdapter`).

---

## 2. WebRTC & WebSocket Signaling Lifecycle

Implemented in `frontend/src/hooks/useWebRTC.js` and `main.py` (`RoomManager` + `@app.websocket("/ws/{room_code}")`):

```mermaid
sequenceDiagram
    autonumber
    participant I as Interviewer Browser
    participant API as FastAPI RoomManager (/ws/{code})
    participant C as Candidate Browser

    I->>API: GET /api/webrtc/config (Bearer JWT)
    API-->>I: ICE servers (Google STUN + optional TURN)
    I->>API: WSS connect /ws/{code}
    I->>API: {"token": "<jwt>", "name": "Interviewer"} (15s timeout)
    API->>API: Verify JWT + DB ownership (close 4401/4403 on fail)
    C->>API: WSS connect /ws/{code} + auth payload
    API-->>I: {"type": "peer-joined", "role": "candidate"}
    API-->>C: {"type": "peer-joined", "role": "interviewer"}
    I->>API: {"type": "offer", "sdp": "..."}
    API-->>C: Relay SDP offer
    C->>API: {"type": "answer", "sdp": "..."}
    API-->>I: Relay SDP answer
    I<<->>C: ICE candidates relayed via WSS until P2P DTLS established
    I<==>C: Direct encrypted WebRTC Audio / Video / Screen Share
    I<<->>C: Heartbeat ping/pong (25s), chat, question-sync, answer-sync
```

### Key Reliability Controls
- **Authentication Timeout**: Unauthenticated WebSocket connections are terminated after **15 seconds** with close code `4408`.
- **Single-Seat Role Replacement**: If a peer reconnects with the same role, `RoomManager.join` closes the stale socket (`4000`) and updates the room map cleanly.
- **Reconnection**: `useWebRTC.js` uses exponential backoff (up to 6 attempts) on transient disconnects without losing UI state.
- **ICE Servers**: Defaults to Google public STUN servers (`stun.l.google.com:19302`, `stun1`, `stun2`) and dynamically appends `TURN_SERVER_URL` credentials from `/api/webrtc/config` when configured for symmetric NAT traversal.

---

## 3. Frontend Runtime & Render Cold-Start Resilience

- **Create React App Bridge (`frontend/scripts/cra-runner.js`)**: Preserves Create React App (`react-scripts: 5.0.1`) while translating Vercel/Vite-style variables (`VITE_API_BASE_URL`, `VITE_WS_URL`, `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY`) into `REACT_APP_*` environment variables at build/start time.
- **Cold-Start Handling (`frontend/src/services/api.js` & `ServerStatusBanner.jsx`)**:
  - Axios uses a `65s` request timeout to survive Render free-tier spin-up (~30–55s).
  - Non-frame-polling API requests retry transient network/`502`/`503`/`504` responses up to 2 times while notifying `ServerStatusBanner` (`waking` state).
  - Expired access tokens (`401`) trigger a single shared `/api/auth/refresh` call before dispatching `truthlens:session-expired`.
- **SPA Routing (`frontend/vercel.json`)**: Configures a fallback rewrite to `/index.html` alongside strict security and media headers (`Permissions-Policy: camera=(self), microphone=(self), display-capture=(self)`).

---

## 4. Backend Database Adapter & Ephemeral Filesystem Safety

`database.py` selects one of three explicit storage backends:

| Mode | Trigger Condition | Behavior |
|---|---|---|
| `SupabaseAdapter` | `TRUTHLENS_STORAGE_MODE=supabase`, or `auto` with `SUPABASE_URL` & `SUPABASE_SERVICE_ROLE_KEY` set | Production HTTPS integration against Supabase Auth, PostgREST, and Storage. Supports both modern `sb_secret_*` (`apikey` only) and legacy 3-part `service_role` JWTs (`apikey` + `Authorization: Bearer`). |
| `LocalSQLiteAdapter` | `ENVIRONMENT=development` without Supabase credentials | Local SQLite (`data/truthlens.db`) + local PDF directory for offline development and unit tests. |
| `UnconfiguredAdapter` | `ENVIRONMENT=production` without valid Supabase credentials | Fails closed (`503`) rather than silently falling back to an ephemeral SQLite file on Render. |

All ReportLab PDFs (`pdf.py`) are built strictly inside `io.BytesIO` buffers and streamed directly to/from Supabase Storage (`interview-reports`) without requiring persistent local disk storage.
