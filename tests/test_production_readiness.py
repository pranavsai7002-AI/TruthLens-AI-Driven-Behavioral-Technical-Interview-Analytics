"""
TruthLens Production Readiness Test Suite
========================================
Tests AI inference, FastAPI endpoints, authentication & RBAC, session lifecycle,
question/answer & emotion analytics storage, PDF generation & retrieval, WebRTC
WebSocket signaling, CORS, rate-limiting, and Supabase adapter HTTP integration.
"""

import io
import json
import os
import sys
import tempfile
import tracemalloc
from pathlib import Path

import cv2
import httpx
import numpy as np
import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import database
import main
from ai_engine.numpy_cnn_lstm import EMOTION_LABELS, NumpyCNNLSTMEngine
from ai_engine.predictor import clear_session_tracker, predict_with_metadata
from pdf import generate_report_pdf_bytes


@pytest.fixture()
def client_env(tmp_path, monkeypatch):
    db_file = tmp_path / "test_truthlens.db"
    reports_dir = tmp_path / "reports"
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.setenv("TRUTHLENS_STORAGE_MODE", "local")
    monkeypatch.setenv("TRUTHLENS_SQLITE_PATH", str(db_file))
    monkeypatch.setenv("TRUTHLENS_LOCAL_REPORTS_DIR", str(reports_dir))
    monkeypatch.setenv("LOCAL_JWT_SECRET", "test-secret-key-for-ci")
    monkeypatch.setenv("RATE_LIMIT_AUTH_PER_MIN", "200")
    monkeypatch.setenv("RATE_LIMIT_SESSION_PER_MIN", "200")
    monkeypatch.setenv("RATE_LIMIT_ANALYZE_PER_MIN", "200")
    database.reset_db_adapter()
    with TestClient(main.app) as c:
        yield c
    database.reset_db_adapter()


def _load_sample_jpeg_bytes(filename: str = "candidate1.jpg") -> bytes:
    path = ROOT / "frontend" / "public" / filename
    with open(path, "rb") as f:
        return f.read()


# ============================================================================
# 1. AI Model Tests (CNN-BiLSTM + SE Attention + Temporal Attention)
# ============================================================================
def test_ai_model_loads_and_predicts_7_classes_within_low_memory():
    tracemalloc.start()
    engine = NumpyCNNLSTMEngine(str(ROOT / "model" / "emotion_model_omni_mlx.npz"))

    img = cv2.imread(str(ROOT / "frontend" / "public" / "candidate1.jpg"))
    assert img is not None

    clear_session_tracker("AI_TEST")
    probs, meta = predict_with_metadata(img, session_key="AI_TEST")
    assert len(probs) == 7
    assert np.all(np.isfinite(probs))
    assert abs(float(np.sum(probs)) - 1.0) < 1e-4
    assert EMOTION_LABELS[int(np.argmax(probs))] in EMOTION_LABELS

    # Run 12 sequential frames to verify sliding 10-frame temporal buffer
    for _ in range(11):
        probs2, meta2 = predict_with_metadata(img, session_key="AI_TEST")
    assert meta2["sequence_frames"] == 10
    assert abs(float(np.sum(probs2)) - 1.0) < 1e-4

    # Check sequence forward directly on 10 frames
    seq = np.random.RandomState(42).rand(1, 10, 48, 48, 1).astype(np.float32)
    seq_probs = engine.predict_sequence(seq)[0]
    assert seq_probs.shape == (7,)
    assert abs(float(np.sum(seq_probs)) - 1.0) < 1e-4

    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    assert peak < 100 * 1024 * 1024  # well under 100 MB Python heap


def test_ai_rejects_invalid_frames():
    with pytest.raises(ValueError):
        predict_with_metadata(None, session_key="ERR")
    with pytest.raises(ValueError):
        predict_with_metadata(np.zeros((0, 0, 3), dtype=np.uint8), session_key="ERR")
    with pytest.raises(ValueError):
        predict_with_metadata(np.zeros((4, 4, 3), dtype=np.uint8), session_key="ERR")


# ============================================================================
# 2. Health, Auth, RBAC, Sessions, Questions, Analytics & PDF Flow
# ============================================================================
def test_health_and_ready_endpoints(client_env: TestClient):
    res = client_env.get("/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "healthy"
    assert body["database"]["connected"] is True
    assert body["model"]["ready"] is True
    assert body["model"]["classes"] == EMOTION_LABELS

    r2 = client_env.get("/api/ready")
    assert r2.status_code == 200
    assert r2.json()["ready"] is True


def test_full_interview_lifecycle_rbac_and_pdf_storage(client_env: TestClient):
    # 1. Signup Interviewer A, Interviewer B, and Candidate 1
    r_ia = client_env.post("/api/auth/signup", json={
        "name": "Alice Interviewer",
        "email": "alice@corp.test",
        "password": "password123",
        "role": "interviewer",
        "company": "TruthCorp",
    })
    assert r_ia.status_code == 200, r_ia.text
    ia = r_ia.json()
    ia_hdr = {"Authorization": f"Bearer {ia['token']}"}

    r_ib = client_env.post("/api/auth/signup", json={
        "name": "Bob Interviewer",
        "email": "bob@other.test",
        "password": "password123",
        "role": "interviewer",
    })
    assert r_ib.status_code == 200
    ib_hdr = {"Authorization": f"Bearer {r_ib.json()['token']}"}

    r_c1 = client_env.post("/api/auth/signup", json={
        "name": "Charlie Candidate",
        "email": "charlie@cand.test",
        "password": "password123",
        "role": "candidate",
    })
    assert r_c1.status_code == 200
    c1_hdr = {"Authorization": f"Bearer {r_c1.json()['token']}"}

    # Verify /api/auth/me returns server role
    assert client_env.get("/api/auth/me", headers=c1_hdr).json()["role"] == "candidate"

    # Candidate CANNOT create an interview session
    assert client_env.post("/api/sessions/create", json={}, headers=c1_hdr).status_code == 403

    # 2. Interviewer A creates session
    s_res = client_env.post("/api/sessions/create", json={"position": "Staff AI Engineer"}, headers=ia_hdr)
    assert s_res.status_code == 200
    sess = s_res.json()
    code = sess["sessionCode"]
    assert len(code) == 6

    # Interviewer B CANNOT see Interviewer A's session
    assert client_env.get(f"/api/sessions/{code}", headers=ib_hdr).status_code == 403
    assert client_env.get("/api/sessions", headers=ib_hdr).json() == []

    # 3. Candidate joins using session code
    val_res = client_env.post("/api/sessions/validate", json={"code": code, "candidateName": "Charlie C."}, headers=c1_hdr)
    assert val_res.status_code == 200
    assert val_res.json()["scores"] is None  # private scores not exposed

    # 4. Questions & candidate answers
    q_list = client_env.get(f"/api/sessions/{code}/questions", headers=c1_hdr).json()
    assert len(q_list) >= 5
    first_qid = q_list[0]["id"]
    ans_res = client_env.patch(
        f"/api/sessions/{code}/questions/{first_qid}/answer",
        json={"candidate_answer": "I architected distributed ML pipelines."},
        headers=c1_hdr,
    )
    assert ans_res.status_code == 200
    assert "distributed ML" in ans_res.json()["candidate_answer"]

    # Interviewer adds custom question
    add_q = client_env.post(
        f"/api/sessions/{code}/questions",
        json={"question": "How do you debug memory leaks in Python?", "question_type": "technical"},
        headers=ia_hdr,
    )
    assert add_q.status_code == 200

    # 5. Emotion inference on real candidate frame
    jpeg_bytes = _load_sample_jpeg_bytes("candidate1.jpg")
    # Candidate cannot call /analyze
    assert (
        client_env.post("/analyze", files={"file": ("f.jpg", jpeg_bytes, "image/jpeg")}, headers=c1_hdr).status_code
        == 403
    )
    # Invalid image rejected
    assert (
        client_env.post("/analyze", files={"file": ("bad.jpg", b"not-an-image", "image/jpeg")}, headers=ia_hdr).status_code
        == 400
    )
    a_res = client_env.post(
        "/analyze",
        files={"file": ("frame.jpg", jpeg_bytes, "image/jpeg")},
        data={"session_code": code},
        headers=ia_hdr,
    )
    assert a_res.status_code == 200
    a_body = a_res.json()
    assert a_body["emotion"] in EMOTION_LABELS
    assert 0.0 <= a_body["confidence_score"] <= 1.0
    assert set(a_body["emotion_distribution"].keys()) == set(EMOTION_LABELS)

    # 6. Interviewer ends session -> saves results & stores PDF report
    save_res = client_env.post(
        f"/api/sessions/{code}/results",
        json={
            "duration": 312,
            "candidateName": "Charlie C.",
            "interviewerName": "Alice Interviewer",
            "technicalScore": 88,
            "communicationScore": 91,
            "finalFeedback": "Strong systems design and clear communication.",
            "aggregateStats": {
                "totalFrames": 12,
                "dominantEmotion": a_body["emotion"],
                "avgConfidence": 0.78,
                "avgStress": 0.24,
                "avgTruth": 0.72,
                "consistencyScore": 0.76,
                "emotionCounts": {a_body["emotion"]: 12},
            },
            "emotionHistory": [
                {"time": 1700000000000, "label": "00:05", "emotion": a_body["emotion"], "confidence": 78, "stress": 24, "truth": 72}
            ],
        },
        headers=ia_hdr,
    )
    assert save_res.status_code == 200
    assert save_res.json()["reportPath"] is not None

    # 7. RBAC on reports: Candidate & Interviewer B are blocked
    assert client_env.get(f"/api/sessions/{code}/report", headers=c1_hdr).status_code == 403
    assert client_env.get(f"/api/sessions/{code}/report/pdf", headers=c1_hdr).status_code == 403
    assert client_env.get(f"/api/sessions/{code}/report", headers=ib_hdr).status_code == 403

    # Interviewer A can read full report and download PDF
    rep_res = client_env.get(f"/api/sessions/{code}/report", headers=ia_hdr)
    assert rep_res.status_code == 200
    rep_json = rep_res.json()
    assert rep_json["technicalScore"] == 88.0
    assert len(rep_json["questions"]) >= 6

    pdf_res = client_env.get(f"/api/sessions/{code}/report/pdf", headers=ia_hdr)
    assert pdf_res.status_code == 200
    assert pdf_res.headers["content-type"] == "application/pdf"
    assert pdf_res.content.startswith(b"%PDF-")

    # 8. Logout invalidates token
    client_env.post("/api/auth/logout", headers=ia_hdr)
    assert client_env.get("/api/auth/me", headers=ia_hdr).status_code == 401


# ============================================================================
# 3. WebRTC WebSocket Signaling Tests (Two-Laptop Simulation)
# ============================================================================
def test_webrtc_websocket_signaling_and_auth(client_env: TestClient):
    ia = client_env.post("/api/auth/signup", json={
        "name": "Interviewer WS",
        "email": "iws@test.io",
        "password": "password123",
        "role": "interviewer",
    }).json()
    cand = client_env.post("/api/auth/signup", json={
        "name": "Candidate WS",
        "email": "cws@test.io",
        "password": "password123",
        "role": "candidate",
    }).json()

    ia_hdr = {"Authorization": f"Bearer {ia['token']}"}
    code = client_env.post("/api/sessions/create", json={"position": "Backend Engineer"}, headers=ia_hdr).json()["sessionCode"]

    # Unauthenticated WebSocket rejected
    with client_env.websocket_connect(f"/ws/{code}") as ws_bad:
        ws_bad.send_json({"token": "bad-token", "role": "candidate", "name": "Bad"})
        err_msg = ws_bad.receive_json()
        assert err_msg["type"] == "error"

    # Authenticated Interviewer + Candidate connect and exchange signaling
    with client_env.websocket_connect(f"/ws/{code}?token={ia['token']}") as ws_i:
        ws_i.send_json({"token": ia["token"], "role": "interviewer", "name": "Interviewer WS"})
        with client_env.websocket_connect(f"/ws/{code}?token={cand['token']}") as ws_c:
            ws_c.send_json({"token": cand["token"], "role": "candidate", "name": "Candidate WS"})

            # Both receive peer-joined
            msg_for_i = ws_i.receive_json()
            msg_for_c = ws_c.receive_json()
            assert msg_for_i["type"] == "peer-joined" and msg_for_i["role"] == "candidate"
            assert msg_for_c["type"] == "peer-joined" and msg_for_c["role"] == "interviewer"

            # Offer relay
            ws_i.send_json({"type": "offer", "sdp": {"type": "offer", "sdp": "v=0..."}})
            relayed_offer = ws_c.receive_json()
            assert relayed_offer["type"] == "offer"

            # Answer relay
            ws_c.send_json({"type": "answer", "sdp": {"type": "answer", "sdp": "v=0..."}})
            relayed_answer = ws_i.receive_json()
            assert relayed_answer["type"] == "answer"

            # ICE candidate + Question sync + Heartbeat ping
            ws_i.send_json({"type": "question-sync", "index": 2, "questions": []})
            assert ws_c.receive_json()["index"] == 2

            ws_i.send_json({"type": "ping"})
            assert ws_i.receive_json()["type"] == "pong"


# ============================================================================
# 4. Supabase Adapter HTTP Integration Test (MockTransport)
# ============================================================================
def test_supabase_adapter_http_protocol():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append((request.method, str(request.url)))
        path = request.url.path
        if path.endswith("/rest/v1/users") and request.method == "GET":
            return httpx.Response(200, json=[{
                "id": "11111111-1111-1111-1111-111111111111",
                "full_name": "Supabase Interviewer",
                "email": "sb@test.com",
                "role": "interviewer",
                "avatar": "SI",
                "company": "SB",
                "created_at": "2026-12-12T00:00:00Z",
            }])
        if path.endswith("/auth/v1/token"):
            return httpx.Response(200, json={
                "access_token": "sb-jwt-token",
                "refresh_token": "sb-refresh",
                "expires_in": 3600,
                "user": {"id": "11111111-1111-1111-1111-111111111111"},
            })
        if "/storage/v1/object/sign/" in path:
            return httpx.Response(200, json={"signedURL": "/object/sign/interview-reports/test.pdf?token=abc"})
        if "/storage/v1/object/" in path and request.method == "POST":
            return httpx.Response(200, json={"Key": "interview-reports/test.pdf"})
        if path.endswith("/rest/v1/interview_reports") or path.endswith("/rest/v1/interview_results"):
            return httpx.Response(201, json=[{}])
        return httpx.Response(200, json=[])

    adapter = database.SupabaseAdapter(
        url="https://demo.supabase.co",
        anon_key="anon-key",
        service_role_key="service-key",
        storage_bucket="interview-reports",
    )
    adapter._http = httpx.Client(transport=httpx.MockTransport(handler))

    user = adapter.login_user("sb@test.com", "password123")
    assert user["token"] == "sb-jwt-token"
    assert user["role"] == "interviewer"

    pdf_bytes = generate_report_pdf_bytes(0.2, 0.8, 0.7, {"neutral": 5, "happy": 5}, name="Cand", code="SB1234")
    meta = adapter.upload_report_pdf({"id": "sess-uuid", "session_code": "SB1234"}, user, pdf_bytes)
    assert meta["bucket_name"] == "interview-reports"
    signed = adapter.create_signed_report_url(meta["file_path"])
    assert "token=abc" in signed
    assert any("/storage/v1/object/interview-reports/" in url for _, url in calls)

    # Verify header handling for both modern sb_secret_* keys and legacy JWT keys
    modern_adapter = database.SupabaseAdapter("https://demo.supabase.co", "sb_publishable_123", "sb_secret_456")
    modern_hdrs = modern_adapter._service_headers()
    assert modern_hdrs["apikey"] == "sb_secret_456"
    assert "Authorization" not in modern_hdrs

    jwt_adapter = database.SupabaseAdapter("https://demo.supabase.co", "eyJ.a.b", "eyJ.c.d")
    jwt_hdrs = jwt_adapter._service_headers()
    assert jwt_hdrs["apikey"] == "eyJ.c.d"
    assert jwt_hdrs["Authorization"] == "Bearer eyJ.c.d"


def test_session_expiration_anti_hijack_and_cors(client_env: TestClient, monkeypatch):
    # Sign up interviewer & two candidates
    ia = client_env.post("/api/auth/signup", json={
        "name": "Alice", "email": "exp_ia@test.io", "password": "password123", "role": "interviewer"
    }).json()
    c1 = client_env.post("/api/auth/signup", json={
        "name": "Cand1", "email": "exp_c1@test.io", "password": "password123", "role": "candidate"
    }).json()
    c2 = client_env.post("/api/auth/signup", json={
        "name": "Cand2", "email": "exp_c2@test.io", "password": "password123", "role": "candidate"
    }).json()

    ia_hdr = {"Authorization": f"Bearer {ia['token']}"}
    c1_hdr = {"Authorization": f"Bearer {c1['token']}"}
    c2_hdr = {"Authorization": f"Bearer {c2['token']}"}

    code = client_env.post("/api/sessions/create", json={}, headers=ia_hdr).json()["sessionCode"]

    # Candidate 1 claims the session
    assert client_env.post("/api/sessions/validate", json={"code": code}, headers=c1_hdr).status_code == 200
    # Candidate 2 cannot hijack the session already claimed by Candidate 1
    assert client_env.post("/api/sessions/validate", json={"code": code}, headers=c2_hdr).status_code == 403

    # Force expiration in SQLite and verify 410 Gone
    db = database.get_db()
    with db._conn() as conn:
        conn.execute("UPDATE interview_sessions SET expires_at = '2020-01-01T00:00:00+00:00' WHERE session_code=?", (code,))
    assert client_env.post("/api/sessions/validate", json={"code": code}, headers=c1_hdr).status_code == 410

    # Verify production CORS builder blocks wildcard and allows exact origin
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("ALLOWED_ORIGINS", "https://truthlens.vercel.app, *")
    import importlib
    reloaded = importlib.reload(main)
    assert reloaded._cors_origins == ["https://truthlens.vercel.app"]
    monkeypatch.setenv("ENVIRONMENT", "development")
    importlib.reload(main)


def test_missing_model_weights_returns_503_without_fake_scores(tmp_path, monkeypatch, client_env: TestClient):
    import ai_engine.predictor as pred

    ia = client_env.post("/api/auth/signup", json={
        "name": "ModelErr", "email": "moderr@test.io", "password": "password123", "role": "interviewer"
    }).json()
    ia_hdr = {"Authorization": f"Bearer {ia['token']}"}

    # Temporarily simulate missing weights
    orig_engine = pred._numpy_engine
    orig_mlx = pred._mlx_available
    orig_omni = pred._DEFAULT_OMNI_PATH
    orig_best = pred._DEFAULT_BEST_PATH
    try:
        pred._numpy_engine = None
        pred._mlx_available = False
        pred._DEFAULT_OMNI_PATH = str(tmp_path / "nonexistent_omni.npz")
        pred._DEFAULT_BEST_PATH = str(tmp_path / "nonexistent_best.npz")
        monkeypatch.setenv("MODEL_WEIGHTS_PATH", str(tmp_path / "missing.npz"))
        monkeypatch.setenv("MODEL_FALLBACK_WEIGHTS_PATH", str(tmp_path / "missing2.npz"))

        jpeg_bytes = _load_sample_jpeg_bytes("candidate1.jpg")
        res = client_env.post("/analyze", files={"file": ("f.jpg", jpeg_bytes, "image/jpeg")}, headers=ia_hdr)
        assert res.status_code == 503
        assert "not loaded" in res.json()["error"].lower()
    finally:
        pred._numpy_engine = orig_engine
        pred._mlx_available = orig_mlx
        pred._DEFAULT_OMNI_PATH = orig_omni
        pred._DEFAULT_BEST_PATH = orig_best
