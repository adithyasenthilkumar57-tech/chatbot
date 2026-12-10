"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  Check,
  Copy,
  ExternalLink,
  Globe,
  Loader2,
  Mic,
  MicOff,
  Monitor,
  Paperclip,
  Pencil,
  Plus,
  RefreshCw,
  Search,
  Send,
  ShieldAlert,
  Square,
  ThumbsDown,
  ThumbsUp,
  Trash2,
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
import { Badge, Button, Card } from "@/components/ui/primitives";

type WebSource = { title: string; url: string; snippet: string };

let _tmpMsgSeq = 0;
function nextTmpId(prefix: string): string {
  _tmpMsgSeq += 1;
  return `tmp-${prefix}-${_tmpMsgSeq}`;
}

export default function ChatPage() {
  const {
    user,
    conversations,
    desktopAgentStatus,
    activeCharacter,
    activePreference,
    animationState,
    speakingAmplitude,
    setAnimationState,
    refreshAll,
  } = useEcho();
  const screen = useScreenCapture();

  const [selectedConvId, setSelectedConvId] = useState<string | null>(null);
  const [convSearch, setConvSearch] = useState("");
  const [renamingConvId, setRenamingConvId] = useState<string | null>(null);
  const [renameText, setRenameText] = useState("");

  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [approvals, setApprovals] = useState<ActionApprovalItem[]>([]);
  const [providerCatalog, setProviderCatalog] = useState<Record<string, AiProviderStatus>>({});
  const [selectedProvider, setSelectedProvider] = useState<string>("auto");
  const [selectedModel, setSelectedModel] = useState<string>("");
  const [webSearchEnabled, setWebSearchEnabled] = useState<boolean>(false);
  const [activeProviderBanner, setActiveProviderBanner] = useState<{
    provider: string;
    model: string;
    switched_from?: string | null;
    reason?: string | null;
  } | null>(null);

  const [input, setInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [editingMessageId, setEditingMessageId] = useState<string | null>(null);
  const [editingMessageText, setEditingMessageText] = useState("");
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [attachedFiles, setAttachedFiles] = useState<Array<{ id: string; filename: string }>>([]);
  const [liveSources, setLiveSources] = useState<WebSource[]>([]);
  const [toolEvents, setToolEvents] = useState<Array<{ tool: string; status: string; detail?: string }>>([]);
  const [error, setError] = useState<string | null>(null);

  const fileInputRef = useRef<HTMLInputElement>(null);
  const abortControllerRef = useRef<AbortController | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);

  const effectiveConvId = selectedConvId || conversations[0]?.id || null;

  const filteredConversations = useMemo(() => {
    const q = convSearch.trim().toLowerCase();
    if (!q) return conversations;
    return conversations.filter((c) => c.title.toLowerCase().includes(q));
  }, [conversations, convSearch]);

  const modelOptionsForProvider = useMemo(() => {
    if (selectedProvider === "auto") {
      return Object.values(providerCatalog).flatMap((p) =>
        (p.models || []).map((m) => ({
          id: m.id,
          label: `${p.id.toUpperCase()} · ${m.label}`,
        }))
      );
    }
    const spec = providerCatalog[selectedProvider];
    return (spec?.models || []).map((m) => ({ id: m.id, label: m.label }));
  }, [providerCatalog, selectedProvider]);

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
        setProviderCatalog(provRes.providers);
        setSelectedProvider(provRes.provider_mode === "manual" ? provRes.primary_provider : "auto");
        setApprovals(appList.filter((a) => a.decision === "pending"));
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [user]);

  useEffect(() => {
    if (!effectiveConvId) return;
    let active = true;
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
  }, [messages]);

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
        const toolName = String(ev.tool || ev.tool_name || "action");
        const st = String(ev.status || "executed");
        const detail = String(ev.summary || ev.reason || ev.error || "");
        setToolEvents((prev) => [...prev.slice(-4), { tool: toolName, status: st, detail }]);
        await loadApprovals();
      },
      onDone: async () => {
        setAttachedFiles([]);
        setLiveSources([]);
        const updated = await echoApi.listMessages(convId);
        setMessages(updated);
        await refreshAll();
        await loadApprovals();
      },
      onError: (err: { message: string }) => {
        setError(err.message);
      },
    };
  };

  const stopGeneration = () => {
    abortControllerRef.current?.abort();
    abortControllerRef.current = null;
    setStreaming(false);
    setAnimationState("IDLE");
  };

  const sendMessage = async (text: string) => {
    const trimmed = text.trim();
    if (!trimmed || streaming) return;
    setError(null);
    setLiveSources([]);
    setInput("");
    setStreaming(true);

    const controller = new AbortController();
    abortControllerRef.current = controller;

    try {
      let convId = effectiveConvId;
      if (!convId) {
        const created = await echoApi.createConversation({
          title: trimmed.slice(0, 64),
          surface: "workspace",
        });
        convId = created.id;
        setSelectedConvId(convId);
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
      const tmpBotId = nextTmpId("a");
      setMessages((prev) => [
        ...prev,
        tmpUser,
        {
          id: tmpBotId,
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
        makeStreamHandlers(convId, tmpBotId),
        controller.signal
      );
    } catch (err) {
      if ((err as Error)?.name !== "AbortError") {
        setError(err instanceof Error ? err.message : "Failed to send message.");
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
        setError(err instanceof Error ? err.message : "Failed to regenerate.");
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
        setError(err instanceof Error ? err.message : "Failed to resend edited message.");
      }
    } finally {
      abortControllerRef.current = null;
      setStreaming(false);
    }
  };

  const voice = useVoicePipeline({
    onUserTranscript: (t) => sendMessage(t),
  });

  const handleNewChat = async () => {
    const conv = await echoApi.createConversation({
      title: "New Conversation",
      surface: "workspace",
    });
    await refreshAll();
    setSelectedConvId(conv.id);
    setMessages([]);
    setActiveProviderBanner(null);
  };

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
    await echoApi.decideApproval(id, decision);
    await loadApprovals();
  };

  const lastAssistantId = [...messages].reverse().find((m) => m.role === "assistant")?.id;

  return (
    <div className="mx-auto grid h-[calc(100vh-8.5rem)] max-w-7xl gap-5 lg:grid-cols-[260px_1fr_270px]">
      {/* Conversation Sidebar with Search, Rename & Delete */}
      <Card className="hidden lg:flex flex-col p-4 overflow-hidden space-y-3">
        <Button onClick={handleNewChat} className="w-full">
          <Plus className="h-4 w-4" /> New Conversation
        </Button>

        <div className="relative">
          <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-[var(--echo-fg-muted)]" />
          <input
            value={convSearch}
            onChange={(e) => setConvSearch(e.target.value)}
            placeholder="Search conversations..."
            className="h-8 w-full rounded-lg border border-[var(--echo-border)] bg-[var(--echo-bg-subtle)] pl-8 pr-2.5 text-xs focus:outline-none focus:border-sky-500/50"
          />
        </div>

        <div className="flex-1 space-y-1.5 overflow-y-auto pr-1">
          {filteredConversations.map((c) => (
            <div
              key={c.id}
              onClick={() => setSelectedConvId(c.id)}
              className={`group flex items-center justify-between gap-1.5 rounded-xl px-3 py-2 text-xs cursor-pointer transition-colors ${
                effectiveConvId === c.id
                  ? "bg-sky-600/20 border border-sky-500/35 text-[var(--echo-fg)]"
                  : "text-[var(--echo-fg-muted)] hover:bg-[var(--echo-bg-subtle)]"
              }`}
            >
              {renamingConvId === c.id ? (
                <form
                  onSubmit={async (e) => {
                    e.preventDefault();
                    if (renameText.trim()) {
                      await echoApi.renameConversation(c.id, renameText.trim());
                      await refreshAll();
                    }
                    setRenamingConvId(null);
                  }}
                  onClick={(e) => e.stopPropagation()}
                  className="flex flex-1 items-center gap-1"
                >
                  <input
                    autoFocus
                    value={renameText}
                    onChange={(e) => setRenameText(e.target.value)}
                    onBlur={() => setRenamingConvId(null)}
                    className="h-6 w-full rounded bg-black/30 px-1.5 text-xs text-white focus:outline-none"
                  />
                </form>
              ) : (
                <>
                  <span className="truncate font-medium">{c.title}</span>
                  <div className="flex items-center gap-1 opacity-0 group-hover:opacity-100">
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        setRenamingConvId(c.id);
                        setRenameText(c.title);
                      }}
                      className="text-[var(--echo-fg-muted)] hover:text-sky-400 cursor-pointer"
                      title="Rename conversation"
                    >
                      <Pencil className="h-3 w-3" />
                    </button>
                    <button
                      type="button"
                      onClick={async (e) => {
                        e.stopPropagation();
                        await echoApi.deleteConversation(c.id);
                        if (selectedConvId === c.id) setSelectedConvId(null);
                        await refreshAll();
                      }}
                      className="text-[var(--echo-fg-muted)] hover:text-rose-400 cursor-pointer"
                      title="Delete conversation"
                    >
                      <Trash2 className="h-3 w-3" />
                    </button>
                  </div>
                </>
              )}
            </div>
          ))}
        </div>
      </Card>

      {/* Main Chat Stream */}
      <Card className="flex flex-col overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--echo-border)] px-4 py-3">
          <div className="flex items-center gap-2">
            <h1 className="text-sm font-semibold">ECHO AI Chat</h1>
            {activeProviderBanner ? (
              <Badge tone="blue">
                {activeProviderBanner.switched_from
                  ? `${activeProviderBanner.switched_from.toUpperCase()} -> ${activeProviderBanner.provider.toUpperCase()}`
                  : activeProviderBanner.provider.toUpperCase()}
                {" · "}
                {activeProviderBanner.model}
              </Badge>
            ) : (
              <Badge tone="violet">
                {selectedProvider === "auto" ? "Auto Failover" : selectedProvider.toUpperCase()}
              </Badge>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-1.5">
            <select
              value={selectedProvider}
              onChange={(e) => {
                setSelectedProvider(e.target.value);
                setSelectedModel("");
              }}
              className="h-8 rounded-lg border border-[var(--echo-border)] bg-[var(--echo-bg-elevated)] px-2 text-xs"
              title="Select AI Provider or Auto Failover"
            >
              <option value="auto">Auto (Gemini -&gt; Groq -&gt; Ollama)</option>
              <option value="gemini">Google Gemini</option>
              <option value="groq">Groq Cloud</option>
              <option value="ollama">Local Ollama</option>
            </select>

            <select
              value={selectedModel}
              onChange={(e) => setSelectedModel(e.target.value)}
              className="h-8 max-w-[190px] rounded-lg border border-[var(--echo-border)] bg-[var(--echo-bg-elevated)] px-2 text-xs"
            >
              <option value="">Provider Default Model</option>
              {modelOptionsForProvider.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.label}
                </option>
              ))}
            </select>

            <Button
              size="sm"
              variant="secondary"
              onClick={async () => {
                const res = await screen.captureAndAnalyze(
                  "Analyze what is visible on screen right now.",
                  effectiveConvId
                );
                if (res && effectiveConvId) {
                  const updated = await echoApi.listMessages(effectiveConvId);
                  setMessages(updated);
                }
              }}
            >
              <Monitor className="h-3.5 w-3.5" /> Screen
            </Button>
          </div>
        </div>

        {/* Pending Action Approvals Banner */}
        {approvals.length > 0 && (
          <div className="border-b border-amber-500/30 bg-amber-500/10 p-3 space-y-2">
            {approvals.map((app) => (
              <div
                key={app.id}
                className="flex flex-wrap items-center justify-between gap-2 text-xs"
              >
                <div className="flex items-center gap-2">
                  <ShieldAlert className="h-4 w-4 text-amber-400 shrink-0" />
                  <span className="font-medium">{app.summary}</span>
                  <Badge tone="warning">{app.risk_level} risk</Badge>
                </div>
                <div className="flex items-center gap-1.5">
                  <Button size="sm" onClick={() => handleApproval(app.id, "approved")}>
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

        {/* Messages Scroll Area */}
        <div className="flex-1 space-y-4 overflow-y-auto p-5">
          {messages.length === 0 ? (
            <div className="flex h-full flex-col items-center justify-center text-center space-y-2.5">
              <p className="text-base font-semibold">Ask ECHO anything</p>
              <p className="max-w-lg text-xs text-[var(--echo-fg-muted)] leading-relaxed">
                Ask general questions, write or debug complete programs, analyze PDF/DOCX/XLSX/CSV files, toggle Live Web Search, or switch smoothly across Gemini, Groq, and Local Ollama.
              </p>
            </div>
          ) : (
            messages.map((m) => {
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
                    <div className="w-full max-w-[82%] rounded-2xl border border-sky-500/40 bg-[var(--echo-bg-elevated)] p-3 space-y-2">
                      <textarea
                        rows={3}
                        value={editingMessageText}
                        onChange={(e) => setEditingMessageText(e.target.value)}
                        className="w-full rounded-xl border border-[var(--echo-border)] bg-[var(--echo-bg-subtle)] p-2 text-sm focus:outline-none"
                      />
                      <div className="flex justify-end gap-2">
                        <Button size="sm" variant="ghost" onClick={() => setEditingMessageId(null)}>
                          Cancel
                        </Button>
                        <Button size="sm" onClick={() => handleEditAndResend(m.id)}>
                          Resend
                        </Button>
                      </div>
                    </div>
                  ) : (
                    <div
                      className={`max-w-[85%] rounded-2xl px-4 py-3 text-sm leading-relaxed ${
                        m.role === "user"
                          ? "bg-gradient-to-r from-violet-600 to-indigo-600 text-white whitespace-pre-wrap"
                          : "border border-[var(--echo-border)] bg-[var(--echo-bg-elevated)]"
                      }`}
                    >
                      {m.role === "assistant" ? (
                        m.content ? (
                          <MarkdownMessage content={m.content} />
                        ) : (
                          <span className="inline-flex items-center gap-2 text-xs text-[var(--echo-fg-muted)]">
                            <Loader2 className="h-3.5 w-3.5 animate-spin" /> Thinking &amp; streaming...
                          </span>
                        )
                      ) : (
                        m.content
                      )}

                      {sources.length > 0 && (
                        <div className="mt-3 border-t border-[var(--echo-border)] pt-2 space-y-1">
                          <div className="text-[10px] font-semibold uppercase tracking-wider text-sky-400">
                            Web Sources Retrieved
                          </div>
                          <div className="flex flex-wrap gap-1.5">
                            {sources.map((src, idx) => (
                              <a
                                key={idx}
                                href={src.url}
                                target="_blank"
                                rel="noopener noreferrer"
                                className="inline-flex items-center gap-1 rounded-lg border border-sky-500/30 bg-sky-500/10 px-2 py-0.5 text-[11px] text-sky-300 hover:bg-sky-500/20"
                              >
                                <span className="max-w-[180px] truncate">{src.title}</span>
                                <ExternalLink className="h-2.5 w-2.5 shrink-0" />
                              </a>
                            ))}
                          </div>
                        </div>
                      )}
                    </div>
                  )}

                  {/* Message Action Controls */}
                  {m.role === "user" && !m.id.startsWith("tmp-") && !streaming && editingMessageId !== m.id && (
                    <button
                      type="button"
                      onClick={() => {
                        setEditingMessageId(m.id);
                        setEditingMessageText(m.content);
                      }}
                      className="mt-1 inline-flex items-center gap-1 text-[11px] text-[var(--echo-fg-muted)] hover:text-sky-400 cursor-pointer"
                    >
                      <Pencil className="h-3 w-3" /> Edit
                    </button>
                  )}

                  {m.role === "assistant" && !m.id.startsWith("tmp-") && (
                    <div className="mt-1 flex flex-wrap items-center gap-2.5 text-[11px] text-[var(--echo-fg-muted)]">
                      {providerUsed && (
                        <Badge tone="default">
                          {switchedFrom ? `${switchedFrom} -> ${providerUsed}` : providerUsed}
                        </Badge>
                      )}
                      {m.model_used && <span>{m.model_used}</span>}
                      <button
                        type="button"
                        onClick={() => {
                          navigator.clipboard?.writeText(m.content);
                          setCopiedId(m.id);
                          setTimeout(() => setCopiedId(null), 1600);
                        }}
                        className="inline-flex items-center gap-1 hover:text-sky-400 cursor-pointer"
                        title="Copy response"
                      >
                        {copiedId === m.id ? <Check className="h-3 w-3 text-emerald-400" /> : <Copy className="h-3 w-3" />}
                        {copiedId === m.id ? "Copied" : "Copy"}
                      </button>
                      {m.id === lastAssistantId && !streaming && (
                        <button
                          type="button"
                          onClick={handleRegenerate}
                          className="inline-flex items-center gap-1 hover:text-violet-400 cursor-pointer"
                          title="Regenerate response"
                        >
                          <RefreshCw className="h-3 w-3" /> Regenerate
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() => echoApi.submitFeedback({ message_id: m.id, rating: 1 })}
                        className="hover:text-emerald-400 cursor-pointer"
                        title="Helpful"
                      >
                        <ThumbsUp className="h-3 w-3" />
                      </button>
                      <button
                        type="button"
                        onClick={() => echoApi.submitFeedback({ message_id: m.id, rating: -1 })}
                        className="hover:text-rose-400 cursor-pointer"
                        title="Needs improvement"
                      >
                        <ThumbsDown className="h-3 w-3" />
                      </button>
                    </div>
                  )}
                </div>
              );
            })
          )}
          <div ref={bottomRef} />
        </div>

        {(error || screen.error || voice.errorMessage) && (
          <div className="mx-5 mb-2 rounded-xl border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-xs text-amber-300">
            {error || screen.error || voice.errorMessage}
          </div>
        )}

        {/* Live Tool / Computer Task Execution Activity */}
        {toolEvents.length > 0 && (
          <div className="border-b border-sky-500/20 bg-sky-500/5 px-4 py-2 flex flex-wrap items-center gap-2 text-xs">
            <span className="font-semibold text-sky-400">Task Activity:</span>
            {toolEvents.map((ev, idx) => (
              <Badge
                key={`${ev.tool}-${idx}`}
                tone={
                  ev.status === "executed"
                    ? "success"
                    : ev.status === "awaiting_approval"
                    ? "warning"
                    : "pink"
                }
              >
                {ev.tool}: {ev.status}
              </Badge>
            ))}
          </div>
        )}

        {/* Composer */}
        <div className="border-t border-[var(--echo-border)] p-4 space-y-2.5">
          {attachedFiles.length > 0 && (
            <div className="flex flex-wrap gap-1.5">
              {attachedFiles.map((f) => (
                <Badge key={f.id} tone="blue">
                  {f.filename}
                </Badge>
              ))}
            </div>
          )}

          <form
            onSubmit={(e) => {
              e.preventDefault();
              sendMessage(input);
            }}
            className="flex items-end gap-2"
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
              variant="secondary"
              onClick={() => fileInputRef.current?.click()}
              title="Attach PDF, DOCX, XLSX, CSV, TXT, Code or Image"
            >
              <Paperclip className="h-4 w-4" />
            </Button>
            <Button
              type="button"
              size="sm"
              variant={webSearchEnabled ? "primary" : "secondary"}
              onClick={() => setWebSearchEnabled((v) => !v)}
              title="Toggle live web search retrieval"
            >
              <Globe className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">Web</span>
            </Button>
            <Button
              type="button"
              size="icon"
              variant={voice.isListening ? "danger" : "secondary"}
              onClick={() => (voice.isListening ? voice.stopListening() : voice.startListening())}
              title="Voice input"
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
              placeholder="Ask ECHO anything... (Enter to send, Shift+Enter for new line)"
              className="min-h-10 max-h-36 flex-1 resize-y rounded-xl border border-[var(--echo-border)] bg-[var(--echo-bg-elevated)] px-3.5 py-2 text-sm focus:outline-none focus:border-sky-500/60"
            />
            {streaming ? (
              <Button type="button" variant="danger" onClick={stopGeneration} title="Stop generation">
                <Square className="h-4 w-4" /> Stop
              </Button>
            ) : voice.isSpeaking ? (
              <Button type="button" size="icon" variant="danger" onClick={voice.interruptSpeech}>
                <Square className="h-4 w-4" />
              </Button>
            ) : (
              <Button type="submit" disabled={!input.trim()}>
                <Send className="h-4 w-4" />
              </Button>
            )}
          </form>
        </div>
      </Card>

      {/* Right Male ECHO Companion Co-Pilot */}
      <Card className="hidden lg:flex flex-col items-center justify-between p-5 text-center">
        <div className="w-full space-y-1">
          <div className="text-xs font-semibold uppercase tracking-wider text-[var(--echo-fg-muted)]">
            Active Companion
          </div>
          <div className="text-sm font-semibold">
            {activePreference?.custom_name || activeCharacter?.name || "ECHO"}
          </div>
        </div>

        <CharacterRenderer
          character={activeCharacter}
          preference={activePreference}
          state={animationState}
          speakingAmplitude={speakingAmplitude}
          size={195}
        />

        <div className="w-full space-y-2 text-left text-xs border-t border-[var(--echo-border)] pt-4">
          <div className="flex justify-between items-center">
            <span className="text-[var(--echo-fg-muted)]">State</span>
            <Badge tone={animationState === "ERROR" ? "pink" : animationState === "EXECUTING" || animationState === "SPEAKING" ? "blue" : "violet"}>
              {animationState}
            </Badge>
          </div>
          <div className="flex justify-between items-center">
            <span className="text-[var(--echo-fg-muted)]">Computer</span>
            <Badge tone={desktopAgentStatus?.connected ? "success" : "warning"}>
              {desktopAgentStatus?.connected
                ? `Online · ${desktopAgentStatus.agents[0]?.hostname || "Host"}`
                : "Agent Offline"}
            </Badge>
          </div>
          <div className="flex justify-between">
            <span className="text-[var(--echo-fg-muted)]">Personality</span>
            <span className="font-medium capitalize">
              {activePreference?.personality_preset || "friendly"}
            </span>
          </div>
          <div className="flex justify-between">
            <span className="text-[var(--echo-fg-muted)]">Voice</span>
            <span className="font-medium">{activePreference?.voice_name || "Fenrir"}</span>
          </div>
          <div className="flex justify-between">
            <span className="text-[var(--echo-fg-muted)]">AI Mode</span>
            <span className="font-medium uppercase">{selectedProvider}</span>
          </div>
        </div>
      </Card>
    </div>
  );
}
