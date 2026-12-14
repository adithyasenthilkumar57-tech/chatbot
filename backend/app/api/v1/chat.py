"""Conversations, SSE streaming chat, regenerate/edit turns, and message feedback routes."""

import json
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.conversation_manager import stream_conversation_reply
from app.api.deps import ensure_owned_record, get_current_user
from app.core.config import get_settings
from app.core.rate_limit import enforce_rate_limit
from app.database.session import get_db
from app.models.conversation import Conversation, Feedback, Message
from app.models.productivity import Project
from app.models.user import User
from app.schemas.all import (
    ChatSendRequest,
    ConversationCreate,
    ConversationOut,
    ConversationUpdateRequest,
    DirectChatRequest,
    EditMessageRequest,
    FeedbackCreate,
    MessageOut,
    RegenerateRequest,
)


router = APIRouter(tags=["chat"])


async def _get_owned_conversation(
    db: AsyncSession, *, conversation_id: str, user_id: str
) -> Conversation:
    conv = (
        await db.execute(
            select(Conversation).where(
                Conversation.id == conversation_id,
                Conversation.user_id == user_id,
            )
        )
    ).scalar_one_or_none()
    if conv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
    return conv


@router.get("/conversations", response_model=list[ConversationOut])
async def list_conversations(
    q: str | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = (
        select(Conversation)
        .where(Conversation.user_id == user.id, Conversation.is_archived.is_(False))
        .order_by(Conversation.last_message_at.desc())
        .limit(80)
    )
    rows = (await db.execute(stmt)).scalars().all()
    if q and q.strip():
        needle = q.strip().lower()
        rows = [c for c in rows if needle in c.title.lower()]
    return [ConversationOut.model_validate(c) for c in rows]


@router.post("/conversations", response_model=ConversationOut, status_code=status.HTTP_201_CREATED)
async def create_conversation(
    payload: ConversationCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await ensure_owned_record(db, Project, payload.project_id, user.id, "Project")
    conv = Conversation(
        user_id=user.id,
        title=payload.title or "New Conversation",
        project_id=payload.project_id,
        character_id=payload.character_id,
        surface=payload.surface,
    )
    db.add(conv)
    await db.commit()
    await db.refresh(conv)
    return ConversationOut.model_validate(conv)


@router.get("/conversations/{conversation_id}", response_model=ConversationOut)
async def get_conversation(
    conversation_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    conv = await _get_owned_conversation(db, conversation_id=conversation_id, user_id=user.id)
    return ConversationOut.model_validate(conv)


@router.patch("/conversations/{conversation_id}", response_model=ConversationOut)
async def rename_conversation(
    conversation_id: str,
    payload: ConversationUpdateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    conv = await _get_owned_conversation(db, conversation_id=conversation_id, user_id=user.id)
    conv.title = payload.title.strip()
    await db.commit()
    await db.refresh(conv)
    return ConversationOut.model_validate(conv)


@router.get("/conversations/{conversation_id}/messages", response_model=list[MessageOut])
async def list_messages(
    conversation_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _get_owned_conversation(db, conversation_id=conversation_id, user_id=user.id)
    rows = (
        await db.execute(
            select(Message)
            .where(Message.conversation_id == conversation_id, Message.user_id == user.id)
            .order_by(Message.created_at.asc())
        )
    ).scalars().all()
    return [MessageOut.model_validate(m) for m in rows]


@router.delete("/conversations/{conversation_id}")
async def delete_conversation(
    conversation_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    conv = await _get_owned_conversation(db, conversation_id=conversation_id, user_id=user.id)
    await db.delete(conv)
    await db.commit()
    return {"status": "deleted", "id": conversation_id}


def _sse_response(iterator):
    return StreamingResponse(
        iterator,
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/conversations/{conversation_id}/stream")
async def stream_message(
    conversation_id: str,
    payload: ChatSendRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await enforce_rate_limit(
        request,
        scope="chat_stream",
        limit=get_settings().echo_ai_rate_limit_per_minute,
        user_id=user.id,
    )
    conv = await _get_owned_conversation(db, conversation_id=conversation_id, user_id=user.id)

    if payload.project_id and conv.project_id != payload.project_id:
        await ensure_owned_record(db, Project, payload.project_id, user.id, "Project")
        conv.project_id = payload.project_id
        await db.commit()

    return _sse_response(
        stream_conversation_reply(
            db,
            user=user,
            conversation=conv,
            user_text=payload.content,
            surface=payload.surface,
            requested_provider=None if payload.provider == "auto" else payload.provider,
            requested_model=payload.model,
            attachment_ids=payload.attachment_ids,
            include_memory=payload.include_memory,
            web_search=payload.web_search,
        )
    )


@router.post("/conversations/{conversation_id}/regenerate")
async def regenerate_last_reply(
    conversation_id: str,
    payload: RegenerateRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await enforce_rate_limit(
        request,
        scope="chat_stream",
        limit=get_settings().echo_ai_rate_limit_per_minute,
        user_id=user.id,
    )
    conv = await _get_owned_conversation(db, conversation_id=conversation_id, user_id=user.id)

    rows = (
        await db.execute(
            select(Message)
            .where(Message.conversation_id == conversation_id, Message.user_id == user.id)
            .order_by(Message.created_at.asc())
        )
    ).scalars().all()

    last_user_msg = next((m for m in reversed(rows) if m.role == "user"), None)
    if last_user_msg is None:
        raise HTTPException(status_code=400, detail="No user message found to regenerate.")

    # Remove assistant/system messages generated at/after the last user message cleanly
    trailing_ids = [
        m.id
        for m in rows
        if m.created_at >= last_user_msg.created_at and m.id != last_user_msg.id
    ]
    if trailing_ids:
        await db.execute(delete(Message).where(Message.id.in_(trailing_ids)))
        await db.commit()

    return _sse_response(
        stream_conversation_reply(
            db,
            user=user,
            conversation=conv,
            user_text=last_user_msg.content,
            surface=conv.surface,
            requested_provider=None if payload.provider == "auto" else payload.provider,
            requested_model=payload.model,
            web_search=payload.web_search,
            existing_user_message=last_user_msg,
        )
    )


@router.post("/conversations/{conversation_id}/messages/{message_id}/edit")
async def edit_and_resend_message(
    conversation_id: str,
    message_id: str,
    payload: EditMessageRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await enforce_rate_limit(
        request,
        scope="chat_stream",
        limit=get_settings().echo_ai_rate_limit_per_minute,
        user_id=user.id,
    )
    conv = await _get_owned_conversation(db, conversation_id=conversation_id, user_id=user.id)

    target_msg = (
        await db.execute(
            select(Message).where(
                Message.id == message_id,
                Message.conversation_id == conversation_id,
                Message.user_id == user.id,
            )
        )
    ).scalar_one_or_none()
    if target_msg is None or target_msg.role != "user":
        raise HTTPException(status_code=404, detail="Editable user message not found.")

    target_msg.content = payload.content.strip()
    rows = (
        await db.execute(
            select(Message)
            .where(Message.conversation_id == conversation_id, Message.user_id == user.id)
            .order_by(Message.created_at.asc())
        )
    ).scalars().all()
    trailing_ids = [
        m.id
        for m in rows
        if m.created_at >= target_msg.created_at and m.id != target_msg.id
    ]
    if trailing_ids:
        await db.execute(delete(Message).where(Message.id.in_(trailing_ids)))
    await db.commit()
    await db.refresh(target_msg)

    return _sse_response(
        stream_conversation_reply(
            db,
            user=user,
            conversation=conv,
            user_text=target_msg.content,
            surface=conv.surface,
            requested_provider=None if payload.provider == "auto" else payload.provider,
            requested_model=payload.model,
            web_search=payload.web_search,
            existing_user_message=target_msg,
        )
    )


@router.post("/chat/stream")
async def direct_chat_stream(
    payload: DirectChatRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await enforce_rate_limit(
        request,
        scope="chat_stream",
        limit=get_settings().echo_ai_rate_limit_per_minute,
        user_id=user.id,
    )
    if payload.conversation_id:
        conv = await _get_owned_conversation(
            db, conversation_id=payload.conversation_id, user_id=user.id
        )
    else:
        await ensure_owned_record(db, Project, payload.project_id, user.id, "Project")
        conv = Conversation(
            user_id=user.id,
            title=payload.content.strip()[:72] or "New Conversation",
            project_id=payload.project_id,
            surface=payload.surface,
        )
        db.add(conv)
        await db.commit()
        await db.refresh(conv)

    return _sse_response(
        stream_conversation_reply(
            db,
            user=user,
            conversation=conv,
            user_text=payload.content,
            surface=payload.surface,
            requested_provider=None if payload.provider == "auto" else payload.provider,
            requested_model=payload.model,
            attachment_ids=payload.attachment_ids,
            include_memory=payload.include_memory,
            web_search=payload.web_search,
        )
    )


@router.post("/chat")
async def direct_chat_json(
    payload: DirectChatRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Non-streaming chat convenience wrapper backed by the exact same AI Provider Manager."""
    await enforce_rate_limit(
        request,
        scope="chat_stream",
        limit=get_settings().echo_ai_rate_limit_per_minute,
        user_id=user.id,
    )
    if payload.conversation_id:
        conv = await _get_owned_conversation(
            db, conversation_id=payload.conversation_id, user_id=user.id
        )
    else:
        await ensure_owned_record(db, Project, payload.project_id, user.id, "Project")
        conv = Conversation(
            user_id=user.id,
            title=payload.content.strip()[:72] or "New Conversation",
            project_id=payload.project_id,
            surface=payload.surface,
        )
        db.add(conv)
        await db.commit()
        await db.refresh(conv)

    full_text = ""
    meta: dict = {"conversation_id": conv.id}
    async for raw_evt in stream_conversation_reply(
        db,
        user=user,
        conversation=conv,
        user_text=payload.content,
        surface=payload.surface,
        requested_provider=None if payload.provider == "auto" else payload.provider,
        requested_model=payload.model,
        attachment_ids=payload.attachment_ids,
        include_memory=payload.include_memory,
        web_search=payload.web_search,
    ):
        for line in raw_evt.splitlines():
            if line.startswith("data: "):
                try:
                    data = json.loads(line[6:])
                    if "text" in data:
                        full_text += data["text"]
                    elif "message_id" in data or "failures" in data:
                        meta.update(data)
                except Exception:
                    pass
    return {"conversation_id": conv.id, "content": full_text, **meta}


@router.post("/feedback", status_code=status.HTTP_201_CREATED)
async def submit_feedback(
    payload: FeedbackCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await ensure_owned_record(db, Message, payload.message_id, user.id, "Message")
    fb = Feedback(
        user_id=user.id,
        message_id=payload.message_id,
        rating=payload.rating,
        category=payload.category,
        comment=payload.comment,
    )
    db.add(fb)
    await db.commit()
    return {"status": "recorded", "id": fb.id}
