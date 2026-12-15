"""Private document storage (Supabase `echo-trust-documents`), signature checks, PII scrubbing, & retention."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import io
from pathlib import Path
import re
from typing import Any
from urllib.parse import quote
from uuid import uuid4
import zipfile

import httpx
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import IS_VERCEL, get_settings
from app.core.logging import redact_secrets
from app.models.trust import UploadedDocument


class TrustStorageConfigError(RuntimeError):
    """Raised when cloud private storage is required without SUPABASE_SERVICE_ROLE_KEY."""


class TrustStorageValidationError(ValueError):
    """Raised on consent failure, unsupported signature, or size violation."""


ALLOWED_DOCUMENT_CATEGORIES: frozenset[str] = frozenset(
    {
        "offer_letter",
        "appointment_letter",
        "internship_letter",
        "experience_certificate",
        "joining_instructions",
        "salary_doc",
        "training_agreement",
        "job_screenshot",
        "payment_screenshot",
        "other",
    }
)

ALLOWED_EXTENSION_MIME_MAP: dict[str, set[str]] = {
    ".pdf": {"application/pdf"},
    ".png": {"image/png"},
    ".jpg": {"image/jpeg"},
    ".jpeg": {"image/jpeg"},
    ".webp": {"image/webp"},
    ".docx": {"application/vnd.openxmlformats-officedocument.wordprocessingml.document"},
    ".xlsx": {"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"},
    ".txt": {"text/plain"},
    ".csv": {"text/csv", "text/plain"},
}

_DISALLOWED_BINARY_PREFIXES = (
    b"MZ",        # PE / Windows EXE/DLL
    b"\x7fELF",   # Linux ELF executable
    b"#!",        # Shebang script
    b"<?php",     # PHP script
)

_SENSITIVE_APPLICANT_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    # Indian Aadhaar 12-digit numeric pattern (avoid touching 15-char GSTIN or phone numbers with +91)
    (re.compile(r"(?<!\d)\d{4}[\s-]?\d{4}[\s-]?\d{4}(?!\d)"), "[REDACTED_AADHAAR_OR_ID]"),
    # PAN-like standalone identifiers in uploaded private letters (not company GSTINs handled explicitly)
    (re.compile(r"(?<![A-Z0-9])[A-Z]{5}\d{4}[A-Z](?![A-Z0-9])"), "[REDACTED_PAN]"),
    # OTPs, UPI PINs, CVVs, passwords, bank account credentials
    (
        re.compile(
            r"((?:otp|one[- ]time[- ]password|upi\s*pin|mpin|cvv|card\s*pin|netbanking\s*password|account\s*password|passcode)\s*[:=\-]?\s*)([A-Za-z0-9\*#@!$%^&_\-]{3,16})",
            re.IGNORECASE,
        ),
        r"\1[REDACTED_CREDENTIAL]",
    ),
    (
        re.compile(
            r"((?:a/c|account\s*no|bank\s*account)\s*[:=\-#]?\s*)(\d{9,18})",
            re.IGNORECASE,
        ),
        r"\1[REDACTED_BANK_ACCOUNT]",
    ),
]


def redact_sensitive_applicant_pii(text: str) -> tuple[str, bool]:
    """Scrub OTPs, UPI PINs, PAN/Aadhaar, bank account numbers, and secrets before storage/LLM."""
    original = text or ""
    cleaned = redact_secrets(original)
    for pattern, replacement in _SENSITIVE_APPLICANT_PATTERNS:
        cleaned = pattern.sub(replacement, cleaned)
    return cleaned, (cleaned != original)


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _sanitize_filename(filename: str) -> str:
    base = Path(filename or "document.bin").name
    cleaned = re.sub(r"[^A-Za-z0-9._\-]", "_", base).strip("._")
    if not cleaned:
        cleaned = "document.bin"
    return cleaned[:160]


def validate_file_signature(
    raw: bytes,
    filename: str,
    declared_mime: str | None = None,
) -> tuple[str, str]:
    """Validate real magic bytes against extension allowlist and reject spoofed/executable files."""
    if not raw:
        raise TrustStorageValidationError("Uploaded file is empty.")

    safe_name = _sanitize_filename(filename)
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_EXTENSION_MIME_MAP:
        raise TrustStorageValidationError(
            f"Unsupported file extension '{ext or '(none)'}'. Allowed: PDF, PNG, JPG, WEBP, DOCX, XLSX, TXT, CSV."
        )

    head = raw[:32]
    for bad in _DISALLOWED_BINARY_PREFIXES:
        if head.startswith(bad):
            raise TrustStorageValidationError("Executable or script payloads are not permitted.")

    detected_mime: str | None = None
    if raw[:5] == b"%PDF-":
        detected_mime = "application/pdf"
    elif raw[:8] == b"\x89PNG\r\n\x1a\n":
        detected_mime = "image/png"
    elif raw[:3] == b"\xff\xd8\xff":
        detected_mime = "image/jpeg"
    elif len(raw) >= 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        detected_mime = "image/webp"
    elif raw[:4] == b"PK\x03\x04":
        try:
            with zipfile.ZipFile(io.BytesIO(raw)) as zf:
                names = zf.namelist()
                if any(name.startswith("/") or ".." in Path(name).parts for name in names):
                    raise TrustStorageValidationError("Invalid archive path traversal detected.")
                if ext == ".docx" and "word/document.xml" in names:
                    detected_mime = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                elif ext == ".xlsx" and "xl/workbook.xml" in names:
                    detected_mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                else:
                    raise TrustStorageValidationError("ZIP archive structure does not match declared DOCX/XLSX type.")
        except zipfile.BadZipFile as exc:
            raise TrustStorageValidationError("Corrupted DOCX/XLSX archive.") from exc
    elif ext in {".txt", ".csv"}:
        if b"\x00" in raw[:4096]:
            raise TrustStorageValidationError("Binary content rejected for text upload.")
        sample = raw[:4096].decode("utf-8", errors="ignore").lstrip().lower()
        if sample.startswith(("<!doctype", "<html", "<script", "<?xml")):
            raise TrustStorageValidationError("Active HTML/script markup rejected in text document.")
        detected_mime = "text/csv" if ext == ".csv" else "text/plain"

    if not detected_mime or detected_mime not in ALLOWED_EXTENSION_MIME_MAP[ext]:
        raise TrustStorageValidationError(
            f"File signature does not match extension '{ext}'. Rejecting potentially spoofed file."
        )

    if declared_mime:
        decl = declared_mime.split(";")[0].strip().lower()
        if decl and decl not in {"application/octet-stream"} and decl not in ALLOWED_EXTENSION_MIME_MAP[ext]:
            # Allow text/plain vs text/csv interoperability smoothly
            if not ({decl, detected_mime} <= {"text/plain", "text/csv"}):
                raise TrustStorageValidationError(
                    f"Declared MIME '{decl}' mismatches verified file signature '{detected_mime}'."
                )

    return safe_name, detected_mime


@dataclass
class SignedDocumentAccess:
    """Short-lived access URL payload returned strictly to the owning authenticated user."""

    document_id: str
    signed_url: str
    expires_in_seconds: int
    storage_provider: str


class TrustStorageService:
    """Handles private Supabase Storage `echo-trust-documents` uploads, signed URLs, and deletion."""

    def __init__(self, *, allow_local_fallback: bool | None = None) -> None:
        self._settings = get_settings()
        if allow_local_fallback is None:
            # Never silently fall back to ephemeral /tmp storage on Vercel cloud deployments!
            self._allow_local_fallback = (not IS_VERCEL) and self._settings.echo_env in {
                "test",
                "development",
            }
        else:
            self._allow_local_fallback = allow_local_fallback

    @property
    def is_cloud_configured(self) -> bool:
        return self._settings.is_supabase_storage_configured

    def _local_root(self) -> Path:
        root = self._settings.storage_path / "trust_private"
        root.mkdir(parents=True, exist_ok=True)
        return root

    def _assert_cloud_or_local(self) -> str:
        if self.is_cloud_configured:
            return "supabase_private"
        if self._allow_local_fallback:
            return "local_sandbox"
        raise TrustStorageConfigError(
            "Private cloud document storage is not configured: set SUPABASE_URL and backend-only "
            "SUPABASE_SERVICE_ROLE_KEY for private bucket 'echo-trust-documents'."
        )

    async def _supabase_upload(self, object_path: str, raw: bytes, content_type: str) -> None:
        supa_url = self._settings.active_supabase_url
        svc_key = self._settings.active_supabase_service_role_key
        bucket = self._settings.supabase_storage_bucket
        if not supa_url or not svc_key:
            raise TrustStorageConfigError("Supabase storage credentials not configured.")

        encoded_path = quote(object_path, safe="/")
        url = f"{supa_url}/storage/v1/object/{quote(bucket, safe='')}/{encoded_path}"
        headers = {
            "Authorization": f"Bearer {svc_key}",
            "apikey": svc_key,
            "Content-Type": content_type,
            "x-upsert": "false",
        }
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(url, content=raw, headers=headers)
        if resp.status_code >= 400:
            raise RuntimeError(
                f"Supabase private upload failed (HTTP {resp.status_code}): {redact_secrets(resp.text[:180])}"
            )

    async def _supabase_sign(self, object_path: str, expires_in: int) -> str:
        supa_url = self._settings.active_supabase_url
        svc_key = self._settings.active_supabase_service_role_key
        bucket = self._settings.supabase_storage_bucket
        if not supa_url or not svc_key:
            raise TrustStorageConfigError("Supabase storage credentials not configured.")

        encoded_path = quote(object_path, safe="/")
        url = f"{supa_url}/storage/v1/object/sign/{quote(bucket, safe='')}/{encoded_path}"
        headers = {
            "Authorization": f"Bearer {svc_key}",
            "apikey": svc_key,
            "Content-Type": "application/json",
        }
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(url, json={"expiresIn": expires_in}, headers=headers)
        if resp.status_code >= 400:
            raise RuntimeError(
                f"Supabase signed URL generation failed (HTTP {resp.status_code})."
            )
        data = resp.json()
        signed_rel = str(data.get("signedURL") or data.get("signedUrl") or "").strip()
        if not signed_rel:
            raise RuntimeError("Supabase did not return a signed URL.")
        if signed_rel.startswith("http"):
            return signed_rel
        if signed_rel.startswith("/storage/v1"):
            return f"{supa_url}{signed_rel}"
        return f"{supa_url}/storage/v1{signed_rel}"

    async def _supabase_delete(self, object_path: str) -> None:
        supa_url = self._settings.active_supabase_url
        svc_key = self._settings.active_supabase_service_role_key
        bucket = self._settings.supabase_storage_bucket
        if not supa_url or not svc_key:
            return
        encoded_path = quote(object_path, safe="/")
        url = f"{supa_url}/storage/v1/object/{quote(bucket, safe='')}/{encoded_path}"
        headers = {"Authorization": f"Bearer {svc_key}", "apikey": svc_key}
        async with httpx.AsyncClient(timeout=10.0) as client:
            await client.delete(url, headers=headers)

    def sign_local_token(self, document_id: str, user_id: str, expires_in: int) -> tuple[str, int]:
        exp = int((datetime.now(timezone.utc) + timedelta(seconds=expires_in)).timestamp())
        msg = f"{document_id}:{user_id}:{exp}".encode("utf-8")
        sig = hmac.new(self._settings.echo_jwt_secret.encode("utf-8"), msg, hashlib.sha256).hexdigest()
        return f"{exp}.{sig}", exp

    def verify_local_token(self, document_id: str, user_id: str, token: str) -> bool:
        try:
            exp_str, sig = token.split(".", 1)
            exp = int(exp_str)
        except (ValueError, TypeError):
            return False
        if exp < int(datetime.now(timezone.utc).timestamp()):
            return False
        expected_msg = f"{document_id}:{user_id}:{exp}".encode("utf-8")
        expected_sig = hmac.new(
            self._settings.echo_jwt_secret.encode("utf-8"), expected_msg, hashlib.sha256
        ).hexdigest()
        return hmac.compare_digest(sig, expected_sig)

    async def store_private_document(
        self,
        db: AsyncSession,
        *,
        user_id: str,
        filename: str,
        raw: bytes,
        declared_mime: str | None,
        consent_granted: bool,
        document_category: str = "other",
        investigation_id: str | None = None,
        retention_days: int | None = None,
    ) -> UploadedDocument:
        if not consent_granted:
            raise TrustStorageValidationError(
                "Explicit processing consent (`consent_granted=true`) is required before storing employment documents."
            )

        category = (document_category or "other").strip().lower()
        if category not in ALLOWED_DOCUMENT_CATEGORIES:
            category = "other"

        max_bytes = self._settings.echo_max_upload_mb * 1024 * 1024
        if len(raw) > max_bytes:
            raise TrustStorageValidationError(
                f"File exceeds maximum allowed size of {self._settings.echo_max_upload_mb}MB."
            )

        safe_name, detected_mime = validate_file_signature(raw, filename, declared_mime)
        provider = self._assert_cloud_or_local()

        doc_id = str(uuid4())
        object_path = f"{user_id}/{doc_id}_{safe_name}"
        if provider == "supabase_private":
            await self._supabase_upload(object_path, raw, detected_mime)
        else:
            target = (self._local_root() / object_path).resolve()
            if not str(target).startswith(str(self._local_root().resolve())):
                raise TrustStorageValidationError("Invalid storage object path.")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(raw)

        now = datetime.now(timezone.utc)
        days = retention_days or self._settings.echo_document_retention_days
        doc = UploadedDocument(
            id=doc_id,
            user_id=user_id,
            investigation_id=investigation_id,
            document_category=category,
            original_filename=safe_name[:255],
            declared_mime_type=(declared_mime or detected_mime)[:120],
            detected_mime_type=detected_mime[:120],
            size_bytes=len(raw),
            sha256=hashlib.sha256(raw).hexdigest(),
            storage_provider=provider,
            storage_bucket=self._settings.supabase_storage_bucket,
            storage_object_path=object_path,
            consent_granted=True,
            consent_recorded_at=now,
            retention_expires_at=now + timedelta(days=max(1, min(days, 365))),
            extraction_status="pending",
        )
        db.add(doc)
        await db.commit()
        await db.refresh(doc)
        return doc

    async def get_signed_access(
        self,
        db: AsyncSession,
        *,
        document_id: str,
        user_id: str,
        expires_in_seconds: int = 120,
    ) -> SignedDocumentAccess:
        doc = (
            await db.execute(
                select(UploadedDocument).where(
                    UploadedDocument.id == document_id,
                    UploadedDocument.user_id == user_id,
                    UploadedDocument.deleted_at.is_(None),
                )
            )
        ).scalar_one_or_none()
        if doc is None:
            raise PermissionError("Document not found or access denied.")

        if _ensure_utc(doc.retention_expires_at) <= datetime.now(timezone.utc):
            raise PermissionError("Document retention period expired; scheduled for deletion.")

        bounded_ttl = max(30, min(expires_in_seconds, 300))
        if doc.storage_provider == "supabase_private":
            signed_url = await self._supabase_sign(doc.storage_object_path, bounded_ttl)
        else:
            token, _ = self.sign_local_token(doc.id, user_id, bounded_ttl)
            signed_url = f"/api/v1/trust/documents/{doc.id}/download?token={token}"

        return SignedDocumentAccess(
            document_id=doc.id,
            signed_url=signed_url,
            expires_in_seconds=bounded_ttl,
            storage_provider=doc.storage_provider,
        )

    def read_local_bytes_if_valid(self, doc: UploadedDocument, user_id: str, token: str) -> bytes:
        if doc.user_id != user_id or doc.deleted_at is not None:
            raise PermissionError("Document access denied.")
        if doc.storage_provider != "local_sandbox":
            raise PermissionError("Local download unavailable for cloud objects; use signed URL.")
        if not self.verify_local_token(doc.id, user_id, token):
            raise PermissionError("Signed download token invalid or expired.")
        path = (self._local_root() / doc.storage_object_path).resolve()
        if not str(path).startswith(str(self._local_root().resolve())) or not path.exists():
            raise FileNotFoundError("Stored document missing.")
        return path.read_bytes()

    async def delete_document(
        self,
        db: AsyncSession,
        *,
        document_id: str,
        user_id: str,
    ) -> bool:
        doc = (
            await db.execute(
                select(UploadedDocument).where(
                    UploadedDocument.id == document_id,
                    UploadedDocument.user_id == user_id,
                )
            )
        ).scalar_one_or_none()
        if doc is None:
            return False

        if doc.storage_provider == "supabase_private":
            await self._supabase_delete(doc.storage_object_path)
        else:
            target = (self._local_root() / doc.storage_object_path).resolve()
            if str(target).startswith(str(self._local_root().resolve())) and target.exists():
                target.unlink(missing_ok=True)

        await db.delete(doc)
        await db.commit()
        return True

    async def purge_expired_documents(self, db: AsyncSession) -> int:
        now = datetime.now(timezone.utc)
        expired = (
            await db.execute(
                select(UploadedDocument).where(UploadedDocument.retention_expires_at <= now)
            )
        ).scalars().all()
        purged = 0
        for doc in expired:
            if doc.storage_provider == "supabase_private":
                await self._supabase_delete(doc.storage_object_path)
            else:
                target = (self._local_root() / doc.storage_object_path).resolve()
                if str(target).startswith(str(self._local_root().resolve())) and target.exists():
                    target.unlink(missing_ok=True)
            purged += 1
        if purged:
            await db.execute(
                delete(UploadedDocument).where(UploadedDocument.retention_expires_at <= now)
            )
            await db.commit()
        return purged
