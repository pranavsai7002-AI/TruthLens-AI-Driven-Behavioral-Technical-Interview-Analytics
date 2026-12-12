"""
TruthLens Production Backend (FastAPI + ASGI / Gunicorn-Uvicorn)
================================================================

Provides:
- Supabase Auth verification & role-based authorization (Interviewer / Candidate)
- Supabase PostgreSQL persistence (sessions, questions, emotion analytics, results, reports)
- Supabase Storage private PDF report upload & signed/authenticated download
- Preserved CNN-BiLSTM + Squeeze-Excitation + Temporal Attention emotion inference
- Authenticated WebRTC WebSocket signaling room manager + TURN/STUN config
"""

import asyncio
from collections import defaultdict, deque
from contextlib import asynccontextmanager
import logging
import os

# Cap BLAS threads before importing NumPy/OpenCV to prevent memory bloat on 512 MB Render containers
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")
os.environ.setdefault("NUMEXPR_NUM_THREADS", "1")

import threading
import time
from typing import Any, Dict, List, Optional

import cv2
from dotenv import load_dotenv
from fastapi import (
    Body,
    Depends,
    FastAPI,
    File,
    Form,
    Header,
    HTTPException,
    Request,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
import numpy as np
from pydantic import BaseModel

import database
from database import AuthError, DatabaseError
from model import (
    EMOTION_LABELS,
    clear_session_tracker,
    get_model_status,
    predict_emotion_detailed,
    warmup_model,
)
from pdf import generate_report_pdf_bytes
from scoring import compute_scores

load_dotenv()

logging.basicConfig(
    level=os.environ.get("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s  %(levelname)s  [%(name)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
log = logging.getLogger("truthlens.api")

ENVIRONMENT = os.environ.get("ENVIRONMENT", "development").strip().lower()
MAX_FRAME_BYTES = 5 * 1024 * 1024  # 5 MB max per /analyze frame


# ── Lifespan: load AI model & verify DB connectivity once at startup ──────────
@asynccontextmanager
async def lifespan(_app: FastAPI):
    log.info("Starting TruthLens backend (env=%s)", ENVIRONMENT)
    try:
        loaded = warmup_model()
        log.info("AI Model ready=%s (%s)", loaded, get_model_status().get("backend"))
    except Exception as exc:
        log.error("AI Model warmup failed: %s", exc)
    try:
        db_health = database.init_db()
        log.info("Database health: %s", db_health)
    except Exception as exc:
        log.error("Database initialization check failed: %s", exc)
    yield
    log.info("Shutting down TruthLens backend")


app = FastAPI(
    title="TruthLens Behavioral & Technical Interview Analytics API",
    version="2.1.0",
    lifespan=lifespan,
)


# ── Production CORS Configuration ─────────────────────────────────────────────
def _build_cors_origins() -> List[str]:
    raw = os.environ.get("ALLOWED_ORIGINS", "").strip()
    if raw:
        origins = [o.strip().rstrip("/") for o in raw.split(",") if o.strip()]
        if "*" in origins and ENVIRONMENT == "production":
            log.warning("Wildcard '*' in ALLOWED_ORIGINS ignored in production; specify exact Vercel domain.")
            origins = [o for o in origins if o != "*"]
        if origins:
            return origins
    if ENVIRONMENT == "production":
        frontend_url = os.environ.get("FRONTEND_URL", "").strip().rstrip("/")
        return [frontend_url] if frontend_url else []
    return [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]


_cors_origins = _build_cors_origins()
_cors_regex = os.environ.get("ALLOWED_ORIGIN_REGEX", "").strip() or None

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_origin_regex=_cors_regex,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


# ── Sliding-Window Rate Limiter ───────────────────────────────────────────────
class RateLimiter:
    def __init__(self):
        self._lock = threading.Lock()
        self._hits: Dict[str, deque] = defaultdict(deque)

    def check(self, key: str, limit: int, window_sec: int = 60) -> None:
        if limit <= 0:
            return
        now = time.time()
        cutoff = now - window_sec
        with self._lock:
            q = self._hits[key]
            while q and q[0] < cutoff:
                q.popleft()
            if len(q) >= limit:
                raise HTTPException(
                    status_code=429,
                    detail="Too many requests. Please wait a moment and try again.",
                )
            q.append(now)


_rate_limiter = RateLimiter()


def _client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for", "")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def rate_limit(bucket: str, env_var: str, default_limit: int):
    def _dep(request: Request):
        limit = int(os.environ.get(env_var, str(default_limit)))
        _rate_limiter.check(f"{bucket}:{_client_ip(request)}", limit=limit, window_sec=60)
    return _dep


# ── Exception Handlers (never leak secrets or stack traces) ───────────────────
@app.exception_handler(AuthError)
async def _auth_error_handler(_req: Request, exc: AuthError):
    return JSONResponse(status_code=exc.status_code, content={"error": exc.message})


@app.exception_handler(DatabaseError)
async def _db_error_handler(_req: Request, exc: DatabaseError):
    return JSONResponse(status_code=exc.status_code, content={"error": exc.message})


@app.exception_handler(HTTPException)
async def _http_error_handler(_req: Request, exc: HTTPException):
    return JSONResponse(status_code=exc.status_code, content={"error": str(exc.detail)})


@app.exception_handler(Exception)
async def _unhandled_error_handler(_req: Request, exc: Exception):
    log.exception("Unhandled server error: %s", exc)
    return JSONResponse(
        status_code=500,
        content={"error": "An internal server error occurred. Please try again."},
    )


# ── Auth Dependencies ─────────────────────────────────────────────────────────
def _extract_bearer(authorization: Optional[str]) -> str:
    if not authorization:
        raise AuthError("Authorization header missing.", 401)
    parts = authorization.split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
        raise AuthError("Invalid Authorization header format.", 401)
    return parts[1].strip()


def get_current_user(authorization: Optional[str] = Header(default=None)) -> Dict[str, Any]:
    token = _extract_bearer(authorization)
    return database.get_db().verify_access_token(token)


def require_interviewer(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    if user.get("role") != "interviewer":
        raise AuthError("Interviewer privileges are required for this action.", 403)
    return user


# ============================================================================
# Health & Readiness Endpoints
# ============================================================================
@app.get("/")
def root():
    return {
        "service": "TruthLens API",
        "status": "running",
        "health": "/health",
    }


@app.get("/health")
def health():
    model_info = get_model_status()
    db_info = database.get_db().health_check()
    overall = "healthy" if (model_info.get("ready") and db_info.get("connected")) else "degraded"
    return {
        "status": overall,
        "environment": ENVIRONMENT,
        "database": db_info,
        "model": model_info,
        "active_rooms": len(room_manager.rooms),
    }


@app.get("/api/ready")
def check_ready():
    model_info = get_model_status()
    db_info = database.get_db().health_check()
    ready = bool(model_info.get("ready"))
    return {
        "ready": ready,
        "model": model_info,
        "database": db_info,
        "message": (
            "CNN-BiLSTM + SE Attention engine ready"
            if ready
            else "AI engine weights unavailable — check server configuration"
        ),
    }


# ============================================================================
# Authentication Endpoints (Supabase Auth)
# ============================================================================
class LoginRequest(BaseModel):
    email: str
    password: str


class SignupRequest(BaseModel):
    name: str
    email: str
    password: str
    role: str
    company: str = ""


class RefreshRequest(BaseModel):
    refreshToken: str


class FaceSignupRequest(BaseModel):
    name: str
    email: str
    role: str
    image: str
    company: str = ""


class FaceLoginRequest(BaseModel):
    image: str


@app.post("/api/auth/login", dependencies=[Depends(rate_limit("auth", "RATE_LIMIT_AUTH_PER_MIN", 20))])
def login(req: LoginRequest):
    return database.get_db().login_user(req.email, req.password)


@app.post("/api/auth/signup", dependencies=[Depends(rate_limit("auth", "RATE_LIMIT_AUTH_PER_MIN", 20))])
def signup(req: SignupRequest):
    return database.get_db().signup_user(
        name=req.name,
        email=req.email,
        password=req.password,
        role=req.role,
        company=req.company,
    )


@app.post("/api/auth/refresh", dependencies=[Depends(rate_limit("auth", "RATE_LIMIT_AUTH_PER_MIN", 20))])
def refresh(req: RefreshRequest):
    return database.get_db().refresh_session(req.refreshToken)


@app.post("/api/auth/logout")
def logout(authorization: Optional[str] = Header(default=None)):
    if authorization:
        try:
            token = _extract_bearer(authorization)
            database.get_db().logout_user(token)
        except AuthError:
            pass
    return {"status": "logged_out"}


@app.get("/api/auth/me")
def get_me(user: Dict[str, Any] = Depends(get_current_user)):
    return user


@app.post("/api/auth/face-signup", dependencies=[Depends(rate_limit("auth", "RATE_LIMIT_AUTH_PER_MIN", 20))])
def face_signup(_req: FaceSignupRequest):
    if os.environ.get("ENABLE_DEEPFACE_AUTH", "false").lower() != "true":
        return JSONResponse(
            status_code=503,
            content={
                "error": "Face ID biometric enrollment requires DeepFace (>1 GB RAM) and is disabled on Render free tier. Please register with email and password."
            },
        )
    return JSONResponse(status_code=501, content={"error": "Use email/password signup with Supabase Auth."})


@app.post("/api/auth/face-login", dependencies=[Depends(rate_limit("auth", "RATE_LIMIT_AUTH_PER_MIN", 20))])
def face_login(_req: FaceLoginRequest):
    if os.environ.get("ENABLE_DEEPFACE_AUTH", "false").lower() != "true":
        return JSONResponse(
            status_code=503,
            content={
                "error": "Face ID biometric login requires DeepFace (>1 GB RAM) and is disabled on Render free tier. Please sign in with email and password."
            },
        )
    return JSONResponse(status_code=501, content={"error": "Use email/password login with Supabase Auth."})


# ============================================================================
# WebRTC ICE Configuration & Authenticated Signaling Room Manager
# ============================================================================
@app.get("/api/webrtc/config")
def get_webrtc_config(_user: Dict[str, Any] = Depends(get_current_user)):
    ice_servers: List[Dict[str, Any]] = [
        {"urls": "stun:stun.l.google.com:19302"},
        {"urls": "stun:stun1.l.google.com:19302"},
        {"urls": "stun:stun2.l.google.com:19302"},
    ]
    turn_url = os.environ.get("TURN_SERVER_URL", "").strip()
    if turn_url:
        turn_entry: Dict[str, Any] = {"urls": [u.strip() for u in turn_url.split(",") if u.strip()]}
        turn_user = os.environ.get("TURN_USERNAME", "").strip()
        turn_cred = os.environ.get("TURN_CREDENTIAL", "").strip()
        if turn_user:
            turn_entry["username"] = turn_user
        if turn_cred:
            turn_entry["credential"] = turn_cred
        ice_servers.append(turn_entry)
    return {"iceServers": ice_servers, "turnConfigured": bool(turn_url)}


class RoomManager:
    def __init__(self):
        self.rooms: Dict[str, Dict[str, Dict[str, Any]]] = {}
        self._lock = threading.Lock()

    async def join(self, room_code: str, role: str, ws: WebSocket, name: str, user_id: str):
        code = room_code.upper()
        old_ws = None
        with self._lock:
            if code not in self.rooms:
                self.rooms[code] = {}
            if role in self.rooms[code]:
                old_ws = self.rooms[code][role].get("ws")
            self.rooms[code][role] = {"ws": ws, "name": name, "user_id": user_id}
            peers_snapshot = {k: v for k, v in self.rooms[code].items()}

        if old_ws and old_ws is not ws:
            try:
                await old_ws.close(code=4000, reason="Replaced by new connection")
            except Exception:
                pass

        log.info("[%s] %s '%s' joined room", code, role.upper(), name)

        # Notify other peer in room
        await self._send_to_others(code, role, {"type": "peer-joined", "role": role, "name": name})

        # Inform joining peer about any peer already waiting
        for existing_role, info in peers_snapshot.items():
            if existing_role != role:
                await ws.send_json(
                    {
                        "type": "peer-joined",
                        "role": existing_role,
                        "name": info.get("name", ""),
                    }
                )

    async def leave(self, room_code: str, role: str, ws: WebSocket):
        code = room_code.upper()
        should_notify = False
        with self._lock:
            room = self.rooms.get(code)
            if not room:
                return
            current = room.get(role)
            if current and current.get("ws") is ws:
                room.pop(role, None)
                should_notify = True
                if not room:
                    self.rooms.pop(code, None)
        if should_notify:
            log.info("[%s] %s left room", code, role.upper())
            await self._send_to_others(code, role, {"type": "peer-left", "role": role})

    async def relay(self, room_code: str, sender_role: str, message: Dict[str, Any]):
        code = room_code.upper()
        target_role = "candidate" if sender_role == "interviewer" else "interviewer"
        with self._lock:
            peer = (self.rooms.get(code) or {}).get(target_role)
        if peer:
            try:
                await peer["ws"].send_json(message)
            except Exception as exc:
                log.warning("[%s] Relay to %s failed: %s", code, target_role, exc)

    async def _send_to_others(self, room_code: str, sender_role: str, message: Dict[str, Any]):
        code = room_code.upper()
        with self._lock:
            peers = [
                (r, p["ws"])
                for r, p in (self.rooms.get(code) or {}).items()
                if r != sender_role
            ]
        for _, ws in peers:
            try:
                await ws.send_json(message)
            except Exception:
                pass


room_manager = RoomManager()


@app.websocket("/ws/{room_code}")
async def websocket_signaling(websocket: WebSocket, room_code: str):
    await websocket.accept()
    role: Optional[str] = None
    try:
        try:
            init_msg = await asyncio.wait_for(websocket.receive_json(), timeout=15.0)
        except asyncio.TimeoutError:
            await websocket.close(code=4408, reason="Authentication timeout")
            return
        token = (
            websocket.query_params.get("token")
            or init_msg.get("token")
            or ""
        ).strip()

        try:
            user = database.get_db().verify_access_token(token)
        except AuthError as exc:
            await websocket.send_json({"type": "error", "error": exc.message})
            await websocket.close(code=4401, reason="Unauthorized")
            return

        requested_role = user["role"]
        display_name = (init_msg.get("name") or user.get("name") or "User").strip()

        try:
            database.get_db().authorize_ws_participant(
                code=room_code,
                user=user,
                role=requested_role,
                name=display_name,
            )
        except (AuthError, DatabaseError) as exc:
            await websocket.send_json({"type": "error", "error": exc.message})
            await websocket.close(code=4403, reason="Forbidden")
            return

        role = requested_role
        await room_manager.join(room_code, role, websocket, display_name, user["id"])

        while True:
            data = await websocket.receive_json()
            msg_type = data.get("type", "")

            if msg_type == "ping":
                await websocket.send_json({"type": "pong"})
            elif msg_type in ("offer", "answer", "ice-candidate"):
                await room_manager.relay(room_code, role, data)
            elif msg_type in ("chat", "question-sync", "answer-sync"):
                await room_manager._send_to_others(room_code, role, data)
            else:
                log.warning("[%s] Ignoring unknown WS message type: %s", room_code, msg_type)

    except WebSocketDisconnect:
        log.info("[%s] WebSocket disconnected (role=%s)", room_code, role)
    except Exception as exc:
        log.error("[%s] WebSocket error: %s", room_code, exc)
    finally:
        if role:
            await room_manager.leave(room_code, role, websocket)


# ============================================================================
# Interview Sessions, Questions, Results & Private PDF Reports
# ============================================================================
@app.post("/api/sessions/create", dependencies=[Depends(rate_limit("sess", "RATE_LIMIT_SESSION_PER_MIN", 60))])
def create_session(
    metadata: Dict[str, Any] = Body(default={}),
    user: Dict[str, Any] = Depends(require_interviewer),
):
    position = (metadata or {}).get("position") or "Senior Software Engineer"
    return database.get_db().create_session(user, position=position)


@app.post("/api/sessions/validate", dependencies=[Depends(rate_limit("validate", "RATE_LIMIT_SESSION_PER_MIN", 30))])
def validate_session(
    data: Dict[str, Any] = Body(...),
    user: Dict[str, Any] = Depends(get_current_user),
):
    code = (data or {}).get("code", "").upper().strip()
    if not code:
        raise DatabaseError("Session code is required.", 400)
    display_name = (data or {}).get("candidateName") or user.get("name")
    return database.get_db().validate_and_join_session(code, user, display_name=display_name)


@app.get("/api/sessions")
def list_sessions(user: Dict[str, Any] = Depends(get_current_user)):
    return database.get_db().list_sessions_for_user(user)


@app.get("/api/sessions/{code}")
def get_session(code: str, user: Dict[str, Any] = Depends(get_current_user)):
    return database.get_db().get_session_for_user(code, user)


@app.get("/api/sessions/{code}/questions")
def get_session_questions(code: str, user: Dict[str, Any] = Depends(get_current_user)):
    return database.get_db().list_questions(code, user)


class QuestionCreateRequest(BaseModel):
    question: str
    question_type: str = "behavioral"


class AnswerUpdateRequest(BaseModel):
    candidate_answer: str


@app.post("/api/sessions/{code}/questions")
def add_session_question(
    code: str,
    req: QuestionCreateRequest,
    user: Dict[str, Any] = Depends(require_interviewer),
):
    if not req.question.strip():
        raise DatabaseError("Question text cannot be empty.", 400)
    return database.get_db().add_question(code, user, req.question, req.question_type)


@app.patch("/api/sessions/{code}/questions/{question_id}/answer")
def update_question_answer(
    code: str,
    question_id: str,
    req: AnswerUpdateRequest,
    user: Dict[str, Any] = Depends(get_current_user),
):
    return database.get_db().update_question_answer(code, question_id, user, req.candidate_answer)


@app.post("/api/sessions/{code}/results")
def save_session_results(
    code: str,
    results: Dict[str, Any] = Body(...),
    user: Dict[str, Any] = Depends(require_interviewer),
):
    db = database.get_db()
    session_info = db.get_session_for_user(code, user)
    questions = db.list_questions(code, user)

    agg = (results or {}).get("aggregateStats") or {}
    history = (results or {}).get("emotionHistory") or []
    pdf_bytes = generate_report_pdf_bytes(
        stress=float(agg.get("avgStress") or 0.0),
        confidence=float(agg.get("avgConfidence") or 0.0),
        truth=float(agg.get("avgTruth") or 0.0),
        emotion_distribution=agg.get("emotionCounts") or {},
        name=(results or {}).get("candidateName") or session_info.get("candidate") or "Candidate",
        interviewer_name=(results or {}).get("interviewerName") or user.get("name") or "Interviewer",
        position=session_info.get("position") or "Software Engineer",
        code=code.upper().strip(),
        duration=int((results or {}).get("duration") or 0),
        total_frames=int(agg.get("totalFrames") or 0),
        dominant_emotion=str(agg.get("dominantEmotion") or "neutral"),
        consistency_score=float(agg.get("consistencyScore") or 0.0),
        technical_score=(results or {}).get("technicalScore"),
        communication_score=(results or {}).get("communicationScore"),
        final_feedback=str((results or {}).get("finalFeedback") or ""),
        emotion_history=history,
        questions=questions,
    )

    res = db.save_session_results(code, user, results, pdf_bytes=pdf_bytes)
    clear_session_tracker(code)
    return res


@app.get("/api/sessions/{code}/report")
def get_session_report(code: str, user: Dict[str, Any] = Depends(require_interviewer)):
    return database.get_db().get_session_report(code, user)


@app.post("/api/sessions/{code}/report/generate")
def generate_session_report_storage(code: str, user: Dict[str, Any] = Depends(require_interviewer)):
    db = database.get_db()
    report = db.get_session_report(code, user)
    agg = report.get("aggregateStats") or {}
    pdf_bytes = generate_report_pdf_bytes(
        stress=float(agg.get("avgStress") or 0.0),
        confidence=float(agg.get("avgConfidence") or 0.0),
        truth=float(agg.get("avgTruth") or 0.0),
        emotion_distribution=agg.get("emotionCounts") or {},
        name=report.get("candidateName") or report.get("candidate") or "Candidate",
        interviewer_name=report.get("interviewerName") or report.get("interviewer") or user["name"],
        position=report.get("position") or "Software Engineer",
        code=code.upper().strip(),
        duration=int(report.get("duration") or 0),
        total_frames=int(agg.get("totalFrames") or 0),
        dominant_emotion=str(agg.get("dominantEmotion") or "neutral"),
        consistency_score=float(agg.get("consistencyScore") or 0.0),
        technical_score=report.get("technicalScore"),
        communication_score=report.get("communicationScore"),
        final_feedback=str(report.get("finalFeedback") or ""),
        emotion_history=report.get("emotionHistory") or [],
        questions=report.get("questions") or [],
    )
    session_row = {"id": report["id"], "session_code": report["sessionCode"]}
    meta = db.upload_report_pdf(session_row, user, pdf_bytes)
    signed_url = db.create_signed_report_url(meta["file_path"], expires_in=300)
    return {
        "status": "generated",
        "filePath": meta["file_path"],
        "fileSizeBytes": meta["file_size_bytes"],
        "signedUrl": signed_url,
    }


@app.get("/api/sessions/{code}/report/signed-url")
def get_report_signed_url(code: str, user: Dict[str, Any] = Depends(require_interviewer)):
    db = database.get_db()
    session_row, path = db.get_latest_report_path(code, user)
    if not path:
        generated = generate_session_report_storage(code, user)
        return generated
    return {"filePath": path, "signedUrl": db.create_signed_report_url(path, expires_in=300)}


@app.get("/api/sessions/{code}/report/pdf")
def download_session_report_pdf(code: str, user: Dict[str, Any] = Depends(require_interviewer)):
    db = database.get_db()
    _, path = db.get_latest_report_path(code, user)
    if not path:
        generated = generate_session_report_storage(code, user)
        path = generated["filePath"]
    pdf_bytes = db.download_report_bytes(path)
    filename = f"TruthLens_Report_{code.upper().strip()}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ============================================================================
# AI Emotion Inference Endpoint (CNN-BiLSTM + SE Attention + Temporal)
# ============================================================================
@app.post("/analyze", dependencies=[Depends(rate_limit("analyze", "RATE_LIMIT_ANALYZE_PER_MIN", 120))])
async def analyze(
    file: UploadFile = File(...),
    session_code: Optional[str] = Form(default=None),
    persist: Optional[bool] = Form(default=True),
    user: Dict[str, Any] = Depends(require_interviewer),
):
    contents = await file.read(MAX_FRAME_BYTES + 1)
    if not contents:
        raise HTTPException(status_code=400, detail="Empty image upload.")
    if len(contents) > MAX_FRAME_BYTES:
        raise HTTPException(status_code=413, detail="Uploaded frame exceeds 5 MB limit.")

    nparr = np.frombuffer(contents, np.uint8)
    frame = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
    if frame is None:
        raise HTTPException(status_code=400, detail="Invalid or corrupted image frame.")

    tracker_key = (session_code or f"user_{user['id']}").upper()
    try:
        preds, meta = predict_emotion_detailed(frame, session_code=tracker_key)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))

    emotion_id = int(np.argmax(preds))
    emotion = EMOTION_LABELS[emotion_id]
    confidence_score = float(np.max(preds))
    emotion_distribution = {EMOTION_LABELS[i]: round(float(preds[i]), 6) for i in range(len(EMOTION_LABELS))}
    stress, confidence, truth = compute_scores(emotion_id, confidence_score)

    if session_code and persist and meta.get("face_detected"):
        try:
            database.get_db().record_emotion_point(
                code=session_code,
                user=user,
                emotion_label=emotion,
                confidence_score=confidence_score,
                stress_score=stress,
                confidence_metric=confidence,
                behavioral_index=truth,
                emotion_distribution=emotion_distribution,
            )
        except Exception as exc:
            log.warning("Non-fatal emotion persistence failure: %s", exc)

    return {
        "emotion": emotion,
        "confidence_score": round(confidence_score, 6),
        "stress": stress,
        "confidence": confidence,
        "truth": truth,
        "emotion_distribution": emotion_distribution,
        "face_detected": bool(meta.get("face_detected", False)),
        "sequence_frames": int(meta.get("sequence_frames", 0)),
        "model_backend": meta.get("backend"),
        "disclaimer": "Estimated facial-expression classification only; not proof of honesty, deception, or psychological state.",
    }


@app.get("/generate-report")
def generate_report_legacy(
    session_code: Optional[str] = None,
    user: Dict[str, Any] = Depends(require_interviewer),
):
    if session_code:
        return download_session_report_pdf(session_code, user)
    pdf_bytes = generate_report_pdf_bytes(
        stress=0.25,
        confidence=0.75,
        truth=0.65,
        emotion_distribution={lbl: 1.0 / len(EMOTION_LABELS) for lbl in EMOTION_LABELS},
        name="Candidate",
        interviewer_name=user.get("name") or "Interviewer",
        code="PREVIEW",
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="TruthLens_Preview_Report.pdf"'},
    )


if __name__ == "__main__":
    import uvicorn

    port = int(os.environ.get("PORT", 8000))
    uvicorn.run("main:app", host="0.0.0.0", port=port)
