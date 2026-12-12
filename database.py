"""
TruthLens Data, Auth & Storage Layer
===================================

Production backend integrates directly with:
- Supabase Auth (GoTrue HTTPS API: signup, login, JWT verification, logout)
- Supabase PostgreSQL (PostgREST HTTPS API over IPv4 across all 6 tables)
- Supabase Storage (Private `interview-reports` PDF bucket + signed URLs)

When `ENVIRONMENT != "production"` and Supabase credentials are not configured
(e.g., local development or offline automated pytest), an isolated SQLite +
HMAC-JWT + local artifact adapter mirrors the exact 6-table relational schema
and authorization invariants so all flows can be tested deterministically.
"""

import base64
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
import logging
import os
import secrets
import sqlite3
import threading
import time
from typing import Any, Dict, List, Optional, Tuple
import uuid

from dotenv import load_dotenv
import httpx

load_dotenv()

log = logging.getLogger("truthlens.db")

DEFAULT_QUESTIONS = [
    ("Tell me about yourself and your background.", "behavioral"),
    ("Why do you want to work at this company?", "behavioral"),
    ("What are your greatest strengths?", "behavioral"),
    ("Describe a challenging technical or team situation and how you overcame it.", "technical"),
    ("Where do you see yourself in 5 years?", "behavioral"),
]

MAX_PDF_BYTES = 10 * 1024 * 1024  # 10 MB
SESSION_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


class AuthError(Exception):
    def __init__(self, message: str, status_code: int = 401):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class DatabaseError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _utc_iso(dt: Optional[datetime] = None) -> str:
    return (dt or _utc_now()).isoformat()


def _parse_iso(val: Optional[str]) -> Optional[datetime]:
    if not val:
        return None
    try:
        s = val.replace("Z", "+00:00")
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except Exception:
        return None


def _initials(name: str) -> str:
    parts = [p[0] for p in (name or "").strip().split() if p]
    initials = "".join(parts).upper()[:2]
    return initials or "TL"


def _normalize_role(role: Optional[str]) -> str:
    r = (role or "").strip().lower()
    if r not in ("interviewer", "candidate"):
        raise DatabaseError("Role must be either 'interviewer' or 'candidate'.", 400)
    return r


# ============================================================================
# Token verification cache (short 30s TTL to reduce /auth/v1/user calls)
# ============================================================================
_token_cache_lock = threading.Lock()
_token_cache: Dict[str, Tuple[float, Dict[str, Any]]] = {}
_TOKEN_CACHE_TTL_SEC = 30.0


def _cache_key(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _get_cached_user(token: str) -> Optional[Dict[str, Any]]:
    key = _cache_key(token)
    with _token_cache_lock:
        entry = _token_cache.get(key)
        if not entry:
            return None
        expires_at, user = entry
        if time.time() > expires_at:
            _token_cache.pop(key, None)
            return None
        return dict(user)


def _set_cached_user(token: str, user: Dict[str, Any]) -> None:
    key = _cache_key(token)
    with _token_cache_lock:
        if len(_token_cache) >= 500:
            _token_cache.clear()
        _token_cache[key] = (time.time() + _TOKEN_CACHE_TTL_SEC, dict(user))


def _evict_cached_user(token: str) -> None:
    if not token:
        return
    key = _cache_key(token)
    with _token_cache_lock:
        _token_cache.pop(key, None)


# ============================================================================
# Supabase Adapter (Production: Auth + PostgREST + Storage)
# ============================================================================
class SupabaseAdapter:
    def __init__(
        self,
        url: str,
        anon_key: str,
        service_role_key: str,
        storage_bucket: str = "interview-reports",
    ):
        self.url = url.rstrip("/")
        self.anon_key = anon_key
        self.service_role_key = service_role_key
        self.storage_bucket = storage_bucket or "interview-reports"
        self.session_ttl_hours = max(1, int(os.environ.get("SESSION_TTL_HOURS", "24")))
        self._http = httpx.Client(
            timeout=httpx.Timeout(20.0, connect=8.0),
            limits=httpx.Limits(max_connections=20, max_keepalive_connections=10),
        )

    def _service_headers(self, extra: Optional[Dict[str, str]] = None) -> Dict[str, str]:
        headers = {
            "apikey": self.service_role_key,
            "Content-Type": "application/json",
        }
        # Only legacy 3-part JWT service_role keys belong in Authorization Bearer.
        # Modern Supabase opaque keys (sb_secret_...) must be sent via apikey only.
        if (
            self.service_role_key
            and self.service_role_key.count(".") == 2
            and not self.service_role_key.startswith("sb_")
        ):
            headers["Authorization"] = f"Bearer {self.service_role_key}"
        if extra:
            headers.update(extra)
        return headers

    def _anon_headers(self, bearer_token: Optional[str] = None) -> Dict[str, str]:
        headers = {
            "apikey": self.anon_key or self.service_role_key,
            "Content-Type": "application/json",
        }
        if bearer_token:
            headers["Authorization"] = f"Bearer {bearer_token}"
        return headers

    @staticmethod
    def _extract_error(res: httpx.Response, fallback: str) -> str:
        try:
            body = res.json()
            if isinstance(body, dict):
                return (
                    body.get("error_description")
                    or body.get("msg")
                    or body.get("message")
                    or body.get("error")
                    or fallback
                )
        except Exception:
            pass
        return fallback

    def health_check(self) -> Dict[str, Any]:
        try:
            res = self._http.get(
                f"{self.url}/rest/v1/users?select=id&limit=1",
                headers=self._service_headers(),
            )
            if res.status_code in (200, 206):
                return {"connected": True, "mode": "supabase"}
            return {
                "connected": False,
                "mode": "supabase",
                "error": f"PostgREST returned status {res.status_code}. Ensure SQL migrations have been executed.",
            }
        except Exception as exc:
            return {"connected": False, "mode": "supabase", "error": str(exc)}

    # ── Auth ────────────────────────────────────────────────────────────────
    def _format_user(self, row: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "id": str(row["id"]),
            "name": row.get("full_name") or row.get("name") or "",
            "email": (row.get("email") or "").lower(),
            "role": row.get("role") or "candidate",
            "avatar": row.get("avatar") or _initials(row.get("full_name") or ""),
            "company": row.get("company") or "",
            "createdAt": row.get("created_at") or _utc_iso(),
            "faceRegistered": bool(row.get("face_registered", False)),
        }

    def _get_user_row(self, user_id: str) -> Optional[Dict[str, Any]]:
        res = self._http.get(
            f"{self.url}/rest/v1/users?id=eq.{user_id}&select=*&limit=1",
            headers=self._service_headers(),
        )
        if res.status_code != 200:
            raise DatabaseError(self._extract_error(res, "Failed to query user profile"), 500)
        rows = res.json()
        return rows[0] if rows else None

    def _upsert_user_row(
        self,
        user_id: str,
        full_name: str,
        email: str,
        role: str,
        company: str = "",
        face_registered: bool = False,
    ) -> Dict[str, Any]:
        payload = {
            "id": user_id,
            "full_name": full_name.strip(),
            "email": email.strip().lower(),
            "role": role,
            "avatar": _initials(full_name),
            "company": (company or "").strip(),
            "face_registered": bool(face_registered),
        }
        res = self._http.post(
            f"{self.url}/rest/v1/users?on_conflict=id",
            headers=self._service_headers({"Prefer": "resolution=merge-duplicates,return=representation"}),
            json=payload,
        )
        if res.status_code not in (200, 201):
            raise DatabaseError(self._extract_error(res, "Failed to persist user profile"), 500)
        rows = res.json()
        return self._format_user(rows[0] if isinstance(rows, list) and rows else payload)

    def signup_user(
        self,
        name: str,
        email: str,
        password: str,
        role: str,
        company: str = "",
        face_registered: bool = False,
    ) -> Dict[str, Any]:
        clean_role = _normalize_role(role)
        clean_email = (email or "").strip().lower()
        clean_name = (name or "").strip()
        if not clean_name:
            raise DatabaseError("Full name is required.", 400)
        if not clean_email or "@" not in clean_email:
            raise DatabaseError("Valid email address is required.", 400)
        if not password or len(password) < 6:
            raise DatabaseError("Password must be at least 6 characters.", 400)

        # Create verified user via Supabase Auth Admin API
        admin_res = self._http.post(
            f"{self.url}/auth/v1/admin/users",
            headers=self._service_headers(),
            json={
                "email": clean_email,
                "password": password,
                "email_confirm": True,
                "user_metadata": {
                    "full_name": clean_name,
                    "role": clean_role,
                    "company": (company or "").strip(),
                },
            },
        )
        if admin_res.status_code not in (200, 201):
            err_msg = self._extract_error(admin_res, "Unable to create account.")
            if "already" in err_msg.lower() or admin_res.status_code == 422:
                raise DatabaseError("An account with this email already exists.", 409)
            raise DatabaseError(err_msg, 400)

        auth_user = admin_res.json()
        uid = auth_user.get("id")
        if not uid:
            raise DatabaseError("Supabase Auth did not return a user id.", 500)

        profile = self._upsert_user_row(
            user_id=uid,
            full_name=clean_name,
            email=clean_email,
            role=clean_role,
            company=company,
            face_registered=face_registered,
        )

        # Obtain JWT access_token + refresh_token via GoTrue password grant
        token_res = self._http.post(
            f"{self.url}/auth/v1/token?grant_type=password",
            headers=self._anon_headers(),
            json={"email": clean_email, "password": password},
        )
        if token_res.status_code != 200:
            raise AuthError(self._extract_error(token_res, "Account created but token issue failed."), 500)
        token_data = token_res.json()
        profile["token"] = token_data["access_token"]
        profile["refreshToken"] = token_data.get("refresh_token", "")
        profile["expiresIn"] = token_data.get("expires_in", 3600)
        return profile

    def login_user(self, email: str, password: str) -> Dict[str, Any]:
        clean_email = (email or "").strip().lower()
        if not clean_email or not password:
            raise AuthError("Email and password are required.", 400)

        token_res = self._http.post(
            f"{self.url}/auth/v1/token?grant_type=password",
            headers=self._anon_headers(),
            json={"email": clean_email, "password": password},
        )
        if token_res.status_code != 200:
            raise AuthError("Invalid email or password. Please try again.", 401)

        token_data = token_res.json()
        auth_user = token_data.get("user") or {}
        uid = auth_user.get("id")
        if not uid:
            raise AuthError("Authentication response missing user identity.", 401)

        row = self._get_user_row(uid)
        if not row:
            meta = auth_user.get("user_metadata") or {}
            profile = self._upsert_user_row(
                user_id=uid,
                full_name=meta.get("full_name") or clean_email.split("@")[0],
                email=clean_email,
                role=meta.get("role") if meta.get("role") in ("interviewer", "candidate") else "candidate",
                company=meta.get("company", ""),
            )
        else:
            profile = self._format_user(row)

        profile["token"] = token_data["access_token"]
        profile["refreshToken"] = token_data.get("refresh_token", "")
        profile["expiresIn"] = token_data.get("expires_in", 3600)
        return profile

    def refresh_session(self, refresh_token: str) -> Dict[str, Any]:
        if not refresh_token:
            raise AuthError("Refresh token is required.", 400)
        res = self._http.post(
            f"{self.url}/auth/v1/token?grant_type=refresh_token",
            headers=self._anon_headers(),
            json={"refresh_token": refresh_token},
        )
        if res.status_code != 200:
            raise AuthError("Session expired. Please sign in again.", 401)
        data = res.json()
        auth_user = data.get("user") or {}
        uid = auth_user.get("id")
        row = self._get_user_row(uid) if uid else None
        if not row:
            raise AuthError("User profile not found.", 401)
        profile = self._format_user(row)
        profile["token"] = data["access_token"]
        profile["refreshToken"] = data.get("refresh_token", refresh_token)
        profile["expiresIn"] = data.get("expires_in", 3600)
        return profile

    def verify_access_token(self, token: str) -> Dict[str, Any]:
        if not token:
            raise AuthError("Authentication token is required.", 401)
        cached = _get_cached_user(token)
        if cached:
            return cached

        res = self._http.get(
            f"{self.url}/auth/v1/user",
            headers=self._anon_headers(bearer_token=token),
        )
        if res.status_code != 200:
            raise AuthError("Invalid or expired session token.", 401)

        auth_user = res.json()
        uid = auth_user.get("id")
        if not uid:
            raise AuthError("Invalid token payload.", 401)

        row = self._get_user_row(uid)
        if not row:
            meta = auth_user.get("user_metadata") or {}
            profile = self._upsert_user_row(
                user_id=uid,
                full_name=meta.get("full_name") or (auth_user.get("email") or "User").split("@")[0],
                email=auth_user.get("email") or "",
                role=meta.get("role") if meta.get("role") in ("interviewer", "candidate") else "candidate",
                company=meta.get("company", ""),
            )
        else:
            profile = self._format_user(row)

        _set_cached_user(token, profile)
        return profile

    def logout_user(self, token: str) -> None:
        _evict_cached_user(token)
        if not token:
            return
        try:
            self._http.post(
                f"{self.url}/auth/v1/logout?scope=local",
                headers=self._anon_headers(bearer_token=token),
            )
        except Exception:
            pass

    # ── Sessions & Questions ────────────────────────────────────────────────
    def _format_session(
        self,
        s: Dict[str, Any],
        result_row: Optional[Dict[str, Any]] = None,
        include_analytics: bool = True,
    ) -> Dict[str, Any]:
        scores = None
        report_blob = None
        if include_analytics and result_row:
            scores = {
                "confidence": float(result_row.get("avg_confidence", 0.0)),
                "stress": float(result_row.get("avg_stress", 0.0)),
                "truth": float(result_row.get("behavioral_score", 0.0)),
                "consistency": float(result_row.get("consistency_score", 0.0)),
                "technicalScore": float(result_row.get("technical_score", 0.0)),
                "communicationScore": float(result_row.get("communication_score", 0.0)),
            }
            report_blob = {
                "sessionCode": s["session_code"],
                "createdAt": s["created_at"],
                "duration": s.get("duration", 0),
                "candidateName": s.get("candidate_name", "Pending"),
                "interviewerName": s.get("interviewer_name", "Interviewer"),
                "position": s.get("position", "Software Engineer"),
                "technicalScore": float(result_row.get("technical_score", 0.0)),
                "communicationScore": float(result_row.get("communication_score", 0.0)),
                "finalFeedback": result_row.get("final_feedback", ""),
                "reportPath": result_row.get("report_path"),
                "aggregateStats": {
                    "totalFrames": int(result_row.get("total_frames", 0)),
                    "dominantEmotion": result_row.get("dominant_emotion") or s.get("dominant_emotion", "neutral"),
                    "avgConfidence": float(result_row.get("avg_confidence", 0.0)),
                    "avgStress": float(result_row.get("avg_stress", 0.0)),
                    "avgTruth": float(result_row.get("behavioral_score", 0.0)),
                    "consistencyScore": float(result_row.get("consistency_score", 0.0)),
                    "emotionCounts": result_row.get("emotion_summary") or {},
                },
                "emotionHistory": result_row.get("emotion_timeline") or [],
            }

        return {
            "id": str(s["id"]),
            "sessionCode": s["session_code"],
            "sessionId": str(s["id"]),
            "interviewerId": str(s["interviewer_id"]),
            "candidateId": str(s["candidate_id"]) if s.get("candidate_id") else None,
            "createdAt": s["created_at"],
            "startedAt": s.get("started_at") or s["created_at"],
            "completedAt": s.get("completed_at"),
            "expiresAt": s.get("expires_at"),
            "status": s["status"],
            "candidate": s.get("candidate_name", "Pending"),
            "position": s.get("position", "Senior Software Engineer"),
            "interviewer": s.get("interviewer_name", "Interviewer"),
            "duration": int(s.get("duration", 0)),
            "dominantEmotion": (s.get("dominant_emotion") or "neutral") if include_analytics else None,
            "scores": scores if include_analytics else None,
            "report": report_blob if include_analytics else None,
            "reportPath": result_row.get("report_path") if (include_analytics and result_row) else None,
        }

    def _get_session_row_by_code(self, code: str) -> Optional[Dict[str, Any]]:
        clean_code = (code or "").strip().upper()
        if not clean_code:
            return None
        res = self._http.get(
            f"{self.url}/rest/v1/interview_sessions?session_code=eq.{clean_code}&select=*&limit=1",
            headers=self._service_headers(),
        )
        if res.status_code != 200:
            raise DatabaseError(self._extract_error(res, "Failed to query interview session"), 500)
        rows = res.json()
        return rows[0] if rows else None

    def _get_result_row(self, session_id: str) -> Optional[Dict[str, Any]]:
        res = self._http.get(
            f"{self.url}/rest/v1/interview_results?session_id=eq.{session_id}&select=*&limit=1",
            headers=self._service_headers(),
        )
        if res.status_code != 200:
            return None
        rows = res.json()
        return rows[0] if rows else None

    def _generate_unique_code(self) -> str:
        for _ in range(12):
            code = "".join(secrets.choice(SESSION_CODE_ALPHABET) for _ in range(6))
            if not self._get_session_row_by_code(code):
                return code
        raise DatabaseError("Unable to generate unique session code.", 500)

    def create_session(self, interviewer_user: Dict[str, Any], position: str = "Senior Software Engineer") -> Dict[str, Any]:
        if interviewer_user["role"] != "interviewer":
            raise AuthError("Only interviewers can create interview sessions.", 403)

        code = self._generate_unique_code()
        now = _utc_now()
        expires_at = now + timedelta(hours=self.session_ttl_hours)
        payload = {
            "interviewer_id": interviewer_user["id"],
            "interviewer_name": interviewer_user["name"],
            "candidate_name": "Pending",
            "position": (position or "Senior Software Engineer").strip()[:120],
            "session_code": code,
            "status": "active",
            "started_at": now.isoformat(),
            "expires_at": expires_at.isoformat(),
        }
        res = self._http.post(
            f"{self.url}/rest/v1/interview_sessions",
            headers=self._service_headers({"Prefer": "return=representation"}),
            json=payload,
        )
        if res.status_code not in (200, 201):
            raise DatabaseError(self._extract_error(res, "Failed to create session"), 500)
        session_row = res.json()[0]

        # Seed default questions in PostgreSQL
        q_rows = [
            {
                "session_id": session_row["id"],
                "question": q_text,
                "question_type": q_type,
                "question_order": idx,
            }
            for idx, (q_text, q_type) in enumerate(DEFAULT_QUESTIONS)
        ]
        q_res = self._http.post(
            f"{self.url}/rest/v1/interview_questions",
            headers=self._service_headers(),
            json=q_rows,
        )
        if q_res.status_code not in (200, 201):
            log.warning("Failed to seed default questions for session %s: status=%s", code, q_res.status_code)
        return self._format_session(session_row, include_analytics=True)

    def list_sessions_for_user(self, user: Dict[str, Any]) -> List[Dict[str, Any]]:
        if user["role"] == "interviewer":
            filter_q = f"interviewer_id=eq.{user['id']}"
            include_analytics = True
        else:
            filter_q = f"candidate_id=eq.{user['id']}"
            include_analytics = False

        res = self._http.get(
            f"{self.url}/rest/v1/interview_sessions?{filter_q}&select=*&order=created_at.desc&limit=100",
            headers=self._service_headers(),
        )
        if res.status_code != 200:
            raise DatabaseError(self._extract_error(res, "Failed to list sessions"), 500)
        sessions = res.json()

        results_by_sid: Dict[str, Dict[str, Any]] = {}
        if include_analytics and sessions:
            sids = ",".join(str(s["id"]) for s in sessions)
            r_res = self._http.get(
                f"{self.url}/rest/v1/interview_results?session_id=in.({sids})&select=*",
                headers=self._service_headers(),
            )
            if r_res.status_code == 200:
                for r in r_res.json():
                    results_by_sid[str(r["session_id"])] = r

        return [
            self._format_session(s, results_by_sid.get(str(s["id"])), include_analytics=include_analytics)
            for s in sessions
        ]

    def get_session_for_user(self, code: str, user: Dict[str, Any]) -> Dict[str, Any]:
        s = self._get_session_row_by_code(code)
        if not s:
            raise DatabaseError("Session not found.", 404)

        is_owner = str(s["interviewer_id"]) == str(user["id"])
        is_assigned_candidate = str(s.get("candidate_id") or "") == str(user["id"])
        if not (is_owner or is_assigned_candidate):
            raise AuthError("You are not authorized to access this interview session.", 403)

        result_row = self._get_result_row(s["id"]) if is_owner else None
        return self._format_session(s, result_row, include_analytics=is_owner)

    def validate_and_join_session(self, code: str, user: Dict[str, Any], display_name: Optional[str] = None) -> Dict[str, Any]:
        s = self._get_session_row_by_code(code)
        if not s:
            raise DatabaseError("Invalid interview code.", 404)

        exp = _parse_iso(s.get("expires_at"))
        if exp and exp < _utc_now() and s["status"] != "completed":
            self._http.patch(
                f"{self.url}/rest/v1/interview_sessions?id=eq.{s['id']}",
                headers=self._service_headers(),
                json={"status": "expired"},
            )
            raise DatabaseError("This interview session code has expired.", 410)

        if s["status"] == "expired":
            raise DatabaseError("This interview session code has expired.", 410)
        if s["status"] == "completed":
            if user["role"] == "interviewer" and str(s["interviewer_id"]) == str(user["id"]):
                pass
            else:
                raise DatabaseError("This interview session has already completed.", 410)

        if user["role"] == "interviewer":
            if str(s["interviewer_id"]) != str(user["id"]):
                raise AuthError("You cannot join another interviewer's private session.", 403)
            return self._format_session(s, include_analytics=True)

        # Candidate joining flow
        existing_cand = s.get("candidate_id")
        if existing_cand and str(existing_cand) != str(user["id"]):
            raise AuthError("This session code is already claimed by another candidate.", 403)

        cand_name = (display_name or user["name"] or "Candidate").strip()[:100]
        upd_res = self._http.patch(
            f"{self.url}/rest/v1/interview_sessions?id=eq.{s['id']}",
            headers=self._service_headers({"Prefer": "return=representation"}),
            json={"candidate_id": user["id"], "candidate_name": cand_name, "status": "active"},
        )
        if upd_res.status_code == 200 and upd_res.json():
            s = upd_res.json()[0]
        return self._format_session(s, include_analytics=False)

    def authorize_ws_participant(self, code: str, user: Dict[str, Any], role: str, name: str) -> Dict[str, Any]:
        # Re-use validate_and_join_session invariants; enforce user's real DB role
        if user["role"] != role:
            raise AuthError("WebSocket role mismatch against authenticated account.", 403)
        return self.validate_and_join_session(code, user, display_name=name)

    def list_questions(self, code: str, user: Dict[str, Any]) -> List[Dict[str, Any]]:
        session = self.get_session_for_user(code, user)
        res = self._http.get(
            f"{self.url}/rest/v1/interview_questions?session_id=eq.{session['id']}&select=*&order=question_order.asc,created_at.asc",
            headers=self._service_headers(),
        )
        if res.status_code != 200:
            raise DatabaseError("Failed to load interview questions.", 500)
        return res.json()

    def add_question(self, code: str, user: Dict[str, Any], question: str, question_type: str = "behavioral") -> Dict[str, Any]:
        if user["role"] != "interviewer":
            raise AuthError("Only the interviewer can add questions.", 403)
        session = self.get_session_for_user(code, user)
        existing = self.list_questions(code, user)
        q_type = question_type if question_type in ("behavioral", "technical", "system_design", "custom") else "custom"
        res = self._http.post(
            f"{self.url}/rest/v1/interview_questions",
            headers=self._service_headers({"Prefer": "return=representation"}),
            json={
                "session_id": session["id"],
                "question": question.strip()[:500],
                "question_type": q_type,
                "question_order": len(existing),
            },
        )
        if res.status_code not in (200, 201):
            raise DatabaseError("Failed to add question.", 500)
        return res.json()[0]

    def update_question_answer(self, code: str, question_id: str, user: Dict[str, Any], answer: str) -> Dict[str, Any]:
        session = self.get_session_for_user(code, user)
        res = self._http.patch(
            f"{self.url}/rest/v1/interview_questions?id=eq.{question_id}&session_id=eq.{session['id']}",
            headers=self._service_headers({"Prefer": "return=representation"}),
            json={"candidate_answer": (answer or "").strip()[:4000]},
        )
        if res.status_code != 200 or not res.json():
            raise DatabaseError("Question not found for this session.", 404)
        return res.json()[0]

    def record_emotion_point(
        self,
        code: str,
        user: Dict[str, Any],
        emotion_label: str,
        confidence_score: float,
        stress_score: float,
        confidence_metric: float,
        behavioral_index: float,
        emotion_distribution: Dict[str, float],
    ) -> None:
        if user["role"] != "interviewer":
            return
        s = self._get_session_row_by_code(code)
        if not s or str(s["interviewer_id"]) != str(user["id"]):
            return
        now = _utc_now()
        self._http.post(
            f"{self.url}/rest/v1/emotion_analytics",
            headers=self._service_headers(),
            json={
                "session_id": s["id"],
                "timestamp": now.isoformat(),
                "label": now.strftime("%M:%S"),
                "emotion_label": emotion_label,
                "confidence_score": float(confidence_score),
                "stress_score": float(stress_score),
                "confidence_metric": float(confidence_metric),
                "behavioral_index": float(behavioral_index),
                "emotion_distribution": emotion_distribution,
            },
        )

    def save_session_results(
        self,
        code: str,
        user: Dict[str, Any],
        results: Dict[str, Any],
        pdf_bytes: Optional[bytes] = None,
    ) -> Dict[str, Any]:
        if user["role"] != "interviewer":
            raise AuthError("Only the session interviewer can save results and reports.", 403)
        s = self._get_session_row_by_code(code)
        if not s:
            raise DatabaseError("Session not found.", 404)
        if str(s["interviewer_id"]) != str(user["id"]):
            raise AuthError("You cannot modify another interviewer's session.", 403)

        agg = results.get("aggregateStats") or {}
        history = results.get("emotionHistory") or []
        duration = max(0, int(results.get("duration") or s.get("duration") or 0))
        dominant = str(agg.get("dominantEmotion") or "neutral")
        cand_name = (results.get("candidateName") or s.get("candidate_name") or "Pending").strip()
        tech_score = float(results.get("technicalScore") or 0.0)
        comm_score = float(results.get("communicationScore") or 0.0)
        final_feedback = str(results.get("finalFeedback") or "")

        now_iso = _utc_iso()
        self._http.patch(
            f"{self.url}/rest/v1/interview_sessions?id=eq.{s['id']}",
            headers=self._service_headers(),
            json={
                "status": "completed",
                "duration": duration,
                "dominant_emotion": dominant,
                "candidate_name": cand_name,
                "completed_at": now_iso,
            },
        )

        # Backfill emotion_analytics if none were streamed directly to DB
        existing_ea = self._http.get(
            f"{self.url}/rest/v1/emotion_analytics?session_id=eq.{s['id']}&select=id&limit=1",
            headers=self._service_headers(),
        )
        if existing_ea.status_code == 200 and not existing_ea.json() and history:
            rows = []
            for item in history[-300:]:
                emo = str(item.get("emotion") or "neutral").lower()
                if emo not in ("angry", "disgust", "fear", "happy", "neutral", "sad", "surprise"):
                    emo = "neutral"
                conf_pct = float(item.get("confidence", 50)) / 100.0
                stress_pct = float(item.get("stress", 25)) / 100.0
                truth_pct = float(item.get("truth", 50)) / 100.0
                ts_ms = item.get("time")
                ts_iso = (
                    datetime.fromtimestamp(ts_ms / 1000.0, tz=timezone.utc).isoformat()
                    if isinstance(ts_ms, (int, float))
                    else now_iso
                )
                rows.append(
                    {
                        "session_id": s["id"],
                        "timestamp": ts_iso,
                        "label": str(item.get("label") or ""),
                        "emotion_label": emo,
                        "confidence_score": max(0.0, min(1.0, conf_pct)),
                        "stress_score": max(0.0, min(1.0, stress_pct)),
                        "confidence_metric": max(0.0, min(1.0, conf_pct)),
                        "behavioral_index": max(0.0, min(1.0, truth_pct)),
                        "emotion_distribution": {},
                    }
                )
            if rows:
                self._http.post(
                    f"{self.url}/rest/v1/emotion_analytics",
                    headers=self._service_headers(),
                    json=rows,
                )

        report_path = None
        if pdf_bytes:
            report_meta = self.upload_report_pdf(s, user, pdf_bytes)
            report_path = report_meta["file_path"]

        result_payload = {
            "session_id": s["id"],
            "technical_score": max(0.0, min(100.0, tech_score)),
            "communication_score": max(0.0, min(100.0, comm_score)),
            "behavioral_score": max(0.0, min(1.0, float(agg.get("avgTruth") or 0.0))),
            "avg_confidence": max(0.0, min(1.0, float(agg.get("avgConfidence") or 0.0))),
            "avg_stress": max(0.0, min(1.0, float(agg.get("avgStress") or 0.0))),
            "consistency_score": max(0.0, min(1.0, float(agg.get("consistencyScore") or 0.0))),
            "total_frames": max(0, int(agg.get("totalFrames") or 0)),
            "dominant_emotion": dominant,
            "emotion_summary": agg.get("emotionCounts") or {},
            "emotion_timeline": history[-200:],
            "final_feedback": final_feedback,
        }
        if report_path:
            result_payload["report_path"] = report_path

        res = self._http.post(
            f"{self.url}/rest/v1/interview_results?on_conflict=session_id",
            headers=self._service_headers({"Prefer": "resolution=merge-duplicates,return=representation"}),
            json=result_payload,
        )
        if res.status_code not in (200, 201):
            raise DatabaseError(self._extract_error(res, "Failed to save interview results."), 500)

        return {"status": "Results saved", "reportPath": report_path}

    def get_session_report(self, code: str, user: Dict[str, Any]) -> Dict[str, Any]:
        if user["role"] != "interviewer":
            raise AuthError("Candidates are not authorized to access interviewer analytics.", 403)
        s = self._get_session_row_by_code(code)
        if not s:
            raise DatabaseError("Session not found.", 404)
        if str(s["interviewer_id"]) != str(user["id"]):
            raise AuthError("You are not authorized to view another interviewer's report.", 403)

        result_row = self._get_result_row(s["id"])
        questions = self.list_questions(code, user)
        formatted = self._format_session(s, result_row, include_analytics=True)
        if formatted.get("report"):
            merged = {**formatted, **formatted["report"], "questions": questions}
            return merged
        return {**formatted, "questions": questions}

    # ── Storage (Private PDF Reports) ───────────────────────────────────────
    @staticmethod
    def _validate_pdf_bytes(pdf_bytes: bytes) -> None:
        if not pdf_bytes or not pdf_bytes.startswith(b"%PDF-"):
            raise DatabaseError("Generated file is not a valid PDF document.", 400)
        if len(pdf_bytes) > MAX_PDF_BYTES:
            raise DatabaseError("Report PDF exceeds maximum allowed size (10 MB).", 413)

    def upload_report_pdf(self, session_row: Dict[str, Any], user: Dict[str, Any], pdf_bytes: bytes) -> Dict[str, Any]:
        self._validate_pdf_bytes(pdf_bytes)
        ts = _utc_now().strftime("%Y%m%dT%H%M%SZ")
        file_path = f"{user['id']}/{session_row['session_code']}/TruthLens_Report_{session_row['session_code']}_{ts}.pdf"

        upload_res = self._http.post(
            f"{self.url}/storage/v1/object/{self.storage_bucket}/{file_path}",
            headers=self._service_headers({
                "Content-Type": "application/pdf",
                "x-upsert": "true",
            }),
            content=pdf_bytes,
        )
        if upload_res.status_code not in (200, 201):
            raise DatabaseError(
                self._extract_error(upload_res, "Failed to upload PDF report to Supabase Storage."),
                500,
            )

        meta_payload = {
            "session_id": session_row["id"],
            "file_path": file_path,
            "bucket_name": self.storage_bucket,
            "file_size_bytes": len(pdf_bytes),
            "generated_by": user["id"],
        }
        rep_res = self._http.post(
            f"{self.url}/rest/v1/interview_reports",
            headers=self._service_headers(),
            json=meta_payload,
        )
        if rep_res.status_code not in (200, 201):
            log.warning("Failed to insert interview_reports row: status=%s", rep_res.status_code)
        upd_res = self._http.patch(
            f"{self.url}/rest/v1/interview_results?session_id=eq.{session_row['id']}",
            headers=self._service_headers(),
            json={"report_path": file_path},
        )
        if upd_res.status_code not in (200, 204):
            log.warning("Failed to patch interview_results.report_path: status=%s", upd_res.status_code)
        return meta_payload

    def get_latest_report_path(self, code: str, user: Dict[str, Any]) -> Tuple[Dict[str, Any], Optional[str]]:
        if user["role"] != "interviewer":
            raise AuthError("Candidates cannot access private interview reports.", 403)
        s = self._get_session_row_by_code(code)
        if not s:
            raise DatabaseError("Session not found.", 404)
        if str(s["interviewer_id"]) != str(user["id"]):
            raise AuthError("You cannot access another interviewer's report.", 403)

        res = self._http.get(
            f"{self.url}/rest/v1/interview_reports?session_id=eq.{s['id']}&select=*&order=created_at.desc&limit=1",
            headers=self._service_headers(),
        )
        if res.status_code == 200 and res.json():
            return s, res.json()[0]["file_path"]
        result_row = self._get_result_row(s["id"])
        return s, result_row.get("report_path") if result_row else None

    def create_signed_report_url(self, file_path: str, expires_in: int = 300) -> str:
        res = self._http.post(
            f"{self.url}/storage/v1/object/sign/{self.storage_bucket}/{file_path}",
            headers=self._service_headers(),
            json={"expiresIn": expires_in},
        )
        if res.status_code != 200:
            raise DatabaseError(self._extract_error(res, "Failed to generate signed report URL."), 500)
        signed = res.json().get("signedURL") or res.json().get("signedUrl") or ""
        if signed.startswith("http"):
            return signed
        if signed.startswith("/"):
            return f"{self.url}/storage/v1{signed}" if not signed.startswith("/storage/v1") else f"{self.url}{signed}"
        return f"{self.url}/storage/v1/{signed.lstrip('/')}"

    def download_report_bytes(self, file_path: str) -> bytes:
        res = self._http.get(
            f"{self.url}/storage/v1/object/authenticated/{self.storage_bucket}/{file_path}",
            headers=self._service_headers(),
        )
        if res.status_code != 200:
            raise DatabaseError("Failed to retrieve report PDF from Supabase Storage.", 404)
        return res.content


# ============================================================================
# Local SQLite Dev/Test Adapter (ONLY active in non-production when Supabase
# credentials are unset; preserves exact relational schema & RLS semantics)
# ============================================================================
class LocalSQLiteAdapter:
    def __init__(self, db_path: str, reports_dir: str):
        self.db_path = db_path
        self.reports_dir = reports_dir
        os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
        os.makedirs(reports_dir, exist_ok=True)
        self._lock = threading.Lock()
        self._jwt_secret = os.environ.get("LOCAL_JWT_SECRET") or secrets.token_hex(32)
        self._revoked_tokens: set = set()
        self.session_ttl_hours = max(1, int(os.environ.get("SESSION_TTL_HOURS", "24")))
        self._init_schema()
        self._seed_demo_users()

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    def _init_schema(self) -> None:
        with self._lock, self._conn() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id TEXT PRIMARY KEY,
                    full_name TEXT NOT NULL,
                    email TEXT NOT NULL UNIQUE,
                    password_hash TEXT NOT NULL,
                    role TEXT NOT NULL CHECK (role IN ('interviewer', 'candidate')),
                    avatar TEXT NOT NULL,
                    company TEXT NOT NULL DEFAULT '',
                    face_registered INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS interview_sessions (
                    id TEXT PRIMARY KEY,
                    interviewer_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    candidate_id TEXT REFERENCES users(id) ON DELETE SET NULL,
                    interviewer_name TEXT NOT NULL,
                    candidate_name TEXT NOT NULL DEFAULT 'Pending',
                    position TEXT NOT NULL DEFAULT 'Senior Software Engineer',
                    session_code TEXT NOT NULL UNIQUE,
                    status TEXT NOT NULL DEFAULT 'active',
                    duration INTEGER NOT NULL DEFAULT 0,
                    dominant_emotion TEXT NOT NULL DEFAULT 'neutral',
                    started_at TEXT NOT NULL,
                    completed_at TEXT,
                    expires_at TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS interview_questions (
                    id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL REFERENCES interview_sessions(id) ON DELETE CASCADE,
                    question TEXT NOT NULL,
                    question_type TEXT NOT NULL DEFAULT 'behavioral',
                    candidate_answer TEXT NOT NULL DEFAULT '',
                    question_order INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS emotion_analytics (
                    id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL REFERENCES interview_sessions(id) ON DELETE CASCADE,
                    timestamp TEXT NOT NULL,
                    label TEXT NOT NULL,
                    emotion_label TEXT NOT NULL,
                    confidence_score REAL NOT NULL,
                    stress_score REAL NOT NULL,
                    confidence_metric REAL NOT NULL,
                    behavioral_index REAL NOT NULL,
                    emotion_distribution TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS interview_results (
                    id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL UNIQUE REFERENCES interview_sessions(id) ON DELETE CASCADE,
                    technical_score REAL NOT NULL DEFAULT 0,
                    communication_score REAL NOT NULL DEFAULT 0,
                    behavioral_score REAL NOT NULL DEFAULT 0,
                    avg_confidence REAL NOT NULL DEFAULT 0,
                    avg_stress REAL NOT NULL DEFAULT 0,
                    consistency_score REAL NOT NULL DEFAULT 0,
                    total_frames INTEGER NOT NULL DEFAULT 0,
                    dominant_emotion TEXT NOT NULL DEFAULT 'neutral',
                    emotion_summary TEXT NOT NULL DEFAULT '{}',
                    emotion_timeline TEXT NOT NULL DEFAULT '[]',
                    final_feedback TEXT NOT NULL DEFAULT '',
                    report_path TEXT,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS interview_reports (
                    id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL REFERENCES interview_sessions(id) ON DELETE CASCADE,
                    file_path TEXT NOT NULL,
                    bucket_name TEXT NOT NULL DEFAULT 'interview-reports',
                    file_size_bytes INTEGER NOT NULL DEFAULT 0,
                    generated_by TEXT REFERENCES users(id),
                    created_at TEXT NOT NULL
                );
                """
            )

    @staticmethod
    def _hash_password(password: str, salt: Optional[str] = None) -> str:
        s = salt or secrets.token_hex(16)
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), s.encode("utf-8"), 100_000)
        return f"{s}${dk.hex()}"

    @classmethod
    def _verify_password(cls, password: str, stored: str) -> bool:
        if "$" not in stored:
            return False
        s, _ = stored.split("$", 1)
        return hmac.compare_digest(cls._hash_password(password, s), stored)

    def _sign_token(self, user_row: Dict[str, Any]) -> str:
        header = base64.urlsafe_b64encode(json.dumps({"alg": "HS256", "typ": "JWT"}).encode()).rstrip(b"=").decode()
        payload_obj = {
            "sub": user_row["id"],
            "email": user_row["email"],
            "role": user_row["role"],
            "exp": int(time.time()) + 3600 * 12,
            "jti": secrets.token_hex(8),
        }
        payload = base64.urlsafe_b64encode(json.dumps(payload_obj).encode()).rstrip(b"=").decode()
        sig = hmac.new(self._jwt_secret.encode(), f"{header}.{payload}".encode(), hashlib.sha256).digest()
        sig_b64 = base64.urlsafe_b64encode(sig).rstrip(b"=").decode()
        return f"{header}.{payload}.{sig_b64}"

    def _decode_token(self, token: str) -> Dict[str, Any]:
        if token in self._revoked_tokens:
            raise AuthError("Token has been revoked.", 401)
        parts = token.split(".")
        if len(parts) != 3:
            raise AuthError("Invalid token format.", 401)
        header, payload, sig_b64 = parts
        expected = hmac.new(self._jwt_secret.encode(), f"{header}.{payload}".encode(), hashlib.sha256).digest()
        expected_b64 = base64.urlsafe_b64encode(expected).rstrip(b"=").decode()
        if not hmac.compare_digest(sig_b64, expected_b64):
            raise AuthError("Invalid token signature.", 401)
        padded = payload + "=" * (-len(payload) % 4)
        claims = json.loads(base64.urlsafe_b64decode(padded))
        if claims.get("exp", 0) < time.time():
            raise AuthError("Token expired.", 401)
        return claims

    def _seed_demo_users(self) -> None:
        demos = [
            ("00000000-0000-4000-8000-000000000001", "Alex Johnson", "alex@interviewer.com", "demo123", "interviewer", "Enterprise Corp"),
            ("00000000-0000-4000-8000-000000000002", "Sam Williams", "sam@candidate.com", "demo123", "candidate", ""),
        ]
        with self._lock, self._conn() as conn:
            for uid, name, email, pwd, role, company in demos:
                exists = conn.execute("SELECT id FROM users WHERE LOWER(email)=?", (email,)).fetchone()
                if not exists:
                    conn.execute(
                        "INSERT INTO users (id, full_name, email, password_hash, role, avatar, company, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                        (uid, name, email, self._hash_password(pwd), role, _initials(name), company, _utc_iso()),
                    )

    @staticmethod
    def _format_user(row: sqlite3.Row) -> Dict[str, Any]:
        return {
            "id": row["id"],
            "name": row["full_name"],
            "email": row["email"],
            "role": row["role"],
            "avatar": row["avatar"],
            "company": row["company"],
            "createdAt": row["created_at"],
            "faceRegistered": bool(row["face_registered"]),
        }

    def health_check(self) -> Dict[str, Any]:
        try:
            with self._conn() as conn:
                conn.execute("SELECT 1").fetchone()
            return {"connected": True, "mode": "local_sqlite_dev"}
        except Exception as exc:
            return {"connected": False, "mode": "local_sqlite_dev", "error": str(exc)}

    def signup_user(self, name: str, email: str, password: str, role: str, company: str = "", face_registered: bool = False) -> Dict[str, Any]:
        clean_role = _normalize_role(role)
        clean_email = (email or "").strip().lower()
        clean_name = (name or "").strip()
        if not clean_name:
            raise DatabaseError("Full name is required.", 400)
        if not clean_email or "@" not in clean_email:
            raise DatabaseError("Valid email address is required.", 400)
        if not password or len(password) < 6:
            raise DatabaseError("Password must be at least 6 characters.", 400)

        uid = str(uuid.uuid4())
        now = _utc_iso()
        with self._lock, self._conn() as conn:
            if conn.execute("SELECT id FROM users WHERE LOWER(email)=?", (clean_email,)).fetchone():
                raise DatabaseError("An account with this email already exists.", 409)
            conn.execute(
                "INSERT INTO users (id, full_name, email, password_hash, role, avatar, company, face_registered, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (uid, clean_name, clean_email, self._hash_password(password), clean_role, _initials(clean_name), (company or "").strip(), int(face_registered), now),
            )
            row = conn.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
        profile = self._format_user(row)
        profile["token"] = self._sign_token(profile)
        profile["refreshToken"] = profile["token"]
        return profile

    def login_user(self, email: str, password: str) -> Dict[str, Any]:
        clean_email = (email or "").strip().lower()
        with self._lock, self._conn() as conn:
            row = conn.execute("SELECT * FROM users WHERE LOWER(email)=?", (clean_email,)).fetchone()
        if not row or not self._verify_password(password, row["password_hash"]):
            raise AuthError("Invalid email or password. Please try again.", 401)
        profile = self._format_user(row)
        profile["token"] = self._sign_token(profile)
        profile["refreshToken"] = profile["token"]
        return profile

    def refresh_session(self, refresh_token: str) -> Dict[str, Any]:
        user = self.verify_access_token(refresh_token)
        user["token"] = self._sign_token(user)
        user["refreshToken"] = user["token"]
        return user

    def verify_access_token(self, token: str) -> Dict[str, Any]:
        if not token:
            raise AuthError("Authentication token is required.", 401)
        claims = self._decode_token(token)
        with self._lock, self._conn() as conn:
            row = conn.execute("SELECT * FROM users WHERE id=?", (claims["sub"],)).fetchone()
        if not row:
            raise AuthError("User account no longer exists.", 401)
        return self._format_user(row)

    def logout_user(self, token: str) -> None:
        if token:
            self._revoked_tokens.add(token)

    def _format_session(self, s: sqlite3.Row, result_row: Optional[sqlite3.Row], include_analytics: bool) -> Dict[str, Any]:
        scores = None
        report_blob = None
        if include_analytics and result_row:
            scores = {
                "confidence": float(result_row["avg_confidence"]),
                "stress": float(result_row["avg_stress"]),
                "truth": float(result_row["behavioral_score"]),
                "consistency": float(result_row["consistency_score"]),
                "technicalScore": float(result_row["technical_score"]),
                "communicationScore": float(result_row["communication_score"]),
            }
            report_blob = {
                "sessionCode": s["session_code"],
                "createdAt": s["created_at"],
                "duration": s["duration"],
                "candidateName": s["candidate_name"],
                "interviewerName": s["interviewer_name"],
                "position": s["position"],
                "technicalScore": float(result_row["technical_score"]),
                "communicationScore": float(result_row["communication_score"]),
                "finalFeedback": result_row["final_feedback"],
                "reportPath": result_row["report_path"],
                "aggregateStats": {
                    "totalFrames": int(result_row["total_frames"]),
                    "dominantEmotion": result_row["dominant_emotion"],
                    "avgConfidence": float(result_row["avg_confidence"]),
                    "avgStress": float(result_row["avg_stress"]),
                    "avgTruth": float(result_row["behavioral_score"]),
                    "consistencyScore": float(result_row["consistency_score"]),
                    "emotionCounts": json.loads(result_row["emotion_summary"] or "{}"),
                },
                "emotionHistory": json.loads(result_row["emotion_timeline"] or "[]"),
            }
        return {
            "id": s["id"],
            "sessionCode": s["session_code"],
            "sessionId": s["id"],
            "interviewerId": s["interviewer_id"],
            "candidateId": s["candidate_id"],
            "createdAt": s["created_at"],
            "startedAt": s["started_at"],
            "completedAt": s["completed_at"],
            "expiresAt": s["expires_at"],
            "status": s["status"],
            "candidate": s["candidate_name"],
            "position": s["position"],
            "interviewer": s["interviewer_name"],
            "duration": int(s["duration"]),
            "dominantEmotion": s["dominant_emotion"] if include_analytics else None,
            "scores": scores if include_analytics else None,
            "report": report_blob if include_analytics else None,
            "reportPath": result_row["report_path"] if (include_analytics and result_row) else None,
        }

    def create_session(self, interviewer_user: Dict[str, Any], position: str = "Senior Software Engineer") -> Dict[str, Any]:
        if interviewer_user["role"] != "interviewer":
            raise AuthError("Only interviewers can create interview sessions.", 403)
        sid = str(uuid.uuid4())
        now = _utc_now()
        exp = now + timedelta(hours=self.session_ttl_hours)
        with self._lock, self._conn() as conn:
            code = ""
            for _ in range(12):
                cand = "".join(secrets.choice(SESSION_CODE_ALPHABET) for _ in range(6))
                if not conn.execute("SELECT id FROM interview_sessions WHERE session_code=?", (cand,)).fetchone():
                    code = cand
                    break
            if not code:
                raise DatabaseError("Unable to generate unique code.", 500)
            conn.execute(
                """INSERT INTO interview_sessions
                   (id, interviewer_id, interviewer_name, candidate_name, position, session_code, status, started_at, expires_at, created_at)
                   VALUES (?, ?, ?, 'Pending', ?, ?, 'active', ?, ?, ?)""",
                (sid, interviewer_user["id"], interviewer_user["name"], (position or "Senior Software Engineer").strip()[:120], code, now.isoformat(), exp.isoformat(), now.isoformat()),
            )
            for idx, (q_text, q_type) in enumerate(DEFAULT_QUESTIONS):
                conn.execute(
                    "INSERT INTO interview_questions (id, session_id, question, question_type, question_order, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                    (str(uuid.uuid4()), sid, q_text, q_type, idx, now.isoformat()),
                )
            s = conn.execute("SELECT * FROM interview_sessions WHERE id=?", (sid,)).fetchone()
        return self._format_session(s, None, True)

    def list_sessions_for_user(self, user: Dict[str, Any]) -> List[Dict[str, Any]]:
        include_analytics = user["role"] == "interviewer"
        with self._lock, self._conn() as conn:
            col = "interviewer_id" if include_analytics else "candidate_id"
            rows = conn.execute(f"SELECT * FROM interview_sessions WHERE {col}=? ORDER BY created_at DESC LIMIT 100", (user["id"],)).fetchall()
            out = []
            for s in rows:
                res_row = conn.execute("SELECT * FROM interview_results WHERE session_id=?", (s["id"],)).fetchone() if include_analytics else None
                out.append(self._format_session(s, res_row, include_analytics))
            return out

    def get_session_for_user(self, code: str, user: Dict[str, Any]) -> Dict[str, Any]:
        clean = (code or "").strip().upper()
        with self._lock, self._conn() as conn:
            s = conn.execute("SELECT * FROM interview_sessions WHERE session_code=?", (clean,)).fetchone()
            if not s:
                raise DatabaseError("Session not found.", 404)
            is_owner = s["interviewer_id"] == user["id"]
            is_cand = s["candidate_id"] == user["id"]
            if not (is_owner or is_cand):
                raise AuthError("You are not authorized to access this interview session.", 403)
            res_row = conn.execute("SELECT * FROM interview_results WHERE session_id=?", (s["id"],)).fetchone() if is_owner else None
            return self._format_session(s, res_row, is_owner)

    def validate_and_join_session(self, code: str, user: Dict[str, Any], display_name: Optional[str] = None) -> Dict[str, Any]:
        clean = (code or "").strip().upper()
        with self._lock, self._conn() as conn:
            s = conn.execute("SELECT * FROM interview_sessions WHERE session_code=?", (clean,)).fetchone()
            if not s:
                raise DatabaseError("Invalid interview code.", 404)
            exp = _parse_iso(s["expires_at"])
            if exp and exp < _utc_now() and s["status"] != "completed":
                conn.execute("UPDATE interview_sessions SET status='expired' WHERE id=?", (s["id"],))
                raise DatabaseError("This interview session code has expired.", 410)
            if s["status"] == "expired":
                raise DatabaseError("This interview session code has expired.", 410)
            if s["status"] == "completed":
                if not (user["role"] == "interviewer" and s["interviewer_id"] == user["id"]):
                    raise DatabaseError("This interview session has already completed.", 410)
            if user["role"] == "interviewer":
                if s["interviewer_id"] != user["id"]:
                    raise AuthError("You cannot join another interviewer's private session.", 403)
                return self._format_session(s, None, True)
            if s["candidate_id"] and s["candidate_id"] != user["id"]:
                raise AuthError("This session code is already claimed by another candidate.", 403)
            cname = (display_name or user["name"] or "Candidate").strip()[:100]
            conn.execute("UPDATE interview_sessions SET candidate_id=?, candidate_name=?, status='active' WHERE id=?", (user["id"], cname, s["id"]))
            s = conn.execute("SELECT * FROM interview_sessions WHERE id=?", (s["id"],)).fetchone()
            return self._format_session(s, None, False)

    def authorize_ws_participant(self, code: str, user: Dict[str, Any], role: str, name: str) -> Dict[str, Any]:
        if user["role"] != role:
            raise AuthError("WebSocket role mismatch against authenticated account.", 403)
        return self.validate_and_join_session(code, user, display_name=name)

    def list_questions(self, code: str, user: Dict[str, Any]) -> List[Dict[str, Any]]:
        session = self.get_session_for_user(code, user)
        with self._lock, self._conn() as conn:
            rows = conn.execute("SELECT * FROM interview_questions WHERE session_id=? ORDER BY question_order ASC", (session["id"],)).fetchall()
        return [dict(r) for r in rows]

    def add_question(self, code: str, user: Dict[str, Any], question: str, question_type: str = "behavioral") -> Dict[str, Any]:
        if user["role"] != "interviewer":
            raise AuthError("Only the interviewer can add questions.", 403)
        session = self.get_session_for_user(code, user)
        q_type = question_type if question_type in ("behavioral", "technical", "system_design", "custom") else "custom"
        qid = str(uuid.uuid4())
        with self._lock, self._conn() as conn:
            cnt = conn.execute("SELECT COUNT(*) FROM interview_questions WHERE session_id=?", (session["id"],)).fetchone()[0]
            conn.execute(
                "INSERT INTO interview_questions (id, session_id, question, question_type, question_order, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (qid, session["id"], question.strip()[:500], q_type, cnt, _utc_iso()),
            )
            row = conn.execute("SELECT * FROM interview_questions WHERE id=?", (qid,)).fetchone()
        return dict(row)

    def update_question_answer(self, code: str, question_id: str, user: Dict[str, Any], answer: str) -> Dict[str, Any]:
        session = self.get_session_for_user(code, user)
        with self._lock, self._conn() as conn:
            conn.execute(
                "UPDATE interview_questions SET candidate_answer=? WHERE id=? AND session_id=?",
                ((answer or "").strip()[:4000], question_id, session["id"]),
            )
            row = conn.execute("SELECT * FROM interview_questions WHERE id=? AND session_id=?", (question_id, session["id"])).fetchone()
        if not row:
            raise DatabaseError("Question not found for this session.", 404)
        return dict(row)

    def record_emotion_point(self, code: str, user: Dict[str, Any], emotion_label: str, confidence_score: float, stress_score: float, confidence_metric: float, behavioral_index: float, emotion_distribution: Dict[str, float]) -> None:
        if user["role"] != "interviewer":
            return
        clean = (code or "").strip().upper()
        now = _utc_now()
        with self._lock, self._conn() as conn:
            s = conn.execute("SELECT id, interviewer_id FROM interview_sessions WHERE session_code=?", (clean,)).fetchone()
            if not s or s["interviewer_id"] != user["id"]:
                return
            conn.execute(
                """INSERT INTO emotion_analytics
                   (id, session_id, timestamp, label, emotion_label, confidence_score, stress_score, confidence_metric, behavioral_index, emotion_distribution)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (str(uuid.uuid4()), s["id"], now.isoformat(), now.strftime("%M:%S"), emotion_label, float(confidence_score), float(stress_score), float(confidence_metric), float(behavioral_index), json.dumps(emotion_distribution)),
            )

    def save_session_results(self, code: str, user: Dict[str, Any], results: Dict[str, Any], pdf_bytes: Optional[bytes] = None) -> Dict[str, Any]:
        if user["role"] != "interviewer":
            raise AuthError("Only the session interviewer can save results and reports.", 403)
        clean = (code or "").strip().upper()
        agg = results.get("aggregateStats") or {}
        history = results.get("emotionHistory") or []
        duration = max(0, int(results.get("duration") or 0))
        dominant = str(agg.get("dominantEmotion") or "neutral")
        now_iso = _utc_iso()

        with self._lock, self._conn() as conn:
            s = conn.execute("SELECT * FROM interview_sessions WHERE session_code=?", (clean,)).fetchone()
            if not s:
                raise DatabaseError("Session not found.", 404)
            if s["interviewer_id"] != user["id"]:
                raise AuthError("You cannot modify another interviewer's session.", 403)
            cand_name = (results.get("candidateName") or s["candidate_name"] or "Pending").strip()
            conn.execute(
                "UPDATE interview_sessions SET status='completed', duration=?, dominant_emotion=?, candidate_name=?, completed_at=? WHERE id=?",
                (duration, dominant, cand_name, now_iso, s["id"]),
            )
            has_ea = conn.execute("SELECT 1 FROM emotion_analytics WHERE session_id=? LIMIT 1", (s["id"],)).fetchone()
            if not has_ea and history:
                for item in history[-300:]:
                    emo = str(item.get("emotion") or "neutral").lower()
                    conn.execute(
                        """INSERT INTO emotion_analytics
                           (id, session_id, timestamp, label, emotion_label, confidence_score, stress_score, confidence_metric, behavioral_index, emotion_distribution)
                           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, '{}')""",
                        (str(uuid.uuid4()), s["id"], now_iso, str(item.get("label") or ""), emo, float(item.get("confidence", 50)) / 100.0, float(item.get("stress", 25)) / 100.0, float(item.get("confidence", 50)) / 100.0, float(item.get("truth", 50)) / 100.0),
                    )
            s_dict = dict(s)

        report_path = None
        if pdf_bytes:
            meta = self.upload_report_pdf(s_dict, user, pdf_bytes)
            report_path = meta["file_path"]

        with self._lock, self._conn() as conn:
            conn.execute(
                """INSERT INTO interview_results
                   (id, session_id, technical_score, communication_score, behavioral_score, avg_confidence, avg_stress, consistency_score, total_frames, dominant_emotion, emotion_summary, emotion_timeline, final_feedback, report_path, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(session_id) DO UPDATE SET
                     technical_score=excluded.technical_score,
                     communication_score=excluded.communication_score,
                     behavioral_score=excluded.behavioral_score,
                     avg_confidence=excluded.avg_confidence,
                     avg_stress=excluded.avg_stress,
                     consistency_score=excluded.consistency_score,
                     total_frames=excluded.total_frames,
                     dominant_emotion=excluded.dominant_emotion,
                     emotion_summary=excluded.emotion_summary,
                     emotion_timeline=excluded.emotion_timeline,
                     final_feedback=excluded.final_feedback,
                     report_path=COALESCE(excluded.report_path, interview_results.report_path)""",
                (
                    str(uuid.uuid4()),
                    s_dict["id"],
                    float(results.get("technicalScore") or 0.0),
                    float(results.get("communicationScore") or 0.0),
                    float(agg.get("avgTruth") or 0.0),
                    float(agg.get("avgConfidence") or 0.0),
                    float(agg.get("avgStress") or 0.0),
                    float(agg.get("consistencyScore") or 0.0),
                    int(agg.get("totalFrames") or 0),
                    dominant,
                    json.dumps(agg.get("emotionCounts") or {}),
                    json.dumps(history[-200:]),
                    str(results.get("finalFeedback") or ""),
                    report_path,
                    now_iso,
                ),
            )
        return {"status": "Results saved", "reportPath": report_path}

    def get_session_report(self, code: str, user: Dict[str, Any]) -> Dict[str, Any]:
        if user["role"] != "interviewer":
            raise AuthError("Candidates are not authorized to access interviewer analytics.", 403)
        session = self.get_session_for_user(code, user)
        questions = self.list_questions(code, user)
        if session.get("report"):
            return {**session, **session["report"], "questions": questions}
        return {**session, "questions": questions}

    def upload_report_pdf(self, session_row: Dict[str, Any], user: Dict[str, Any], pdf_bytes: bytes) -> Dict[str, Any]:
        SupabaseAdapter._validate_pdf_bytes(pdf_bytes)
        ts = _utc_now().strftime("%Y%m%dT%H%M%SZ")
        rel_path = f"{user['id']}/{session_row['session_code']}/TruthLens_Report_{session_row['session_code']}_{ts}.pdf"
        abs_path = os.path.join(self.reports_dir, rel_path)
        os.makedirs(os.path.dirname(abs_path), exist_ok=True)
        with open(abs_path, "wb") as f:
            f.write(pdf_bytes)
        with self._lock, self._conn() as conn:
            conn.execute(
                "INSERT INTO interview_reports (id, session_id, file_path, bucket_name, file_size_bytes, generated_by, created_at) VALUES (?, ?, ?, 'interview-reports', ?, ?, ?)",
                (str(uuid.uuid4()), session_row["id"], rel_path, len(pdf_bytes), user["id"], _utc_iso()),
            )
            conn.execute("UPDATE interview_results SET report_path=? WHERE session_id=?", (rel_path, session_row["id"]))
        return {"session_id": session_row["id"], "file_path": rel_path, "bucket_name": "interview-reports", "file_size_bytes": len(pdf_bytes)}

    def get_latest_report_path(self, code: str, user: Dict[str, Any]) -> Tuple[Dict[str, Any], Optional[str]]:
        if user["role"] != "interviewer":
            raise AuthError("Candidates cannot access private interview reports.", 403)
        clean = (code or "").strip().upper()
        with self._lock, self._conn() as conn:
            s = conn.execute("SELECT * FROM interview_sessions WHERE session_code=?", (clean,)).fetchone()
            if not s:
                raise DatabaseError("Session not found.", 404)
            if s["interviewer_id"] != user["id"]:
                raise AuthError("You cannot access another interviewer's report.", 403)
            r = conn.execute("SELECT file_path FROM interview_reports WHERE session_id=? ORDER BY created_at DESC LIMIT 1", (s["id"],)).fetchone()
            return dict(s), (r["file_path"] if r else None)

    def create_signed_report_url(self, file_path: str, expires_in: int = 300) -> str:
        return f"/api/sessions/{file_path.split('/')[1]}/report/pdf"

    def download_report_bytes(self, file_path: str) -> bytes:
        abs_path = os.path.join(self.reports_dir, file_path)
        if not os.path.exists(abs_path):
            raise DatabaseError("Report PDF file not found.", 404)
        with open(abs_path, "rb") as f:
            return f.read()


# ============================================================================
# Unconfigured Production Guard
# ============================================================================
class UnconfiguredAdapter:
    def health_check(self) -> Dict[str, Any]:
        return {
            "connected": False,
            "mode": "unconfigured",
            "error": "Set SUPABASE_URL, SUPABASE_ANON_KEY, and SUPABASE_SERVICE_ROLE_KEY.",
        }

    def __getattr__(self, name: str):
        def _fail(*args, **kwargs):
            raise DatabaseError(
                "Database is not configured. Set SUPABASE_URL, SUPABASE_ANON_KEY, and SUPABASE_SERVICE_ROLE_KEY.",
                503,
            )
        return _fail


# ============================================================================
# Singleton Backend Selector
# ============================================================================
_adapter_lock = threading.Lock()
_adapter = None


def _build_adapter():
    mode = os.environ.get("TRUTHLENS_STORAGE_MODE", "auto").strip().lower()
    env = os.environ.get("ENVIRONMENT", "development").strip().lower()
    sb_url = os.environ.get("SUPABASE_URL", "").strip()
    sb_anon = os.environ.get("SUPABASE_ANON_KEY", "").strip()
    sb_service = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    bucket = os.environ.get("SUPABASE_STORAGE_BUCKET", "interview-reports").strip() or "interview-reports"

    if mode == "local":
        root = os.path.dirname(os.path.abspath(__file__))
        db_path = os.environ.get("TRUTHLENS_SQLITE_PATH", os.path.join(root, "data", "local_truthlens.db"))
        reports_dir = os.environ.get("TRUTHLENS_LOCAL_REPORTS_DIR", os.path.join(root, "reports"))
        log.info("Database adapter initialized in explicit LOCAL SQLite mode (%s)", db_path)
        return LocalSQLiteAdapter(db_path=db_path, reports_dir=reports_dir)

    if sb_url and sb_service:
        log.info("Database adapter initialized in SUPABASE PostgreSQL + Auth + Storage mode")
        return SupabaseAdapter(url=sb_url, anon_key=sb_anon, service_role_key=sb_service, storage_bucket=bucket)

    if mode == "supabase" or env == "production":
        log.error("Supabase credentials missing while ENVIRONMENT=%s / mode=%s", env, mode)
        return UnconfiguredAdapter()

    root = os.path.dirname(os.path.abspath(__file__))
    db_path = os.environ.get("TRUTHLENS_SQLITE_PATH", os.path.join(root, "data", "local_truthlens.db"))
    reports_dir = os.environ.get("TRUTHLENS_LOCAL_REPORTS_DIR", os.path.join(root, "reports"))
    log.warning("Supabase env vars not set; using local SQLite dev adapter (%s)", db_path)
    return LocalSQLiteAdapter(db_path=db_path, reports_dir=reports_dir)


def get_db():
    global _adapter
    if _adapter is None:
        with _adapter_lock:
            if _adapter is None:
                _adapter = _build_adapter()
    return _adapter


def reset_db_adapter() -> None:
    """Used in tests to re-initialize adapter after env changes."""
    global _adapter
    with _adapter_lock:
        _adapter = None
    with _token_cache_lock:
        _token_cache.clear()


def init_db() -> Dict[str, Any]:
    return get_db().health_check()
