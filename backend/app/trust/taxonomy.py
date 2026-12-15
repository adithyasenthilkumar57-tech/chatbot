"""Canonical ECHO TRUST domain taxonomy: 8 risk dimensions, evidence states, and A-F bands."""

from enum import StrEnum


class AssessmentDimension(StrEnum):
    """Independent verification dimensions evaluated separately per investigation."""

    COMPANY_LEGAL_REGISTRATION = "company_legal_registration"
    OPERATIONAL_EVIDENCE = "operational_evidence"
    COMPANY_IDENTITY_CONSISTENCY = "company_identity_consistency"
    JOB_VACANCY_AUTHENTICITY = "job_vacancy_authenticity"
    RECRUITER_IDENTITY = "recruiter_identity"
    DOCUMENT_CONSISTENCY = "document_consistency"
    PAYMENT_RISK = "payment_risk"
    PUBLIC_REPUTATION_COMPLAINTS = "public_reputation_complaints"


class VerificationStatus(StrEnum):
    """Per-finding and per-dimension evidence status categories."""

    VERIFIED = "VERIFIED"
    PARTIALLY_VERIFIED = "PARTIALLY VERIFIED"
    UNVERIFIED = "UNVERIFIED"
    WARNING = "WARNING"
    HIGH_RISK = "HIGH RISK"
    INSUFFICIENT_DATA = "INSUFFICIENT DATA"


class ClaimType(StrEnum):
    """Epistemic classification distinguishing verified evidence from unverified statements."""

    VERIFIED_FACT = "verified_fact"
    UNVERIFIED_CLAIM = "unverified_claim"
    ALLEGATION = "allegation"
    COMPANY_RESPONSE = "company_response"
    AI_INFERENCE = "ai_inference"


class SourceCategory(StrEnum):
    """Source hierarchy classes ordered by evidentiary authority."""

    GOVERNMENT_RECORD = "government_record"
    REGULATORY_STATEMENT = "regulatory_statement"
    COURT_FINDING = "court_finding"
    REPUTABLE_NEWS = "reputable_news"
    COMPANY_STATEMENT = "company_statement"
    INDEPENDENT_THIRD_PARTY = "independent_third_party"
    USER_COMPLAINT = "user_complaint"
    ANONYMOUS_ALLEGATION = "anonymous_allegation"
    AI_INFERENCE = "ai_inference"
    ASSISTED_LOOKUP = "assisted_lookup"


class RecruiterIdentityStatus(StrEnum):
    """Explicit separation between discoverability and verified company representation."""

    IDENTITY_FOUND = "identity_found"
    IDENTITY_INDEPENDENTLY_VERIFIED = "identity_independently_verified"
    COMPANY_ASSOCIATION_VERIFIED = "company_association_verified"
    ASSOCIATION_NOT_ESTABLISHED = "association_not_established"


class OverallAssessmentBand(StrEnum):
    """Non-binary A-F investigation outcome classification."""

    A = "A"  # Strong verification evidence
    B = "B"  # Generally consistent, with minor unresolved checks
    C = "C"  # Mixed evidence; further verification recommended
    D = "D"  # Significant warning signs; proceed with caution
    E = "E"  # High risk; do not make payments or share sensitive information until verified
    F = "F"  # Insufficient evidence to assess


OVERALL_BAND_DESCRIPTIONS: dict[OverallAssessmentBand, str] = {
    OverallAssessmentBand.A: "Strong verification evidence across checked company, digital, and recruitment dimensions.",
    OverallAssessmentBand.B: "Generally consistent evidence, with minor unresolved checks noted.",
    OverallAssessmentBand.C: "Mixed or partial evidence; independent verification recommended before acting.",
    OverallAssessmentBand.D: "Significant warning signs detected; proceed with caution and verify independently.",
    OverallAssessmentBand.E: "High risk indicators detected; do not make payments or share sensitive personal information until independently verified.",
    OverallAssessmentBand.F: "Insufficient reliable evidence available to reach a verification assessment.",
}

SOURCE_AUTHORITY_PRIORITY: tuple[SourceCategory, ...] = (
    SourceCategory.GOVERNMENT_RECORD,
    SourceCategory.REGULATORY_STATEMENT,
    SourceCategory.COURT_FINDING,
    SourceCategory.COMPANY_STATEMENT,
    SourceCategory.REPUTABLE_NEWS,
    SourceCategory.INDEPENDENT_THIRD_PARTY,
    SourceCategory.ASSISTED_LOOKUP,
    SourceCategory.USER_COMPLAINT,
    SourceCategory.ANONYMOUS_ALLEGATION,
    SourceCategory.AI_INFERENCE,
)

PLATFORM_DISCLAIMER = (
    "ECHO TRUST provides structured informational risk assessments based on observable technical, "
    "document, and publicly referenced evidence with explicit reliability limitations. "
    "It never certifies an employer as '100% genuine' or '100% scam', does not provide legal advice, "
    "and format validity alone does not confirm live government registration."
)
