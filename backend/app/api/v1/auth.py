"""Authentication, user identity, full data export, and account deletion endpoints."""

import secrets
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.client import resolve_user_gemini_key
from app.ai.groq_client import resolve_user_groq_key
from app.api.deps import get_current_user, get_optional_current_user, is_user_admin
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
from app.services.google_sheets import (
    build_login_event_id,
    extract_supabase_session_hint,
    record_login_to_google_sheets,
)
from app.services.seed import bootstrap_user_defaults
from app.services.supabase_auth import (
    resolve_or_provision_supabase_user,
    verify_supabase_access_token as _verify_supabase_access_token,
)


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
        is_admin=is_user_admin(user),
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
    user_out = await _build_user_out(db, user)
    await _log_auth_to_google_sheets(
        user,
        user_out,
        provider="email",
        event_type="register",
    )
    return AuthResponse(access_token=token, user=user_out)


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
    user_out = await _build_user_out(db, user)
    await _log_auth_to_google_sheets(
        user,
        user_out,
        provider="email",
        event_type="login",
    )
    return AuthResponse(access_token=token, user=user_out)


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


async def _log_auth_to_google_sheets(
    user: User,
    user_out: UserOut,
    *,
    provider: str,
    event_type: str,
    session_hint: str | None = None,
) -> None:
    """Safely record verified user & login activity to Google Sheets without interrupting auth."""
    display_name = (user_out.profile.display_name if user_out.profile else None) or user.username
    dedup_scope = "supabase_session" if session_hint else event_type
    try:
        await record_login_to_google_sheets(
            supabase_user_id=user.supabase_user_id,
            echo_user_id=user.id,
            email=user.email,
            name=display_name,
            provider=provider,
            created_at=user.created_at,
            event_type=event_type,
            event_id=build_login_event_id(
                user_id=user.supabase_user_id or user.id,
                event_type=dedup_scope,
                session_hint=session_hint,
            ),
        )
    except Exception:
        pass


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

    raw_supa_token = payload.access_token.strip()
    supa_user = await _verify_supabase_access_token(
        raw_supa_token, supabase_url, supabase_key
    )
    user, created_new, supa_provider = await resolve_or_provision_supabase_user(
        db,
        supa_user,
        client_ip=request.client.host if request.client else None,
        record_login_audit=True,
    )
    token = create_access_token(
        user.id,
        {
            "username": user.username,
            "supabase_user_id": user.supabase_user_id,
        },
    )
    _set_auth_cookie(response, request, token)
    user_out = await _build_user_out(db, user)
    provider_label = (supa_provider or "supabase").strip().lower()
    event_type = f"{provider_label}_signup" if created_new else f"{provider_label}_login"
    await _log_auth_to_google_sheets(
        user,
        user_out,
        provider=provider_label,
        event_type=event_type,
        session_hint=extract_supabase_session_hint(raw_supa_token),
    )
    return AuthResponse(access_token=token, user=user_out)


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
