-- ============================================================================
-- TruthLens — Migration 001: Initial PostgreSQL Schema for Supabase
-- Safe, idempotent migration (non-destructive).
-- Execute in Supabase SQL Editor or via psql.
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- ----------------------------------------------------------------------------
-- Helper trigger function for updated_at timestamps
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.set_updated_at()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$;

-- ----------------------------------------------------------------------------
-- 1. USERS (linked 1:1 with Supabase auth.users)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.users (
    id              UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
    full_name       TEXT NOT NULL,
    email           TEXT NOT NULL UNIQUE,
    role            TEXT NOT NULL CHECK (role IN ('interviewer', 'candidate')),
    avatar          TEXT NOT NULL DEFAULT 'TL',
    company         TEXT NOT NULL DEFAULT '',
    face_registered BOOLEAN NOT NULL DEFAULT FALSE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_users_email ON public.users (LOWER(email));
CREATE INDEX IF NOT EXISTS idx_users_role  ON public.users (role);

DROP TRIGGER IF EXISTS trg_users_updated_at ON public.users;
CREATE TRIGGER trg_users_updated_at
    BEFORE UPDATE ON public.users
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- Automatically sync new Supabase Auth signups into public.users
CREATE OR REPLACE FUNCTION public.handle_new_auth_user()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
    v_name    TEXT;
    v_role    TEXT;
    v_company TEXT;
    v_avatar  TEXT;
BEGIN
    v_name := COALESCE(NULLIF(TRIM(NEW.raw_user_meta_data->>'full_name'), ''), split_part(NEW.email, '@', 1));
    v_role := LOWER(COALESCE(NULLIF(TRIM(NEW.raw_user_meta_data->>'role'), ''), 'candidate'));
    IF v_role NOT IN ('interviewer', 'candidate') THEN
        v_role := 'candidate';
    END IF;
    v_company := COALESCE(NEW.raw_user_meta_data->>'company', '');
    v_avatar := UPPER(LEFT(REGEXP_REPLACE(v_name, '\s+', '', 'g'), 2));
    IF LENGTH(v_avatar) = 0 THEN
        v_avatar := 'TL';
    END IF;

    INSERT INTO public.users (id, full_name, email, role, avatar, company)
    VALUES (NEW.id, v_name, LOWER(NEW.email), v_role, v_avatar, v_company)
    ON CONFLICT (id) DO UPDATE
        SET full_name = EXCLUDED.full_name,
            email     = EXCLUDED.email,
            company   = COALESCE(NULLIF(EXCLUDED.company, ''), public.users.company);

    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS on_auth_user_created ON auth.users;
CREATE TRIGGER on_auth_user_created
    AFTER INSERT ON auth.users
    FOR EACH ROW EXECUTE FUNCTION public.handle_new_auth_user();

-- ----------------------------------------------------------------------------
-- 2. INTERVIEW_SESSIONS
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.interview_sessions (
    id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    interviewer_id   UUID NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
    candidate_id     UUID REFERENCES public.users(id) ON DELETE SET NULL,
    interviewer_name TEXT NOT NULL DEFAULT 'Interviewer',
    candidate_name   TEXT NOT NULL DEFAULT 'Pending',
    position         TEXT NOT NULL DEFAULT 'Senior Software Engineer',
    session_code     TEXT NOT NULL UNIQUE,
    status           TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('scheduled', 'active', 'completed', 'expired')),
    duration         INTEGER NOT NULL DEFAULT 0 CHECK (duration >= 0),
    dominant_emotion TEXT NOT NULL DEFAULT 'neutral',
    started_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at     TIMESTAMPTZ,
    expires_at       TIMESTAMPTZ NOT NULL DEFAULT (NOW() + INTERVAL '24 hours'),
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_sessions_code           ON public.interview_sessions (UPPER(session_code));
CREATE INDEX IF NOT EXISTS idx_sessions_interviewer_id ON public.interview_sessions (interviewer_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_sessions_candidate_id   ON public.interview_sessions (candidate_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_sessions_status         ON public.interview_sessions (status);

DROP TRIGGER IF EXISTS trg_sessions_updated_at ON public.interview_sessions;
CREATE TRIGGER trg_sessions_updated_at
    BEFORE UPDATE ON public.interview_sessions
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- ----------------------------------------------------------------------------
-- 3. INTERVIEW_QUESTIONS
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.interview_questions (
    id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id       UUID NOT NULL REFERENCES public.interview_sessions(id) ON DELETE CASCADE,
    question         TEXT NOT NULL,
    question_type    TEXT NOT NULL DEFAULT 'behavioral' CHECK (question_type IN ('behavioral', 'technical', 'system_design', 'custom')),
    candidate_answer TEXT NOT NULL DEFAULT '',
    question_order   INTEGER NOT NULL DEFAULT 0,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_questions_session_order ON public.interview_questions (session_id, question_order);

-- ----------------------------------------------------------------------------
-- 4. EMOTION_ANALYTICS (Timeline of facial-expression predictions)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.emotion_analytics (
    id                 UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id         UUID NOT NULL REFERENCES public.interview_sessions(id) ON DELETE CASCADE,
    timestamp          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    label              TEXT NOT NULL DEFAULT '',
    emotion_label      TEXT NOT NULL CHECK (emotion_label IN ('angry', 'disgust', 'fear', 'happy', 'neutral', 'sad', 'surprise')),
    confidence_score   DOUBLE PRECISION NOT NULL CHECK (confidence_score >= 0.0 AND confidence_score <= 1.0),
    stress_score       DOUBLE PRECISION NOT NULL DEFAULT 0.0 CHECK (stress_score >= 0.0 AND stress_score <= 1.0),
    confidence_metric  DOUBLE PRECISION NOT NULL DEFAULT 0.0 CHECK (confidence_metric >= 0.0 AND confidence_metric <= 1.0),
    behavioral_index   DOUBLE PRECISION NOT NULL DEFAULT 0.0 CHECK (behavioral_index >= 0.0 AND behavioral_index <= 1.0),
    emotion_distribution JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE INDEX IF NOT EXISTS idx_emotion_session_ts ON public.emotion_analytics (session_id, timestamp ASC);

-- ----------------------------------------------------------------------------
-- 5. INTERVIEW_RESULTS (Aggregated scores, summary, feedback, latest report)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.interview_results (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id          UUID NOT NULL UNIQUE REFERENCES public.interview_sessions(id) ON DELETE CASCADE,
    technical_score     DOUBLE PRECISION NOT NULL DEFAULT 0.0 CHECK (technical_score >= 0.0 AND technical_score <= 100.0),
    communication_score DOUBLE PRECISION NOT NULL DEFAULT 0.0 CHECK (communication_score >= 0.0 AND communication_score <= 100.0),
    behavioral_score    DOUBLE PRECISION NOT NULL DEFAULT 0.0 CHECK (behavioral_score >= 0.0 AND behavioral_score <= 1.0),
    avg_confidence      DOUBLE PRECISION NOT NULL DEFAULT 0.0 CHECK (avg_confidence >= 0.0 AND avg_confidence <= 1.0),
    avg_stress          DOUBLE PRECISION NOT NULL DEFAULT 0.0 CHECK (avg_stress >= 0.0 AND avg_stress <= 1.0),
    consistency_score   DOUBLE PRECISION NOT NULL DEFAULT 0.0 CHECK (consistency_score >= 0.0 AND consistency_score <= 1.0),
    total_frames        INTEGER NOT NULL DEFAULT 0 CHECK (total_frames >= 0),
    dominant_emotion    TEXT NOT NULL DEFAULT 'neutral',
    emotion_summary     JSONB NOT NULL DEFAULT '{}'::jsonb,
    emotion_timeline    JSONB NOT NULL DEFAULT '[]'::jsonb,
    final_feedback      TEXT NOT NULL DEFAULT '',
    report_path         TEXT,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_results_session_id ON public.interview_results (session_id);

DROP TRIGGER IF EXISTS trg_results_updated_at ON public.interview_results;
CREATE TRIGGER trg_results_updated_at
    BEFORE UPDATE ON public.interview_results
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- ----------------------------------------------------------------------------
-- 6. INTERVIEW_REPORTS (Metadata for PDF files in private Supabase Storage)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.interview_reports (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id      UUID NOT NULL REFERENCES public.interview_sessions(id) ON DELETE CASCADE,
    file_path       TEXT NOT NULL,
    bucket_name     TEXT NOT NULL DEFAULT 'interview-reports',
    file_size_bytes BIGINT NOT NULL DEFAULT 0 CHECK (file_size_bytes >= 0),
    generated_by    UUID REFERENCES public.users(id) ON DELETE SET NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_reports_session_created ON public.interview_reports (session_id, created_at DESC);
