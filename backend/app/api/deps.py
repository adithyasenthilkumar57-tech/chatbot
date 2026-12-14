"""FastAPI dependencies for authenticated user lookup and strict user isolation."""

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import decode_access_token
from app.database.session import get_db
from app.models.user import User
from app.services.supabase_auth import (
    resolve_or_provision_supabase_user,
    verify_supabase_access_token,
)


bearer_scheme = HTTPBearer(auto_error=False)


def _looks_like_jwt(token: str | None) -> bool:
    return bool(token and token.count(".") == 2 and len(token) >= 16)


async def _recover_from_supabase_token(
    supa_token: str | None,
    *,
    expected_supabase_id: str | None,
    client_ip: str | None,
    db: AsyncSession,
    raise_on_error: bool,
) -> User | None:
    settings = get_settings()
    if (
        not _looks_like_jwt(supa_token)
        or not settings.active_supabase_url
        or not settings.active_supabase_key
    ):
        return None

    try:
        supa_user = await verify_supabase_access_token(
            supa_token.strip(),
            settings.active_supabase_url,
            settings.active_supabase_key,
        )
        verified_supa_id = str(supa_user["id"]).strip()
        if expected_supabase_id and verified_supa_id != expected_supabase_id.strip():
            if raise_on_error:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Session mismatch. Please sign in again.",
                )
            return None
        user, _, _ = await resolve_or_provision_supabase_user(
            db,
            supa_user,
            client_ip=client_ip,
            record_login_audit=False,
        )
        return user
    except HTTPException:
        if raise_on_error:
            raise
        return None


async def _resolve_request_user(
    credentials: HTTPAuthorizationCredentials | None,
    request: Request | None,
    db: AsyncSession,
    *,
    raise_on_error: bool,
) -> User | None:
    token: str | None = credentials.credentials if credentials else None
    credentials_provided = credentials is not None
    if not token and request is not None:
        token = request.cookies.get("echo_token")

    supa_header_token: str | None = (
        request.headers.get("x-supabase-access-token") if request is not None else None
    )
    supa_candidate = (supa_header_token or "").strip() or None
    client_ip = request.client.host if request is not None and request.client else None

    if not token and not supa_candidate:
        if raise_on_error:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required.",
            )
        return None

    if token:
        try:
            payload = decode_access_token(token)
            user_id = payload.get("sub")
            if not user_id:
                raise ValueError("Missing subject")
        except (jwt.PyJWTError, ValueError):
            recovered = await _recover_from_supabase_token(
                supa_candidate or (token if credentials_provided else None),
                expected_supabase_id=None,
                client_ip=client_ip,
                db=db,
                raise_on_error=raise_on_error,
            )
            if recovered is not None:
                return recovered
            if raise_on_error:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid or expired session token.",
                )
            return None

        user = (
            await db.execute(select(User).where(User.id == user_id))
        ).scalar_one_or_none()
        if user is not None:
            if not user.is_active:
                if raise_on_error:
                    raise HTTPException(
                        status_code=status.HTTP_401_UNAUTHORIZED,
                        detail="Account not found or inactive.",
                    )
                return None
            return user

        token_supa_id = payload.get("supabase_user_id")
        if token_supa_id:
            user_by_supa = (
                await db.execute(
                    select(User).where(User.supabase_user_id == str(token_supa_id).strip()).limit(1)
                )
            ).scalars().first()
            if user_by_supa is not None:
                if not user_by_supa.is_active:
                    if raise_on_error:
                        raise HTTPException(
                            status_code=status.HTTP_401_UNAUTHORIZED,
                            detail="Account not found or inactive.",
                        )
                    return None
                return user_by_supa

        recovered = await _recover_from_supabase_token(
            supa_candidate,
            expected_supabase_id=str(token_supa_id) if token_supa_id else None,
            client_ip=client_ip,
            db=db,
            raise_on_error=raise_on_error,
        )
        if recovered is not None:
            return recovered

        if raise_on_error:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Account not found or inactive.",
            )
        return None

    recovered = await _recover_from_supabase_token(
        supa_candidate,
        expected_supabase_id=None,
        client_ip=client_ip,
        db=db,
        raise_on_error=raise_on_error,
    )
    if recovered is not None:
        return recovered

    if raise_on_error:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )
    return None


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    request: Request = None,  # type: ignore[assignment]
    db: AsyncSession = Depends(get_db),
) -> User:
    user = await _resolve_request_user(
        credentials, request, db, raise_on_error=True
    )
    assert user is not None
    return user


def is_user_admin(user: User) -> bool:
    """Return True when the user holds DB admin privilege or matches ECHO_ADMIN_EMAILS."""
    if bool(getattr(user, "is_admin", False)):
        return True
    admin_emails = get_settings().admin_emails_set
    if admin_emails and (user.email or "").strip().lower() in admin_emails:
        return True
    return False


async def require_admin_user(
    user: User = Depends(get_current_user),
) -> User:
    if not is_user_admin(user):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator access required for server provider management.",
        )
    return user


async def get_optional_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    request: Request = None,  # type: ignore[assignment]
    db: AsyncSession = Depends(get_db),
) -> User | None:
    return await _resolve_request_user(
        credentials, request, db, raise_on_error=False
    )


async def ensure_owned_record(
    db: AsyncSession,
    model,
    record_id: str | None,
    user_id: str,
    label: str = "Record",
) -> str | None:
    """Verify an optional foreign key ID exists and belongs to the authenticated user."""
    if not record_id:
        return None
    row = (
        await db.execute(
            select(model.id).where(model.id == record_id, model.user_id == user_id).limit(1)
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"{label} not found or access denied.",
        )
    return record_id
