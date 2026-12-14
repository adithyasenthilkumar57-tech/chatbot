"""Integrations registry and real health verification endpoints."""

from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.client import GeminiClientService, resolve_user_gemini_key
from app.api.deps import get_current_user
from app.database.session import get_db
from app.models.governance import Integration
from app.models.user import User


router = APIRouter(prefix="/integrations", tags=["integrations"])


@router.get("")
async def list_integrations(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    rows = (
        await db.execute(select(Integration).where(Integration.user_id == user.id))
    ).scalars().all()
    key_info = await resolve_user_gemini_key(db, user.id)
    results = []
    for r in rows:
        status_val = r.status
        if r.provider == "gemini":
            status_val = "connected" if key_info.api_key else "requires_config"
        results.append(
            {
                "id": r.id,
                "provider": r.provider,
                "display_name": r.display_name,
                "status": status_val,
                "capabilities": r.capabilities_json,
                "last_checked_at": r.last_checked_at,
            }
        )
    return {"integrations": results}


@router.post("/{provider}/check")
async def check_integration(
    provider: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    integ = (
        await db.execute(
            select(Integration).where(
                Integration.user_id == user.id, Integration.provider == provider
            )
        )
    ).scalar_one_or_none()
    if integ is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Integration not found.")

    integ.last_checked_at = datetime.now(timezone.utc)
    if provider == "gemini":
        key_info = await resolve_user_gemini_key(db, user.id)
        if not key_info.api_key:
            integ.status = "requires_config"
            await db.commit()
            return {
                "provider": provider,
                "status": "requires_config",
                "detail": "Central backend GEMINI_API_KEY is not configured. Contact an administrator.",
            }
        try:
            res = await GeminiClientService(key_info.api_key).validate_connection()
            integ.status = "connected"
            await db.commit()
            return {"provider": provider, "status": "connected", "details": res}
        except Exception as exc:
            integ.status = "error"
            await db.commit()
            return {"provider": provider, "status": "error", "detail": type(exc).__name__}

    await db.commit()
    return {"provider": provider, "status": integ.status}
