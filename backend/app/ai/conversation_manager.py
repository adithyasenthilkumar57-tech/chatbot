"""Streaming conversation orchestration with Gemini function calling, persistence, and permission gating."""

from collections.abc import AsyncIterator
from datetime import datetime, timezone
import json
import time
from typing import Any

from google.genai import types
from google.genai.errors import APIError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.client import GeminiClientService, resolve_user_gemini_key
from app.ai.context_manager import assemble_user_context
from app.ai.models_registry import get_fallback_models, resolve_chat_model
from app.ai.prompt_manager import build_system_instruction
from app.ai.providers import stream_openai_compatible
from app.ai.safety import (
    default_safety_settings,
    infer_animation_state,
    sanitize_assistant_output,
)
from app.ai.tool_registry import get_gemini_tool_declarations
from app.ai.usage_tracker import log_model_usage
from app.core.logging import redact_secrets
from app.core.security import sanitize_untrusted_text
from app.models.conversation import Attachment, Conversation, Message
from app.models.user import User
from app.tools.executor import propose_or_execute_tool


def _sse_event(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


async def stream_conversation_reply(
    db: AsyncSession,
    *,
    user: User,
    conversation: Conversation,
    user_text: str,
    surface: str = "workspace",
    requested_model: str | None = None,
    attachment_ids: list[str] | None = None,
    include_memory: bool = True,
) -> AsyncIterator[str]:
    start_ts = time.perf_counter()

    # 1. Persist the user's message immediately
    user_msg = Message(
        conversation_id=conversation.id,
        user_id=user.id,
        role="user",
        content=user_text,
        metadata_json={"surface": surface, "attachment_ids": attachment_ids or []},
    )
    db.add(user_msg)
    conversation.last_message_at = datetime.now(timezone.utc)
    if conversation.title == "New Conversation" and user_text.strip():
        conversation.title = user_text.strip()[:72]
    await db.commit()
    await db.refresh(user_msg)

    yield _sse_event("meta", {"conversation_id": conversation.id, "user_message_id": user_msg.id})
    yield _sse_event("state", {"animation_state": "THINKING"})

    # 2. Assemble user context, operational mode, and knowledge RAG first
    ctx = await assemble_user_context(
        db,
        user=user,
        query=user_text,
        project_id=conversation.project_id,
        include_memory=include_memory,
    )
    ai_provider = ctx.get("ai_provider", "gemini")

    # 3. Resolve Gemini API key only when using Gemini primary provider
    key_info = await resolve_user_gemini_key(db, user.id)
    if ai_provider == "gemini" and not key_info.api_key:
        msg_text = (
            "Gemini API key is not connected yet. Add `GEMINI_API_KEY` in your backend `.env` "
            "or securely save your API key under **Settings -> Gemini AI** to enable live responses."
        )
        assistant_msg = Message(
            conversation_id=conversation.id,
            user_id=user.id,
            role="assistant",
            content=msg_text,
            model_used="unconfigured",
            animation_state="NOTIFICATION",
            metadata_json={"error_code": "GEMINI_KEY_MISSING"},
        )
        db.add(assistant_msg)
        await db.commit()
        await db.refresh(assistant_msg)
        yield _sse_event("state", {"animation_state": "NOTIFICATION"})
        yield _sse_event("token", {"text": msg_text})
        yield _sse_event(
            "done",
            {
                "message_id": assistant_msg.id,
                "animation_state": "NOTIFICATION",
                "model": "unconfigured",
                "requires_api_key": True,
            },
        )
        return

    model_name = resolve_chat_model(requested_model, ctx.get("preferred_model"))
    system_instruction = build_system_instruction(
        character_name=ctx["character_name"],
        personality_preset=ctx["personality_preset"],
        custom_personality_prompt=ctx["custom_personality_prompt"],
        interaction_style=ctx["interaction_style"],
        operation_mode=ctx["operation_mode"],
        echo_mode=ctx.get("echo_mode", "general"),
        user_display_name=ctx["display_name"],
        language=ctx["language"],
        context_block=ctx["context_block"],
    )

    history_rows = (
        await db.execute(
            select(Message)
            .where(Message.conversation_id == conversation.id)
            .order_by(Message.created_at.asc())
            .limit(24)
        )
    ).scalars().all()

    attachment_blocks: list[str] = []
    if attachment_ids:
        att_rows = (
            await db.execute(
                select(Attachment).where(
                    Attachment.user_id == user.id,
                    Attachment.id.in_(attachment_ids),
                )
            )
        ).scalars().all()
        for att in att_rows:
            att.message_id = user_msg.id
            if att.extracted_text_preview:
                attachment_blocks.append(
                    sanitize_untrusted_text(att.extracted_text_preview, source_label=att.filename)
                )
        await db.commit()

    contents: list[types.Content] = []
    for row in history_rows:
        role = "model" if row.role == "assistant" else "user"
        text_val = row.content
        if row.id == user_msg.id and attachment_blocks:
            text_val = f"{text_val}\n\nAttached files:\n" + "\n\n".join(attachment_blocks)
        contents.append(types.Content(role=role, parts=[types.Part.from_text(text=text_val)]))

    config = types.GenerateContentConfig(
        system_instruction=system_instruction,
        tools=get_gemini_tool_declarations(),
        safety_settings=default_safety_settings(),
        temperature=0.65,
    )

    accumulated_text = ""
    proposed_tools: list[dict[str, Any]] = []
    tool_calls_found: list[Any] = []
    input_tokens = 0
    output_tokens = 0
    total_tokens = 0
    used_model = (
        (ctx.get("local_llm_model") or "local-llm")
        if ai_provider != "gemini"
        else model_name
    )

    try:
        yield _sse_event("state", {"animation_state": "SPEAKING"})
        if ai_provider != "gemini":
            local_url = (ctx.get("local_llm_base_url") or "").strip()
            if not local_url:
                raise ValueError(
                    "Local/Custom LLM provider is selected, but no OpenAI-compatible Base URL is configured in Settings."
                )
            openai_messages = []
            for row in history_rows:
                role = "assistant" if row.role == "assistant" else "user"
                text_val = row.content
                if row.id == user_msg.id and attachment_blocks:
                    text_val = f"{text_val}\n\nAttached files:\n" + "\n\n".join(attachment_blocks)
                openai_messages.append({"role": role, "content": text_val})

            async for delta in stream_openai_compatible(
                base_url=local_url,
                model=used_model,
                system_instruction=system_instruction,
                messages=openai_messages,
            ):
                clean_piece = redact_secrets(delta)
                accumulated_text += clean_piece
                yield _sse_event("token", {"text": clean_piece})
        else:
            service = GeminiClientService(key_info.api_key)
            candidate_models = get_fallback_models(model_name)
            last_api_error: Exception | None = None
            for idx, candidate_model in enumerate(candidate_models):
                try:
                    async for chunk in service.stream_generate(
                        model=candidate_model, contents=contents, config=config
                    ):
                        used_model = candidate_model
                        usage = getattr(chunk, "usage_metadata", None)
                        if usage:
                            input_tokens = int(getattr(usage, "prompt_token_count", 0) or input_tokens)
                            output_tokens = int(getattr(usage, "candidates_token_count", 0) or output_tokens)
                            total_tokens = int(getattr(usage, "total_token_count", 0) or total_tokens)

                        candidates = getattr(chunk, "candidates", None) or []
                        if not candidates or not candidates[0].content or not candidates[0].content.parts:
                            continue
                        for part in candidates[0].content.parts:
                            if getattr(part, "function_call", None):
                                fc = part.function_call
                                tool_calls_found.append(fc)
                            elif getattr(part, "text", None):
                                clean_piece = redact_secrets(part.text)
                                accumulated_text += clean_piece
                                yield _sse_event("token", {"text": clean_piece})
                    last_api_error = None
                    break
                except APIError as api_err:
                    last_api_error = api_err
                    code = getattr(api_err, "code", None)
                    can_fallback = (
                        not accumulated_text
                        and not tool_calls_found
                        and code in {404, 429, 500, 503}
                        and idx < len(candidate_models) - 1
                    )
                    if can_fallback:
                        continue
                    raise

            if last_api_error is not None:
                raise last_api_error

            # 4. Handle function calls through ECHO's permission & approval layer
            if tool_calls_found:
                yield _sse_event("state", {"animation_state": "WORKING"})
                tool_response_parts: list[types.Part] = []
                model_call_parts: list[types.Part] = []

                for fc in tool_calls_found:
                    fc_name = getattr(fc, "name", "")
                    fc_args = dict(getattr(fc, "args", {}) or {})
                    outcome = await propose_or_execute_tool(
                        db,
                        user_id=user.id,
                        tool_name=fc_name,
                        arguments=fc_args,
                        conversation_id=conversation.id,
                    )
                    proposed_tools.append({"tool": fc_name, "arguments": fc_args, "outcome": outcome})
                    yield _sse_event(
                        "tool_event",
                        {"tool": fc_name, "arguments": fc_args, "outcome": outcome},
                    )
                    model_call_parts.append(
                        types.Part.from_function_call(name=fc_name, args=fc_args)
                    )
                    tool_response_parts.append(
                        types.Part.from_function_response(name=fc_name, response=outcome)
                    )

                # Follow-up synthesis turn after tool evaluation so ECHO truthfully explains what happened or awaits approval
                followup_contents = contents + [
                    types.Content(role="model", parts=model_call_parts),
                    types.Content(role="user", parts=tool_response_parts),
                ]
                yield _sse_event("state", {"animation_state": "SPEAKING"})
                async for chunk in service.stream_generate(
                    model=used_model,
                    contents=followup_contents,
                    config=types.GenerateContentConfig(
                        system_instruction=system_instruction,
                        safety_settings=default_safety_settings(),
                        temperature=0.5,
                    ),
                ):
                    usage = getattr(chunk, "usage_metadata", None)
                    if usage:
                        input_tokens += int(getattr(usage, "prompt_token_count", 0) or 0)
                        output_tokens += int(getattr(usage, "candidates_token_count", 0) or 0)
                        total_tokens += int(getattr(usage, "total_token_count", 0) or 0)
                    if getattr(chunk, "text", None):
                        piece = redact_secrets(chunk.text)
                        accumulated_text += piece
                        yield _sse_event("token", {"text": piece})

        final_text = sanitize_assistant_output(accumulated_text) or "Done."
        final_state = infer_animation_state(final_text, had_tool_calls=bool(tool_calls_found))

        assistant_msg = Message(
            conversation_id=conversation.id,
            user_id=user.id,
            role="assistant",
            content=final_text,
            model_used=used_model,
            animation_state=final_state,
            metadata_json={"tool_events": proposed_tools, "surface": surface},
            token_count=total_tokens or output_tokens,
        )
        db.add(assistant_msg)
        conversation.last_message_at = datetime.now(timezone.utc)
        await db.commit()
        await db.refresh(assistant_msg)

        latency_ms = int((time.perf_counter() - start_ts) * 1000)
        await log_model_usage(
            db,
            user_id=user.id,
            conversation_id=conversation.id,
            model_name=used_model,
            feature="chat",
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            total_tokens=total_tokens,
            latency_ms=latency_ms,
        )

        yield _sse_event("state", {"animation_state": final_state})
        yield _sse_event(
            "done",
            {
                "message_id": assistant_msg.id,
                "animation_state": final_state,
                "model": used_model,
                "tool_events": proposed_tools,
                "latency_ms": latency_ms,
            },
        )
    except Exception as exc:
        err_msg = redact_secrets(str(exc))
        latency_ms = int((time.perf_counter() - start_ts) * 1000)
        await log_model_usage(
            db,
            user_id=user.id,
            conversation_id=conversation.id,
            model_name=model_name,
            feature="chat",
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            total_tokens=total_tokens,
            latency_ms=latency_ms,
            status="error",
            error_code=type(exc).__name__,
        )
        fallback_content = (
            f"I hit a connection issue reaching Gemini ({type(exc).__name__}). "
            "Please verify your API key, model access, or network connection and try again."
        )
        assistant_msg = Message(
            conversation_id=conversation.id,
            user_id=user.id,
            role="assistant",
            content=fallback_content,
            model_used=model_name,
            animation_state="ERROR",
            metadata_json={"error": err_msg},
        )
        db.add(assistant_msg)
        await db.commit()
        yield _sse_event("state", {"animation_state": "ERROR"})
        yield _sse_event("error", {"message": fallback_content, "detail": err_msg})
