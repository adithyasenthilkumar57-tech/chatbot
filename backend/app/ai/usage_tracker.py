"""Record Gemini API usage, token metrics, and latency into `model_usage`."""

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.governance import ModelUsage


async def log_model_usage(
    db: AsyncSession,
    *,
    user_id: str,
    conversation_id: str | None,
    model_name: str,
    feature: str,
    input_tokens: int,
    output_tokens: int,
    total_tokens: int,
    latency_ms: int,
    status: str = "success",
    error_code: str | None = None,
) -> None:
    db.add(
        ModelUsage(
            user_id=user_id,
            conversation_id=conversation_id,
            model_name=model_name,
            feature=feature,
            input_tokens=max(0, input_tokens),
            output_tokens=max(0, output_tokens),
            total_tokens=max(0, total_tokens or (input_tokens + output_tokens)),
            latency_ms=max(0, latency_ms),
            status=status,
            error_code=error_code,
        )
    )
    await db.commit()
