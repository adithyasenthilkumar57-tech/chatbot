# Google Gemini API Integration Guide

## SDK & Models

ECHO integrates the official **Google GenAI Python SDK** (`google-genai`) inside `backend/app/ai/` and `backend/app/voice/`:

- **Default Chat & Multimodal**: `gemini-4-hydrogen` (`GEMINI_MODEL`)
- **Fast / Low-Latency**: `gemini-3.8-flash` (`GEMINI_FAST_MODEL`)
- **Deep Reasoning**: `gemini-4-carbon` (`GEMINI_REASONING_MODEL`)
- **Live Voice WebSocket**: `gemini-4-live` (`GEMINI_LIVE_MODEL`) via `client.aio.live.connect()`
- **Text-to-Speech**: `gemini-3.8-flash-tts` (`GEMINI_TTS_MODEL`) via `SpeechConfig`
- **Speech-to-Text**: `gemini-3.5-transcribe` (`GEMINI_STT_MODEL`)

All model IDs are configurable via `.env` and validated dynamically against the live `client.models.list()` endpoint.

## Capabilities Implemented

- **Streaming**: Server-Sent Events (`POST /api/v1/conversations/{id}/stream`) streaming tokens, character animation states, and tool proposals in real time.
- **Function Calling**: Allowlisted `FunctionDeclaration` tools (`list_tasks`, `create_task`, `schedule_reminder`, `search_memories`, `save_memory`, `search_workspace_files`, `create_workspace_file`, `open_approved_url`, `launch_approved_app`).
- **Multimodal Vision**: Screen understanding via `POST /api/v1/screen/analyze` (gated by explicit user screen permission).
- **Voice Pipelines**: Bidirectional Gemini Live WebSocket (`/api/v1/voice/ws/live`) with automatic fallback to Gemini TTS/STT and browser Web Speech API when offline or unconfigured.
- **Resilience**: `tenacity` exponential backoff retries on `429`/`5xx`, configurable timeouts, rate limiting, and `model_usage` tracking.
