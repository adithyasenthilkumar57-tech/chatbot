"""Streaming conversation orchestration with intelligent multi-provider failover (Gemini -> Groq -> Ollama)."""

from collections.abc import AsyncIterator
from datetime import datetime, timezone
import json
from pathlib import Path
import time
from typing import Any

from google.genai import types
from google.genai.errors import APIError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.client import GeminiClientService, resolve_user_gemini_key
from app.ai.context_manager import assemble_user_context
from app.ai.groq_client import (
    RECOMMENDED_GROQ_MODELS,
    GroqClientService,
    GroqProviderError,
    resolve_user_groq_key,
)
from app.ai.models_registry import get_fallback_models, resolve_chat_model
from app.ai.ollama_client import check_ollama_status, stream_ollama_chat
from app.ai.prompt_manager import build_system_instruction
from app.ai.provider_manager import classify_gemini_error, resolve_provider_chain
from app.ai.providers import stream_openai_compatible
from app.ai.safety import (
    default_safety_settings,
    infer_animation_state,
    sanitize_assistant_output,
)
from app.ai.tool_registry import get_gemini_tool_declarations
from app.ai.usage_tracker import log_model_usage
from app.core.config import get_settings
from app.core.logging import redact_secrets
from app.core.security import sanitize_untrusted_text
from app.models.conversation import Attachment, Conversation, Message
from app.models.user import User
from app.services.google_sheets import record_chat_to_google_sheets
from app.tools.executor import propose_or_execute_tool
from app.tools.web_search import search_web_sources


def _sse_event(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


async def _safely_log_chat_to_sheets(
    *,
    message_id: str,
    user: User,
    conversation_id: str,
    question: str,
    answer: str,
    ai_model: str,
    status_value: str,
) -> None:
    """Record completed exchange to Google Sheets once without interrupting SSE completion."""
    try:
        await record_chat_to_google_sheets(
            event_id=f"chat_{message_id}",
            supabase_user_id=user.supabase_user_id,
            echo_user_id=user.id,
            email=user.email,
            conversation_id=conversation_id,
            question=question,
            answer=answer,
            ai_model=ai_model,
            status_value=status_value,
        )
    except Exception:
        pass


def _build_openai_history(
    history_rows: list[Message],
    user_msg_id: str | None,
    extra_user_suffix: str,
) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    for row in history_rows:
        role = "assistant" if row.role == "assistant" else "user"
        text_val = row.content
        if user_msg_id and row.id == user_msg_id and extra_user_suffix:
            text_val = f"{text_val}\n\n{extra_user_suffix}"
        out.append({"role": role, "content": text_val})
    return out


async def stream_conversation_reply(
    db: AsyncSession,
    *,
    user: User,
    conversation: Conversation,
    user_text: str,
    surface: str = "workspace",
    requested_provider: str | None = None,
    requested_model: str | None = None,
    attachment_ids: list[str] | None = None,
    include_memory: bool = True,
    web_search: bool = False,
    existing_user_message: Message | None = None,
) -> AsyncIterator[str]:
    start_ts = time.perf_counter()
    cfg = get_settings()

    # 1. Persist new user message unless regenerating an existing turn
    if existing_user_message is not None:
        user_msg = existing_user_message
    else:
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

    # 2. Wrap context assembly, streaming, and persistence so mid-stream errors yield clean SSE error frames
    try:
        ctx = await assemble_user_context(
            db,
            user=user,
            query=user_text,
            project_id=conversation.project_id,
            include_memory=include_memory,
        )
        settings_row = ctx.get("settings_row")
        effective_mode, provider_queue = resolve_provider_chain(
            settings_row, requested_provider=requested_provider
        )

        # 3. Optional live Web Search grounding (strictly modular & free)
        web_sources_list: list[dict[str, Any]] = []
        web_context_block = ""
        if web_search:
            search_res = await search_web_sources(user_text, limit=5)
            if search_res.get("results"):
                web_sources_list = search_res["results"]
                yield _sse_event("sources", {"results": web_sources_list})
                formatted_refs = "\n".join(
                    f"- [{r['title']}]({r['url']}): {r['snippet']}" for r in web_sources_list
                )
                web_context_block = f"\n<web_sources>\n{formatted_refs}\n</web_sources>"
            elif search_res.get("error"):
                web_context_block = (
                    f"\n<web_sources_unavailable>{search_res['error']}</web_sources_unavailable>"
                )

        system_instruction = build_system_instruction(
            character_name=ctx["character_name"],
            personality_preset=ctx["personality_preset"],
            custom_personality_prompt=ctx["custom_personality_prompt"],
            interaction_style=ctx["interaction_style"],
            operation_mode=ctx["operation_mode"],
            echo_mode=ctx.get("echo_mode", "general"),
            user_display_name=ctx["display_name"],
            language=ctx["language"],
            context_block=ctx["context_block"] + web_context_block,
        )

        # 4. Load newest 32 messages in chronological order + attachments
        recent_desc = (
            await db.execute(
                select(Message)
                .where(Message.conversation_id == conversation.id)
                .order_by(Message.created_at.desc())
                .limit(32)
            )
        ).scalars().all()
        history_rows = list(reversed(recent_desc))

        effective_att_ids = attachment_ids or (
            (user_msg.metadata_json or {}).get("attachment_ids") if user_msg else []
        )
        attachment_blocks: list[str] = []
        image_parts: list[types.Part] = []
        if effective_att_ids:
            att_rows = (
                await db.execute(
                    select(Attachment).where(
                        Attachment.user_id == user.id,
                        Attachment.id.in_(effective_att_ids),
                    )
                )
            ).scalars().all()
            for att in att_rows:
                if not att.message_id:
                    att.message_id = user_msg.id
                if att.extracted_text_preview:
                    attachment_blocks.append(
                        sanitize_untrusted_text(att.extracted_text_preview, source_label=att.filename)
                    )
                elif (
                    att.content_type in {"image/png", "image/jpeg", "image/webp", "image/gif"}
                    and Path(att.storage_path).exists()
                ):
                    try:
                        raw_img = Path(att.storage_path).read_bytes()
                        if len(raw_img) <= 8 * 1024 * 1024:
                            image_parts.append(
                                types.Part.from_bytes(data=raw_img, mime_type=att.content_type)
                            )
                            attachment_blocks.append(f"[Attached image file: {att.filename}]")
                    except OSError:
                        pass
            await db.commit()

        extra_user_suffix = ("Attached files:\n" + "\n\n".join(attachment_blocks)) if attachment_blocks else ""
        openai_messages = _build_openai_history(history_rows, user_msg.id, extra_user_suffix)

        gemini_contents: list[types.Content] = []
        for row in history_rows:
            role = "model" if row.role == "assistant" else "user"
            text_val = row.content
            parts: list[types.Part] = []
            if row.id == user_msg.id:
                if extra_user_suffix:
                    text_val = f"{text_val}\n\n{extra_user_suffix}"
                parts.append(types.Part.from_text(text=text_val))
                parts.extend(image_parts)
            else:
                parts.append(types.Part.from_text(text=text_val))
            gemini_contents.append(types.Content(role=role, parts=parts))
    except Exception as exc:
        err_detail = f"Failed preparing conversation context ({type(exc).__name__}): {exc}"
        yield _sse_event("state", {"animation_state": "ERROR"})
        yield _sse_event("error", {"message": err_detail, "detail": err_detail})
        return

    # 5. Execute Provider Failover Chain cleanly (Gemini -> Groq -> Ollama / Custom)
    accumulated_text = ""
    proposed_tools: list[dict[str, Any]] = []
    tool_calls_found: list[Any] = []
    input_tokens = 0
    output_tokens = 0
    total_tokens = 0
    active_provider = provider_queue[0]
    used_model = requested_model or ctx.get("preferred_model") or cfg.gemini_model
    switched_from: str | None = None
    switch_reason: str | None = None
    provider_failures: list[dict[str, str]] = []
    succeeded = False

    for provider_name in provider_queue:
        if accumulated_text:
            break

        try:
            # ------------------ GOOGLE GEMINI PROVIDER ------------------
            if provider_name == "gemini":
                key_info = await resolve_user_gemini_key(db, user.id)
                if not key_info.api_key:
                    provider_failures.append(
                        {"provider": "gemini", "category": "missing_key", "message": "GEMINI_API_KEY is not configured."}
                    )
                    if effective_mode == "auto" and len(provider_queue) > 1:
                        switched_from = switched_from or "gemini"
                        switch_reason = "GEMINI_API_KEY not configured"
                        continue
                    raise RuntimeError("GEMINI_API_KEY is not configured in backend .env or Settings Vault.")

                gemini_primary_model = resolve_chat_model(
                    requested_model if (not requested_provider or requested_provider == "gemini") else None,
                    ctx.get("preferred_model"),
                )
                yield _sse_event(
                    "provider",
                    {
                        "provider": "gemini",
                        "model": gemini_primary_model,
                        "mode": effective_mode,
                        "switched_from": switched_from,
                        "reason": switch_reason,
                    },
                )
                service = GeminiClientService(key_info.api_key)
                gem_config = types.GenerateContentConfig(
                    system_instruction=system_instruction,
                    tools=get_gemini_tool_declarations(),
                    safety_settings=default_safety_settings(),
                    temperature=0.65,
                )
                candidate_models = get_fallback_models(gemini_primary_model)
                last_api_error: Exception | None = None
                for idx, cand_model in enumerate(candidate_models):
                    try:
                        yield _sse_event("state", {"animation_state": "SPEAKING"})
                        async for chunk in service.stream_generate(
                            model=cand_model, contents=gemini_contents, config=gem_config
                        ):
                            used_model = cand_model
                            active_provider = "gemini"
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
                                    tool_calls_found.append(part.function_call)
                                elif getattr(part, "text", None):
                                    clean_piece = redact_secrets(part.text)
                                    accumulated_text += clean_piece
                                    yield _sse_event("token", {"text": clean_piece})
                        last_api_error = None
                        break
                    except APIError as api_err:
                        last_api_error = api_err
                        code = getattr(api_err, "code", None)
                        if (
                            not accumulated_text
                            and not tool_calls_found
                            and code in {404, 429, 500, 503}
                            and idx < len(candidate_models) - 1
                        ):
                            continue
                        raise

                if last_api_error is not None:
                    raise last_api_error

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
                        if fc_name == "web_search" and isinstance(outcome, dict) and outcome.get("results"):
                            web_sources_list.extend(outcome["results"])
                            yield _sse_event("sources", {"results": web_sources_list})
                        model_call_parts.append(types.Part.from_function_call(name=fc_name, args=fc_args))
                        tool_response_parts.append(types.Part.from_function_response(name=fc_name, response=outcome))

                    followup_contents = gemini_contents + [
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

                succeeded = True
                break

            # ------------------ GROQ CLOUD PROVIDER ------------------
            if provider_name == "groq":
                g_key = await resolve_user_groq_key(db, user.id)
                if not g_key.api_key:
                    provider_failures.append(
                        {"provider": "groq", "category": "missing_key", "message": "GROQ_API_KEY is not configured."}
                    )
                    if effective_mode == "auto":
                        switched_from = switched_from or "groq"
                        switch_reason = "GROQ_API_KEY not configured"
                        continue
                    raise RuntimeError("GROQ_API_KEY is not configured in backend .env or Settings Vault.")

                groq_svc = GroqClientService(g_key.api_key)
                chosen_groq = (
                    (requested_model if requested_provider == "groq" else None)
                    or ctx.get("preferred_groq_model")
                    or cfg.groq_model
                )
                groq_candidates = [chosen_groq] + [
                    m["id"] for m in RECOMMENDED_GROQ_MODELS if m["id"] != chosen_groq
                ]
                groq_err: GroqProviderError | None = None
                for idx, g_model in enumerate(groq_candidates[:2]):
                    try:
                        yield _sse_event(
                            "provider",
                            {
                                "provider": "groq",
                                "model": g_model,
                                "mode": effective_mode,
                                "switched_from": switched_from,
                                "reason": switch_reason,
                            },
                        )
                        yield _sse_event("state", {"animation_state": "SPEAKING"})
                        async for evt in groq_svc.stream_chat(
                            model=g_model,
                            system_instruction=system_instruction,
                            messages=openai_messages,
                            timeout_seconds=cfg.gemini_timeout_seconds,
                        ):
                            used_model = g_model
                            active_provider = "groq"
                            if evt["type"] == "usage":
                                input_tokens = evt["input_tokens"]
                                output_tokens = evt["output_tokens"]
                                total_tokens = evt["total_tokens"]
                            elif evt["type"] == "token":
                                clean_piece = redact_secrets(evt["text"])
                                accumulated_text += clean_piece
                                yield _sse_event("token", {"text": clean_piece})
                        groq_err = None
                        break
                    except GroqProviderError as g_exc:
                        groq_err = g_exc
                        if not accumulated_text and g_exc.category == "model_unavailable" and idx == 0:
                            continue
                        raise
                if groq_err is not None:
                    raise groq_err
                succeeded = True
                break

            # ------------------ LOCAL OLLAMA PROVIDER ------------------
            if provider_name == "ollama":
                ollama_url = ctx.get("ollama_base_url") or cfg.ollama_base_url or "http://localhost:11434"
                status_info = await check_ollama_status(ollama_url)
                installed = status_info.get("models") or []
                if not status_info.get("connected") or not installed:
                    msg = status_info.get("error") or "Local Ollama is not running."
                    provider_failures.append({"provider": "ollama", "category": "offline", "message": msg})
                    if effective_mode == "auto":
                        switched_from = switched_from or "ollama"
                        switch_reason = msg
                        continue
                    raise RuntimeError(msg)

                chosen_ollama = (
                    (requested_model if requested_provider == "ollama" else None)
                    or (ctx.get("ollama_model") if ctx.get("ollama_model") in installed else None)
                    or installed[0]
                )
                yield _sse_event(
                    "provider",
                    {
                        "provider": "ollama",
                        "model": chosen_ollama,
                        "mode": effective_mode,
                        "switched_from": switched_from,
                        "reason": switch_reason,
                    },
                )
                yield _sse_event("state", {"animation_state": "SPEAKING"})
                async for delta in stream_ollama_chat(
                    base_url=ollama_url,
                    model=chosen_ollama,
                    system_instruction=system_instruction,
                    messages=openai_messages,
                ):
                    used_model = chosen_ollama
                    active_provider = "ollama"
                    clean_piece = redact_secrets(delta)
                    accumulated_text += clean_piece
                    yield _sse_event("token", {"text": clean_piece})
                succeeded = True
                break

            # ------------------ CUSTOM OPENAI-COMPATIBLE LLM ------------------
            if provider_name in {"local_llm", "custom_finetuned"}:
                local_url = (ctx.get("local_llm_base_url") or "").strip()
                if not local_url:
                    raise RuntimeError("Local/Custom LLM endpoint URL is not configured in Settings.")
                local_model = requested_model or ctx.get("local_llm_model") or "local-llm"
                yield _sse_event(
                    "provider",
                    {"provider": provider_name, "model": local_model, "mode": effective_mode},
                )
                yield _sse_event("state", {"animation_state": "SPEAKING"})
                async for delta in stream_openai_compatible(
                    base_url=local_url,
                    model=local_model,
                    system_instruction=system_instruction,
                    messages=openai_messages,
                ):
                    used_model = local_model
                    active_provider = provider_name
                    clean_piece = redact_secrets(delta)
                    accumulated_text += clean_piece
                    yield _sse_event("token", {"text": clean_piece})
                succeeded = True
                break

        except GroqProviderError as g_err:
            provider_failures.append(
                {"provider": "groq", "category": g_err.category, "message": redact_secrets(str(g_err))}
            )
            if not accumulated_text and effective_mode == "auto" and g_err.is_fallback_eligible:
                switched_from = switched_from or "groq"
                switch_reason = str(g_err)
                continue
            break
        except APIError as api_err:
            cat, msg = classify_gemini_error(api_err)
            provider_failures.append({"provider": "gemini", "category": cat, "message": redact_secrets(msg)})
            if not accumulated_text and effective_mode == "auto" and cat in {"quota_exhausted", "transient", "model_unavailable", "auth_error"}:
                switched_from = switched_from or "gemini"
                switch_reason = msg
                continue
            break
        except Exception as exc:
            raw_err = redact_secrets(str(exc)) or type(exc).__name__
            if "11001" in raw_err or "getaddrinfo" in raw_err.lower():
                err_str = (
                    f"DNS/Network error resolving {provider_name} host ({raw_err}). "
                    "Check internet/VPN/DNS, or restart 'npm run dev' in a fresh terminal if an old proxy env var expired."
                )
            else:
                err_str = raw_err
            provider_failures.append(
                {"provider": provider_name, "category": "transient", "message": err_str}
            )
            if not accumulated_text and effective_mode == "auto" and provider_name != provider_queue[-1]:
                switched_from = switched_from or provider_name
                switch_reason = err_str
                continue
            break

    # 6. Persist final assistant reply OR honest multi-provider error diagnostic
    try:
        if succeeded and (accumulated_text or proposed_tools or not provider_failures):
            final_text = (
                sanitize_assistant_output(accumulated_text)
                or "Completed without additional text output."
            )
            final_state = infer_animation_state(final_text, had_tool_calls=bool(tool_calls_found))
            assistant_msg = Message(
                conversation_id=conversation.id,
                user_id=user.id,
                role="assistant",
                content=final_text,
                model_used=f"{active_provider}:{used_model}",
                animation_state=final_state,
                metadata_json={
                    "provider": active_provider,
                    "model": used_model,
                    "switched_from": switched_from,
                    "switch_reason": switch_reason,
                    "web_sources": web_sources_list,
                    "tool_events": proposed_tools,
                    "surface": surface,
                },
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
                model_name=f"{active_provider}:{used_model}",
                feature="chat",
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                total_tokens=total_tokens,
                latency_ms=latency_ms,
            )

            await _safely_log_chat_to_sheets(
                message_id=assistant_msg.id,
                user=user,
                conversation_id=conversation.id,
                question=user_msg.content or user_text,
                answer=final_text,
                ai_model=f"{active_provider}:{used_model}",
                status_value="completed",
            )

            yield _sse_event("state", {"animation_state": final_state})
            yield _sse_event(
                "done",
                {
                    "message_id": assistant_msg.id,
                    "animation_state": final_state,
                    "provider": active_provider,
                    "model": used_model,
                    "switched_from": switched_from,
                    "switch_reason": switch_reason,
                    "web_sources": web_sources_list,
                    "tool_events": proposed_tools,
                    "latency_ms": latency_ms,
                },
            )
            return

        # All attempted providers failed — surface exact transparent details cleanly
        latency_ms = int((time.perf_counter() - start_ts) * 1000)
        summary_parts = [f"- **{f['provider'].upper()}**: {f['message']}" for f in provider_failures]
        failure_summary = "\n".join(summary_parts) if summary_parts else "- No configured AI provider was able to respond."
        error_message = (
            "All configured AI providers are currently unavailable:\n"
            f"{failure_summary}\n\n"
            "Configure `GEMINI_API_KEY` or `GROQ_API_KEY` in Settings / `.env`, or start local Ollama (`http://localhost:11434`)."
        )
        await log_model_usage(
            db,
            user_id=user.id,
            conversation_id=conversation.id,
            model_name=f"{active_provider}:{used_model}",
            feature="chat",
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            total_tokens=total_tokens,
            latency_ms=latency_ms,
            status="error",
            error_code="ALL_PROVIDERS_UNAVAILABLE",
        )
        assistant_msg = Message(
            conversation_id=conversation.id,
            user_id=user.id,
            role="assistant",
            content=error_message,
            model_used="unavailable",
            animation_state="ERROR",
            metadata_json={"provider_failures": provider_failures},
        )
        db.add(assistant_msg)
        await db.commit()
        await db.refresh(assistant_msg)
        await _safely_log_chat_to_sheets(
            message_id=assistant_msg.id,
            user=user,
            conversation_id=conversation.id,
            question=user_msg.content or user_text,
            answer=error_message,
            ai_model="unavailable",
            status_value="error",
        )
        yield _sse_event("state", {"animation_state": "ERROR"})
        yield _sse_event(
            "error",
            {
                "message": "AI providers unavailable. Inspect provider status or Settings.",
                "detail": failure_summary,
                "failures": provider_failures,
            },
        )
    except Exception as exc:
        err_detail = f"Failed saving AI response ({type(exc).__name__}): {exc}"
        yield _sse_event("state", {"animation_state": "ERROR"})
        yield _sse_event("error", {"message": err_detail, "detail": err_detail})
