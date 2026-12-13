"""Authentication, user identity, full data export, and account deletion endpoints."""

import re
import secrets
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
import httpx
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.client import resolve_user_gemini_key
from app.ai.groq_client import resolve_user_groq_key
from app.api.deps import get_current_user, get_optional_current_user
from app.api.v1.settings import serialize_user_settings
from app.core.config import IS_VERCEL, get_settings
from app.core.rate_limit import enforce_rate_limit
from app.core.security import create_access_token, hash_password, verify_password
from app.database.session import get_db
from app.models.character import CharacterPreference
from app.models.conversation import Conversation, Message
from app.models.governance import AuditLog, ModelUsage, Permission
from app.models.memory import Memory
from app.models.productivity import Project, Reminder, Task
from app.models.user import User, UserProfile, UserSettings
from app.schemas.all import (
    AuthResponse,
    LoginRequest,
    RegisterRequest,
    SupabaseExchangeRequest,
    UserOut,
    UserProfileOut,
    UserSettingsOut,
)
from app.services.audit import record_audit
from app.services.seed import bootstrap_user_defaults


router = APIRouter(prefix="/auth", tags=["auth"])


def _is_https_request(request: Request) -> bool:
    proto = (request.headers.get("x-forwarded-proto") or "").split(",")[0].strip().lower()
    return request.url.scheme == "https" or proto == "https" or IS_VERCEL


def _set_auth_cookie(response: Response, request: Request, token: str) -> None:
    response.set_cookie(
        "echo_token",
        token,
        httponly=True,
        samesite="lax",
        secure=_is_https_request(request),
        path="/",
        max_age=86400,
    )


def _clear_auth_cookie(response: Response, request: Request) -> None:
    response.delete_cookie(
        "echo_token",
        path="/",
        samesite="lax",
        secure=_is_https_request(request),
    )


async def _build_user_out(db: AsyncSession, user: User) -> UserOut:
    profile = (
        await db.execute(select(UserProfile).where(UserProfile.user_id == user.id))
    ).scalar_one_or_none()
    settings_row = (
        await db.execute(select(UserSettings).where(UserSettings.user_id == user.id))
    ).scalar_one_or_none()
    key_info = await resolve_user_gemini_key(db, user.id)
    groq_info = await resolve_user_groq_key(db, user.id)

    settings_out = (
        serialize_user_settings(settings_row, key_info, groq_info)
        if settings_row
        else None
    )

    return UserOut(
        id=user.id,
        email=user.email,
        username=user.username,
        supabase_user_id=user.supabase_user_id,
        is_active=user.is_active,
        created_at=user.created_at,
        profile=UserProfileOut.model_validate(profile) if profile else None,
        settings=settings_out,
    )


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
async def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
):
    await enforce_rate_limit(request, scope="auth_register", limit=20)
    email_norm = payload.email.lower().strip()
    username_norm = payload.username.lower().strip()

    existing = (
        await db.execute(
            select(User)
            .where(or_(User.email == email_norm, User.username == username_norm))
            .limit(1)
        )
    ).scalars().first()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with that email or username already exists.",
        )

    user = User(
        email=email_norm,
        username=username_norm,
        password_hash=hash_password(payload.password),
        is_active=True,
    )
    try:
        db.add(user)
        await db.flush()
        await bootstrap_user_defaults(db, user, payload.display_name or payload.username)
        await record_audit(
            db,
            user_id=user.id,
            event_type="auth_register",
            resource_type="user",
            resource_id=user.id,
            ip_address=request.client.host if request.client else None,
        )
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with that email or username already exists.",
        ) from exc

    await db.refresh(user)
    token = create_access_token(user.id, {"username": user.username})
    _set_auth_cookie(response, request, token)
    return AuthResponse(access_token=token, user=await _build_user_out(db, user))


@router.post("/login", response_model=AuthResponse)
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
):
    await enforce_rate_limit(request, scope="auth_login", limit=30)
    ident = payload.email_or_username.lower().strip()
    user = (
        await db.execute(
            select(User).where(or_(User.email == ident, User.username == ident))
        )
    ).scalar_one_or_none()
    if user is None or not verify_password(payload.password, user.password_hash):
        await record_audit(
            db,
            user_id=user.id if user else None,
            event_type="auth_login_failed",
            resource_type="user",
            status="failed",
            ip_address=request.client.host if request.client else None,
            details={"identifier": ident},
        )
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials.",
        )

    await record_audit(
        db,
        user_id=user.id,
        event_type="auth_login",
        resource_type="user",
        resource_id=user.id,
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()

    token = create_access_token(user.id, {"username": user.username})
    _set_auth_cookie(response, request, token)
    return AuthResponse(access_token=token, user=await _build_user_out(db, user))


@router.post("/local-workspace", response_model=AuthResponse)
async def local_workspace_session(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
):
    """Issue a local workstation session without a login wall when running in local desktop/dev mode."""
    settings = get_settings()
    client_host = (request.client.host if request.client else "").lower()
    is_loopback = client_host in {"127.0.0.1", "::1", "localhost", "testclient", ""}
    if not settings.echo_local_auto_workspace or IS_VERCEL or not is_loopback:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Automatic local workspace mode is disabled in this environment.",
        )

    local_email = "local@echo.workstation"
    local_username = "echo_operator"
    user = (
        await db.execute(
            select(User).where(or_(User.email == local_email, User.username == local_username))
        )
    ).scalar_one_or_none()
    if user is None:
        user = User(
            email=local_email,
            username=local_username,
            password_hash=hash_password(secrets.token_urlsafe(32)),
            is_active=True,
        )
        db.add(user)
        await db.flush()
        await bootstrap_user_defaults(db, user, "ECHO Operator")
        await record_audit(
            db,
            user_id=user.id,
            event_type="auth_local_workspace_created",
            resource_type="user",
            resource_id=user.id,
            ip_address=request.client.host if request.client else None,
        )
        await db.commit()
        await db.refresh(user)

    token = create_access_token(user.id, {"username": user.username, "local_workspace": True})
    _set_auth_cookie(response, request, token)
    return AuthResponse(access_token=token, user=await _build_user_out(db, user))


async def _verify_supabase_access_token(
    access_token: str, supabase_url: str, supabase_key: str
) -> dict:
    """Validate a Supabase user access token directly with Supabase Auth /auth/v1/user."""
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


async def _generate_unique_username(
    db: AsyncSession, email: str, preferred: str | None = None
) -> str:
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


@router.post("/supabase-exchange", response_model=AuthResponse)
async def supabase_exchange(
    payload: SupabaseExchangeRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
):
    """Verify a Supabase JWT, link supabase_user_id to ECHO User, sync profile, and set session cookie."""
    await enforce_rate_limit(request, scope="auth_supabase", limit=45)
    settings = get_settings()
    supabase_url = settings.active_supabase_url
    supabase_key = settings.active_supabase_key
    if not supabase_url or not supabase_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Supabase authentication is not configured on the backend.",
        )

    supa_user = await _verify_supabase_access_token(
        payload.access_token.strip(), supabase_url, supabase_key
    )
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

    user = (
        await db.execute(select(User).where(User.supabase_user_id == supabase_id).limit(1))
    ).scalars().first()
    created_new = False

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
        else:
            username = await _generate_unique_username(db, raw_email, preferred_username)
            user = User(
                email=raw_email,
                username=username,
                supabase_user_id=supabase_id,
                password_hash=hash_password(secrets.token_urlsafe(32)),
                is_active=True,
                is_verified=is_email_verified,
            )
            created_new = True
            db.add(user)
            await db.flush()
            await bootstrap_user_defaults(db, user, display_name)
            await db.flush()

    profile = (
        await db.execute(select(UserProfile).where(UserProfile.user_id == user.id))
    ).scalar_one_or_none()
    if profile is None:
        profile = UserProfile(
            user_id=user.id,
            display_name=display_name,
            avatar_url=avatar_url,
        )
        db.add(profile)
    else:
        if avatar_url:
            profile.avatar_url = avatar_url
        if not profile.display_name or profile.display_name == user.username:
            profile.display_name = display_name

    try:
        await record_audit(
            db,
            user_id=user.id,
            event_type="auth_supabase_register" if created_new else "auth_supabase_login",
            resource_type="user",
            resource_id=user.id,
            ip_address=request.client.host if request.client else None,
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
        if existing_retry is None or (
            existing_retry.supabase_user_id
            and existing_retry.supabase_user_id != supabase_id
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Account conflict while linking Supabase user.",
            ) from exc
        user = existing_retry

    await db.refresh(user)
    token = create_access_token(
        user.id, {"username": user.username, "supabase_user_id": supabase_id}
    )
    _set_auth_cookie(response, request, token)
    return AuthResponse(access_token=token, user=await _build_user_out(db, user))


@router.post("/logout")
async def logout(request: Request, response: Response):
    _clear_auth_cookie(response, request)
    return {"status": "logged_out"}


@router.get("/session")
async def session_status(
    user: User | None = Depends(get_optional_current_user),
    db: AsyncSession = Depends(get_db),
):
    if user is None:
        return {"authenticated": False, "user": None}
    return {"authenticated": True, "user": await _build_user_out(db, user)}


@router.get("/me", response_model=UserOut)
async def me(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await _build_user_out(db, user)


@router.get("/export")
async def export_user_data(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Export all user-owned data cleanly (excluding secrets/password hashes)."""
    profile = (await db.execute(select(UserProfile).where(UserProfile.user_id == user.id))).scalar_one_or_none()
    memories = (await db.execute(select(Memory).where(Memory.user_id == user.id))).scalars().all()
    tasks = (await db.execute(select(Task).where(Task.user_id == user.id))).scalars().all()
    reminders = (await db.execute(select(Reminder).where(Reminder.user_id == user.id))).scalars().all()
    projects = (await db.execute(select(Project).where(Project.user_id == user.id))).scalars().all()
    conversations = (await db.execute(select(Conversation).where(Conversation.user_id == user.id))).scalars().all()
    messages = (await db.execute(select(Message).where(Message.user_id == user.id))).scalars().all()
    permissions = (await db.execute(select(Permission).where(Permission.user_id == user.id))).scalars().all()
    char_prefs = (await db.execute(select(CharacterPreference).where(CharacterPreference.user_id == user.id))).scalars().all()
    usage = (await db.execute(select(ModelUsage).where(ModelUsage.user_id == user.id))).scalars().all()
    audits = (await db.execute(select(AuditLog).where(AuditLog.user_id == user.id).limit(200))).scalars().all()

    await record_audit(db, user_id=user.id, event_type="data_exported", resource_type="user", resource_id=user.id)
    await db.commit()

    return {
        "user": {
            "id": user.id,
            "email": user.email,
            "username": user.username,
            "supabase_user_id": user.supabase_user_id,
            "created_at": user.created_at.isoformat(),
        },
        "profile": UserProfileOut.model_validate(profile).model_dump() if profile else None,
        "memories": [{"id": m.id, "category": m.category, "title": m.title, "content": m.content, "created_at": m.created_at.isoformat()} for m in memories],
        "projects": [{"id": p.id, "name": p.name, "description": p.description, "status": p.status} for p in projects],
        "tasks": [{"id": t.id, "title": t.title, "status": t.status, "priority": t.priority} for t in tasks],
        "reminders": [{"id": r.id, "title": r.title, "remind_at": r.remind_at.isoformat(), "status": r.status} for r in reminders],
        "conversations": [{"id": c.id, "title": c.title, "surface": c.surface} for c in conversations],
        "messages_count": len(messages),
        "permissions": [{"scope": p.scope, "granted": p.granted} for p in permissions],
        "character_preferences": [{"character_id": cp.character_id, "custom_name": cp.custom_name, "personality": cp.personality_preset} for cp in char_prefs],
        "usage_records": len(usage),
        "audit_logs_sample": len(audits),
    }


@router.delete("/account")
async def delete_account(
    request: Request,
    response: Response,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await record_audit(db, user_id=user.id, event_type="account_deleted", resource_type="user", resource_id=user.id)
    await db.delete(user)
    await db.commit()
    _clear_auth_cookie(response, request)
    return {"status": "deleted"}
