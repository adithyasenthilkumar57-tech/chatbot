"""Verified Supabase JWT authentication and atomic ECHO User linking/provisioning."""

from __future__ import annotations

import asyncio
import re
import secrets
import uuid
import weakref

from fastapi import HTTPException, status
import httpx
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password
from app.models.user import User, UserProfile
from app.services.audit import record_audit
from app.services.seed import bootstrap_user_defaults


def deterministic_supabase_echo_id(supabase_id: str) -> str:
    """Generate a deterministic 36-char UUID for a Supabase user across serverless instances."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"echo:supabase:{supabase_id.strip()}"))


async def verify_supabase_access_token(
    access_token: str, supabase_url: str, supabase_key: str
) -> dict:
    """Verify a raw Supabase access token server-side via Supabase Auth /auth/v1/user."""
    headers = {
        "apikey": supabase_key,
        "Authorization": f"Bearer {access_token}",
    }
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(f"{supabase_url}/auth/v1/user", headers=headers)
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Unable to reach Supabase authentication service.",
        ) from exc

    if resp.status_code in {401, 403}:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired Supabase session.",
        )
    if resp.status_code >= 500:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Supabase authentication service is temporarily unavailable.",
        )
    if resp.status_code != 200:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not verify Supabase session.",
        )

    data = resp.json()
    if not isinstance(data, dict) or not data.get("id"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Supabase session returned an incomplete user identity.",
        )
    return data


async def generate_unique_username(
    db: AsyncSession, email: str, preferred: str | None = None
) -> str:
    """Generate a unique ECHO username derived from verified user metadata or email."""
    raw = (preferred or email.split("@", 1)[0] or "echo_user").lower().strip()
    cleaned = re.sub(r"[^a-z0-9_.\-]+", "_", raw).strip("._-")
    if len(cleaned) < 3:
        cleaned = f"{cleaned or 'echo'}_user"
    base = cleaned[:32]

    for attempt in range(10):
        candidate = base if attempt == 0 else f"{base[:26]}_{secrets.token_hex(3)}"
        exists = (
            await db.execute(select(User.id).where(User.username == candidate).limit(1))
        ).scalar_one_or_none()
        if exists is None:
            return candidate
    return f"echo_{secrets.token_hex(6)}"


def extract_verified_supabase_claims(supa_user: dict) -> dict:
    """Extract normalized identity and profile claims from a verified Supabase user payload."""
    supabase_id = str(supa_user["id"]).strip()[:64]
    raw_email = str(supa_user.get("email") or "").strip().lower()
    if not raw_email or "@" not in raw_email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Supabase account is missing a valid email address.",
        )

    user_meta = (
        supa_user.get("user_metadata")
        if isinstance(supa_user.get("user_metadata"), dict)
        else {}
    )
    app_meta = (
        supa_user.get("app_metadata")
        if isinstance(supa_user.get("app_metadata"), dict)
        else {}
    )
    identities = (
        supa_user.get("identities")
        if isinstance(supa_user.get("identities"), list)
        else []
    )
    identity_data = (
        identities[0].get("identity_data")
        if identities
        and isinstance(identities[0], dict)
        and isinstance(identities[0].get("identity_data"), dict)
        else {}
    )
    combined_meta = {**identity_data, **user_meta}

    provider = str(app_meta.get("provider") or "supabase").strip().lower()
    is_email_verified = bool(
        supa_user.get("email_confirmed_at")
        or supa_user.get("confirmed_at")
        or combined_meta.get("email_verified")
        or provider == "google"
    )

    display_name_raw = (
        combined_meta.get("full_name")
        or combined_meta.get("name")
        or combined_meta.get("preferred_username")
        or combined_meta.get("user_name")
        or raw_email.split("@", 1)[0]
    )
    display_name = str(display_name_raw).strip()[:120] or raw_email.split("@", 1)[0][:120]
    preferred_username = (
        str(combined_meta.get("preferred_username") or combined_meta.get("user_name") or "").strip()
        or None
    )

    avatar_raw = combined_meta.get("avatar_url") or combined_meta.get("picture")
    avatar_url: str | None = None
    if isinstance(avatar_raw, str):
        candidate_avatar = avatar_raw.strip()
        if candidate_avatar.startswith(("https://", "http://")):
            avatar_url = candidate_avatar[:512]

    return {
        "supabase_id": supabase_id,
        "email": raw_email,
        "provider": provider,
        "is_email_verified": is_email_verified,
        "display_name": display_name,
        "preferred_username": preferred_username,
        "avatar_url": avatar_url,
    }


async def _sync_user_profile(
    db: AsyncSession,
    user: User,
    *,
    display_name: str,
    avatar_url: str | None,
) -> None:
    profile = (
        await db.execute(select(UserProfile).where(UserProfile.user_id == user.id))
    ).scalar_one_or_none()
    if profile is None:
        db.add(
            UserProfile(
                user_id=user.id,
                display_name=display_name,
                avatar_url=avatar_url,
            )
        )
    else:
        if avatar_url and profile.avatar_url != avatar_url:
            profile.avatar_url = avatar_url
        if not profile.display_name or profile.display_name == user.username:
            profile.display_name = display_name


_supabase_provision_locks: "weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, dict[str, asyncio.Lock]]" = (
    weakref.WeakKeyDictionary()
)


def _get_supabase_provision_lock(supabase_id: str) -> asyncio.Lock:
    """Serialize concurrent OAuth provisioning per user within the active event loop."""
    loop = asyncio.get_running_loop()
    per_loop = _supabase_provision_locks.get(loop)
    if per_loop is None:
        per_loop = {}
        _supabase_provision_locks[loop] = per_loop
    lock = per_loop.get(supabase_id)
    if lock is None:
        lock = asyncio.Lock()
        per_loop[supabase_id] = lock
    return lock


async def resolve_or_provision_supabase_user(
    db: AsyncSession,
    supa_user: dict,
    *,
    client_ip: str | None = None,
    record_login_audit: bool = False,
) -> tuple[User, bool, str]:
    """Find, safely link, or atomically provision an active ECHO User from verified Supabase claims."""
    claims = extract_verified_supabase_claims(supa_user)
    async with _get_supabase_provision_lock(claims["supabase_id"]):
        return await _resolve_or_provision_supabase_user_locked(
            db,
            claims=claims,
            client_ip=client_ip,
            record_login_audit=record_login_audit,
        )


async def _resolve_or_provision_supabase_user_locked(
    db: AsyncSession,
    *,
    claims: dict,
    client_ip: str | None = None,
    record_login_audit: bool = False,
) -> tuple[User, bool, str]:
    supabase_id: str = claims["supabase_id"]
    raw_email: str = claims["email"]
    provider: str = claims["provider"]
    is_email_verified: bool = claims["is_email_verified"]
    display_name: str = claims["display_name"]
    preferred_username: str | None = claims["preferred_username"]
    avatar_url: str | None = claims["avatar_url"]

    created_new = False
    try:
        user = (
            await db.execute(select(User).where(User.supabase_user_id == supabase_id).limit(1))
        ).scalars().first()

        if user is not None:
            if not user.is_active:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="This ECHO account has been deactivated.",
                )
            if is_email_verified and raw_email != user.email:
                email_owner = (
                    await db.execute(
                        select(User.id).where(User.email == raw_email, User.id != user.id).limit(1)
                    )
                ).scalar_one_or_none()
                if email_owner is None:
                    user.email = raw_email
            if is_email_verified and not user.is_verified:
                user.is_verified = True
        else:
            existing_by_email = (
                await db.execute(select(User).where(User.email == raw_email).limit(1))
            ).scalars().first()
            if existing_by_email is not None:
                if (
                    existing_by_email.supabase_user_id
                    and existing_by_email.supabase_user_id != supabase_id
                ):
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="This email is already linked to another Supabase user.",
                    )
                if not is_email_verified:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Verify your email address in Supabase before linking this account.",
                    )
                if not existing_by_email.is_active:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="This ECHO account has been deactivated.",
                    )
                user = existing_by_email
                user.supabase_user_id = supabase_id
                user.is_verified = True
                await bootstrap_user_defaults(db, user, display_name, commit=False)
            else:
                username = await generate_unique_username(db, raw_email, preferred_username)
                candidate_id = deterministic_supabase_echo_id(supabase_id)
                id_taken = (
                    await db.execute(select(User.id).where(User.id == candidate_id).limit(1))
                ).scalar_one_or_none()
                user_kwargs: dict = {
                    "email": raw_email,
                    "username": username,
                    "supabase_user_id": supabase_id,
                    "password_hash": hash_password(secrets.token_urlsafe(32)),
                    "is_active": True,
                    "is_verified": is_email_verified,
                }
                if id_taken is None:
                    user_kwargs["id"] = candidate_id
                user = User(**user_kwargs)
                created_new = True
                db.add(user)
                await db.flush()
                await bootstrap_user_defaults(db, user, display_name, commit=False)

        await db.flush()
        await _sync_user_profile(db, user, display_name=display_name, avatar_url=avatar_url)

        if record_login_audit or created_new:
            await record_audit(
                db,
                user_id=user.id,
                event_type="auth_supabase_register" if created_new else "auth_supabase_login",
                resource_type="user",
                resource_id=user.id,
                ip_address=client_ip,
                details={"provider": provider, "supabase_user_id": supabase_id},
            )

        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        existing_retry = (
            await db.execute(
                select(User)
                .where(or_(User.supabase_user_id == supabase_id, User.email == raw_email))
                .limit(1)
            )
        ).scalars().first()
        if existing_retry is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Account conflict while linking Supabase user.",
            ) from exc
        if existing_retry.supabase_user_id and existing_retry.supabase_user_id != supabase_id:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This email is already linked to another Supabase user.",
            ) from exc
        if not existing_retry.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This ECHO account has been deactivated.",
            ) from exc

        user = existing_retry
        created_new = False
        if not user.supabase_user_id:
            if not is_email_verified:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Verify your email address in Supabase before linking this account.",
                ) from exc
            user.supabase_user_id = supabase_id
            user.is_verified = True
        await bootstrap_user_defaults(db, user, display_name, commit=False)
        await _sync_user_profile(db, user, display_name=display_name, avatar_url=avatar_url)
        await db.commit()

    await db.refresh(user)
    return user, created_new, provider
