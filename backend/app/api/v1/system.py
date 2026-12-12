"""System telemetry, open desktop windows, and permission-gated OS controls."""

import asyncio
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.database.session import get_db
from app.hands.system_monitor import get_system_telemetry
from app.hands.windows_control import ALLOWLISTED_APPS, list_open_windows
from app.models.user import User
from app.schemas.all import BrightnessAdjustRequest, VolumeAdjustRequest
from app.tools.executor import propose_or_execute_tool


router = APIRouter(prefix="/system", tags=["system"])


@router.get("/telemetry")
async def read_system_telemetry(_user: User = Depends(get_current_user)):
    telemetry = await asyncio.to_thread(get_system_telemetry)
    return {
        "telemetry": telemetry,
        "allowlisted_apps": sorted(ALLOWLISTED_APPS.keys()),
    }


@router.get("/windows")
async def read_open_windows(_user: User = Depends(get_current_user)):
    windows = list_open_windows()
    return {"windows": windows}


@router.post("/volume")
async def request_volume_change(
    payload: VolumeAdjustRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await propose_or_execute_tool(
        db,
        user_id=user.id,
        tool_name="set_system_volume",
        arguments={"action": payload.action, "steps": payload.steps},
    )


@router.post("/brightness")
async def request_brightness_change(
    payload: BrightnessAdjustRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await propose_or_execute_tool(
        db,
        user_id=user.id,
        tool_name="set_display_brightness",
        arguments={"percent": payload.percent},
    )
