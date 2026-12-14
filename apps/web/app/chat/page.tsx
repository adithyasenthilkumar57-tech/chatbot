"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import {
  Check,
  Copy,
  Cpu,
  ExternalLink,
  FileUp,
  Globe,
  Loader2,
  Mic,
  MicOff,
  Monitor,
  PanelRight,
  Pencil,
  RefreshCw,
  Send,
  ShieldAlert,
  Sparkles,
  Square,
  ThumbsDown,
  ThumbsUp,
  X,
} from "lucide-react";
import { useEcho } from "@/hooks/EchoProvider";
import { useScreenCapture } from "@/hooks/useScreenCapture";
import { useVoicePipeline } from "@/hooks/useVoicePipeline";
import {
  ActionApprovalItem,
  AiProviderStatus,
  ChatMessage,
  echoApi,
} from "@/services/api";
import { CharacterRenderer } from "@/components/character/CharacterRenderer";
import { MarkdownMessage } from "@/components/chat/MarkdownMessage";
import { Badge, Button } from "@/components/ui/primitives";

type WebSource = { title: string; url: string; snippet: string };

let _tmpMsgSeq = 0;
function nextTmpId(prefix: string): string {
  _tmpMsgSeq += 1;
  return `tmp-${prefix}-${_tmpMsgSeq}`;
}

const WELCOME_SUGGESTIONS = [
  { label: "Help me with my work", prompt: "Help me prioritize and plan my open tasks and active projects today.", kind: "prompt" as const },
  { label: "Explain something", prompt: "Explain how asynchronous event loops and WebSockets work clearly with an example.", kind: "prompt" as const },
  { label: "Analyze a file", prompt: "", kind: "upload" as const },
  { label: "Help me automate a task", prompt: "What desktop and computer control automations can you help me run safely right now?", kind: "prompt" as const },
];

export default function ChatPage() {
  const {
    user,
    settings,
    conversations,
    activeConversationId,
    setActiveConversationId,
    desktopAgentStatus,
    activeCharacter,
    activePreference,
    animationState,
    speakingAmplitude,
    setAnimationState,
    refreshAll,
  } = useEcho();
  const screen = useScreenCapture();

  const [renamingConvId, setRenamingConvId] = useState<string | null>(null);
  const [renameText, setRenameText] = useState("");
  const [showContextPanel, setShowContextPanel] = useState(false);

  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [approvals, setApprovals] = useState<ActionApprovalItem[]>([]);
  const [providerCatalog, setProviderCatalog] = useState<Record<string, AiProviderStatus>>({});
  const [selectedProvider, setSelectedProvider] = useState<"groq" | "gemini">("groq");
  const [selectedModel, setSelectedModel] = useState<string>("");
  const [savedModelByProvider, setSavedModelByProvider] = useState<{
    groq: string;
    gemini: string;
  }>({ groq: "", gemini: "" });
  const [savingPreference, setSavingPreference] = useState(false);
  const [webSearchEnabled, setWebSearchEnabled] = useState<boolean>(false);
  const [activeProviderBanner, setActiveProviderBanner] = useState<{
    provider: string;
    model: string;
    switched_from?: string | null;
    reason?: string | null;
  } | null>(null);

  const [input, setInput] = useState("");
  const [lastPromptSent, setLastPromptSent] = useState<string | null>(null);
  const [streaming, setStreaming] = useState(false);
  const [editingMessageId, setEditingMessageId] = useState<string | null>(null);
  const [editingMessageText, setEditingMessageText] = useState("");
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [attachedFiles, setAttachedFiles] = useState<Array<{ id: string; filename: string }>>([]);
  const [liveSources, setLiveSources] = useState<WebSource[]>([]);
  const [toolEvents, setToolEvents] = useState<Array<{ tool: string; status: string; detail?: string }>>([]);
  const [adminNotice, setAdminNotice] = useState<string | null>(null);
  const [sharedPrimaryProvider, setSharedPrimaryProvider] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const fileInputRef = useRef<HTMLInputElement>(null);
  const abortControllerRef = useRef<AbortController | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);

  const effectiveConvId = activeConversationId || conversations[0]?.id || null;
  const activeConversation = conversations.find((c) => c.id === effectiveConvId) || null;

  const modelOptionsForProvider = useMemo(() => {
    const spec = providerCatalog[selectedProvider];
    return (spec?.models || []).map((m) => ({
      id: m.id,
      label: m.label === m.id ? m.id : `${m.label} (${m.id})`,
    }));
  }, [providerCatalog, selectedProvider]);

  const resolveValidModelForProvider = (
    catalog: Record<string, AiProviderStatus>,
    prov: "groq" | "gemini",
    preferred?: string | null
  ): string => {
    const models = catalog[prov]?.models || [];
    if (preferred && models.some((m) => m.id === preferred)) {
      return preferred;
    }
    const specDefault = catalog[prov]?.selected_model;
    if (specDefault && models.some((m) => m.id === specDefault)) {
      return specDefault;
    }
    return models[0]?.id || (prov === "groq" ? "llama-3.3-70b-versatile" : "gemini-3.6-flash");
  };

  const persistProviderPreference = async (
    nextProvider: "groq" | "gemini",
    nextModel: string
  ) => {
    setSavingPreference(true);
    try {
      await echoApi.updateSettings({
        ai_provider: nextProvider,
        provider_mode: "manual",
        ...(nextProvider === "groq"
          ? { preferred_groq_model: nextModel }
          : { preferred_model: nextModel }),
      });
      await refreshAll();
    } catch {
      // Non-blocking: keep immediate UI selection active even if preference sync hits a transient blip
    } finally {
      setSavingPreference(false);
    }
  };

  const handleSelectProvider = (nextProvider: "groq" | "gemini") => {
    if (streaming) return;
    setError(null);
    setActiveProviderBanner(null);
    const preferredForNext =
      savedModelByProvider[nextProvider] ||
      (nextProvider === "groq" ? settings?.preferred_groq_model : settings?.preferred_model);
    const nextModel = resolveValidModelForProvider(providerCatalog, nextProvider, preferredForNext);
    setSelectedProvider(nextProvider);
    setSelectedModel(nextModel);
    setSavedModelByProvider((prev) => ({ ...prev, [nextProvider]: nextModel }));
    void persistProviderPreference(nextProvider, nextModel);
  };

  const handleSelectModel = (nextModel: string) => {
    if (streaming || !nextModel) return;
    setError(null);
    setActiveProviderBanner(null);
    setSelectedModel(nextModel);
    setSavedModelByProvider((prev) => ({ ...prev, [selectedProvider]: nextModel }));
    void persistProviderPreference(selectedProvider, nextModel);
  };

  const loadApprovals = async () => {
    const list = await echoApi.listApprovals().catch(() => []);
    setApprovals(list.filter((a) => a.decision === "pending"));
  };

  useEffect(() => {
    if (!user) return;
    let active = true;
    Promise.all([echoApi.listAiProviders(), echoApi.listApprovals()])
      .then(([provRes, appList]) => {
        if (!active) return;
        const catalog = provRes.providers || {};
        setProviderCatalog(catalog);

        const initialProvider: "groq" | "gemini" =
          provRes.primary_provider === "gemini" ? "gemini" : "groq";

        const groqModel = resolveValidModelForProvider(catalog, "groq", catalog.groq?.selected_model);
        const geminiModel = resolveValidModelForProvider(catalog, "gemini", catalog.gemini?.selected_model);
        setSavedModelByProvider({ groq: groqModel, gemini: geminiModel });
        setSelectedProvider(initialProvider);
        setSelectedModel(initialProvider === "groq" ? groqModel : geminiModel);
        setAdminNotice(provRes.admin_notice || null);
        setSharedPrimaryProvider(provRes.shared_primary_provider || null);
        setApprovals(appList.filter((a) => a.decision === "pending"));
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [user]);

  useEffect(() => {
    let active = true;
    if (!effectiveConvId) {
      Promise.resolve().then(() => {
        if (active) setMessages([]);
      });
      return () => {
        active = false;
      };
    }
    echoApi
      .listMessages(effectiveConvId)
      .then((rows) => {
        if (active) setMessages(rows);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [effectiveConvId]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages.length]);

  const makeStreamHandlers = (convId: string, tmpBotId: string) => {
    let acc = "";
    return {
      onState: (st: Parameters<typeof setAnimationState>[0]) => setAnimationState(st),
      onProvider: (p: {
        provider: string;
        model: string;
        switched_from?: string | null;
        reason?: string | null;
      }) => setActiveProviderBanner(p),
      onSources: (s: { results: WebSource[] }) => setLiveSources(s.results),
      onToken: (tok: string) => {
        acc += tok;
        setMessages((prev) =>
          prev.map((m) => (m.id === tmpBotId ? { ...m, content: acc } : m))
        );
      },
      onToolEvent: async (ev: Record<string, unknown>) => {
        const outcome =
          ev.outcome && typeof ev.outcome === "object"
            ? (ev.outcome as Record<string, unknown>)
            : ev;
        const toolName = String(ev.tool || ev.tool_name || "action");
        const st = String(outcome.status || ev.status || "executed");
        const detail = String(
          outcome.summary || outcome.reason || outcome.error || ev.summary || ""
        );
        setToolEvents((prev) => [...prev.slice(-4), { tool: toolName, status: st, detail }]);
        await loadApprovals().catch(() => {});
      },
      onDone: async () => {
        setAttachedFiles([]);
        setLiveSources([]);
        const updated = await echoApi.listMessages(convId);
        setMessages(updated);
        await refreshAll();
        await loadApprovals().catch(() => {});
      },
      onError: (err: { message: string }) => {
        setError(err.message);
        setMessages((prev) =>
          prev
            .map((m) =>
              m.id === tmpBotId && !m.content
                ? { ...m, content: err.message || "Provider returned an error." }
                : m
            )
        );
      },
    };
  };

  const stopGeneration = () => {
    abortControllerRef.current?.abort();
    abortControllerRef.current = null;
    setMessages((prev) => prev.filter((m) => !(m.id.startsWith("tmp-") && !m.content)));
    setStreaming(false);
    setAnimationState("IDLE");
  };

  const sendMessage = async (text: string) => {
    const trimmed = text.trim();
    if (!trimmed || streaming) return;
    setError(null);
    setLiveSources([]);
    setLastPromptSent(trimmed);
    setInput("");
    setStreaming(true);

    const controller = new AbortController();
    abortControllerRef.current = controller;
    let tmpBotId: string | null = null;

    try {
      let convId = effectiveConvId;
      if (!convId) {
        const created = await echoApi.createConversation({
          title: trimmed.slice(0, 64),
          surface: "workspace",
        });
        convId = created.id;
        setActiveConversationId(convId);
      }

      const tmpUser: ChatMessage = {
        id: nextTmpId("u"),
        conversation_id: convId,
        role: "user",
        content: trimmed,
        metadata_json: {},
        token_count: 0,
        created_at: "",
      };
      tmpBotId = nextTmpId("a");
      const botIdSnapshot = tmpBotId;
      setMessages((prev) => [
        ...prev,
        tmpUser,
        {
          id: botIdSnapshot,
          conversation_id: convId!,
          role: "assistant",
          content: "",
          metadata_json: {},
          token_count: 0,
          created_at: "",
        },
      ]);

      await echoApi.streamMessage(
        convId,
        {
          content: trimmed,
          surface: "workspace",
          provider: selectedProvider,
          model: selectedModel || null,
          attachment_ids: attachedFiles.map((f) => f.id),
          web_search: webSearchEnabled,
        },
        makeStreamHandlers(convId, botIdSnapshot),
        controller.signal
      );
    } catch (err) {
      if ((err as Error)?.name !== "AbortError") {
        const msg = err instanceof Error ? err.message : "Failed to send message.";
        setError(msg);
        if (tmpBotId) {
          const deadId = tmpBotId;
          setMessages((prev) => prev.filter((m) => !(m.id === deadId && !m.content)));
        }
      }
    } finally {
      abortControllerRef.current = null;
      setStreaming(false);
    }
  };

  const handleRegenerate = async () => {
    if (!effectiveConvId || streaming) return;
    setError(null);
    setStreaming(true);
    const controller = new AbortController();
    abortControllerRef.current = controller;

    const tmpBotId = nextTmpId("regen");
    setMessages((prev) => {
      const lastUserIdx = [...prev].reverse().findIndex((m) => m.role === "user");
      const sliced =
        lastUserIdx >= 0 ? prev.slice(0, prev.length - lastUserIdx) : prev;
      return [
        ...sliced,
        {
          id: tmpBotId,
          conversation_id: effectiveConvId,
          role: "assistant",
          content: "",
          metadata_json: {},
          token_count: 0,
          created_at: "",
        },
      ];
    });

    try {
      await echoApi.regenerateReply(
        effectiveConvId,
        {
          provider: selectedProvider,
          model: selectedModel || null,
          web_search: webSearchEnabled,
        },
        makeStreamHandlers(effectiveConvId, tmpBotId),
        controller.signal
      );
    } catch (err) {
      if ((err as Error)?.name !== "AbortError") {
        const msg = err instanceof Error ? err.message : "Failed to regenerate.";
        setError(msg);
        setMessages((prev) => prev.filter((m) => !(m.id === tmpBotId && !m.content)));
      }
    } finally {
      abortControllerRef.current = null;
      setStreaming(false);
    }
  };

  const handleEditAndResend = async (msgId: string) => {
    const trimmed = editingMessageText.trim();
    if (!effectiveConvId || !trimmed || streaming) return;
    setEditingMessageId(null);
    setError(null);
    setStreaming(true);
    const controller = new AbortController();
    abortControllerRef.current = controller;

    const tmpBotId = nextTmpId("edit");
    setMessages((prev) => {
      const idx = prev.findIndex((m) => m.id === msgId);
      const base = idx >= 0 ? prev.slice(0, idx + 1) : prev;
      return [
        ...base.map((m) => (m.id === msgId ? { ...m, content: trimmed } : m)),
        {
          id: tmpBotId,
          conversation_id: effectiveConvId,
          role: "assistant",
          content: "",
          metadata_json: {},
          token_count: 0,
          created_at: "",
        },
      ];
    });

    try {
      await echoApi.editMessageAndResend(
        effectiveConvId,
        msgId,
        {
          content: trimmed,
          provider: selectedProvider,
          model: selectedModel || null,
          web_search: webSearchEnabled,
        },
        makeStreamHandlers(effectiveConvId, tmpBotId),
        controller.signal
      );
    } catch (err) {
      if ((err as Error)?.name !== "AbortError") {
        const msg = err instanceof Error ? err.message : "Failed to resend edited message.";
        setError(msg);
        setMessages((prev) => prev.filter((m) => !(m.id === tmpBotId && !m.content)));
      }
    } finally {
      abortControllerRef.current = null;
      setStreaming(false);
    }
  };

  const voice = useVoicePipeline({
    onUserTranscript: (t) => sendMessage(t),
  });

  const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const up = await echoApi.uploadFile(file);
      setAttachedFiles((prev) => [...prev, { id: up.id, filename: up.filename }]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "File upload failed.");
    } finally {
      e.target.value = "";
    }
  };

  const handleApproval = async (id: string, decision: "approved" | "rejected") => {
    try {
      await echoApi.decideApproval(id, decision);
      await loadApprovals();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Approval action failed.");
    }
  };

  const lastAssistantId = [...messages].reverse().find((m) => m.role === "assistant")?.id;

  return (
    <div className="flex h-full min-h-0 w-full overflow-hidden">
      {/* Main Conversation Column (Majority Desktop Width + Full Mobile Canvas) */}
      <div className="flex flex-1 flex-col min-w-0 min-h-0">
        {/* Conversation Toolbar */}
        <div className="flex shrink-0 flex-wrap items-center justify-between gap-2 border-b border-[var(--echo-border)] bg-[var(--echo-bg)] px-4 py-2.5 sm:px-6">
          <div className="flex items-center gap-2 min-w-0">
            {renamingConvId === effectiveConvId && effectiveConvId ? (
              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  if (renameText.trim()) {
                    try {
                      await echoApi.renameConversation(effectiveConvId, renameText.trim());
                      await refreshAll();
                    } catch (err) {
                      setError(err instanceof Error ? err.message : "Could not rename conversation.");
                    }
                  }
                  setRenamingConvId(null);
                }}
              >
                <input
                  autoFocus
                  value={renameText}
                  onChange={(e) => setRenameText(e.target.value)}
                  onBlur={() => setRenamingConvId(null)}
                  className="h-7 rounded border border-[var(--echo-accent)] bg-[var(--echo-bg-elevated)] px-2 text-xs text-[var(--echo-fg)] focus:outline-none"
                />
              </form>
            ) : (
              <div className="flex items-center gap-1.5 min-w-0">
                <h1 className="truncate text-sm font-semibold text-[var(--echo-fg)] max-w-[160px] sm:max-w-[260px]">
                  {activeConversation?.title || "New Conversation"}
                </h1>
                {effectiveConvId && (
                  <button
                    type="button"
                    onClick={() => {
                      setRenamingConvId(effectiveConvId);
                      setRenameText(activeConversation?.title || "Conversation");
                    }}
                    title="Rename conversation"
                    className="text-[var(--echo-fg-muted)] hover:text-[var(--echo-fg)] cursor-pointer shrink-0"
                  >
                    <Pencil className="h-3 w-3" />
                  </button>
                )}
              </div>
            )}

            {activeProviderBanner ? (
              <Badge tone="accent" className="hidden sm:inline-flex">
                {activeProviderBanner.provider === "gemini" ? "GEMINI" : "GROQ"}
                {" · "}
                {activeProviderBanner.model}
              </Badge>
            ) : (
              <Badge
                tone={providerCatalog[selectedProvider]?.configured ? "success" : "warning"}
                className="hidden sm:inline-flex"
              >
                {selectedProvider === "gemini" ? "Gemini" : "Groq"}
                {selectedModel ? ` · ${selectedModel}` : ""}
              </Badge>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-1.5 shrink-0">
            <div
              role="group"
              aria-label="Select AI Provider"
              className="inline-flex h-8 items-center rounded-md border border-[var(--echo-border)] bg-[var(--echo-bg-elevated)] p-0.5"
            >
              {(["groq", "gemini"] as const).map((prov) => {
                const isSelected = selectedProvider === prov;
                const isReady = Boolean(providerCatalog[prov]?.configured);
                return (
                  <button
                    key={prov}
                    type="button"
                    disabled={streaming}
                    onClick={() => handleSelectProvider(prov)}
                    className={`inline-flex h-7 items-center gap-1.5 rounded px-2.5 text-xs font-medium transition-colors cursor-pointer disabled:opacity-50 ${
                      isSelected
                        ? "bg-[var(--echo-accent)] text-[#031018]"
                        : "text-[var(--echo-fg-muted)] hover:text-[var(--echo-fg)]"
                    }`}
                    title={
                      isReady
                        ? `${prov === "groq" ? "Groq Cloud" : "Google Gemini"} (Ready)`
                        : `${prov === "groq" ? "Groq Cloud" : "Google Gemini"} (Not configured on server)`
                    }
                  >
                    <span
                      className={`h-1.5 w-1.5 rounded-full ${
                        isSelected
                          ? isReady
                            ? "bg-emerald-950"
                            : "bg-amber-950"
                          : isReady
                          ? "bg-emerald-400"
                          : "bg-amber-400"
                      }`}
                    />
                    <span>{prov === "groq" ? "Groq" : "Gemini"}</span>
                  </button>
                );
              })}
            </div>

            <select
              aria-label="Select AI Model"
              value={selectedModel}
              disabled={streaming || modelOptionsForProvider.length === 0}
              onChange={(e) => handleSelectModel(e.target.value)}
              className="h-8 max-w-[180px] sm:max-w-[230px] rounded-md border border-[var(--echo-border)] bg-[var(--echo-bg-elevated)] px-2 text-xs text-[var(--echo-fg)] focus:outline-none focus:border-[var(--echo-accent)] disabled:opacity-50"
              title={savingPreference ? "Saving preference..." : "Select AI Model"}
            >
              {modelOptionsForProvider.length === 0 ? (
                <option value="">Loading models...</option>
              ) : (
                modelOptionsForProvider.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.label}
                  </option>
                ))
              )}
            </select>

            <Button
              size="sm"
              variant="secondary"
              disabled={screen.analyzing}
              onClick={async () => {
                setError(null);
                try {
                  let targetConvId = effectiveConvId;
                  if (!targetConvId) {
                    const created = await echoApi.createConversation({
                      title: "Screen Analysis",
                      surface: "workspace",
                    });
                    targetConvId = created.id;
                    setActiveConversationId(targetConvId);
                  }
                  const res = await screen.captureAndAnalyze(
                    "Analyze what is visible on screen right now.",
                    targetConvId
                  );
                  if (res && targetConvId) {
                    const updated = await echoApi.listMessages(targetConvId);
                    setMessages(updated);
                    await refreshAll();
                  }
                } catch (err) {
                  setError(err instanceof Error ? err.message : "Screen analysis failed.");
                }
              }}
              title="Analyze Screen"
            >
              <Monitor className="h-3.5 w-3.5" />
              <span className="hidden md:inline">{screen.analyzing ? "Analyzing..." : "Screen"}</span>
            </Button>

            <Button
              size="icon"
              variant={showContextPanel ? "accent" : "secondary"}
              onClick={() => setShowContextPanel((v) => !v)}
              title="Toggle Assistant Context Panel"
            >
              <PanelRight className="h-4 w-4" />
            </Button>
          </div>
        </div>

        {/* Central Provider Unavailable Notice (Administrator Action Required) */}
        {adminNotice && (
          <div className="shrink-0 border-b border-amber-500/30 bg-amber-500/10 px-4 py-2 text-xs text-[var(--echo-fg)]">
            <div className="mx-auto flex max-w-3xl items-center justify-between gap-2">
              <span>{adminNotice}</span>
              {user?.is_admin && (
                <Link href="/settings" className="font-medium text-[var(--echo-accent)] hover:underline shrink-0">
                  Admin Settings
                </Link>
              )}
            </div>
          </div>
        )}

        {/* Pending Action Approvals Banner */}
        {approvals.length > 0 && (
          <div className="shrink-0 border-b border-amber-500/25 bg-amber-500/10 px-4 py-2.5 space-y-2">
            {approvals.map((app) => (
              <div
                key={app.id}
                className="mx-auto flex max-w-3xl flex-wrap items-center justify-between gap-2 text-xs"
              >
                <div className="flex items-center gap-2 min-w-0">
                  <ShieldAlert className="h-4 w-4 text-amber-400 shrink-0" />
                  <span className="font-medium truncate">{app.summary}</span>
                  <Badge tone="warning">{app.risk_level} risk</Badge>
                </div>
                <div className="flex items-center gap-1.5">
                  <Button size="sm" variant="accent" onClick={() => handleApproval(app.id, "approved")}>
                    <Check className="h-3 w-3" /> Approve
                  </Button>
                  <Button
                    size="sm"
                    variant="danger"
                    onClick={() => handleApproval(app.id, "rejected")}
                  >
                    <X className="h-3 w-3" /> Reject
                  </Button>
                </div>
              </div>
            ))}
          </div>
        )}

        {/* Messages / Welcome Viewport */}
        <div className="flex-1 min-h-0 overflow-y-auto px-4 py-6 sm:px-6">
          <div className="mx-auto max-w-3xl">
            {messages.length === 0 ? (
              <div className="flex min-h-[55vh] flex-col items-center justify-center text-center py-6 space-y-6">
                <CharacterRenderer
                  character={activeCharacter}
                  preference={activePreference}
                  state={animationState}
                  speakingAmplitude={speakingAmplitude}
                  size={136}
                />

                <div className="space-y-1.5">
                  <h2 className="text-2xl font-semibold tracking-tight text-[var(--echo-fg)]">
                    ECHO
                  </h2>
                  <p className="text-sm text-[var(--echo-fg-muted)]">
                    Your intelligent personal assistant.
                  </p>
                </div>

                <div className="grid w-full max-w-xl gap-2.5 sm:grid-cols-2">
                  {WELCOME_SUGGESTIONS.map((s) => (
                    <button
                      key={s.label}
                      type="button"
                      onClick={() => {
                        if (s.kind === "upload") fileInputRef.current?.click();
                        else void sendMessage(s.prompt);
                      }}
                      className="flex items-center justify-between rounded-lg border border-[var(--echo-border)] bg-[var(--echo-bg-surface)] px-4 py-3 text-left text-xs font-medium text-[var(--echo-fg)] hover:border-[var(--echo-accent)]/50 hover:bg-[var(--echo-bg-subtle)] transition-colors cursor-pointer min-h-[44px]"
                    >
                      <span>{s.label}</span>
                      {s.kind === "upload" ? (
                        <FileUp className="h-3.5 w-3.5 text-[var(--echo-accent)] shrink-0" />
                      ) : (
                        <Sparkles className="h-3.5 w-3.5 text-[var(--echo-fg-muted)] shrink-0" />
                      )}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              <div className="space-y-6 pb-4">
                {messages.map((m) => {
                  const sources: WebSource[] = Array.isArray(m.metadata_json?.web_sources)
                    ? (m.metadata_json.web_sources as WebSource[])
                    : m.id.startsWith("tmp-a-")
                    ? liveSources
                    : [];
                  const providerUsed = m.metadata_json?.provider
                    ? String(m.metadata_json.provider).toUpperCase()
                    : null;
                  const switchedFrom = m.metadata_json?.switched_from
                    ? String(m.metadata_json.switched_from).toUpperCase()
                    : null;

                  return (
                    <div
                      key={m.id}
                      className={`flex flex-col ${m.role === "user" ? "items-end" : "items-start"}`}
                    >
                      {m.role === "user" && editingMessageId === m.id ? (
                        <div className="w-full max-w-[85%] rounded-lg border border-[var(--echo-accent)] bg-[var(--echo-bg-surface)] p-3 space-y-2">
                          <textarea
                            rows={3}
                            value={editingMessageText}
                            onChange={(e) => setEditingMessageText(e.target.value)}
                            className="w-full rounded-md border border-[var(--echo-border)] bg-[var(--echo-bg-elevated)] p-2 text-sm focus:outline-none"
                          />
                          <div className="flex justify-end gap-2">
                            <Button size="sm" variant="ghost" onClick={() => setEditingMessageId(null)}>
                              Cancel
                            </Button>
                            <Button size="sm" variant="accent" onClick={() => handleEditAndResend(m.id)}>
                              Resend
                            </Button>
                          </div>
                        </div>
                      ) : m.role === "user" ? (
                        <div className="max-w-[86%] sm:max-w-[78%] rounded-xl border border-[var(--echo-border)] bg-[var(--echo-bg-subtle)] px-4 py-2.5 text-sm leading-relaxed text-[var(--echo-fg)] whitespace-pre-wrap">
                          {m.content}
                        </div>
                      ) : (
                        <div className="w-full space-y-2">
                          <div className="flex items-center gap-2 text-[11px] font-medium text-[var(--echo-fg-muted)]">
                            <span className="h-2 w-2 rounded-full bg-[var(--echo-accent)]" />
                            <span>ECHO</span>
                          </div>
                          <div className="pl-4 border-l border-[var(--echo-border)] text-sm leading-relaxed text-[var(--echo-fg)]">
                            {m.content ? (
                              <MarkdownMessage content={m.content} />
                            ) : (
                              <span className="inline-flex items-center gap-2 text-xs text-[var(--echo-fg-muted)]">
                                <Loader2 className="h-3.5 w-3.5 animate-spin text-[var(--echo-accent)]" /> Generating response...
                              </span>
                            )}

                            {sources.length > 0 && (
                              <div className="mt-3 border-t border-[var(--echo-border)] pt-2.5 space-y-1.5">
                                <div className="text-[10px] font-semibold uppercase tracking-wider text-[var(--echo-fg-muted)]">
                                  Sources
                                </div>
                                <div className="flex flex-wrap gap-1.5">
                                  {sources.map((src, idx) => (
                                    <a
                                      key={idx}
                                      href={src.url}
                                      target="_blank"
                                      rel="noopener noreferrer"
                                      className="inline-flex items-center gap-1 rounded-md border border-[var(--echo-border)] bg-[var(--echo-bg-elevated)] px-2 py-1 text-[11px] text-[var(--echo-fg)] hover:border-[var(--echo-accent)]"
                                    >
                                      <span className="max-w-[180px] truncate">{src.title}</span>
                                      <ExternalLink className="h-2.5 w-2.5 shrink-0 text-[var(--echo-accent)]" />
                                    </a>
                                  ))}
                                </div>
                              </div>
                            )}
                          </div>
                        </div>
                      )}

                      {m.role === "user" && !m.id.startsWith("tmp-") && !streaming && editingMessageId !== m.id && (
                        <button
                          type="button"
                          onClick={() => {
                            setEditingMessageId(m.id);
                            setEditingMessageText(m.content);
                          }}
                          className="mt-1 inline-flex items-center gap-1 text-[11px] text-[var(--echo-fg-muted)] hover:text-[var(--echo-accent)] cursor-pointer"
                        >
                          <Pencil className="h-3 w-3" /> Edit
                        </button>
                      )}

                      {m.role === "assistant" && !m.id.startsWith("tmp-") && (
                        <div className="mt-1.5 pl-4 flex flex-wrap items-center gap-3 text-[11px] text-[var(--echo-fg-muted)]">
                          {providerUsed && (
                            <Badge tone="default">
                              {switchedFrom ? `${switchedFrom} -> ${providerUsed}` : providerUsed}
                            </Badge>
                          )}
                          {m.model_used && <span className="font-mono text-[10px]">{m.model_used}</span>}
                          <button
                            type="button"
                            onClick={() => {
                              navigator.clipboard?.writeText(m.content).catch(() => {});
                              setCopiedId(m.id);
                              setTimeout(() => setCopiedId(null), 1600);
                            }}
                            className="inline-flex items-center gap-1 hover:text-[var(--echo-fg)] cursor-pointer"
                          >
                            {copiedId === m.id ? <Check className="h-3 w-3 text-[var(--echo-success)]" /> : <Copy className="h-3 w-3" />}
                            {copiedId === m.id ? "Copied" : "Copy"}
                          </button>
                          {m.id === lastAssistantId && !streaming && (
                            <button
                              type="button"
                              onClick={handleRegenerate}
                              className="inline-flex items-center gap-1 hover:text-[var(--echo-accent)] cursor-pointer"
                            >
                              <RefreshCw className="h-3 w-3" /> Regenerate
                            </button>
                          )}
                          <button
                            type="button"
                            onClick={() => echoApi.submitFeedback({ message_id: m.id, rating: 1 }).catch(() => {})}
                            className="hover:text-[var(--echo-success)] cursor-pointer"
                            title="Helpful"
                          >
                            <ThumbsUp className="h-3 w-3" />
                          </button>
                          <button
                            type="button"
                            onClick={() => echoApi.submitFeedback({ message_id: m.id, rating: -1 }).catch(() => {})}
                            className="hover:text-[var(--echo-danger)] cursor-pointer"
                            title="Needs improvement"
                          >
                            <ThumbsDown className="h-3 w-3" />
                          </button>
                        </div>
                      )}
                    </div>
                  );
                })}
                <div ref={bottomRef} />
              </div>
            )}
          </div>
        </div>

        {/* Error Banner with Retry & Quick Provider Switch */}
        {(error || screen.error || voice.errorMessage) && (
          <div className="shrink-0 px-4 pb-2 sm:px-6">
            <div className="mx-auto flex max-w-3xl flex-wrap items-center justify-between gap-2 rounded-lg border border-[var(--echo-danger)]/35 bg-[var(--echo-danger)]/10 px-3.5 py-2 text-xs text-[var(--echo-danger)]">
              <span className="flex-1 min-w-[200px]">{error || screen.error || voice.errorMessage}</span>
              <div className="flex items-center gap-1.5 shrink-0">
                {error &&
                  !streaming &&
                  (() => {
                    const alt = selectedProvider === "groq" ? "gemini" : "groq";
                    if (!providerCatalog[alt]?.configured) return null;
                    return (
                      <Button
                        size="sm"
                        variant="secondary"
                        onClick={() => handleSelectProvider(alt)}
                      >
                        Switch to {alt === "groq" ? "Groq" : "Gemini"}
                      </Button>
                    );
                  })()}
                {lastPromptSent && !streaming && (
                  <Button size="sm" variant="secondary" onClick={() => void sendMessage(lastPromptSent)}>
                    <RefreshCw className="h-3 w-3" /> Retry
                  </Button>
                )}
              </div>
            </div>
          </div>
        )}

        {/* Tool Activity Strip */}
        {toolEvents.length > 0 && (
          <div className="shrink-0 border-t border-[var(--echo-border)] bg-[var(--echo-bg-elevated)] px-4 py-1.5">
            <div className="mx-auto flex max-w-3xl flex-wrap items-center gap-2 text-xs">
              <span className="font-medium text-[var(--echo-fg-muted)]">Tools:</span>
              {toolEvents.map((ev, idx) => (
                <Badge
                  key={`${ev.tool}-${idx}`}
                  tone={ev.status === "executed" ? "success" : ev.status === "awaiting_approval" ? "warning" : "danger"}
                >
                  {ev.tool} · {ev.status}
                </Badge>
              ))}
            </div>
          </div>
        )}

        {/* Integrated Bottom Message Composer */}
        <div className="shrink-0 border-t border-[var(--echo-border)] bg-[var(--echo-bg)] px-3 py-3 sm:px-6 pb-[max(0.75rem,env(safe-area-inset-bottom))]">
          <div className="mx-auto max-w-3xl space-y-2">
            {(attachedFiles.length > 0 || voice.isListening) && (
              <div className="flex flex-wrap items-center gap-1.5">
                {voice.isListening && (
                  <Badge tone="accent">
                    <span className="h-1.5 w-1.5 rounded-full bg-[var(--echo-accent)] animate-pulse" />
                    Listening — speak now
                  </Badge>
                )}
                {attachedFiles.map((f) => (
                  <Badge key={f.id} tone="default">
                    {f.filename}
                  </Badge>
                ))}
              </div>
            )}

            <form
              onSubmit={(e) => {
                e.preventDefault();
                void sendMessage(input);
              }}
              className="flex items-end gap-1.5 rounded-xl border border-[var(--echo-border-strong)] bg-[var(--echo-bg-elevated)] p-2 focus-within:border-[var(--echo-accent)] transition-colors"
            >
              <input
                ref={fileInputRef}
                type="file"
                accept=".pdf,.txt,.docx,.csv,.xlsx,.md,.json,.py,.ts,.tsx,.js,.png,.jpg,.jpeg,.webp"
                className="hidden"
                onChange={handleUpload}
              />
              <Button
                type="button"
                size="icon"
                variant="ghost"
                onClick={() => fileInputRef.current?.click()}
                title="Attach file (PDF, DOCX, XLSX, CSV, Code, Image)"
              >
                <FileUp className="h-4 w-4" />
              </Button>
              <Button
                type="button"
                size="sm"
                variant={webSearchEnabled ? "accent" : "ghost"}
                onClick={() => setWebSearchEnabled((v) => !v)}
                title="Toggle live web search"
              >
                <Globe className="h-3.5 w-3.5" />
                <span className="hidden sm:inline">Web</span>
              </Button>
              <Button
                type="button"
                size="icon"
                variant={voice.isListening ? "danger" : "ghost"}
                onClick={() => (voice.isListening ? voice.stopListening() : voice.startListening())}
                title={voice.isListening ? "Stop recording" : "Voice input"}
              >
                {voice.isListening ? <MicOff className="h-4 w-4" /> : <Mic className="h-4 w-4" />}
              </Button>

              <textarea
                rows={1}
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    void sendMessage(input);
                  }
                }}
                placeholder="Message ECHO... (Enter to send, Shift+Enter for newline)"
                className="min-h-[38px] max-h-36 flex-1 resize-y bg-transparent px-2 py-2 text-sm text-[var(--echo-fg)] placeholder:text-[var(--echo-fg-muted)] focus:outline-none"
              />

              {streaming ? (
                <Button type="button" variant="danger" size="sm" onClick={stopGeneration}>
                  <Square className="h-3.5 w-3.5" />
                  <span className="hidden sm:inline">Stop</span>
                </Button>
              ) : voice.isSpeaking ? (
                <Button type="button" size="icon" variant="danger" onClick={voice.interruptSpeech} title="Interrupt speech">
                  <Square className="h-4 w-4" />
                </Button>
              ) : (
                <Button type="submit" variant="accent" size="icon" disabled={!input.trim()} title="Send message">
                  <Send className="h-4 w-4" />
                </Button>
              )}
            </form>
          </div>
        </div>
      </div>

      {/* Optional Toggleable Right Context Panel */}
      {showContextPanel && (
        <aside className="fixed inset-y-0 right-0 z-40 flex w-72 flex-col justify-between border-l border-[var(--echo-border)] bg-[var(--echo-bg-elevated)] p-4 shadow-2xl xl:static xl:shadow-none">
          <div className="space-y-4 overflow-y-auto">
            <div className="flex items-center justify-between border-b border-[var(--echo-border)] pb-3">
              <span className="text-xs font-semibold uppercase tracking-wider text-[var(--echo-fg-muted)]">
                Assistant Context
              </span>
              <button
                type="button"
                onClick={() => setShowContextPanel(false)}
                className="rounded p-1 text-[var(--echo-fg-muted)] hover:text-[var(--echo-fg)] cursor-pointer"
                aria-label="Hide context panel"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="flex flex-col items-center rounded-lg border border-[var(--echo-border)] bg-[var(--echo-bg)] py-4">
              <CharacterRenderer
                character={activeCharacter}
                preference={activePreference}
                state={animationState}
                speakingAmplitude={speakingAmplitude}
                size={152}
              />
            </div>

            <div className="space-y-2.5 text-xs">
              <div className="flex items-center justify-between rounded-md border border-[var(--echo-border)] bg-[var(--echo-bg)] px-3 py-2">
                <span className="text-[var(--echo-fg-muted)]">Status</span>
                <Badge tone="accent">{animationState}</Badge>
              </div>
              <div className="flex items-center justify-between rounded-md border border-[var(--echo-border)] bg-[var(--echo-bg)] px-3 py-2">
                <span className="text-[var(--echo-fg-muted)]">AI Model</span>
                <span className="font-mono text-[11px] truncate max-w-[160px]">
                  {activeProviderBanner
                    ? `${activeProviderBanner.provider}: ${activeProviderBanner.model}`
                    : `${selectedProvider}: ${
                        selectedModel ||
                        providerCatalog[selectedProvider]?.selected_model ||
                        sharedPrimaryProvider ||
                        selectedProvider
                      }`}
                </span>
              </div>
              <Link
                href="/computer"
                className="flex items-center justify-between rounded-md border border-[var(--echo-border)] bg-[var(--echo-bg)] px-3 py-2 hover:border-[var(--echo-accent)]/50"
              >
                <span className="inline-flex items-center gap-1.5 text-[var(--echo-fg-muted)]">
                  <Cpu className="h-3.5 w-3.5" /> Desktop Agent
                </span>
                <Badge tone={desktopAgentStatus?.connected ? "success" : "warning"}>
                  {desktopAgentStatus?.connected ? "Online" : "Offline"}
                </Badge>
              </Link>
              <div className="flex items-center justify-between rounded-md border border-[var(--echo-border)] bg-[var(--echo-bg)] px-3 py-2">
                <span className="text-[var(--echo-fg-muted)]">Voice Output</span>
                <span>{activePreference?.voice_name || "Fenrir"}</span>
              </div>
            </div>
          </div>

          <div className="border-t border-[var(--echo-border)] pt-3 flex items-center justify-between text-[11px] text-[var(--echo-fg-muted)]">
            <Link href="/studio" className="hover:text-[var(--echo-fg)]">
              Identity Settings
            </Link>
            <Link href="/integrations" className="hover:text-[var(--echo-fg)]">
              Permissions
            </Link>
          </div>
        </aside>
      )}
    </div>
  );
}
