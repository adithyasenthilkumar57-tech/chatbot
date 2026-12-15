"""Phase 2 ECHO TRUST foundation routes: identifiers, SSRF-safe connectors, and private storage."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import ensure_owned_record, get_current_user
from app.core.config import IS_VERCEL, get_settings
from app.database.session import get_db
from app.models.trust import Investigation, SourceRecord, UploadedDocument
from app.models.user import User
from app.services.audit import record_audit
from app.trust.cache import PostgresTrustCache, get_trust_cache
from app.trust.connectors import (
    AssistedIndianRegistryConnector,
    OfficialWebsiteConnector,
    RdapDnsTlsConnector,
    UrlReputationConnector,
)
from app.trust.identifiers import (
    analyze_email_domain,
    detect_lookalike_domain,
    normalize_domain,
    validate_cin,
    validate_gstin,
    validate_llpin,
    validate_udyam,
)
from app.trust.ssrf import SSRFBlockedError
from app.trust.storage import (
    TrustStorageConfigError,
    TrustStorageService,
    TrustStorageValidationError,
)
from app.trust.taxonomy import (
    AssessmentDimension,
    OverallAssessmentBand,
    OVERALL_BAND_DESCRIPTIONS,
    PLATFORM_DISCLAIMER,
    VerificationStatus,
)


router = APIRouter(prefix="/trust", tags=["trust-foundation"])


class IdentifierValidationRequest(BaseModel):
    cin: str | None = Field(default=None, max_length=64)
    llpin: str | None = Field(default=None, max_length=32)
    gstin: str | None = Field(default=None, max_length=32)
    udyam: str | None = Field(default=None, max_length=48)
    email: str | None = Field(default=None, max_length=255)
    domain: str | None = Field(default=None, max_length=255)
    official_reference_domain: str | None = Field(default=None, max_length=255)


class DomainInspectRequest(BaseModel):
    domain_or_url: str = Field(..., min_length=3, max_length=512)
    include_website: bool = True
    include_rdap_dns_tls: bool = True


class UrlInspectRequest(BaseModel):
    url: str = Field(..., min_length=4, max_length=2048)
    official_reference_domain: str | None = Field(default=None, max_length=255)


def _persist_source_record(result_dict: dict[str, Any]) -> SourceRecord:
    pub_dt: datetime | None = None
    if result_dict.get("published_at"):
        try:
            pub_dt = datetime.fromisoformat(str(result_dict["published_at"]).replace("Z", "+00:00"))
        except ValueError:
            pub_dt = None
    return SourceRecord(
        source_name=str(result_dict.get("source_name") or "Connector")[:160],
        connector_id=str(result_dict.get("connector_id") or "connector")[:96],
        source_category=str(result_dict.get("source_category") or "independent_third_party")[:48],
        is_official=bool(result_dict.get("is_official", False)),
        url=(str(result_dict["url"])[:1024] if result_dict.get("url") else None),
        published_at=pub_dt,
        retrieved_at=datetime.now(timezone.utc),
        freshness_note=str(result_dict.get("freshness_note") or "")[:255],
        verification_method=str(result_dict.get("verification_method") or "automated")[:96],
        reliability_limitations=str(result_dict.get("reliability_limitations") or "") or None,
    )


@router.get("/health")
async def trust_foundation_health(user: User = Depends(get_current_user)):
    """Report ECHO TRUST storage, cache, connector readiness, and missing optional configuration."""
    settings = get_settings()
    storage_svc = TrustStorageService()
    missing_cloud_config: list[str] = []
    if not settings.active_supabase_url:
        missing_cloud_config.append("SUPABASE_URL")
    if not settings.active_supabase_service_role_key:
        missing_cloud_config.append("SUPABASE_SERVICE_ROLE_KEY")

    return {
        "status": "ready",
        "authenticated_user_id": user.id,
        "database_backend": "postgresql" if settings.is_postgres else "sqlite",
        "cache_backend": "redis" if settings.redis_url else "postgresql",
        "storage": {
            "bucket": settings.supabase_storage_bucket,
            "cloud_configured": storage_svc.is_cloud_configured,
            "is_vercel": IS_VERCEL,
            "missing_cloud_env_vars": missing_cloud_config,
            "retention_days": settings.echo_document_retention_days,
        },
        "external_connectors": {
            "rdap_dns_tls": "enabled",
            "website_ssrf_crawler": "enabled",
            "indian_registries": "assisted_portal_workflow",
            "google_safe_browsing": bool(settings.google_safe_browsing_api_key),
            "virustotal": bool(settings.virustotal_api_key),
        },
        "taxonomy": {
            "dimensions": [d.value for d in AssessmentDimension],
            "statuses": [s.value for s in VerificationStatus],
            "overall_bands": {b.value: OVERALL_BAND_DESCRIPTIONS[b] for b in OverallAssessmentBand},
        },
        "disclaimer": PLATFORM_DISCLAIMER,
    }


@router.post("/validate-identifier")
async def validate_identifiers_endpoint(
    payload: IdentifierValidationRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Run deterministic CIN, LLPIN, GSTIN (MOD-36), Udyam, email & lookalike checks + assisted links."""
    assisted = await AssistedIndianRegistryConnector().run(
        cin=payload.cin,
        llpin=payload.llpin,
        gstin=payload.gstin,
        udyam=payload.udyam,
    )
    results: dict[str, Any] = {
        "identifiers": assisted.facts.get("identifier_validations", {}),
        "assisted_portals": assisted.facts.get("assisted_portals", {}),
        "registry_connector_status": assisted.status.value,
        "reliability_limitations": assisted.reliability_limitations,
    }
    if payload.cin and "cin" not in results["identifiers"]:
        r = validate_cin(payload.cin)
        results["identifiers"]["cin"] = r.__dict__
    if payload.llpin and "llpin" not in results["identifiers"]:
        r = validate_llpin(payload.llpin)
        results["identifiers"]["llpin"] = r.__dict__
    if payload.gstin and "gstin" not in results["identifiers"]:
        r = validate_gstin(payload.gstin)
        results["identifiers"]["gstin"] = r.__dict__
    if payload.udyam and "udyam" not in results["identifiers"]:
        r = validate_udyam(payload.udyam)
        results["identifiers"]["udyam"] = r.__dict__

    if payload.email:
        results["email_analysis"] = analyze_email_domain(
            payload.email,
            official_company_domain=payload.official_reference_domain,
        )
    if payload.domain:
        refs = [payload.official_reference_domain] if payload.official_reference_domain else None
        results["lookalike_analysis"] = detect_lookalike_domain(payload.domain, refs)

    await record_audit(
        db,
        user_id=user.id,
        event_type="trust_identifier_validation",
        resource_type="trust_foundation",
        details={
            "has_cin": bool(payload.cin),
            "has_gstin": bool(payload.gstin),
            "has_llpin": bool(payload.llpin),
            "has_udyam": bool(payload.udyam),
        },
    )
    await db.commit()
    return results


@router.post("/connectors/inspect-domain")
async def inspect_domain_endpoint(
    payload: DomainInspectRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Run SSRF-safe cached RDAP/DNS/TLS and official website checks."""
    allowed, remaining = await PostgresTrustCache(db).check_external_quota(
        "connector_domain_rl", user.id, limit=25, window_seconds=60
    )
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Connector inspection rate limit reached. Wait briefly before querying again.",
        )

    domain = normalize_domain(payload.domain_or_url)
    if not domain:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Valid domain or URL is required.")

    cache = get_trust_cache(db)
    results: dict[str, Any] = {"domain": domain, "quota_remaining": remaining, "connectors": {}}

    try:
        if payload.include_rdap_dns_tls:
            rdap_res = await RdapDnsTlsConnector().execute_cached(cache, domain, domain=domain)
            rdap_dict = rdap_res.to_dict()
            results["connectors"]["rdap_dns_tls"] = rdap_dict
            db.add(_persist_source_record(rdap_dict))

        if payload.include_website:
            web_url = payload.domain_or_url if "://" in payload.domain_or_url else f"https://{domain}"
            web_res = await OfficialWebsiteConnector().execute_cached(
                cache, web_url, website_url=web_url
            )
            web_dict = web_res.to_dict()
            results["connectors"]["official_website"] = web_dict
            db.add(_persist_source_record(web_dict))
    except SSRFBlockedError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    await db.commit()
    return results


@router.post("/connectors/inspect-url")
async def inspect_url_endpoint(
    payload: UrlInspectRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Run SSRF-safe URL reputation & lookalike diagnostics."""
    allowed, _ = await PostgresTrustCache(db).check_external_quota(
        "connector_url_rl", user.id, limit=30, window_seconds=60
    )
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="URL inspection rate limit reached.",
        )
    cache = get_trust_cache(db)
    res = await UrlReputationConnector().execute_cached(
        cache,
        f"{payload.url}|{payload.official_reference_domain or ''}",
        url=payload.url,
        reference_domain=payload.official_reference_domain,
    )
    data = res.to_dict()
    db.add(_persist_source_record(data))
    await db.commit()
    return data


@router.post("/documents/upload", status_code=status.HTTP_201_CREATED)
async def upload_trust_document(
    file: UploadFile = File(...),
    consent_granted: bool = Form(...),
    document_category: str = Form(default="other"),
    investigation_id: str | None = Form(default=None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Upload a private employment/offer document to `echo-trust-documents` with consent & signature check."""
    if investigation_id:
        await ensure_owned_record(db, Investigation, investigation_id, user.id, "Investigation")
    raw = await file.read()
    svc = TrustStorageService()
    try:
        doc = await svc.store_private_document(
            db,
            user_id=user.id,
            filename=file.filename or "document.bin",
            raw=raw,
            declared_mime=file.content_type,
            consent_granted=consent_granted,
            document_category=document_category,
            investigation_id=investigation_id,
        )
    except TrustStorageValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except TrustStorageConfigError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc

    await record_audit(
        db,
        user_id=user.id,
        event_type="trust_document_uploaded",
        resource_type="uploaded_document",
        resource_id=doc.id,
        details={
            "category": doc.document_category,
            "detected_mime": doc.detected_mime_type,
            "size_bytes": doc.size_bytes,
            "storage_provider": doc.storage_provider,
            "consent_granted": doc.consent_granted,
        },
    )
    await db.commit()
    return {
        "id": doc.id,
        "filename": doc.original_filename,
        "document_category": doc.document_category,
        "detected_mime_type": doc.detected_mime_type,
        "size_bytes": doc.size_bytes,
        "sha256": doc.sha256,
        "storage_provider": doc.storage_provider,
        "storage_bucket": doc.storage_bucket,
        "consent_granted": doc.consent_granted,
        "consent_recorded_at": doc.consent_recorded_at,
        "retention_expires_at": doc.retention_expires_at,
    }


@router.get("/documents")
async def list_trust_documents(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return strictly the authenticated user's active private trust documents."""
    rows = (
        await db.execute(
            select(UploadedDocument)
            .where(UploadedDocument.user_id == user.id, UploadedDocument.deleted_at.is_(None))
            .order_by(UploadedDocument.created_at.desc())
        )
    ).scalars().all()
    return {
        "documents": [
            {
                "id": d.id,
                "filename": d.original_filename,
                "document_category": d.document_category,
                "detected_mime_type": d.detected_mime_type,
                "size_bytes": d.size_bytes,
                "sha256": d.sha256,
                "storage_provider": d.storage_provider,
                "consent_recorded_at": d.consent_recorded_at,
                "retention_expires_at": d.retention_expires_at,
            }
            for d in rows
        ]
    }


@router.get("/documents/{document_id}/signed-url")
async def get_document_signed_url(
    document_id: str,
    expires_in: int = Query(default=120, ge=30, le=300),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Issue a short-lived signed access URL strictly to the document owner."""
    svc = TrustStorageService()
    try:
        access = await svc.get_signed_access(
            db, document_id=document_id, user_id=user.id, expires_in_seconds=expires_in
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return {
        "document_id": access.document_id,
        "signed_url": access.signed_url,
        "expires_in_seconds": access.expires_in_seconds,
        "storage_provider": access.storage_provider,
    }


@router.get("/documents/{document_id}/download")
async def download_local_signed_document(
    document_id: str,
    token: str = Query(..., min_length=10),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Download private sandbox document via short-lived HMAC-signed token (dev/test only)."""
    doc = (
        await db.execute(
            select(UploadedDocument).where(
                UploadedDocument.id == document_id,
                UploadedDocument.user_id == user.id,
                UploadedDocument.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

    svc = TrustStorageService()
    try:
        raw = svc.read_local_bytes_if_valid(doc, user.id, token)
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    return Response(
        content=raw,
        media_type=doc.detected_mime_type,
        headers={"Content-Disposition": f'attachment; filename="{doc.original_filename}"'},
    )


@router.delete("/documents/{document_id}")
async def delete_trust_document(
    document_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Delete an owned private document from cloud/local storage and database."""
    svc = TrustStorageService()
    deleted = await svc.delete_document(db, document_id=document_id, user_id=user.id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    await record_audit(
        db,
        user_id=user.id,
        event_type="trust_document_deleted",
        resource_type="uploaded_document",
        resource_id=document_id,
    )
    await db.commit()
    return {"status": "deleted", "document_id": document_id}
