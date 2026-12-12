<div align="center">

# TruthLens

### AI-Driven Behavioral & Technical Interview Intelligence Platform

Real-time WebRTC peer-to-peer video interviewing, WebSocket session synchronization, and pure-NumPy **CNN-BiLSTM + Squeeze-and-Excitation + Temporal Attention** facial-expression analytics backed by **FastAPI**, **React**, and **Supabase**.

[![Live Demo](https://img.shields.io/badge/🚀_Live_Demo-truthlens--lovat--gamma.vercel.app-22d3ee?style=for-the-badge&labelColor=0f172a)](https://truthlens-lovat-gamma.vercel.app)
[![Backend Health](https://img.shields.io/badge/Backend_Health-Render_API-10b981?style=for-the-badge&labelColor=0f172a)](https://truthlens-backend-1ia4.onrender.com/health)
[![GitHub](https://img.shields.io/badge/GitHub-Repository-38bdf8?style=for-the-badge&logo=github&labelColor=0f172a)](https://github.com/N-PRANAV-SAI/TruthLens-AI-Driven-Behavioral-Technical-Interview-Analytics)

![Python](https://img.shields.io/badge/Python-3.11-3776AB?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-ASGI_%26_WebSockets-009688?style=flat-square&logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-19_SPA-61DAFB?style=flat-square&logo=react&logoColor=black)
![WebRTC](https://img.shields.io/badge/WebRTC-Peer--to--Peer-8B5CF6?style=flat-square&logo=webrtc&logoColor=white)
![Supabase](https://img.shields.io/badge/Supabase-Auth_%7C_PostgreSQL_%7C_Storage-3ECF8E?style=flat-square&logo=supabase&logoColor=black)
![Vercel](https://img.shields.io/badge/Vercel-Frontend-000000?style=flat-square&logo=vercel&logoColor=white)
![Render](https://img.shields.io/badge/Render-Backend-46E3B7?style=flat-square&logo=render&logoColor=black)

</div>

> **Explore the Live App:** Open **[truthlens-lovat-gamma.vercel.app](https://truthlens-lovat-gamma.vercel.app)** to view the platform. To access protected dashboards, create rooms, or test WebRTC interviews, sign up for a free **Interviewer** or **Candidate** account. *(Note: The Render free-tier backend sleeps after 15 minutes of inactivity and wakes automatically within ~30–50 seconds on the first request.)*

---

## Table of Contents

- [Overview](#overview)
- [Problem Statement & Solution](#problem-statement--solution)
- [Features: Implemented vs. Planned](#features-implemented-vs-planned)
- [System Architecture](#system-architecture)
- [End-to-End Working Flow](#end-to-end-working-flow)
- [AI / ML Architecture](#ai--ml-architecture)
- [Screenshots](#screenshots)
- [Technology Stack](#technology-stack)
- [Project Structure](#project-structure)
- [Local Setup & Environment Variables](#local-setup--environment-variables)
- [Deployment & Live Endpoints](#deployment--live-endpoints)
- [API & WebSocket Overview](#api--websocket-overview)
- [Security Architecture](#security-architecture)
- [Testing & Verification Results](#testing--validation-results)
- [Known Limitations & Ethics](#known-limitations--ethical-boundaries)
- [Future Roadmap](#future-roadmap)
- [Author & Documentation Index](#author--documentation-index)

---

## Overview

**TruthLens** is a full-stack AI interview intelligence platform designed to help engineering teams conduct structured remote interviews and review behavioral engagement signals alongside technical assessments.

Rather than relying on heavy cloud-ML frameworks or saving raw interview video files, TruthLens pairs direct **peer-to-peer WebRTC media streaming** with an **in-process pure-NumPy CPU inference engine** (`ai_engine/numpy_cnn_lstm.py`) running trained **CNN-BiLSTM + Squeeze-and-Excitation + Bahdanau Temporal Attention** weights inside a ~95 MB RAM backend footprint. Session state, role isolation, emotion timelines, and generated PDF reports are persisted securely using **Supabase Auth**, **PostgreSQL Row Level Security**, and **private Supabase Storage**.

---

## Problem Statement & Solution

### Limitations of Traditional Remote Interviews
- **Fragmented workflows:** Video calls, interview questions, candidate notes, and evaluation forms typically live across disconnected tools.
- **Retrospective recall gaps:** Interviewers rarely capture structured timelines of candidate composure or response progression alongside technical feedback.
- **Overweight ML stacks:** Deploying TensorFlow or PyTorch pipelines in free or constrained cloud containers often exceeds 512 MB RAM limits and introduces unstable cold starts.
- **Unrestricted data exposure:** Poorly scoped dashboards or public cloud buckets risk exposing candidate analytics and evaluation PDFs to unauthorized users.

### How TruthLens Solves This
- **Unified Two-Role Room:** Synchronized `interviewer` and `candidate` workflows via unique 6-character session codes, WebSocket signaling (`/ws/{room_code}`), live Q&A syncing, chat, and direct WebRTC video/audio/screen sharing.
- **Sequential Emotion Context:** Samples remote candidate frames every 3 seconds (`useEmotionAnalysis.js`) into a 10-frame per-session temporal window with exponential moving average (EMA) smoothing, producing interpretable seven-class expression signals (`angry`, `disgust`, `fear`, `happy`, `neutral`, `sad`, `surprise`).
- **Lightweight Production Inference:** Preserves the trained 78-tensor CNN-BiLSTM + SE Attention model mathematically in pure NumPy + OpenBLAS, eliminating TensorFlow runtime overhead while caching per-frame CNN embeddings.
- **Interviewer-Only Confidential Analytics:** Row Level Security (`public.is_session_interviewer`), FastAPI RBAC guards, private Storage buckets (`interview-reports`), and 300-second signed URLs keep candidate behavioral reports strictly private.

---

## Features: Implemented vs. Planned

| Capability | Status | Details in Codebase |
|---|---|---|
| **Role-Based Auth (Interviewer & Candidate)** | Implemented | Supabase Auth (`/auth/v1/*`) + server-verified JWTs + `public.users` sync (`database.py`, `AuthContext.jsx`). |
| **Session Lifecycle & Anti-Hijack Codes** | Implemented | 6-character codes with TTL expiration (`24h`), candidate lock after join, and owner isolation (`main.py`). |
| **WebRTC P2P Video, Audio & Screen Share** | Implemented | Authenticated `RoomManager` WebSocket signaling, Google STUN, optional TURN config, heartbeat & auto-reconnect (`useWebRTC.js`). |
| **CNN-BiLSTM + SE + Temporal Attention** | Implemented | Pure-NumPy CPU inference (`NumpyCNNLSTMEngine`), OpenCV Haar Cascade preprocessing, 10-frame sliding buffer, EMA smoothing (`ai_engine/`). |
| **Live Behavioral & Question Sync** | Implemented | Real-time expression gauges, confidence trend, 7-class radar, live chat, and synced prompt/answer notes (`InterviewRoom.jsx`). |
| **In-Memory PDF Reports & Private Storage** | Implemented | ReportLab `BytesIO` PDFs uploaded to private `interview-reports` bucket (`pdf.py`), authenticated streaming & 300s signed URLs (`+` client jsPDF fallback). |
| **Biometric Face ID Auth (`DeepFace`)** | Optional / Disabled on Free Tier | Disabled via `ENABLE_DEEPFACE_AUTH=false` (`503` notice) to stay within Render 512 MB RAM; supported for local ML workers (`requirements-full-ml.txt`). |
| **Speech/Transcript NLP Grading** | Planned | Currently candidate answers are stored as text prompts and scored manually by interviewers (`technicalScore`, `communicationScore`). |
| **Managed Cloud TURN Relay** | Configurable (Env) | Backend `/api/webrtc/config` supports `TURN_SERVER_URL`, `TURN_USERNAME`, and `TURN_CREDENTIAL`; currently uses Google STUN defaults unless configured. |

---

## System Architecture

![TruthLens Production System Architecture](docs/images/truthlens-architecture.png)

**Architecture Summary:** Interviewer and Candidate browsers establish direct peer-to-peer media channels over **WebRTC** coordinated by **FastAPI's WebSocket `RoomManager`** on **Render** (`wss://.../ws/{room_code}`). The **React 19 SPA** on **Vercel** communicates exclusively over HTTPS REST (`ALLOWED_ORIGINS` CORS + Bearer JWT) for session management, live question synchronization, and 3-second frame inference (`POST /analyze`). Inside the FastAPI process, **`NumpyCNNLSTMEngine`** runs the 3-stage SE-CNN + dual BiLSTM + Bahdanau Temporal Attention pipeline in ~95 MB total app RAM. **Supabase** serves as the single system of record via **GoTrue Auth**, **PostgreSQL with RLS**, and **private PDF Storage**.

<details>
<summary>Editable Mermaid System Diagram (click to expand)</summary>

```mermaid
flowchart TB
    subgraph Clients["Client Browsers"]
        I["Interviewer Browser (Dashboard, Room, Analytics, PDF)"]
        C["Candidate Browser (Join via Code, Questions, Video)"]
        I <-->|"WebRTC Direct P2P (Audio, Video, Screen Share via STUN/TURN)"| C
    end

    subgraph Vercel["Vercel Frontend (frontend/)"]
        SPA["React 19 SPA (Create React App + Tailwind, Protected Routes, Recharts)"]
    end

    subgraph Render["Render Backend · Singapore (main.py)"]
        API["FastAPI + Gunicorn UvicornWorker (CORS, Rate Limiter, RBAC, /health)"]
        WS["WebSocket RoomManager (/ws/{room_code}, 15s JWT Auth)"]
        PDF["ReportLab PDF Engine (In-Memory BytesIO)"]
        AI["AI Engine (OpenCV Haar -> SE-CNN -> BiLSTM1 -> Temporal Attn -> BiLSTM2 -> 7 Classes)"]
        API --> AI
        API --> PDF
    end

    subgraph Supabase["Supabase Cloud (ap-northeast-1 · database.py)"]
        AUTH["Supabase Auth GoTrue (Email/Password & JWT Verify)"]
        DB["PostgreSQL + RLS (6 UUID Tables, 22 Policies)"]
        STG["Private Storage Buckets (interview-reports, profile-assets)"]
    end

    I -->|"HTTPS"| SPA
    C -->|"HTTPS"| SPA
    SPA -->|"HTTPS REST + Bearer JWT"| API
    SPA <-->|"WSS Signaling & Sync"| WS
    API -->|"HTTPS /auth/v1/*"| AUTH
    API -->|"HTTPS /rest/v1/*"| DB
    WS -->|"Authorize Room"| DB
    PDF -->|"Upload & 300s Signed URL (/storage/v1)"| STG
```

</details>

> Deep dive: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)

---

## End-to-End Working Flow

1. **Authentication:** Users register or log in as `interviewer` or `candidate` on `/auth`. FastAPI creates/verifies the user in Supabase Auth and resolves their authoritative role from PostgreSQL `public.users`.
2. **Session Creation:** An authenticated interviewer creates a room on `/dashboard/interviewer` (`POST /api/sessions/create`), generating a unique 6-character code (`24h` TTL) and seeded behavioral/technical prompts.
3. **Candidate Joining:** On another device, the candidate opens `/dashboard/candidate`, enters their name and the 6-character code (`POST /api/sessions/validate`), binds exclusively to that session, and enters `/room/{code}`.
4. **WebRTC & Signaling:** Both peers authenticate over `wss://.../ws/{room_code}` (`token` handshake within 15 seconds), exchange SDP offers/answers and ICE candidates, and connect directly peer-to-peer (`useWebRTC.js`) alongside live chat and synced questions.
5. **Frame Sampling:** Only the interviewer client samples frames from the candidate's remote `<video>` element every 3 seconds and uploads JPEG blobs (`<= 5 MB`) to `POST /analyze`.
6. **SE-CNN Feature Extraction:** OpenCV extracts the face (`15%` bounding-box padding) into a normalized `48×48×1` grayscale crop, and the 3-stage Squeeze-and-Excitation CNN produces a `256`-d spatial embedding cached in the session's `10`-frame sliding buffer.
7. **BiLSTM + Temporal Attention Classification:** `BiLSTM1` → Bahdanau `TemporalAttention` → `BiLSTM2` → dense classification head outputs Softmax probabilities across seven classes (`angry`, `disgust`, `fear`, `happy`, `neutral`, `sad`, `surprise`) with EMA smoothing (`alpha = 0.3`).
8. **Analytics & Scoring:** Detected emotion frames are stored in `emotion_analytics`, mapped to bounded behavioral composure/stress/confidence indicators (`scoring.py`), and graphed live in the room.
9. **PDF Report & Private Storage:** Ending the session persists technical/communication scores and timelines (`POST /api/sessions/{code}/results`), generates a PDF in memory (`pdf.py`), uploads it to the private `interview-reports` bucket, and serves it strictly to the owning interviewer via `/report/{code}`, `/report/pdf`, or 300-second signed URLs.

---

## AI / ML Architecture

TruthLens runs the exact **CNN-BiLSTM + Squeeze-and-Excitation + Bahdanau Temporal Attention** model (`78` float32 arrays stored in `model/emotion_model_omni_mlx.npz`, fallback `model/emotion_model_best_mlx.npz`):

```text
48×48×1 Face Crop ─► [SE-CNN Block 1 (64ch)] ─► [Depthwise+PW SE-CNN Block 2 (128ch)] ─► [SE-CNN Block 3 (256ch) + GAP]
                                                                                                    │
  10-Frame Per-Session Feature Buffer (B, 10, 256) ◄────────────────────────────────────────────────┘
         │
         ├──► BiLSTM-1 (128/dir ─► 256) ──► Bahdanau Temporal Attention (64u) ──► Context (256) ─┐
         │                                                                                       ├─► Concat (384) ─► Dense(256─►128─►7) ─► Softmax
         └──► BiLSTM-1 ─► BiLSTM-2 (64/dir ─► 128) ─► Final Timestep (128) ──────────────────────┘
```

- **Why Pure-NumPy (`ai_engine/numpy_cnn_lstm.py`):** Executing the trained weights directly in NumPy + OpenBLAS (with `OMP_NUM_THREADS=1` / `OPENBLAS_NUM_THREADS=1`) removes TensorFlow/DeepFace container bloat (~700 MB–1.2 GB RAM) and brings full FastAPI application memory down to **~89.7–95.2 MB** so it operates comfortably within Render's 512 MB free tier.
- **Per-Frame Caching:** `NumpyCNNLSTMEngine` evaluates the CNN backbone on only **one new frame** per `/analyze` request (`extract_frame_features`) and reuses the last 9 cached embeddings (`classify_sequence_features`), completing inference in ~`62–90 ms` in Windows CPU benchmarks.
- **Emotion Classes (0–6):** `angry`, `disgust`, `fear`, `happy`, `neutral`, `sad`, `surprise`.
- **Non-Deception Disclaimer:** TruthLens outputs **estimated facial-expression classifications** and heuristic engagement/stability metrics. It is **not** a lie detector and must never be used to judge honesty, guilt, deception, or psychological traits.

> Full layer breakdown, formulas, and benchmark details: [docs/AI_MODEL.md](docs/AI_MODEL.md)  
> *Note on historical datasets:* Original development training experiments on FER-2013, RAF-DB, CK+, and RAVDESS are archived in `TruthLens_Submission/results/metrics.txt` and were not re-evaluated on live cloud traffic.

---

## Screenshots

All screenshots below were captured directly from the live production deployment at **[https://truthlens-lovat-gamma.vercel.app](https://truthlens-lovat-gamma.vercel.app)** using headless Chrome *(with temporary demo accounts deleted afterward; the Interview Room capture streams the repository's sample portrait via Chromium fake camera capture to demonstrate live WebRTC + AI UI states)*.

| Landing Page (`/`) | Role-Isolated Authentication (`/auth`) |
| :---: | :---: |
| ![TruthLens Landing Page](docs/images/screenshot-landing.png) | ![TruthLens Auth Page](docs/images/screenshot-auth.png) |

| Interviewer Dashboard (`/dashboard/interviewer`) | Candidate Join Portal (`/dashboard/candidate`) |
| :---: | :---: |
| ![Interviewer Dashboard](docs/images/screenshot-interviewer-dashboard.png) | ![Candidate Dashboard](docs/images/screenshot-candidate-dashboard.png) |

| Live WebRTC & AI Room (`/room/{code}`) | Persistent Behavioral Report (`/report/{code}`) |
| :---: | :---: |
| ![Live Interview Room](docs/images/screenshot-interview-room.png) | ![Analytics & PDF Report Page](docs/images/screenshot-analytics-report.png) |

---

## Technology Stack

| Layer | Technologies |
|---|---|
| **Frontend** | React 19 (Create React App 5), React Router v7, Tailwind CSS 3, Framer Motion, Axios, Recharts, Chart.js, jsPDF, Lucide Icons (`frontend/`) |
| **Backend** | Python 3.11.9, FastAPI, Gunicorn + UvicornWorker (`Uvicorn`), Pydantic v2, WebSockets, HTTPX, ReportLab (`main.py`, `pdf.py`) |
| **AI / ML** | Pure-NumPy + OpenBLAS CPU Engine (`NumpyCNNLSTMEngine`), CNN-BiLSTM + Squeeze-and-Excitation + Bahdanau Temporal Attention, OpenCV (`opencv-python-headless`), optional Apple MLX / Keras training scripts (`ai_engine/`, `train*.py`) |
| **Database & Auth** | Supabase PostgreSQL 17 with Row Level Security (6 UUID tables, 22 policies, Auth trigger), Supabase Auth (GoTrue JWTs), SQLite dev fallback (`database/`, `database.py`) |
| **Storage** | Private Supabase Storage buckets (`interview-reports`, `profile-assets`), in-memory `BytesIO` PDF uploads, 300s Signed URLs |
| **Deployment & Tooling** | Vercel (Frontend SPA + security headers), Render Singapore Free Web Service (`render.yaml`, `Procfile`), GitHub, Pytest, Jest + React Testing Library |

---

## Project Structure

```text
.
├── main.py                              # FastAPI server, CORS, rate limiting, REST routes & /ws/{code} signaling
├── database.py                          # SupabaseAdapter (Auth/PostgREST/Storage) & LocalSQLiteAdapter fallback
├── model.py                             # Model router & warmup wrapper
├── scoring.py                           # Bounded stress, confidence & behavioral index formulas
├── pdf.py                               # In-memory ReportLab PDF report builder
├── requirements.txt                     # Lightweight Render free-tier dependencies
├── requirements-full-ml.txt             # Optional full ML dependencies (MLX / Keras / DeepFace)
├── render.yaml / Procfile               # Render Blueprint & Gunicorn + UvicornWorker start configuration
├── .env.example                         # Backend environment template (placeholders only)
├── ai_engine/
│   ├── numpy_cnn_lstm.py                # Pure-NumPy CPU inference engine (78 weights)
│   ├── predictor.py                     # OpenCV face crop, 10-frame sliding buffer & EMA smoothing
│   ├── mlx_cnn_lstm_model.py            # Canonical Apple MLX CNN-BiLSTM + SE + Temporal Attention definition
│   └── cnn_lstm_model.py / enhanced_model.py
├── model/
│   ├── emotion_model_omni_mlx.npz       # Production trained weights (78 float32 arrays, 4.4 MB)
│   └── emotion_model_best_mlx.npz       # Fallback trained weights (4.4 MB)
├── database/migrations/
│   ├── 001_initial_schema.sql           # 6 PostgreSQL tables, indexes & auth sync trigger
│   └── 002_rls_and_storage.sql          # RLS policies, role GRANTs & private storage buckets
├── frontend/
│   ├── vercel.json                      # Vercel SPA rewrites & camera/mic Permissions-Policy headers
│   ├── .env.example                     # Frontend public env template (VITE_API_BASE_URL)
│   ├── scripts/cra-runner.js            # Bridges VITE_* env vars into Create React App
│   └── src/
│       ├── config/env.js                # Runtime API/WS URLs & STUN/TURN helpers
│       ├── context/                     # AuthContext.jsx & InterviewContext.jsx
│       ├── hooks/                       # useWebRTC.js & useEmotionAnalysis.js
│       ├── services/                    # api.js (cold-start retries & refresh) & pdfUtils.js
│       └── pages/                       # Landing, Auth, Interviewer/Candidate Dashboards, Room, Report
├── docs/
│   ├── images/truthlens-architecture.png # Verified system architecture diagram
│   ├── images/screenshot-*.png          # Live production UI captures
│   ├── ARCHITECTURE.md / AI_MODEL.md / API_DOCUMENTATION.md / SECURITY.md / DEPLOYMENT.md
├── tests/test_production_readiness.py   # Backend pytest suite (AI, REST, RBAC, WSS, Supabase mock)
├── CONTRIBUTING.md
└── TRUTHLENS_FINAL_DEPLOYMENT_REPORT.md # Full live deployment & verification audit log
```

---

## Local Setup & Environment Variables

### Prerequisites
- **Python 3.11+**
- **Node.js 18+** & **npm**

### 1. Clone & Configure Environment Files

```bash
git clone https://github.com/N-PRANAV-SAI/TruthLens-AI-Driven-Behavioral-Technical-Interview-Analytics.git
cd TruthLens-AI-Driven-Behavioral-Technical-Interview-Analytics

# Copy example env templates (never commit real .env files)
cp .env.example .env
cp frontend/.env.example frontend/.env.local
```

When `ENVIRONMENT=development` and Supabase credentials are left empty in `.env`, the backend automatically uses `LocalSQLiteAdapter` (`data/truthlens.db`) so you can explore the full stack offline. To test against Supabase locally, populate `SUPABASE_URL`, `SUPABASE_ANON_KEY`, and `SUPABASE_SERVICE_ROLE_KEY` in `.env` only (never put `SUPABASE_SERVICE_ROLE_KEY` inside `frontend/`).

<details>
<summary>Example Placeholders (.env.example & frontend/.env.example)</summary>

Backend `.env`:
```env
ENVIRONMENT=development
PORT=8000
ALLOWED_ORIGINS=http://localhost:3000,http://127.0.0.1:3000
TRUTHLENS_STORAGE_MODE=auto
SUPABASE_URL=https://your-project-ref.supabase.co
SUPABASE_ANON_KEY=your-supabase-anon-public-key
SUPABASE_SERVICE_ROLE_KEY=your-supabase-service-role-secret-key
SUPABASE_STORAGE_BUCKET=interview-reports
MODEL_WEIGHTS_PATH=model/emotion_model_omni_mlx.npz
ENABLE_DEEPFACE_AUTH=false
```

Frontend `frontend/.env.local`:
```env
VITE_API_BASE_URL=http://127.0.0.1:8000
```

</details>

### 2. Run the FastAPI Backend

```bash
python -m venv venv
# Windows: venv\Scripts\activate  |  macOS/Linux: source venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

Interactive Swagger docs open at `http://127.0.0.1:8000/docs` and health status at `http://127.0.0.1:8000/health`. *(Optional legacy prototype: `streamlit run app.py`.)*

### 3. Run the React Frontend (Separate Terminal)

```bash
cd frontend
npm install --legacy-peer-deps
npm start
```

Open `http://localhost:3000` in your browser.

---

## Deployment & Live Endpoints

| Service | Host & Configuration | Live Endpoint |
|---|---|---|
| **Frontend (Primary)** | Vercel (`frontend/`, CRA build, `ssoProtection: false`) | **[https://truthlens-lovat-gamma.vercel.app](https://truthlens-lovat-gamma.vercel.app)** |
| **Frontend (Alias)** | Vercel alternate domain | [https://truthlens-n-pranav-sai.vercel.app](https://truthlens-n-pranav-sai.vercel.app) |
| **Backend Health Check** | Render (`singapore`, Free tier, Gunicorn + UvicornWorker) | **[https://truthlens-backend-1ia4.onrender.com/health](https://truthlens-backend-1ia4.onrender.com/health)** |
| **AI & DB Readiness** | Render readiness probe | [https://truthlens-backend-1ia4.onrender.com/api/ready](https://truthlens-backend-1ia4.onrender.com/api/ready) |
| **Database, Auth & Storage** | Supabase (`ap-northeast-1`, RLS on 6 tables, private buckets) | Project `yxjxuzgmzyefyitrpius` |

> Full cloud configuration & deployment log: [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) and [TRUTHLENS_FINAL_DEPLOYMENT_REPORT.md](TRUTHLENS_FINAL_DEPLOYMENT_REPORT.md).

---

## API & WebSocket Overview

| Endpoint | Method / Protocol | Access | Purpose |
|---|---|---|---|
| `/health`, `/api/ready` | `GET` | Public | Backend health, Supabase DB connectivity & AI model status |
| `/api/auth/signup`, `/login`, `/refresh`, `/logout`, `/me` | `POST` / `GET` | Public / Bearer | Supabase Auth signup/login, token refresh, profile verification |
| `/api/sessions/create`, `/validate`, `/api/sessions/{code}` | `POST` / `GET` | Interviewer / Participant | Room creation, 6-char code join lock, session history |
| `/api/sessions/{code}/questions`, `.../answer` | `GET` / `POST` / `PATCH` | Interviewer / Participant | Ordered behavioral/technical prompts & candidate notes |
| `/analyze` | `POST` (Multipart) | Interviewer (`120/min`) | CNN-BiLSTM + SE Attention 7-class inference + analytics row write |
| `/api/sessions/{code}/results`, `/report`, `/report/pdf`, `/report/signed-url` | `POST` / `GET` | Interviewer Only | Save results, upload PDF to private bucket, stream PDF or 300s signed URL |
| `/api/webrtc/config` | `GET` | Authenticated | STUN + optional TURN ICE server list |
| `/ws/{room_code}` | `WSS` | Room Participant | 15s JWT auth handshake, SDP offer/answer/ICE relay, chat & prompt sync |

> Complete request/response specification: [docs/API_DOCUMENTATION.md](docs/API_DOCUMENTATION.md)

---

## Security Architecture

- **Server-Side JWT Verification & Authoritative Roles:** FastAPI validates every Bearer token via Supabase Auth (`/auth/v1/user`) and loads the user's `role` from `public.users` (`users_update_own_profile` RLS blocks self-elevation).
- **Row Level Security Across All 6 Tables:** `emotion_analytics`, `interview_results`, and `interview_reports` enforce `public.is_session_interviewer(session_id)`, blocking candidates and other interviewers both at API (`403`) and PostgreSQL layers.
- **Private Storage & Signed URLs:** `interview-reports` (`public = false`, `10 MB`, `application/pdf`) and `profile-assets` (`public = false`, `2 MB`, image MIME types) require server-side owner checks or 300-second signed URLs.
- **Hardened Transport & Inputs:** Production `ALLOWED_ORIGINS` strips wildcards (`*`), per-IP sliding-window rate limits guard auth/session/analyze endpoints, and frame uploads enforce `5 MB` size and OpenCV decode checks.

> Full security breakdown: [docs/SECURITY.md](docs/SECURITY.md)

---

## Testing & Validation Results

### Verified Local Suites
- **Backend (`pytest -v tests/test_production_readiness.py`):** **8 passed in 7.54s** — covers AI weight loading & low-RAM 7-class inference, invalid frame rejection (`400`), missing weights safety (`503`), `/health` & `/api/ready`, full session RBAC & PDF lifecycle, WebSocket signaling handshake/relay, `SupabaseAdapter` HTTP protocol (`sb_secret_*` and JWT headers), session expiry (`410`), anti-hijack (`403`), and production CORS wildcard stripping.
- **Frontend (`npm test -- --watchAll=false --forceExit`):** **4 passed, 4 total in 7.72s** — landing render, `/login` form & role selection, unauthenticated redirect to `/auth`, and blocking `candidate` accounts from `/report/:sessionCode`.

### Verified Live Cloud & Browser E2E Checks
- **Cloud API, WSS & Private Storage (`truthlens-backend-1ia4.onrender.com` ↔ Supabase `yxjxuzgmzyefyitrpius`):** Verified `/health` (`200`), `/api/ready` (`200`), strict CORS (`200` for both Vercel origins, `400` for `http://localhost:3000`), live Auth signup/login, session creation & joining, Q&A persistence, live `wss://` SDP/ping relay, CNN-BiLSTM `/analyze` inference on `frontend/public/candidate1.jpg` (`happy`, confidence `0.799`), private PDF Storage upload/download/signed URL, and candidate `403` isolation.
- **Headless Chrome UI E2E (`truthlens-lovat-gamma.vercel.app`):** Verified `/` , `/auth`, `/login`, `/signup` across desktop (`1440×900`) and mobile (`375×812`) with `0` console errors, `0` JS page errors, `0` broken images, and `0` horizontal overflow, plus live browser flows (interviewer signup → logout → login → room creation → candidate signup → candidate `/report/{code}` block → room join → AI analysis & PDF report rendering), with all temporary test records deleted afterward. *(Note: On one regional ISP DNS connection during testing, default A-records for `*.vercel.app` timed out until routed via Vercel edge `76.76.21.21`; Chrome Secure DNS resolves this cleanly.)*
- **Not Yet Tested Across Physical Devices:** Two-laptop WebRTC calls across two separate physical cameras and external networks have not yet been executed (verified via two isolated headless Chrome contexts using simulated media capture + live Render WSS signaling).

---

## Known Limitations & Ethical Boundaries

- **Not a Lie Detector:** Automated facial-expression outputs estimate surface facial configurations across 7 categories. They do **not** determine honesty, truthfulness, deception, or inner psychological intent, and should be used solely as advisory context alongside human judgment.
- **Render Free-Tier Cold Starts & 512 MB RAM:** Idle services spin down after 15 minutes (~30–50s wake latency). Biometric Face ID auth (`DeepFace`) is intentionally disabled (`ENABLE_DEEPFACE_AUTH=false`) to stay comfortably under 512 MB RAM.
- **Strict NAT / Enterprise Firewalls:** WebRTC uses Google STUN servers by default; cross-network calls behind symmetric NAT firewalls may require setting optional `TURN_SERVER_URL`, `TURN_USERNAME`, and `TURN_CREDENTIAL` environment variables on Render.
- **ISP DNS Routing for `*.vercel.app`:** Regional ISPs occasionally block default shared `*.vercel.app` IPs (`64.29.17.*` / `216.198.79.*`); enabling browser DNS-over-HTTPS (e.g., Cloudflare `1.1.1.1`) or attaching a custom domain resolves this.
- **No `LICENSE` File Present:** No open-source license file is currently included at the repository root.

---

## Future Roadmap

- Bind a custom production domain on Vercel to eliminate regional ISP `*.vercel.app` DNS variability.
- Provision optional managed TURN relay support in production for enterprise firewall traversal.
- Add optional separate high-memory ML worker deployment for Face ID (`DeepFace`) and speech/transcript analysis (`requirements-full-ml.txt`).
- Connect Vercel Git Integration for automatic preview deployments on pull requests.

---

## Author & Documentation Index

**Author:** Pranav Sai (`N-PRANAV-SAI`) — [GitHub Profile](https://github.com/N-PRANAV-SAI)

| Document | Purpose |
|---|---|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Detailed system design, WebRTC signaling sequence, cold-start resilience & DB adapter architecture |
| [docs/AI_MODEL.md](docs/AI_MODEL.md) | Layer-by-layer CNN-BiLSTM + SE Attention + Temporal Attention specs, feature cache & ethical scope |
| [docs/API_DOCUMENTATION.md](docs/API_DOCUMENTATION.md) | Full REST API & `/ws/{room_code}` WebSocket protocol reference |
| [docs/SECURITY.md](docs/SECURITY.md) | Auth verification, RBAC matrix, 6-table PostgreSQL RLS & private Storage security |
| [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) | Vercel, Render & Supabase setup, env templates & troubleshooting |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Contributor workflow, test suites & ethical/security standards |
| [TRUTHLENS_FINAL_DEPLOYMENT_REPORT.md](TRUTHLENS_FINAL_DEPLOYMENT_REPORT.md) | Live cloud verification evidence & manual checklist |
