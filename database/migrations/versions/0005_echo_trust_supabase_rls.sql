-- ECHO TRUST: Supabase PostgreSQL Row Level Security (RLS) & Private Storage Policies
-- Run automatically via Alembic 0005 when Supabase `auth.uid()` is available,
-- or apply directly in Supabase SQL Editor.

-- 1. Enable Row Level Security on all user-private investigation entities
ALTER TABLE IF EXISTS public.investigations ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.investigation_steps ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.jobs ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.recruiters ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.uploaded_documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.document_extractions ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.evidence_records ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.risk_assessments ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.generated_reports ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.user_complaints ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.complaint_evidence ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.notifications ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.public_reports ENABLE ROW LEVEL SECURITY;

-- 2. Map authenticated Supabase UUID (auth.uid()) cleanly to internal ECHO users.id
CREATE OR REPLACE FUNCTION public.echo_current_user_id()
RETURNS VARCHAR(36)
LANGUAGE SQL
STABLE
SECURITY DEFINER
AS $$
  SELECT id FROM public.users
  WHERE supabase_user_id = auth.uid()::text
  LIMIT 1;
$$;

-- 3. Per-user ownership policies (strict user isolation)
DROP POLICY IF EXISTS investigations_owner_all ON public.investigations;
CREATE POLICY investigations_owner_all ON public.investigations
  FOR ALL USING (user_id = public.echo_current_user_id())
  WITH CHECK (user_id = public.echo_current_user_id());

DROP POLICY IF EXISTS investigation_steps_owner_all ON public.investigation_steps;
CREATE POLICY investigation_steps_owner_all ON public.investigation_steps
  FOR ALL USING (user_id = public.echo_current_user_id())
  WITH CHECK (user_id = public.echo_current_user_id());

DROP POLICY IF EXISTS jobs_owner_all ON public.jobs;
CREATE POLICY jobs_owner_all ON public.jobs
  FOR ALL USING (user_id = public.echo_current_user_id())
  WITH CHECK (user_id = public.echo_current_user_id());

DROP POLICY IF EXISTS recruiters_owner_all ON public.recruiters;
CREATE POLICY recruiters_owner_all ON public.recruiters
  FOR ALL USING (user_id = public.echo_current_user_id())
  WITH CHECK (user_id = public.echo_current_user_id());

DROP POLICY IF EXISTS uploaded_documents_owner_all ON public.uploaded_documents;
CREATE POLICY uploaded_documents_owner_all ON public.uploaded_documents
  FOR ALL USING (user_id = public.echo_current_user_id())
  WITH CHECK (user_id = public.echo_current_user_id());

DROP POLICY IF EXISTS document_extractions_owner_all ON public.document_extractions;
CREATE POLICY document_extractions_owner_all ON public.document_extractions
  FOR ALL USING (user_id = public.echo_current_user_id())
  WITH CHECK (user_id = public.echo_current_user_id());

DROP POLICY IF EXISTS evidence_records_owner_all ON public.evidence_records;
CREATE POLICY evidence_records_owner_all ON public.evidence_records
  FOR ALL USING (user_id = public.echo_current_user_id())
  WITH CHECK (user_id = public.echo_current_user_id());

DROP POLICY IF EXISTS risk_assessments_owner_all ON public.risk_assessments;
CREATE POLICY risk_assessments_owner_all ON public.risk_assessments
  FOR ALL USING (user_id = public.echo_current_user_id())
  WITH CHECK (user_id = public.echo_current_user_id());

DROP POLICY IF EXISTS generated_reports_owner_all ON public.generated_reports;
CREATE POLICY generated_reports_owner_all ON public.generated_reports
  FOR ALL USING (user_id = public.echo_current_user_id())
  WITH CHECK (user_id = public.echo_current_user_id());

DROP POLICY IF EXISTS user_complaints_owner_all ON public.user_complaints;
CREATE POLICY user_complaints_owner_all ON public.user_complaints
  FOR ALL USING (user_id = public.echo_current_user_id())
  WITH CHECK (user_id = public.echo_current_user_id());

DROP POLICY IF EXISTS complaint_evidence_owner_all ON public.complaint_evidence;
CREATE POLICY complaint_evidence_owner_all ON public.complaint_evidence
  FOR ALL USING (user_id = public.echo_current_user_id())
  WITH CHECK (user_id = public.echo_current_user_id());

DROP POLICY IF EXISTS notifications_owner_all ON public.notifications;
CREATE POLICY notifications_owner_all ON public.notifications
  FOR ALL USING (user_id = public.echo_current_user_id())
  WITH CHECK (user_id = public.echo_current_user_id());

-- 4. Moderated Public Reports: read-only access strictly when published
DROP POLICY IF EXISTS public_reports_published_read ON public.public_reports;
CREATE POLICY public_reports_published_read ON public.public_reports
  FOR SELECT USING (is_published = TRUE);

-- 5. Private Supabase Storage bucket `echo-trust-documents` (only signed URLs or owner path)
INSERT INTO storage.buckets (id, name, public)
VALUES ('echo-trust-documents', 'echo-trust-documents', FALSE)
ON CONFLICT (id) DO NOTHING;

DROP POLICY IF EXISTS trust_docs_owner_select ON storage.objects;
CREATE POLICY trust_docs_owner_select ON storage.objects
  FOR SELECT TO authenticated
  USING (
    bucket_id = 'echo-trust-documents'
    AND (storage.foldername(name))[1] = public.echo_current_user_id()
  );

DROP POLICY IF EXISTS trust_docs_owner_delete ON storage.objects;
CREATE POLICY trust_docs_owner_delete ON storage.objects
  FOR DELETE TO authenticated
  USING (
    bucket_id = 'echo-trust-documents'
    AND (storage.foldername(name))[1] = public.echo_current_user_id()
  );
