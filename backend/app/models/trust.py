"""ECHO TRUST relational models: companies, jobs, recruiters, investigations, documents, and moderation."""

from datetime import datetime
from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, utc_now


class Company(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Canonical organization node linking identifiers, domains, jobs, and public evidence."""

    __tablename__ = "companies"

    canonical_name: Mapped[str] = mapped_column(String(240), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(240), index=True, nullable=False)
    trade_name: Mapped[str | None] = mapped_column(String(240), nullable=True)
    legal_structure: Mapped[str] = mapped_column(String(48), default="unknown", nullable=False)
    country_code: Mapped[str] = mapped_column(String(8), default="IN", nullable=False)
    primary_domain: Mapped[str | None] = mapped_column(String(255), index=True, nullable=True)
    registered_address: Mapped[str | None] = mapped_column(Text, nullable=True)
    incorporation_date: Mapped[str | None] = mapped_column(String(32), nullable=True)
    registration_status: Mapped[str] = mapped_column(String(48), default="UNVERIFIED", nullable=False)
    operational_status: Mapped[str] = mapped_column(String(48), default="UNVERIFIED", nullable=False)
    source_summary_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)


class SourceRecord(UUIDPrimaryKeyMixin, Base):
    """Provenance record storing source reliability classification, URL, and retrieval date."""

    __tablename__ = "source_records"

    source_name: Mapped[str] = mapped_column(String(160), nullable=False)
    connector_id: Mapped[str] = mapped_column(String(96), index=True, nullable=False)
    source_category: Mapped[str] = mapped_column(String(48), index=True, nullable=False)
    is_official: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    retrieved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, index=True, nullable=False
    )
    freshness_note: Mapped[str | None] = mapped_column(String(255), nullable=True)
    verification_method: Mapped[str] = mapped_column(String(96), nullable=False)
    reliability_limitations: Mapped[str | None] = mapped_column(Text, nullable=True)
    content_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    raw_excerpt: Mapped[str | None] = mapped_column(Text, nullable=True)


class CompanyIdentifier(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Deduplicated official/claimed business identifiers (CIN, LLPIN, GSTIN, Udyam, EPFO)."""

    __tablename__ = "company_identifiers"

    company_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("companies.id", ondelete="CASCADE"), index=True, nullable=False
    )
    identifier_type: Mapped[str] = mapped_column(String(32), nullable=False)
    raw_value: Mapped[str] = mapped_column(String(120), nullable=False)
    normalized_value: Mapped[str] = mapped_column(String(120), nullable=False)
    format_valid: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    registry_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    verification_status: Mapped[str] = mapped_column(String(32), default="UNVERIFIED", nullable=False)
    details_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    source_record_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("source_records.id", ondelete="SET NULL"), nullable=True
    )

    __table_args__ = (
        UniqueConstraint("identifier_type", "normalized_value", name="uq_company_identifier_norm"),
    )


class CompanyDomain(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Domain identity, RDAP registration metadata, DNS email posture, and TLS inspection."""

    __tablename__ = "company_domains"

    company_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("companies.id", ondelete="CASCADE"), index=True, nullable=True
    )
    domain: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    is_official_claimed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_verified_ownership: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    lookalike_of_domain: Mapped[str | None] = mapped_column(String(255), nullable=True)
    rdap_data_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    dns_security_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    tls_info_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (UniqueConstraint("company_id", "domain", name="uq_company_domain"),)


class CompanyVerificationRecord(UUIDPrimaryKeyMixin, Base):
    """Time-stamped verification snapshots from connectors or assisted portal checks."""

    __tablename__ = "company_verification_records"

    company_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("companies.id", ondelete="CASCADE"), index=True, nullable=False
    )
    source_record_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("source_records.id", ondelete="SET NULL"), nullable=True
    )
    source_name: Mapped[str] = mapped_column(String(120), nullable=False)
    verification_scope: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="UNVERIFIED", nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    data_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    verified_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, index=True, nullable=False
    )
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class VerifiedJob(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """User-submitted job, internship, or training listing scoped strictly to owner user."""

    __tablename__ = "jobs"

    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    company_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("companies.id", ondelete="SET NULL"), index=True, nullable=True
    )
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    company_name_claimed: Mapped[str | None] = mapped_column(String(240), nullable=True)
    location: Mapped[str | None] = mapped_column(String(160), nullable=True)
    work_mode: Mapped[str | None] = mapped_column(String(48), nullable=True)
    salary_text: Mapped[str | None] = mapped_column(String(160), nullable=True)
    employment_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    source_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    application_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    description_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    extracted_claims_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    payment_requested: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    payment_amount_text: Mapped[str | None] = mapped_column(String(160), nullable=True)


class JobVerificationRecord(UUIDPrimaryKeyMixin, Base):
    """Per-job verification checks separating careers-page matching from legal registration."""

    __tablename__ = "job_verification_records"

    job_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("jobs.id", ondelete="CASCADE"), index=True, nullable=False
    )
    source_record_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("source_records.id", ondelete="SET NULL"), nullable=True
    )
    official_careers_match: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="UNVERIFIED", nullable=False)
    indicators_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    verified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class Recruiter(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Private user-submitted recruiter contact under investigation."""

    __tablename__ = "recruiters"

    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    company_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("companies.id", ondelete="SET NULL"), index=True, nullable=True
    )
    full_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    designation: Mapped[str | None] = mapped_column(String(160), nullable=True)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    email_domain: Mapped[str | None] = mapped_column(String(255), index=True, nullable=True)
    phone: Mapped[str | None] = mapped_column(String(64), nullable=True)
    linkedin_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    channel_used: Mapped[str | None] = mapped_column(String(64), nullable=True)


class RecruiterVerificationRecord(UUIDPrimaryKeyMixin, Base):
    """Explicit separation between social identity presence and verified company employment."""

    __tablename__ = "recruiter_verification_records"

    recruiter_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("recruiters.id", ondelete="CASCADE"), index=True, nullable=False
    )
    source_record_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("source_records.id", ondelete="SET NULL"), nullable=True
    )
    identity_status: Mapped[str] = mapped_column(
        String(48), default="association_not_established", nullable=False
    )
    domain_matches_company: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    indicators_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    verified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class Investigation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Master investigation workspace tying target artifacts, steps, evidence, and reports."""

    __tablename__ = "investigations"

    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    company_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("companies.id", ondelete="SET NULL"), index=True, nullable=True
    )
    job_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("jobs.id", ondelete="SET NULL"), nullable=True
    )
    recruiter_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("recruiters.id", ondelete="SET NULL"), nullable=True
    )
    investigation_type: Mapped[str] = mapped_column(String(48), index=True, nullable=False)
    target_summary: Mapped[str] = mapped_column(String(280), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="draft", index=True, nullable=False)
    overall_band: Mapped[str] = mapped_column(String(8), default="F", nullable=False)
    overall_label: Mapped[str] = mapped_column(
        String(255), default="Insufficient evidence to assess", nullable=False
    )
    methodology_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    coverage_ratio: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    submitted_inputs_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    missing_inputs_json: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (Index("ix_investigations_user_recent", "user_id", "created_at"),)


class InvestigationStep(UUIDPrimaryKeyMixin, Base):
    """Per-investigation execution progress stages shown live in the UI."""

    __tablename__ = "investigation_steps"

    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    investigation_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("investigations.id", ondelete="CASCADE"), index=True, nullable=False
    )
    step_order: Mapped[int] = mapped_column(Integer, nullable=False)
    step_key: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="pending", nullable=False)
    detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class UploadedDocument(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Private consent-tracked document stored in Supabase Storage `echo-trust-documents`."""

    __tablename__ = "uploaded_documents"

    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    investigation_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("investigations.id", ondelete="SET NULL"), index=True, nullable=True
    )
    document_category: Mapped[str] = mapped_column(String(48), default="other", nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    declared_mime_type: Mapped[str] = mapped_column(String(120), nullable=False)
    detected_mime_type: Mapped[str] = mapped_column(String(120), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    storage_provider: Mapped[str] = mapped_column(String(32), default="supabase_private", nullable=False)
    storage_bucket: Mapped[str] = mapped_column(
        String(120), default="echo-trust-documents", nullable=False
    )
    storage_object_path: Mapped[str] = mapped_column(String(512), unique=True, nullable=False)
    consent_granted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    consent_recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    retention_expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), index=True, nullable=False
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    extraction_status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)


class DocumentExtraction(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Structured document extraction with PII redaction and prompt-injection telemetry."""

    __tablename__ = "document_extractions"

    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    uploaded_document_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("uploaded_documents.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    extraction_method: Mapped[str] = mapped_column(String(48), nullable=False)
    extracted_fields_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    payment_clauses_json: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    redacted_preview: Mapped[str | None] = mapped_column(Text, nullable=True)
    prompt_injection_detected: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    injection_signals_json: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    pii_redacted: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class EvidenceRecord(UUIDPrimaryKeyMixin, Base):
    """Atomic explainable finding attached to source provenance, status, and recommended action."""

    __tablename__ = "evidence_records"

    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    investigation_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("investigations.id", ondelete="CASCADE"), index=True, nullable=False
    )
    source_record_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("source_records.id", ondelete="SET NULL"), nullable=True
    )
    dimension: Mapped[str] = mapped_column(String(48), index=True, nullable=False)
    claim_type: Mapped[str] = mapped_column(String(32), nullable=False)
    finding: Mapped[str] = mapped_column(String(280), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    severity: Mapped[str] = mapped_column(String(24), default="info", nullable=False)
    confidence: Mapped[str] = mapped_column(String(24), default="medium", nullable=False)
    evidence_detail: Mapped[str] = mapped_column(Text, nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    recommended_action: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_deterministic: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class RiskAssessment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Independent per-dimension score/status (8 separate dimensions per investigation)."""

    __tablename__ = "risk_assessments"

    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    investigation_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("investigations.id", ondelete="CASCADE"), index=True, nullable=False
    )
    dimension: Mapped[str] = mapped_column(String(48), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    score_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    evidence_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    limitations: Mapped[str | None] = mapped_column(Text, nullable=True)
    factors_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)

    __table_args__ = (
        UniqueConstraint("investigation_id", "dimension", name="uq_risk_assessment_dim"),
    )


class PublicReport(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Published, curated or moderator-approved public warnings and official notices."""

    __tablename__ = "public_reports"

    company_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("companies.id", ondelete="SET NULL"), index=True, nullable=True
    )
    source_record_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("source_records.id", ondelete="SET NULL"), nullable=True
    )
    organisation_name: Mapped[str] = mapped_column(String(240), index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(280), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    source_category: Mapped[str] = mapped_column(String(48), nullable=False)
    verification_status: Mapped[str] = mapped_column(String(48), nullable=False)
    original_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    is_published: Mapped[bool] = mapped_column(Boolean, default=False, index=True, nullable=False)
    contradictory_note: Mapped[str | None] = mapped_column(Text, nullable=True)


class UserComplaint(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Private user-submitted recruitment scam reports pending moderation & duplicate check."""

    __tablename__ = "user_complaints"

    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    company_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("companies.id", ondelete="SET NULL"), index=True, nullable=True
    )
    investigation_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("investigations.id", ondelete="SET NULL"), nullable=True
    )
    organisation_name: Mapped[str] = mapped_column(String(240), nullable=False)
    complaint_category: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    duplicate_of_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("user_complaints.id", ondelete="SET NULL"), nullable=True
    )
    submission_hash: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    moderation_status: Mapped[str] = mapped_column(
        String(32), default="pending", index=True, nullable=False
    )
    pii_scrubbed: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    published_report_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("public_reports.id", ondelete="SET NULL"), nullable=True
    )


class ComplaintEvidence(UUIDPrimaryKeyMixin, Base):
    """Supporting evidence links or sanitized documents attached to a complaint."""

    __tablename__ = "complaint_evidence"

    complaint_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("user_complaints.id", ondelete="CASCADE"), index=True, nullable=False
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    uploaded_document_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("uploaded_documents.id", ondelete="SET NULL"), nullable=True
    )
    source_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    evidence_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    verified_by_moderator: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class ModerationRecord(UUIDPrimaryKeyMixin, Base):
    """Audit trail for review decisions on user-submitted scam reports."""

    __tablename__ = "moderation_records"

    complaint_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("user_complaints.id", ondelete="CASCADE"), index=True, nullable=False
    )
    moderator_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    action: Mapped[str] = mapped_column(String(48), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class GeneratedReport(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Structured 10-section investigation report snapshot and optional PDF export reference."""

    __tablename__ = "generated_reports"

    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    investigation_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("investigations.id", ondelete="CASCADE"), index=True, nullable=False
    )
    report_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    overall_band: Mapped[str] = mapped_column(String(8), nullable=False)
    report_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    pdf_storage_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    pdf_generated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    disclaimer: Mapped[str] = mapped_column(Text, nullable=False)


class TrustNotification(UUIDPrimaryKeyMixin, Base):
    """Per-user alerts for completed investigations, document expiry, and moderation updates."""

    __tablename__ = "notifications"

    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    investigation_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("investigations.id", ondelete="SET NULL"), nullable=True
    )
    notification_type: Mapped[str] = mapped_column(String(48), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, index=True, nullable=False)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class VerificationCacheEntry(Base):
    """PostgreSQL/SQLite-backed connector & rate-limit cache with Redis-compatible key/TTL semantics."""

    __tablename__ = "verification_cache"

    cache_key: Mapped[str] = mapped_column(String(255), primary_key=True)
    namespace: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    payload_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)
    hit_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )
