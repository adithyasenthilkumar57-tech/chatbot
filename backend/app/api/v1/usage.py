"""Model usage analytics dashboard endpoint."""

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.database.session import get_db
from app.models.governance import ModelUsage
from app.models.user import User


router = APIRouter(prefix="/usage", tags=["usage"])


@router.get("/summary")
async def usage_summary(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    rows = (
        await db.execute(
            select(ModelUsage)
            .where(ModelUsage.user_id == user.id)
            .order_by(ModelUsage.created_at.desc())
            .limit(200)
        )
    ).scalars().all()

    total_tokens = sum(r.total_tokens for r in rows)
    total_requests = len(rows)
    errors = sum(1 for r in rows if r.status != "success")
    avg_latency = int(sum(r.latency_ms for r in rows) / total_requests) if total_requests else 0

    by_model: dict[str, dict[str, int]] = {}
    for r in rows:
        bucket = by_model.setdefault(r.model_name, {"requests": 0, "tokens": 0})
        bucket["requests"] += 1
        bucket["tokens"] += r.total_tokens

    return {
        "total_requests": total_requests,
        "total_tokens": total_tokens,
        "error_count": errors,
        "avg_latency_ms": avg_latency,
        "by_model": by_model,
        "recent": [
            {
                "id": r.id,
                "model_name": r.model_name,
                "feature": r.feature,
                "total_tokens": r.total_tokens,
                "latency_ms": r.latency_ms,
                "status": r.status,
                "created_at": r.created_at,
            }
            for r in rows[:25]
        ],
    }
