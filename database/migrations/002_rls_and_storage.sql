-- ============================================================================
-- TruthLens — Migration 002: Row Level Security (RLS) & Storage Policies
-- Safe, idempotent migration (non-destructive).
-- Execute AFTER 001_initial_schema.sql in Supabase SQL Editor.
-- ============================================================================

-- ----------------------------------------------------------------------------
-- Security-definer helpers to avoid RLS recursion across tables
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.is_session_interviewer(p_session_id UUID)
RETURNS BOOLEAN
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public
AS $$
    SELECT EXISTS (
        SELECT 1
        FROM public.interview_sessions s
        WHERE s.id = p_session_id
          AND s.interviewer_id = auth.uid()
    );
$$;

CREATE OR REPLACE FUNCTION public.is_session_participant(p_session_id UUID)
RETURNS BOOLEAN
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public
AS $$
    SELECT EXISTS (
        SELECT 1
        FROM public.interview_sessions s
        WHERE s.id = p_session_id
          AND (s.interviewer_id = auth.uid() OR s.candidate_id = auth.uid())
    );
$$;

-- ----------------------------------------------------------------------------
-- Enable RLS on all tables
-- ----------------------------------------------------------------------------
ALTER TABLE public.users              ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.interview_sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.interview_questions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.emotion_analytics  ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.interview_results  ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.interview_reports  ENABLE ROW LEVEL SECURITY;

-- ----------------------------------------------------------------------------
-- 1. USERS policies
-- ----------------------------------------------------------------------------
DROP POLICY IF EXISTS "users_select_own" ON public.users;
CREATE POLICY "users_select_own"
    ON public.users FOR SELECT
    TO authenticated
    USING (auth.uid() = id);

DROP POLICY IF EXISTS "users_update_own_profile" ON public.users;
CREATE POLICY "users_update_own_profile"
    ON public.users FOR UPDATE
    TO authenticated
    USING (auth.uid() = id)
    WITH CHECK (
        auth.uid() = id
        AND role = (SELECT u.role FROM public.users u WHERE u.id = auth.uid())
    );

-- ----------------------------------------------------------------------------
-- 2. INTERVIEW_SESSIONS policies
--    - Interviewers can only view/manage their OWN sessions.
--    - Candidates can only view sessions they are assigned to.
-- ----------------------------------------------------------------------------
DROP POLICY IF EXISTS "sessions_interviewer_select" ON public.interview_sessions;
CREATE POLICY "sessions_interviewer_select"
    ON public.interview_sessions FOR SELECT
    TO authenticated
    USING (interviewer_id = auth.uid() OR candidate_id = auth.uid());

DROP POLICY IF EXISTS "sessions_interviewer_insert" ON public.interview_sessions;
CREATE POLICY "sessions_interviewer_insert"
    ON public.interview_sessions FOR INSERT
    TO authenticated
    WITH CHECK (
        interviewer_id = auth.uid()
        AND EXISTS (
            SELECT 1 FROM public.users u
            WHERE u.id = auth.uid() AND u.role = 'interviewer'
        )
    );

DROP POLICY IF EXISTS "sessions_interviewer_update" ON public.interview_sessions;
CREATE POLICY "sessions_interviewer_update"
    ON public.interview_sessions FOR UPDATE
    TO authenticated
    USING (interviewer_id = auth.uid())
    WITH CHECK (interviewer_id = auth.uid());

DROP POLICY IF EXISTS "sessions_interviewer_delete" ON public.interview_sessions;
CREATE POLICY "sessions_interviewer_delete"
    ON public.interview_sessions FOR DELETE
    TO authenticated
    USING (interviewer_id = auth.uid());

-- ----------------------------------------------------------------------------
-- 3. INTERVIEW_QUESTIONS policies
-- ----------------------------------------------------------------------------
DROP POLICY IF EXISTS "questions_participant_select" ON public.interview_questions;
CREATE POLICY "questions_participant_select"
    ON public.interview_questions FOR SELECT
    TO authenticated
    USING (public.is_session_participant(session_id));

DROP POLICY IF EXISTS "questions_interviewer_insert" ON public.interview_questions;
CREATE POLICY "questions_interviewer_insert"
    ON public.interview_questions FOR INSERT
    TO authenticated
    WITH CHECK (public.is_session_interviewer(session_id));

DROP POLICY IF EXISTS "questions_participant_update" ON public.interview_questions;
CREATE POLICY "questions_participant_update"
    ON public.interview_questions FOR UPDATE
    TO authenticated
    USING (public.is_session_participant(session_id))
    WITH CHECK (public.is_session_participant(session_id));

DROP POLICY IF EXISTS "questions_interviewer_delete" ON public.interview_questions;
CREATE POLICY "questions_interviewer_delete"
    ON public.interview_questions FOR DELETE
    TO authenticated
    USING (public.is_session_interviewer(session_id));

-- ----------------------------------------------------------------------------
-- 4. EMOTION_ANALYTICS policies (STRICTLY INTERVIEWER-ONLY)
-- ----------------------------------------------------------------------------
DROP POLICY IF EXISTS "emotion_analytics_interviewer_only_select" ON public.emotion_analytics;
CREATE POLICY "emotion_analytics_interviewer_only_select"
    ON public.emotion_analytics FOR SELECT
    TO authenticated
    USING (public.is_session_interviewer(session_id));

DROP POLICY IF EXISTS "emotion_analytics_interviewer_only_insert" ON public.emotion_analytics;
CREATE POLICY "emotion_analytics_interviewer_only_insert"
    ON public.emotion_analytics FOR INSERT
    TO authenticated
    WITH CHECK (public.is_session_interviewer(session_id));

-- ----------------------------------------------------------------------------
-- 5. INTERVIEW_RESULTS policies (STRICTLY INTERVIEWER-ONLY)
-- ----------------------------------------------------------------------------
DROP POLICY IF EXISTS "results_interviewer_only_select" ON public.interview_results;
CREATE POLICY "results_interviewer_only_select"
    ON public.interview_results FOR SELECT
    TO authenticated
    USING (public.is_session_interviewer(session_id));

DROP POLICY IF EXISTS "results_interviewer_only_insert" ON public.interview_results;
CREATE POLICY "results_interviewer_only_insert"
    ON public.interview_results FOR INSERT
    TO authenticated
    WITH CHECK (public.is_session_interviewer(session_id));

DROP POLICY IF EXISTS "results_interviewer_only_update" ON public.interview_results;
CREATE POLICY "results_interviewer_only_update"
    ON public.interview_results FOR UPDATE
    TO authenticated
    USING (public.is_session_interviewer(session_id))
    WITH CHECK (public.is_session_interviewer(session_id));

-- ----------------------------------------------------------------------------
-- 6. INTERVIEW_REPORTS policies (STRICTLY INTERVIEWER-ONLY)
-- ----------------------------------------------------------------------------
DROP POLICY IF EXISTS "reports_interviewer_only_select" ON public.interview_reports;
CREATE POLICY "reports_interviewer_only_select"
    ON public.interview_reports FOR SELECT
    TO authenticated
    USING (public.is_session_interviewer(session_id));

DROP POLICY IF EXISTS "reports_interviewer_only_insert" ON public.interview_reports;
CREATE POLICY "reports_interviewer_only_insert"
    ON public.interview_reports FOR INSERT
    TO authenticated
    WITH CHECK (public.is_session_interviewer(session_id));

DROP POLICY IF EXISTS "reports_interviewer_only_delete" ON public.interview_reports;
CREATE POLICY "reports_interviewer_only_delete"
    ON public.interview_reports FOR DELETE
    TO authenticated
    USING (public.is_session_interviewer(session_id));

-- ----------------------------------------------------------------------------
-- 7. SUPABASE STORAGE BUCKETS & POLICIES (Private PDF reports)
--    Path convention: <interviewer_uuid>/<session_code>/<filename>.pdf
-- ----------------------------------------------------------------------------
INSERT INTO storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
VALUES (
    'interview-reports',
    'interview-reports',
    FALSE,
    10485760, -- 10 MB max per PDF report
    ARRAY['application/pdf']
)
ON CONFLICT (id) DO UPDATE
    SET public             = FALSE,
        file_size_limit    = 10485760,
        allowed_mime_types = ARRAY['application/pdf'];

INSERT INTO storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
VALUES (
    'profile-assets',
    'profile-assets',
    FALSE,
    2097152, -- 2 MB max per avatar/profile asset
    ARRAY['image/jpeg', 'image/png', 'image/webp']
)
ON CONFLICT (id) DO UPDATE
    SET public             = FALSE,
        file_size_limit    = 2097152,
        allowed_mime_types = ARRAY['image/jpeg', 'image/png', 'image/webp'];

-- Policies on storage.objects for interview-reports (interviewer owner only)
DROP POLICY IF EXISTS "reports_bucket_interviewer_read" ON storage.objects;
CREATE POLICY "reports_bucket_interviewer_read"
    ON storage.objects FOR SELECT
    TO authenticated
    USING (
        bucket_id = 'interview-reports'
        AND (storage.foldername(name))[1] = auth.uid()::text
        AND EXISTS (SELECT 1 FROM public.users u WHERE u.id = auth.uid() AND u.role = 'interviewer')
    );

DROP POLICY IF EXISTS "reports_bucket_interviewer_insert" ON storage.objects;
CREATE POLICY "reports_bucket_interviewer_insert"
    ON storage.objects FOR INSERT
    TO authenticated
    WITH CHECK (
        bucket_id = 'interview-reports'
        AND (storage.foldername(name))[1] = auth.uid()::text
        AND EXISTS (SELECT 1 FROM public.users u WHERE u.id = auth.uid() AND u.role = 'interviewer')
    );

DROP POLICY IF EXISTS "reports_bucket_interviewer_delete" ON storage.objects;
CREATE POLICY "reports_bucket_interviewer_delete"
    ON storage.objects FOR DELETE
    TO authenticated
    USING (
        bucket_id = 'interview-reports'
        AND (storage.foldername(name))[1] = auth.uid()::text
    );

-- Policies on storage.objects for profile-assets (owner only)
DROP POLICY IF EXISTS "profile_assets_owner_all" ON storage.objects;
CREATE POLICY "profile_assets_owner_all"
    ON storage.objects FOR ALL
    TO authenticated
    USING (
        bucket_id = 'profile-assets'
        AND (storage.foldername(name))[1] = auth.uid()::text
    )
    WITH CHECK (
        bucket_id = 'profile-assets'
        AND (storage.foldername(name))[1] = auth.uid()::text
    );

-- ----------------------------------------------------------------------------
-- 8. ROLE GRANTS (PostgREST access; row-level isolation enforced by RLS)
-- ----------------------------------------------------------------------------
GRANT USAGE ON SCHEMA public TO postgres, anon, authenticated, service_role;

GRANT ALL ON ALL TABLES IN SCHEMA public TO postgres, service_role;
GRANT ALL ON ALL SEQUENCES IN SCHEMA public TO postgres, service_role;
GRANT ALL ON ALL FUNCTIONS IN SCHEMA public TO postgres, service_role;

GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO authenticated;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO authenticated;
GRANT EXECUTE ON FUNCTION public.is_session_interviewer(UUID) TO authenticated;
GRANT EXECUTE ON FUNCTION public.is_session_participant(UUID) TO authenticated;

REVOKE ALL ON public.users, public.interview_sessions, public.interview_questions,
    public.emotion_analytics, public.interview_results, public.interview_reports
    FROM anon;
