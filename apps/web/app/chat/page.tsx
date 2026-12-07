"use client";

import React, { useEffect, useRef, useState } from "react";
import {
  Check,
  Loader2,
  Mic,
  MicOff,
  Monitor,
  Paperclip,
  Plus,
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
import { ActionApprovalItem, ChatMessage, echoApi } from "@/services/api";
import { CharacterRenderer } from "@/components/character/CharacterRenderer";
import { Badge, Button, Card } from "@/components/ui/primitives";

export default function ChatPage() {
  const {
    user,
    conversations,
    activeCharacter,
    activePreference,
    animationState,
    speakingAmplitude,
    setAnimationState,
    refreshAll,
  } = useEcho();
  const screen = useScreenCapture();

  const [selectedConvId, setSelectedConvId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [approvals, setApprovals] = useState<ActionApprovalItem[]>([]);
  const [models, setModels] = useState<Array<{ id: string; label: string }>>([]);
  const [selectedModel, setSelectedModel] = useState<string>("");
  const [input, setInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [attachedFiles, setAttachedFiles] = useState<Array<{ id: string; filename: string }>>([]);
  const [error, setError] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const bottomRef = useRef<HTMLDivElement>(null);

  const loadApprovals = async () => {
    const list = await echoApi.listApprovals().catch(() => []);
    setApprovals(list.filter((a) => a.decision === "pending"));
  };

  const effectiveConvId = selectedConvId || conversations[0]?.id || null;

  useEffect(() => {
    if (!user) return;
    let active = true;
    echoApi
      .listModels()
      .then((res) => {
        if (!active) return;
        const textModels = res.configured_models.filter((m) =>
          m.capabilities.includes("text")
        );
        setModels(textModels);
        if (textModels[0] && !selectedModel) {
          setSelectedModel(textModels[0].id);
        }
      })
      .catch(() => {});
    echoApi
      .listApprovals()
      .then((list) => {
        if (active) setApprovals(list.filter((a) => a.decision === "pending"));
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [selectedModel, user]);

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

  const sendMessage = async (text: string) => {
    const trimmed = text.trim();
    if (!trimmed || streaming) return;
    setError(null);
    setInput("");
    setStreaming(true);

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
        id: `tmp-u-${Date.now()}`,
        conversation_id: convId,
        role: "user",
        content: trimmed,
        metadata_json: {},
        token_count: 0,
        created_at: new Date().toISOString(),
      };
      const tmpBotId = `tmp-a-${Date.now()}`;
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
          created_at: new Date().toISOString(),
        },
      ]);

      let acc = "";
      await echoApi.streamMessage(
        convId,
        {
          content: trimmed,
          surface: "workspace",
          model: selectedModel || null,
          attachment_ids: attachedFiles.map((f) => f.id),
        },
        {
          onState: (st) => setAnimationState(st),
          onToken: (tok) => {
            acc += tok;
            setMessages((prev) =>
              prev.map((m) => (m.id === tmpBotId ? { ...m, content: acc } : m))
            );
          },
          onToolEvent: async () => {
            await loadApprovals();
          },
          onDone: async () => {
            setAttachedFiles([]);
            const updated = await echoApi.listMessages(convId!);
            setMessages(updated);
            await refreshAll();
            await loadApprovals();
          },
          onError: (err) => {
            setError(err.message);
          },
        }
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to send message.");
    } finally {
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
  };

  const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const up = await echoApi.uploadFile(file);
    setAttachedFiles((prev) => [...prev, { id: up.id, filename: up.filename }]);
  };

  const handleApproval = async (id: string, decision: "approved" | "rejected") => {
    await echoApi.decideApproval(id, decision);
    await loadApprovals();
  };

  return (
    <div className="mx-auto grid h-[calc(100vh-8.5rem)] max-w-7xl gap-5 lg:grid-cols-[260px_1fr_280px]">
      {/* Conversation Sidebar */}
      <Card className="hidden lg:flex flex-col p-4 overflow-hidden">
        <Button onClick={handleNewChat} className="w-full mb-4">
          <Plus className="h-4 w-4" /> New Conversation
        </Button>

        <div className="flex-1 space-y-1.5 overflow-y-auto pr-1">
          {conversations.map((c) => (
            <div
              key={c.id}
              onClick={() => {
                setSelectedConvId(c.id);
              }}
              className={`group flex items-center justify-between rounded-xl px-3 py-2.5 text-xs cursor-pointer transition-colors ${
                effectiveConvId === c.id
                  ? "bg-violet-600/20 border border-violet-500/30 text-[var(--echo-fg)]"
                  : "text-[var(--echo-fg-muted)] hover:bg-[var(--echo-bg-subtle)]"
              }`}
            >
              <span className="truncate font-medium">{c.title}</span>
              <button
                onClick={async (e) => {
                  e.stopPropagation();
                  await echoApi.deleteConversation(c.id);
                  if (selectedConvId === c.id) setSelectedConvId(null);
                  await refreshAll();
                }}
                className="opacity-0 group-hover:opacity-100 text-[var(--echo-fg-muted)] hover:text-rose-400"
                title="Delete conversation"
              >
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </div>
          ))}
        </div>
      </Card>

      {/* Main Chat Stream */}
      <Card className="flex flex-col overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--echo-border)] px-5 py-3">
          <div className="flex items-center gap-2">
            <h1 className="text-sm font-semibold">Workspace Conversation</h1>
            <Badge tone="violet">Streaming</Badge>
          </div>
          <div className="flex items-center gap-2">
            <select
              value={selectedModel}
              onChange={(e) => setSelectedModel(e.target.value)}
              className="h-8 rounded-lg border border-[var(--echo-border)] bg-[var(--echo-bg-elevated)] px-2.5 text-xs"
            >
              {models.map((m) => (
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
              <Monitor className="h-3.5 w-3.5" /> Screen Vision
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

        <div className="flex-1 space-y-4 overflow-y-auto p-5">
          {messages.length === 0 ? (
            <div className="flex h-full flex-col items-center justify-center text-center space-y-2">
              <p className="text-sm font-medium">Start a conversation with ECHO</p>
              <p className="max-w-md text-xs text-[var(--echo-fg-muted)]">
                Attach files safely, ask about your projects or tasks, or use voice and screen understanding.
              </p>
            </div>
          ) : (
            messages.map((m) => (
              <div
                key={m.id}
                className={`flex flex-col ${m.role === "user" ? "items-end" : "items-start"}`}
              >
                <div
                  className={`max-w-[82%] rounded-2xl px-4 py-3 text-sm leading-relaxed whitespace-pre-wrap ${
                    m.role === "user"
                      ? "bg-gradient-to-r from-violet-600 to-indigo-600 text-white"
                      : "border border-[var(--echo-border)] bg-[var(--echo-bg-elevated)]"
                  }`}
                >
                  {m.content || (
                    <span className="inline-flex items-center gap-2 text-xs text-[var(--echo-fg-muted)]">
                      <Loader2 className="h-3.5 w-3.5 animate-spin" /> Generating response...
                    </span>
                  )}
                </div>
                {m.role === "assistant" && !m.id.startsWith("tmp-") && (
                  <div className="mt-1 flex items-center gap-2 text-[11px] text-[var(--echo-fg-muted)]">
                    {m.model_used && <span>{m.model_used}</span>}
                    <button
                      onClick={() => echoApi.submitFeedback({ message_id: m.id, rating: 1 })}
                      className="hover:text-emerald-400 cursor-pointer"
                      title="Helpful"
                    >
                      <ThumbsUp className="h-3 w-3" />
                    </button>
                    <button
                      onClick={() => echoApi.submitFeedback({ message_id: m.id, rating: -1 })}
                      className="hover:text-rose-400 cursor-pointer"
                      title="Needs improvement"
                    >
                      <ThumbsDown className="h-3 w-3" />
                    </button>
                  </div>
                )}
              </div>
            ))
          )}
          <div ref={bottomRef} />
        </div>

        {(error || screen.error || voice.errorMessage) && (
          <div className="mx-5 mb-2 rounded-xl border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-xs text-amber-300">
            {error || screen.error || voice.errorMessage}
          </div>
        )}

        <div className="border-t border-[var(--echo-border)] p-4 space-y-2.5">
          {attachedFiles.length > 0 && (
            <div className="flex flex-wrap gap-1.5">
              {attachedFiles.map((f) => (
                <Badge key={f.id} tone="blue">
                  {f.filename} (isolated)
                </Badge>
              ))}
            </div>
          )}

          <form
            onSubmit={(e) => {
              e.preventDefault();
              sendMessage(input);
            }}
            className="flex items-center gap-2"
          >
            <input ref={fileInputRef} type="file" className="hidden" onChange={handleUpload} />
            <Button
              type="button"
              size="icon"
              variant="secondary"
              onClick={() => fileInputRef.current?.click()}
              title="Attach untrusted file safely"
            >
              <Paperclip className="h-4 w-4" />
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
            <input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Write a message to ECHO..."
              className="h-10 flex-1 rounded-xl border border-[var(--echo-border)] bg-[var(--echo-bg-elevated)] px-3.5 text-sm focus:outline-none focus:border-violet-500/60"
            />
            {voice.isSpeaking && (
              <Button type="button" size="icon" variant="danger" onClick={voice.interruptSpeech}>
                <Square className="h-4 w-4" />
              </Button>
            )}
            <Button type="submit" disabled={streaming || !input.trim()}>
              <Send className="h-4 w-4" />
            </Button>
          </form>
        </div>
      </Card>

      {/* Right Companion Co-Pilot Panel */}
      <Card className="hidden lg:flex flex-col items-center justify-between p-5 text-center">
        <div className="w-full space-y-1">
          <div className="text-xs font-semibold uppercase tracking-wider text-[var(--echo-fg-muted)]">
            Active Companion
          </div>
          <div className="text-sm font-semibold">
            {activePreference?.custom_name ||
              activeCharacter?.name.replace(" (Prototype)", "") ||
              "Echo"}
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
          <div className="flex justify-between">
            <span className="text-[var(--echo-fg-muted)]">Personality</span>
            <span className="font-medium capitalize">
              {activePreference?.personality_preset || "friendly"}
            </span>
          </div>
          <div className="flex justify-between">
            <span className="text-[var(--echo-fg-muted)]">Voice</span>
            <span className="font-medium">{activePreference?.voice_name || "Aoede"}</span>
          </div>
          <div className="flex justify-between">
            <span className="text-[var(--echo-fg-muted)]">Speed</span>
            <span className="font-medium">{activePreference?.speaking_speed || 1.0}x</span>
          </div>
        </div>
      </Card>
    </div>
  );
}
