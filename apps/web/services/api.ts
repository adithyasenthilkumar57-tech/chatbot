/**
 * ECHO Typed Backend API Client
 * NOTE: Never stores or calls GEMINI_API_KEY directly from the browser.
 * All AI requests flow exclusively through the authenticated FastAPI backend.
 */

import {
  getActiveSupabaseAccessToken,
  refreshActiveSupabaseAccessToken,
} from "@/lib/supabase";

export function getServerBackendUrl(): string {
  return (
    process.env.BACKEND_URL?.trim() ||
    process.env.ECHO_INTERNAL_BACKEND_URL?.trim() ||
    process.env.NEXT_PUBLIC_API_URL?.trim() ||
    "http://127.0.0.1:8000"
  );
}

export function getApiBaseUrl(): string {
  const configured = process.env.NEXT_PUBLIC_API_URL?.trim();
  if (typeof window !== "undefined") {
    const isTauri = "__TAURI_INTERNALS__" in window;
    if (isTauri) {
      return configured || "http://127.0.0.1:8000";
    }
    // Web browser (both local localhost:3000 and single-link Vercel deployment):
    // ignore localhost defaults when served from a deployed domain so requests stay same-origin.
    if (configured && !configured.includes("127.0.0.1") && !configured.includes("localhost")) {
      return configured;
    }
    return "";
  }
  return getServerBackendUrl();
}

export function getWsBaseUrl(): string {
  const configured = process.env.NEXT_PUBLIC_WS_URL?.trim();
  if (typeof window !== "undefined") {
    if ("__TAURI_INTERNALS__" in window) {
      return configured || "ws://127.0.0.1:8000";
    }
    if (configured && !configured.includes("127.0.0.1") && !configured.includes("localhost")) {
      return configured;
    }
    if (window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1") {
      return "ws://127.0.0.1:8000";
    }
    const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
    return `${proto}//${window.location.host}`;
  }
  return configured || "ws://127.0.0.1:8000";
}

export const API_BASE_URL = getApiBaseUrl();
export const WS_BASE_URL = getWsBaseUrl();

const TOKEN_STORAGE_KEY = "echo_session_token";

export function getSessionToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(TOKEN_STORAGE_KEY);
}

export function setSessionToken(token: string | null): void {
  if (typeof window === "undefined") return;
  if (token) {
    window.localStorage.setItem(TOKEN_STORAGE_KEY, token);
  } else {
    window.localStorage.removeItem(TOKEN_STORAGE_KEY);
  }
}

export interface ApiError extends Error {
  status?: number;
}

const SKIP_RECOVERY_PATHS = new Set([
  "/auth/supabase-exchange",
  "/auth/login",
  "/auth/register",
  "/auth/logout",
  "/auth/local-workspace",
]);

let _inFlightSupaExchangeToken: string | null = null;
let _inFlightSupaExchangePromise: Promise<EchoUser> | null = null;

export async function syncSupabaseBackendSession(
  supaAccessToken: string
): Promise<EchoUser> {
  const trimmed = supaAccessToken.trim();
  if (_inFlightSupaExchangePromise && _inFlightSupaExchangeToken === trimmed) {
    return _inFlightSupaExchangePromise;
  }
  _inFlightSupaExchangeToken = trimmed;
  _inFlightSupaExchangePromise = (async () => {
    try {
      const exchanged = await apiFetch<{ access_token: string; user: EchoUser }>(
        "/auth/supabase-exchange",
        {
          method: "POST",
          body: JSON.stringify({ access_token: trimmed }),
        },
        { skipAuthRecovery: true }
      );
      setSessionToken(exchanged.access_token);
      return exchanged.user;
    } finally {
      if (_inFlightSupaExchangeToken === trimmed) {
        _inFlightSupaExchangeToken = null;
        _inFlightSupaExchangePromise = null;
      }
    }
  })();
  return _inFlightSupaExchangePromise;
}

async function buildEchoAuthHeaders(
  initHeaders?: HeadersInit,
  body?: BodyInit | null,
  explicitSupaToken?: string | null
): Promise<Headers> {
  const headers = new Headers(initHeaders || {});
  if (!(body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const token = getSessionToken();
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  const supaToken =
    explicitSupaToken !== undefined
      ? explicitSupaToken
      : await getActiveSupabaseAccessToken();
  if (supaToken) {
    headers.set("X-Supabase-Access-Token", supaToken);
  }
  return headers;
}

export async function fetchWithEchoAuth(
  path: string,
  init: RequestInit = {},
  options: { skipAuthRecovery?: boolean } = {}
): Promise<Response> {
  const headers = await buildEchoAuthHeaders(init.headers, init.body);
  const url = `${getApiBaseUrl()}/api/v1${path}`;
  const res = await fetch(url, {
    ...init,
    headers,
    credentials: "include",
  });

  const cleanPath = path.split("?")[0];
  if (
    res.status === 401 &&
    !options.skipAuthRecovery &&
    !SKIP_RECOVERY_PATHS.has(cleanPath) &&
    !init.signal?.aborted
  ) {
    const supaToken =
      (await getActiveSupabaseAccessToken()) ||
      (await refreshActiveSupabaseAccessToken());
    if (supaToken) {
      try {
        await syncSupabaseBackendSession(supaToken);
        const retryHeaders = await buildEchoAuthHeaders(
          init.headers,
          init.body,
          supaToken
        );
        return await fetch(url, {
          ...init,
          headers: retryHeaders,
          credentials: "include",
        });
      } catch {
        // Fall through to return the original 401 response if recovery fails.
      }
    }
  }
  return res;
}

async function apiFetch<T>(
  path: string,
  init: RequestInit = {},
  options: { skipAuthRecovery?: boolean } = {}
): Promise<T> {
  const res = await fetchWithEchoAuth(path, init, options);

  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    const rawText = await res.text().catch(() => "");
    if (rawText) {
      try {
        const data = JSON.parse(rawText) as {
          detail?: string | Array<{ loc?: Array<string | number>; msg?: string }>;
          message?: string;
          error?: string;
        };
        if (Array.isArray(data.detail)) {
          const msgs = data.detail
            .map((item) => {
              const loc = Array.isArray(item.loc)
                ? item.loc.filter((seg) => seg !== "body").join(".")
                : "";
              return loc && item.msg ? `${loc}: ${item.msg}` : item.msg || "";
            })
            .filter(Boolean);
          detail = msgs.length > 0 ? msgs.join("; ") : detail;
        } else {
          detail = data.detail || data.message || data.error || detail;
        }
      } catch {
        const cleaned = rawText
          .replace(/<[^>]+>/g, " ")
          .replace(/\s+/g, " ")
          .trim()
          .slice(0, 180);
        if (res.status >= 500) {
          detail =
            cleaned && !/^internal server error$/i.test(cleaned)
              ? `Backend service error (${res.status}): ${cleaned}`
              : `Backend service error (${res.status}). Check Vercel Services logs and DATABASE_URL / POSTGRES_URL configuration.`;
        } else if (cleaned) {
          detail = `${detail}: ${cleaned}`;
        }
      }
    } else if (res.status >= 500) {
      detail = `Backend service error (${res.status}). Check Vercel runtime logs and DATABASE_URL / POSTGRES_URL configuration.`;
    }
    const err: ApiError = new Error(detail);
    err.status = res.status;
    throw err;
  }

  if (res.status === 204) {
    return {} as T;
  }
  return res.json() as Promise<T>;
}

export type AnimationState =
  | "IDLE"
  | "LISTENING"
  | "THINKING"
  | "SPEAKING"
  | "EXECUTING"
  | "WORKING"
  | "HAPPY"
  | "EXCITED"
  | "CURIOUS"
  | "CONFUSED"
  | "SURPRISED"
  | "SERIOUS"
  | "FOCUSED"
  | "SAD"
  | "LAUGHING"
  | "NOTIFICATION"
  | "SLEEPING"
  | "SLEEP"
  | "SLEEPY"
  | "ERROR";

export interface UserProfile {
  display_name: string;
  avatar_url?: string | null;
  timezone: string;
  locale: string;
  bio?: string | null;
  occupation?: string | null;
}

export interface UserSettings {
  theme: "dark" | "light" | "system";
  companion_enabled: boolean;
  companion_always_on_top: boolean;
  companion_size: number;
  companion_position_json: { x: number; y: number };
  global_shortcut: string;
  startup_launch: boolean;
  pause_companion: boolean;
  voice_wake_word_enabled: boolean;
  voice_language: string;
  voice_speed: number;
  mic_permission_granted: boolean;
  screen_permission_granted: boolean;
  operation_mode: "observe" | "assist" | "execute";
  memory_paused: boolean;
  gemini_key_configured: boolean;
  gemini_key_hint?: string | null;
  gemini_key_source: string;
  shared_ai_available?: boolean;
  shared_gemini_configured?: boolean;
  shared_groq_configured?: boolean;
  ai_access_ready?: boolean;
  preferred_model?: string | null;
  ai_provider?: "gemini" | "groq" | "ollama" | "local_llm" | "custom_finetuned";
  provider_mode?: "auto" | "manual";
  fallback_provider?: "gemini" | "groq" | "ollama" | "none";
  provider_priority_json?: string[];
  groq_key_configured?: boolean;
  groq_key_hint?: string | null;
  groq_key_source?: string;
  preferred_groq_model?: string | null;
  ollama_base_url?: string;
  ollama_model?: string | null;
  auto_fallback_enabled?: boolean;
  local_llm_base_url?: string | null;
  local_llm_model?: string | null;
  echo_mode?:
    | "auto"
    | "general"
    | "developer"
    | "system"
    | "study"
    | "research"
    | "productivity"
    | "creative";
  camera_privacy_locked?: boolean;
}

export interface EchoUser {
  id: string;
  email: string;
  username: string;
  supabase_user_id?: string | null;
  is_active: boolean;
  is_admin?: boolean;
  created_at: string;
  profile?: UserProfile | null;
  settings?: UserSettings | null;
}

export interface CharacterModel {
  id: string;
  slug: string;
  name: string;
  tagline: string;
  description: string;
  renderer_type: string;
  asset_manifest_path: string;
  rive_asset_url?: string | null;
  default_voice: string;
  default_personality: string;
  is_builtin: boolean;
  is_prototype_ip: boolean;
  licensing_notice?: string | null;
  appearance_schema_json: {
    palette?: Record<string, string>;
    fields?: Record<
      string,
      { type: string; label: string; options?: string[]; default: unknown }
    >;
  };
  animation_states_json: AnimationState[];
}

export interface CharacterPreference {
  id: string;
  character_id: string;
  is_active: boolean;
  custom_name?: string | null;
  voice_name: string;
  speaking_speed: number;
  language: string;
  personality_preset:
    | "friendly"
    | "professional"
    | "playful"
    | "calm"
    | "creative"
    | "technical";
  custom_personality_prompt?: string | null;
  animation_intensity: "calm" | "balanced" | "expressive";
  interaction_style: "conversational" | "concise" | "proactive";
  notification_behavior: "gentle" | "standard" | "quiet";
  appearance_config_json: Record<string, unknown>;
}

export interface Conversation {
  id: string;
  title: string;
  project_id?: string | null;
  character_id?: string | null;
  surface: string;
  is_archived: boolean;
  last_message_at: string;
  created_at: string;
}

export interface ChatMessage {
  id: string;
  conversation_id: string;
  role: "user" | "assistant" | "system" | "tool";
  content: string;
  model_used?: string | null;
  animation_state?: AnimationState | null;
  metadata_json: Record<string, unknown>;
  token_count: number;
  created_at: string;
}

export interface MemoryItem {
  id: string;
  category:
    | "conversation"
    | "preference"
    | "profile"
    | "project"
    | "task"
    | "custom_instruction";
  title: string;
  content: string;
  project_id?: string | null;
  importance: number;
  consent_granted: boolean;
  is_paused: boolean;
  source: string;
  last_accessed_at?: string | null;
  created_at: string;
  updated_at: string;
}

export interface TaskItem {
  id: string;
  project_id?: string | null;
  title: string;
  description?: string | null;
  status: "todo" | "in_progress" | "completed" | "cancelled";
  priority: "low" | "medium" | "high" | "urgent";
  category: string;
  due_at?: string | null;
  completed_at?: string | null;
  created_at: string;
  updated_at: string;
}

export interface ReminderItem {
  id: string;
  task_id?: string | null;
  title: string;
  message?: string | null;
  remind_at: string;
  status:
    | "pending_confirmation"
    | "scheduled"
    | "triggered"
    | "dismissed"
    | "cancelled";
  confirmed_by_user: boolean;
  channel: string;
  created_at: string;
}

export interface ProjectItem {
  id: string;
  name: string;
  description?: string | null;
  status: "active" | "paused" | "completed" | "archived";
  color: string;
  context_summary?: string | null;
  created_at: string;
  updated_at: string;
}

export interface PermissionItem {
  id: string;
  scope: string;
  granted: boolean;
  mode_required: string;
  updated_at: string;
}

export interface ActionApprovalItem {
  id: string;
  tool_execution_id: string;
  action_type: string;
  risk_level: string;
  summary: string;
  details_json: Record<string, unknown>;
  decision: "pending" | "approved" | "rejected" | "expired";
  decided_at?: string | null;
  created_at: string;
}

export interface StreamEventHandlers {
  onMeta?: (data: { conversation_id: string; user_message_id: string }) => void;
  onState?: (state: AnimationState) => void;
  onProvider?: (data: {
    provider: string;
    model: string;
    mode: string;
    switched_from?: string | null;
    reason?: string | null;
  }) => void;
  onSources?: (data: {
    results: Array<{ title: string; url: string; snippet: string }>;
  }) => void;
  onToken?: (text: string) => void;
  onToolEvent?: (payload: {
    tool: string;
    arguments: Record<string, unknown>;
    outcome: Record<string, unknown>;
  }) => void;
  onDone?: (payload: Record<string, unknown>) => void;
  onError?: (err: { message: string; detail?: string }) => void;
}

export interface DesktopAgentStatus {
  connected: boolean;
  local_agent_url: string;
  agents: Array<{
    agent_id: string;
    hostname: string;
    os: string;
    agent_port: number;
    connected_at: string;
    bound_to_user: boolean;
  }>;
  telemetry?: Record<string, unknown>;
}

export interface AiProviderStatus {
  id: string;
  label: string;
  configured: boolean;
  key_source?: string;
  key_hint?: string | null;
  selected_model?: string | null;
  connected?: boolean;
  base_url?: string;
  last_error?: string | null;
  models: Array<{
    id: string;
    label: string;
    tier?: string;
    capabilities?: string[];
    recommended_for?: string;
  }>;
}

async function consumeSseStream(
  res: Response,
  handlers: StreamEventHandlers
): Promise<void> {
  if (!res.ok || !res.body) {
    let detail = `Streaming request failed (${res.status})`;
    const rawText = await res.text().catch(() => "");
    if (rawText) {
      try {
        const data = JSON.parse(rawText) as { detail?: string; message?: string };
        if (typeof data.detail === "string") detail = data.detail;
        else if (typeof data.message === "string") detail = data.message;
      } catch {
        // fallback to status message
      }
    }
    throw new Error(detail);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const blocks = buffer.split("\n\n");
    buffer = blocks.pop() || "";

    for (const block of blocks) {
      let eventName = "message";
      let dataLine = "";
      for (const line of block.split("\n")) {
        if (line.startsWith("event:")) {
          eventName = line.slice(6).trim();
        } else if (line.startsWith("data:")) {
          dataLine += line.slice(5).trim();
        }
      }
      if (!dataLine) continue;
      try {
        const parsed = JSON.parse(dataLine);
        if (eventName === "meta") handlers.onMeta?.(parsed);
        else if (eventName === "state") handlers.onState?.(parsed.animation_state);
        else if (eventName === "provider") handlers.onProvider?.(parsed);
        else if (eventName === "sources") handlers.onSources?.(parsed);
        else if (eventName === "token") handlers.onToken?.(parsed.text || "");
        else if (eventName === "tool_event") handlers.onToolEvent?.(parsed);
        else if (eventName === "done") handlers.onDone?.(parsed);
        else if (eventName === "error") handlers.onError?.(parsed);
      } catch {
        // ignore partial parse
      }
    }
  }
}

export const echoApi = {
  health: async (): Promise<{
    status: string;
    service?: string;
    env?: string;
    is_vercel?: boolean;
    database_backend?: string;
    database_ready?: boolean;
    database_error?: string | null;
    vercel_ephemeral_sqlite_warning?: boolean;
    default_model?: string;
    live_model?: string;
    gemini_env_key_present?: boolean;
    http_status?: number;
  }> => {
    const res = await fetch(`${getApiBaseUrl()}/health`);
    const raw = await res.text().catch(() => "");
    try {
      const data = JSON.parse(raw);
      return { ...data, http_status: res.status };
    } catch {
      const cleaned = raw
        .replace(/<[^>]+>/g, " ")
        .replace(/\s+/g, " ")
        .trim()
        .slice(0, 180);
      return {
        status: "unreachable",
        http_status: res.status,
        database_ready: false,
        database_error:
          cleaned ||
          `Backend /health returned ${res.status}. Verify Vercel Services routing and backend environment variables.`,
      };
    }
  },

  // Auth
  localWorkspaceSession: () =>
    apiFetch<{ access_token: string; user: EchoUser }>("/auth/local-workspace", {
      method: "POST",
    }),
  register: (payload: {
    email: string;
    username: string;
    password: string;
    display_name?: string;
  }) =>
    apiFetch<{ access_token: string; user: EchoUser }>("/auth/register", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  login: (payload: { email_or_username: string; password: string }) =>
    apiFetch<{ access_token: string; user: EchoUser }>("/auth/login", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  supabaseExchange: (access_token: string) =>
    apiFetch<{ access_token: string; user: EchoUser }>(
      "/auth/supabase-exchange",
      {
        method: "POST",
        body: JSON.stringify({ access_token }),
      },
      { skipAuthRecovery: true }
    ),

  logout: () => apiFetch("/auth/logout", { method: "POST" }),
  session: () =>
    apiFetch<{ authenticated: boolean; user: EchoUser | null }>("/auth/session"),
  me: () => apiFetch<EchoUser>("/auth/me"),
  exportData: () => apiFetch<Record<string, unknown>>("/auth/export"),
  deleteAccount: () => apiFetch("/auth/account", { method: "DELETE" }),

  // Settings & Gemini Key Vault
  getSettings: () => apiFetch<UserSettings>("/settings"),
  updateSettings: (payload: Partial<UserSettings>) =>
    apiFetch<UserSettings>("/settings", {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  updateProfile: (payload: Partial<UserProfile>) =>
    apiFetch<UserProfile>("/profile", {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  saveGeminiKey: (api_key: string, validate_live = true) =>
    apiFetch<{
      configured: boolean;
      hint: string;
      validation: { connected: boolean; available_models_sample: string[]; error?: string };
    }>("/settings/gemini-key", {
      method: "PUT",
      body: JSON.stringify({ api_key, validate_live }),
    }),
  clearGeminiKey: () =>
    apiFetch<{ configured: boolean }>("/settings/gemini-key", {
      method: "DELETE",
    }),
  saveGroqKey: (api_key: string, validate_live = true) =>
    apiFetch<{
      configured: boolean;
      hint: string;
      validation: { connected: boolean; models?: string[]; error?: string };
    }>("/settings/groq-key", {
      method: "PUT",
      body: JSON.stringify({ api_key, validate_live }),
    }),
  clearGroqKey: () =>
    apiFetch<{ configured: boolean }>("/settings/groq-key", {
      method: "DELETE",
    }),
  listAiProviders: () =>
    apiFetch<{
      provider_mode: "auto" | "manual";
      primary_provider: string;
      fallback_provider: string;
      auto_fallback_enabled: boolean;
      provider_priority: string[];
      supported_providers?: string[];
      shared_ai_available?: boolean;
      shared_primary_provider?: string | null;
      default_provider?: string;
      shared_gemini_configured?: boolean;
      shared_groq_configured?: boolean;
      is_admin?: boolean;
      admin_notice?: string | null;
      pricing_notice?: string;
      free_tier_notice: string;
      providers: Record<string, AiProviderStatus>;
    }>("/ai/providers"),
  getAdminProviderOverview: () =>
    apiFetch<{
      shared_ai_available: boolean;
      shared_gemini_configured: boolean;
      shared_groq_configured: boolean;
      default_gemini_model: string;
      default_groq_model: string;
      ai_provider_mode: string;
      ai_primary_provider: string;
      ai_fallback_provider: string;
      ai_rate_limit_per_minute: number;
      admin_emails_configured: number;
    }>("/settings/admin/providers"),
  adminTestConnection: (provider: "gemini" | "groq") =>
    apiFetch<{
      provider: string;
      connected: boolean;
      available_models_sample?: string[];
      models?: string[];
      error?: string;
    }>("/settings/admin/test-connection", {
      method: "POST",
      body: JSON.stringify({ provider }),
    }),
  testAiConnection: (provider: "gemini" | "groq" | "ollama" | "local_llm", base_url?: string) =>
    apiFetch<{
      provider: string;
      connected: boolean;
      models?: string[];
      error?: string;
    }>("/ai/test-connection", {
      method: "POST",
      body: JSON.stringify({ provider, base_url: base_url || null }),
    }),
  listModels: () =>
    apiFetch<{
      gemini_key_configured: boolean;
      key_source: string;
      key_hint?: string | null;
      configured_models: Array<{
        id: string;
        label: string;
        tier: string;
        capabilities: string[];
        recommended_for: string;
      }>;
      live_api_models_sample: string[];
      live_validation_error?: string | null;
    }>("/models"),

  // Characters & Studio
  listCharacters: () => apiFetch<CharacterModel[]>("/characters"),
  listPersonalities: () =>
    apiFetch<{ presets: Array<{ id: string; label: string; description: string }> }>(
      "/characters/personalities"
    ),
  listCharacterPrefs: () =>
    apiFetch<CharacterPreference[]>("/characters/preferences"),
  updateCharacterPref: (
    payload: Partial<CharacterPreference> & { character_id?: string }
  ) =>
    apiFetch<CharacterPreference>("/characters/preferences", {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  activateCharacter: (characterId: string) =>
    apiFetch<CharacterPreference>(`/characters/${characterId}/activate`, {
      method: "POST",
    }),

  // Conversations & SSE Streaming
  listConversations: () => apiFetch<Conversation[]>("/conversations"),
  createConversation: (payload: {
    title?: string;
    project_id?: string | null;
    surface?: string;
  }) =>
    apiFetch<Conversation>("/conversations", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listMessages: (conversationId: string) =>
    apiFetch<ChatMessage[]>(`/conversations/${conversationId}/messages`),
  renameConversation: (conversationId: string, title: string) =>
    apiFetch<Conversation>(`/conversations/${conversationId}`, {
      method: "PATCH",
      body: JSON.stringify({ title }),
    }),
  deleteConversation: (conversationId: string) =>
    apiFetch(`/conversations/${conversationId}`, { method: "DELETE" }),

  streamMessage: async (
    conversationId: string,
    payload: {
      content: string;
      surface?: string;
      provider?: string | null;
      model?: string | null;
      attachment_ids?: string[];
      project_id?: string | null;
      include_memory?: boolean;
      web_search?: boolean;
    },
    handlers: StreamEventHandlers,
    signal?: AbortSignal
  ) => {
    const res = await fetchWithEchoAuth(
      `/conversations/${conversationId}/stream`,
      {
        method: "POST",
        body: JSON.stringify(payload),
        signal,
      }
    );
    await consumeSseStream(res, handlers);
  },

  regenerateReply: async (
    conversationId: string,
    payload: { provider?: string | null; model?: string | null; web_search?: boolean },
    handlers: StreamEventHandlers,
    signal?: AbortSignal
  ) => {
    const res = await fetchWithEchoAuth(
      `/conversations/${conversationId}/regenerate`,
      {
        method: "POST",
        body: JSON.stringify(payload),
        signal,
      }
    );
    await consumeSseStream(res, handlers);
  },

  editMessageAndResend: async (
    conversationId: string,
    messageId: string,
    payload: {
      content: string;
      provider?: string | null;
      model?: string | null;
      web_search?: boolean;
    },
    handlers: StreamEventHandlers,
    signal?: AbortSignal
  ) => {
    const res = await fetchWithEchoAuth(
      `/conversations/${conversationId}/messages/${messageId}/edit`,
      {
        method: "POST",
        body: JSON.stringify(payload),
        signal,
      }
    );
    await consumeSseStream(res, handlers);
  },

  submitFeedback: (payload: {
    message_id?: string;
    rating: number;
    category?: string;
    comment?: string;
  }) =>
    apiFetch("/feedback", { method: "POST", body: JSON.stringify(payload) }),

  // Voice
  listVoices: () =>
    apiFetch<{
      voices: Array<{ id: string; label: string; recommended_for: string }>;
    }>("/voice/voices"),
  synthesizeSpeech: (payload: {
    text: string;
    voice_name?: string;
    speed?: number;
    language?: string;
  }) =>
    apiFetch<{
      mode: "gemini_tts" | "browser_fallback";
      mime_type?: string;
      audio_base64?: string;
      reason?: string;
      voice_name: string;
      speed: number;
      text?: string;
    }>("/voice/tts", { method: "POST", body: JSON.stringify(payload) }),
  transcribeAudio: async (blob: Blob, language = "en-US") => {
    const fd = new FormData();
    fd.append("audio", blob, "speech.webm");
    fd.append("language", language);
    return apiFetch<{ mode: string; text: string; error?: string }>("/voice/stt", {
      method: "POST",
      body: fd,
    });
  },

  // Screen Understanding
  captureLocalScreen: () =>
    apiFetch<{
      mime_type: "image/png";
      image_base64: string;
      width: number;
      height: number;
    }>("/screen/capture-local", { method: "POST" }),
  analyzeScreen: (payload: {
    image_base64: string;
    mime_type?: "image/png" | "image/jpeg" | "image/webp";
    prompt: string;
    conversation_id?: string | null;
    capture_source?: string;
  }) =>
    apiFetch<{
      explanation: string;
      model: string;
      latency_ms: number;
      animation_state: AnimationState;
    }>("/screen/analyze", { method: "POST", body: JSON.stringify(payload) }),

  // Memory
  listMemories: (category?: string, q?: string) => {
    const qs = new URLSearchParams();
    if (category) qs.set("category", category);
    if (q) qs.set("q", q);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return apiFetch<MemoryItem[]>(`/memories${suffix}`);
  },
  createMemory: (payload: {
    category: MemoryItem["category"];
    title: string;
    content: string;
    project_id?: string | null;
    importance?: number;
  }) =>
    apiFetch<MemoryItem>("/memories", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateMemory: (id: string, payload: Partial<MemoryItem>) =>
    apiFetch<MemoryItem>(`/memories/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteMemory: (id: string) =>
    apiFetch(`/memories/${id}`, { method: "DELETE" }),
  toggleMemoryPause: (paused: boolean) =>
    apiFetch<{ memory_paused: boolean }>(`/memories/pause?paused=${paused}`, {
      method: "POST",
    }),
  clearMemories: () => apiFetch("/memories", { method: "DELETE" }),

  // Tasks & Reminders
  listTasks: () => apiFetch<TaskItem[]>("/tasks"),
  createTask: (payload: {
    title: string;
    description?: string;
    priority?: TaskItem["priority"];
    category?: string;
    project_id?: string | null;
    due_at?: string | null;
  }) => apiFetch<TaskItem>("/tasks", { method: "POST", body: JSON.stringify(payload) }),
  updateTask: (id: string, payload: Partial<TaskItem>) =>
    apiFetch<TaskItem>(`/tasks/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteTask: (id: string) => apiFetch(`/tasks/${id}`, { method: "DELETE" }),
  dailySummary: () =>
    apiFetch<{
      open_count: number;
      completed_count: number;
      urgent_count: number;
      upcoming_reminders: number;
      top_priorities: TaskItem[];
    }>("/tasks/daily-summary"),

  listReminders: () => apiFetch<ReminderItem[]>("/reminders"),
  createReminder: (payload: {
    title: string;
    message?: string;
    remind_at: string;
    confirmed_by_user?: boolean;
  }) =>
    apiFetch<ReminderItem>("/reminders", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  confirmReminder: (id: string) =>
    apiFetch<ReminderItem>(`/reminders/${id}/confirm`, { method: "POST" }),
  updateReminder: (id: string, payload: Partial<ReminderItem>) =>
    apiFetch<ReminderItem>(`/reminders/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  // Projects & Files
  listProjects: () => apiFetch<ProjectItem[]>("/projects"),
  createProject: (payload: {
    name: string;
    description?: string;
    color?: string;
    context_summary?: string;
  }) =>
    apiFetch<ProjectItem>("/projects", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateProject: (id: string, payload: Partial<ProjectItem>) =>
    apiFetch<ProjectItem>(`/projects/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteProject: (id: string) =>
    apiFetch(`/projects/${id}`, { method: "DELETE" }),

  listFiles: () =>
    apiFetch<{
      attachments: Array<{
        id: string;
        filename: string;
        content_type: string;
        size_bytes: number;
        sha256: string;
        is_untrusted_source: boolean;
        created_at: string;
      }>;
      workspace_files: Array<{ filename: string; size_bytes: number }>;
    }>("/files"),
  uploadFile: async (file: File, projectId?: string | null) => {
    const fd = new FormData();
    fd.append("file", file);
    if (projectId) fd.append("project_id", projectId);
    return apiFetch<{
      id: string;
      filename: string;
      content_type: string;
      size_bytes: number;
      sha256: string;
      has_text_preview: boolean;
    }>("/files/upload", { method: "POST", body: fd });
  },
  deleteFile: (id: string) => apiFetch(`/files/${id}`, { method: "DELETE" }),

  // Governance: Permissions, Tools, Approvals, Audit, Integrations, Usage
  listPermissions: () => apiFetch<PermissionItem[]>("/permissions"),
  updatePermission: (scope: string, granted: boolean) =>
    apiFetch<PermissionItem>("/permissions", {
      method: "PATCH",
      body: JSON.stringify({ scope, granted }),
    }),
  listTools: () =>
    apiFetch<{
      tools: Array<{
        name: string;
        description: string;
        required_mode: string;
        required_scope?: string | null;
        risk_level: string;
        always_requires_confirmation: boolean;
      }>;
    }>("/tools"),
  proposeTool: (tool_name: string, argumentsObj: Record<string, unknown> = {}) =>
    apiFetch<Record<string, unknown>>("/tools/propose", {
      method: "POST",
      body: JSON.stringify({ tool_name, arguments: argumentsObj }),
    }),
  listApprovals: () => apiFetch<ActionApprovalItem[]>("/approvals"),
  decideApproval: (id: string, decision: "approved" | "rejected") =>
    apiFetch<Record<string, unknown>>(`/approvals/${id}/decision`, {
      method: "POST",
      body: JSON.stringify({ decision }),
    }),
  listExecutions: () => apiFetch<Array<Record<string, unknown>>>("/executions"),
  listAuditLogs: () => apiFetch<Array<Record<string, unknown>>>("/audit-logs"),
  listIntegrations: () =>
    apiFetch<{
      integrations: Array<{
        id: string;
        provider: string;
        display_name: string;
        status: string;
        capabilities: string[];
        last_checked_at?: string | null;
      }>;
    }>("/integrations"),
  checkIntegration: (provider: string) =>
    apiFetch<Record<string, unknown>>(`/integrations/${provider}/check`, {
      method: "POST",
    }),
  usageSummary: () =>
    apiFetch<{
      total_requests: number;
      total_tokens: number;
      error_count: number;
      avg_latency_ms: number;
      by_model: Record<string, { requests: number; tokens: number }>;
      recent: Array<Record<string, unknown>>;
    }>("/usage/summary"),

  // Modular AI Providers & Operational Modes
  testLocalLlm: (base_url: string) =>
    apiFetch<{ connected: boolean; models?: string[]; error?: string }>(
      "/settings/test-local-llm",
      { method: "POST", body: JSON.stringify({ base_url }) }
    ),
  listEchoModes: () =>
    apiFetch<{
      modes: Array<{ id: string; label: string; description: string }>;
    }>("/settings/modes"),

  // Windows Hands & System Telemetry
  getSystemTelemetry: () =>
    apiFetch<{
      telemetry: {
        os: string;
        hostname: string;
        cpu: { percent: number; logical_cores: number; physical_cores?: number | null };
        memory: { total_gb: number; used_gb: number; available_gb: number; percent: number };
        storage: { drive: string; total_gb: number; used_gb: number; free_gb: number; percent: number };
        battery: { percent: number; power_plugged: boolean; secs_left?: number | null } | null;
        network: { connected: boolean; active_interfaces: string[]; bytes_sent_mb: number; bytes_recv_mb: number };
        brightness_percent?: number | null;
      };
      allowlisted_apps: string[];
    }>("/system/telemetry"),
  listOpenWindows: () =>
    apiFetch<{ windows: Array<{ title: string; handle: number; class_name: string }> }>(
      "/system/windows"
    ),
  adjustVolume: (action: "up" | "down" | "mute", steps = 4) =>
    apiFetch<Record<string, unknown>>("/system/volume", {
      method: "POST",
      body: JSON.stringify({ action, steps }),
    }),
  adjustBrightness: (percent: number) =>
    apiFetch<Record<string, unknown>>("/system/brightness", {
      method: "POST",
      body: JSON.stringify({ percent }),
    }),

  // Autonomous Task Planner & Emergency Stop
  listAgentRuns: () =>
    apiFetch<{
      runs: Array<{
        id: string;
        goal: string;
        mode: string;
        status: string;
        summary?: string | null;
        created_at: string;
        completed_at?: string | null;
        steps: Array<{
          id: string;
          run_id: string;
          step_number: number;
          tool_name: string;
          rationale: string;
          arguments: Record<string, unknown>;
          risk_level: string;
          status: string;
          approval_id?: string | null;
          result?: Record<string, unknown> | null;
          verification_note?: string | null;
        }>;
      }>;
    }>("/agent/runs"),
  createAgentRun: (goal: string, mode = "auto", auto_execute = true) =>
    apiFetch<{ run: Record<string, unknown> }>("/agent/runs", {
      method: "POST",
      body: JSON.stringify({ goal, mode, auto_execute }),
    }),
  decideAgentStep: (runId: string, stepId: string, decision: "approved" | "rejected") =>
    apiFetch<{ run: Record<string, unknown> }>(
      `/agent/runs/${runId}/steps/${stepId}/decision`,
      { method: "POST", body: JSON.stringify({ decision }) }
    ),
  triggerEmergencyStop: () =>
    apiFetch<{
      stopped: boolean;
      cancelled_runs: number;
      cancelled_steps: number;
      operation_mode_reset_to: string;
    }>("/agent/emergency-stop", { method: "POST" }),

  // Google Sheets & RAG Knowledge Base
  listKnowledgeSources: () =>
    apiFetch<{
      sources: Array<{
        id: string;
        source_type: string;
        name: string;
        category: string;
        source_url?: string | null;
        sync_status: string;
        auto_sync: boolean;
        chunk_count: number;
        last_synced_at?: string | null;
        created_at: string;
      }>;
    }>("/knowledge/sources"),
  syncGoogleSheet: (sheet_url_or_id: string, name?: string, category = "google_sheet") =>
    apiFetch<{ source: Record<string, unknown> }>("/knowledge/google-sheet", {
      method: "POST",
      body: JSON.stringify({ sheet_url_or_id, name: name || null, category }),
    }),
  ingestKnowledgeText: (
    name: string,
    content: string,
    source_type: "csv" | "document" = "document",
    category = "dataset"
  ) =>
    apiFetch<{ source: Record<string, unknown> }>("/knowledge/text", {
      method: "POST",
      body: JSON.stringify({ name, content, source_type, category }),
    }),
  uploadKnowledgeFile: async (file: File, category = "document") => {
    const fd = new FormData();
    fd.append("file", file);
    fd.append("category", category);
    return apiFetch<{ source: Record<string, unknown> }>("/knowledge/upload", {
      method: "POST",
      body: fd,
    });
  },
  searchKnowledge: (q: string) =>
    apiFetch<{
      results: Array<{
        source_name: string;
        category: string;
        title?: string | null;
        content: string;
        score: number;
      }>;
    }>(`/knowledge/search?q=${encodeURIComponent(q)}`),
  deleteKnowledgeSource: (id: string) =>
    apiFetch<{ deleted: boolean }>(`/knowledge/sources/${id}`, { method: "DELETE" }),
  getGoogleOAuthStatus: () =>
    apiFetch<{
      oauth_configured: boolean;
      public_sheet_csv_supported: boolean;
      setup_instructions: string;
    }>("/knowledge/google-oauth/status"),

  // Local Windows Desktop Agent Relay
  getDesktopAgentStatus: () => apiFetch<DesktopAgentStatus>("/desktop-agent/status"),
  getDesktopAgentHealth: () =>
    apiFetch<{
      connected: boolean;
      agents: DesktopAgentStatus["agents"];
      metrics?: {
        pid: number;
        uptime_seconds: number;
        agent_cpu_percent: number;
        agent_ram_mb: number;
        system_cpu_percent: number;
        system_ram_percent: number;
        system_ram_available_gb: number;
        backend_relay_connected: boolean;
        emergency_stop: boolean;
        startup?: { supported: boolean; enabled: boolean; scope?: string; command?: string | null };
        supervisor?: { supervised: boolean; restart_count: number; last_exit_code?: number | null; last_restart_at?: string | null };
      } | null;
      message?: string;
      error?: string | null;
    }>("/desktop-agent/health"),
  sendDesktopNotification: (title: string, message: string) =>
    apiFetch<{ ok: boolean; verified?: boolean; channel?: string; error?: string }>(
      "/desktop-agent/notify",
      { method: "POST", body: JSON.stringify({ title, message }) }
    ),
  getDesktopAgentStartup: () =>
    apiFetch<{
      connected: boolean;
      supported: boolean;
      enabled: boolean;
      scope?: string;
      command?: string | null;
      message?: string;
      error?: string;
    }>("/desktop-agent/startup"),
  setDesktopAgentStartup: (enabled: boolean) =>
    apiFetch<{
      connected: boolean;
      ok: boolean;
      verified?: boolean;
      supported: boolean;
      enabled: boolean;
      error?: string;
    }>("/desktop-agent/startup", {
      method: "POST",
      body: JSON.stringify({ enabled }),
    }),
  createDesktopAgentPairCode: () =>
    apiFetch<{ pair_code: string; expires_in_minutes: number; ws_endpoint: string }>(
      "/desktop-agent/pair",
      { method: "POST" }
    ),
  executeDesktopAgentAction: (
    action: string,
    args: Record<string, unknown> = {},
    confirmed = false
  ) =>
    apiFetch<Record<string, unknown>>("/desktop-agent/execute", {
      method: "POST",
      body: JSON.stringify({ action, arguments: args, confirmed }),
    }),
};
