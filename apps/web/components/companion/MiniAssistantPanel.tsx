"use client";

import React, { useEffect, useRef, useState } from "react";
import {
  CheckCircle2,
  ExternalLink,
  Loader2,
  Mic,
  MicOff,
  Monitor,
  Paperclip,
  Send,
  Square,
  X,
} from "lucide-react";
import { useRouter } from "next/navigation";
import { useEcho } from "@/hooks/EchoProvider";
import { useDesktopBridge } from "@/hooks/useDesktopBridge";
import { useScreenCapture } from "@/hooks/useScreenCapture";
import { useVoicePipeline } from "@/hooks/useVoicePipeline";
import { ChatMessage, echoApi, TaskItem } from "@/services/api";
import { EchoLogo, EchoVoiceWave } from "@/components/brand/EchoLogo";
import { CharacterRenderer } from "@/components/character/CharacterRenderer";
import { Badge, Button } from "@/components/ui/primitives";

const QUICK_COMMANDS = [
  "What should I work on today?",
  "Summarize my active projects",
  "Remind me tomorrow at 9 AM to review my priorities",
];

export function MiniAssistantPanel({
  standaloneWindow = false,
}: {
  standaloneWindow?: boolean;
}) {
  const router = useRouter();
  const {
    user,
    activeCharacter,
    activePreference,
    animationState,
    speakingAmplitude,
    screenCaptureActive,
    miniOpen,
    setMiniOpen,
    setAnimationState,
    conversations,
    refreshAll,
  } = useEcho();
  const { isDesktop, openWorkspaceWindow } = useDesktopBridge();
  const screen = useScreenCapture();

  const [activeConvId, setActiveConvId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [tasks, setTasks] = useState<TaskItem[]>([]);
  const [input, setInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [attachedIds, setAttachedIds] = useState<string[]>([]);
  const [attachedNames, setAttachedNames] = useState<string[]>([]);
  const [panelError, setPanelError] = useState<string | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const tmpIdCounterRef = useRef(0);

  const sendPrompt = async (text: string) => {
    const trimmed = text.trim();
    if (!trimmed || streaming) return;
    if (!user) {
      setPanelError("Sign in to chat with ECHO.");
      return;
    }
    setPanelError(null);
    setInput("");
    setStreaming(true);
    let tempBotId: string | null = null;

    try {
      let convId = effectiveConvId;
      if (!convId) {
        const conv = await echoApi.createConversation({
          title: trimmed.slice(0, 64),
          surface: "mini",
        });
        convId = conv.id;
        setActiveConvId(conv.id);
      }

      tmpIdCounterRef.current += 1;
      const tmpUserId = `tmp-u-${tmpIdCounterRef.current}`;
      const tempUserMsg: ChatMessage = {
        id: tmpUserId,
        conversation_id: convId,
        role: "user",
        content: trimmed,
        metadata_json: {},
        token_count: 0,
        created_at: "",
      };
      tmpIdCounterRef.current += 1;
      tempBotId = `tmp-a-${tmpIdCounterRef.current}`;
      const botIdSnapshot = tempBotId;
      setMessages((prev) => [
        ...prev,
        tempUserMsg,
        {
          id: botIdSnapshot,
          conversation_id: convId!,
          role: "assistant",
          content: "",
          metadata_json: {},
          token_count: 0,
          created_at: new Date().toISOString(),
        },
      ]);

      let fullReply = "";
      await echoApi.streamMessage(
        convId,
        {
          content: trimmed,
          surface: "mini",
          attachment_ids: attachedIds,
        },
        {
          onState: (st) => setAnimationState(st),
          onToken: (token) => {
            fullReply += token;
            setMessages((prev) =>
              prev.map((m) => (m.id === botIdSnapshot ? { ...m, content: fullReply } : m))
            );
          },
          onDone: async () => {
            setAttachedIds([]);
            setAttachedNames([]);
            const updatedMsgs = await echoApi.listMessages(convId!);
            setMessages(updatedMsgs);
            await refreshAll();
          },
          onError: (err) => {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === botIdSnapshot ? { ...m, content: err.message } : m
              )
            );
          },
        }
      );
      if (fullReply) {
        voice.speakText(fullReply);
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Could not send message.";
      setPanelError(msg);
      if (tempBotId) {
        setMessages((prev) =>
          prev.map((m) => (m.id === tempBotId && !m.content ? { ...m, content: msg } : m))
        );
      }
    } finally {
      setStreaming(false);
    }
  };

  const voice = useVoicePipeline({
    onUserTranscript: (transcript) => {
      sendPrompt(transcript);
    },
  });

  const effectiveConvId = activeConvId || conversations[0]?.id || null;

  useEffect(() => {
    if (!user || (!miniOpen && !standaloneWindow)) return;
    let active = true;
    echoApi
      .listTasks()
      .then((res) => {
        if (active) setTasks(res);
      })
      .catch(() => {});
    if (effectiveConvId) {
      echoApi
        .listMessages(effectiveConvId)
        .then((res) => {
          if (active) setMessages(res);
        })
        .catch(() => {});
    }
    return () => {
      active = false;
    };
  }, [effectiveConvId, miniOpen, standaloneWindow, user]);

  if (!standaloneWindow && !miniOpen) return null;

  const openTasks = tasks.filter((t) => t.status === "todo" || t.status === "in_progress");

  const handleFilePick = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    if (!user) {
      setPanelError("Sign in before uploading files.");
      e.target.value = "";
      return;
    }
    setPanelError(null);
    try {
      const uploaded = await echoApi.uploadFile(file);
      setAttachedIds((prev) => [...prev, uploaded.id]);
      setAttachedNames((prev) => [...prev, uploaded.filename]);
    } catch (err) {
      setPanelError(err instanceof Error ? err.message : "File upload failed.");
    } finally {
      e.target.value = "";
    }
  };

  const handleExplainScreen = async () => {
    if (!user) {
      setPanelError("Sign in before analyzing your screen.");
      return;
    }
    setPanelError(null);
    try {
      const res = await screen.captureAndAnalyze(
        "Explain what I am looking at right now and suggest helpful next steps.",
        effectiveConvId,
        isDesktop ? "desktop" : "browser"
      );
      if (res && effectiveConvId) {
        const updated = await echoApi.listMessages(effectiveConvId);
        setMessages(updated);
        voice.speakText(res.explanation);
      } else if (res) {
        setMessages((prev) => [
          ...prev,
          {
            id: `scr-${Date.now()}`,
            conversation_id: "screen",
            role: "assistant",
            content: res.explanation,
            metadata_json: {},
            token_count: 0,
            created_at: new Date().toISOString(),
          },
        ]);
        voice.speakText(res.explanation);
      }
    } catch (err) {
      setPanelError(err instanceof Error ? err.message : "Screen explanation failed.");
    }
  };

  return (
    <div
      className={
        standaloneWindow
          ? "flex h-screen w-screen flex-col bg-[var(--echo-bg)] text-[var(--echo-fg)]"
          : "fixed bottom-6 right-6 z-50 flex h-[580px] w-[410px] max-w-[94vw] flex-col overflow-hidden rounded-xl border border-[var(--echo-border-strong)] bg-[var(--echo-bg-elevated)] shadow-2xl"
      }
    >
      {/* Header */}
      <div
        className="flex items-center justify-between border-b border-[var(--echo-border)] px-4 py-3"
        data-tauri-drag-region={standaloneWindow ? "" : undefined}
      >
        <div className="flex items-center gap-3">
          {!activeCharacter || activeCharacter.slug === "echo" ? (
            <EchoLogo
              variant="mark"
              size={44}
              state={animationState}
              speakingAmplitude={speakingAmplitude}
              priority
            />
          ) : (
            <CharacterRenderer
              character={activeCharacter}
              preference={activePreference}
              state={animationState}
              speakingAmplitude={speakingAmplitude}
              size={54}
              showStateBadge={false}
            />
          )}
          <div>
            <div className="flex items-center gap-2">
              <span className="text-sm font-semibold">
                {activePreference?.custom_name ||
                  activeCharacter?.name.replace(" (Prototype)", "") ||
                  "Echo"}
              </span>
              <Badge tone="accent">{animationState}</Badge>
              {(animationState === "SPEAKING" || animationState === "LISTENING") && (
                <EchoVoiceWave active amplitude={speakingAmplitude} compact />
              )}
            </div>
            <p className="text-[11px] text-[var(--echo-fg-muted)]">
              Mini Companion · {openTasks.length} active task{openTasks.length === 1 ? "" : "s"}
            </p>
          </div>
        </div>

        <div className="flex items-center gap-1">
          <Button
            size="sm"
            variant="secondary"
            onClick={() => {
              if (isDesktop && standaloneWindow) openWorkspaceWindow("/");
              else {
                setMiniOpen(false);
                router.push("/chat");
              }
            }}
            title="Open Full Workspace"
          >
            <ExternalLink className="h-3.5 w-3.5" />
            Workspace
          </Button>
          {!standaloneWindow && (
            <Button
              size="icon"
              variant="ghost"
              onClick={() => setMiniOpen(false)}
              title="Close Mini Assistant"
            >
              <X className="h-4 w-4" />
            </Button>
          )}
        </div>
      </div>

      {/* Active Screen-Sharing Indicator */}
      {(screenCaptureActive || screen.analyzing) && (
        <div className="flex items-center justify-between bg-[var(--echo-danger)]/10 px-4 py-1.5 text-xs text-[var(--echo-danger)] border-b border-[var(--echo-danger)]/25">
          <span className="flex items-center gap-2 font-medium">
            <span className="h-2 w-2 rounded-full bg-[var(--echo-danger)]" />
            Screen capture active for permitted frame
          </span>
        </div>
      )}

      {/* Task Progress Strip */}
      {openTasks.length > 0 && (
        <div className="flex items-center gap-2 border-b border-[var(--echo-border)] bg-[var(--echo-bg-subtle)] px-4 py-2 text-xs">
          <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-[var(--echo-accent)]" />
          <span className="truncate text-[var(--echo-fg-muted)]">
            Next up: <strong className="text-[var(--echo-fg)]">{openTasks[0].title}</strong>
          </span>
        </div>
      )}

      {/* Conversation History */}
      <div className="flex-1 space-y-3 overflow-y-auto p-4">
        {messages.length === 0 ? (
          <div className="space-y-3 pt-4 text-center">
            <p className="text-xs text-[var(--echo-fg-muted)]">
              Ask anything, speak naturally, or try a quick command below.
            </p>
            <div className="flex flex-col gap-1.5">
              {QUICK_COMMANDS.map((cmd) => (
                <button
                  key={cmd}
                  onClick={() => sendPrompt(cmd)}
                  className="rounded-md border border-[var(--echo-border)] bg-[var(--echo-bg-subtle)] px-3 py-2 text-left text-xs text-[var(--echo-fg)] hover:border-[var(--echo-accent)] transition-colors cursor-pointer"
                >
                  {cmd}
                </button>
              ))}
            </div>
          </div>
        ) : (
          messages.map((m) => (
            <div
              key={m.id}
              className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}
            >
              <div
                className={`max-w-[85%] rounded-lg px-3.5 py-2.5 text-xs leading-relaxed whitespace-pre-wrap ${
                  m.role === "user"
                    ? "bg-[var(--echo-ink-btn-bg)] text-[var(--echo-ink-btn-fg)]"
                    : "border border-[var(--echo-border)] bg-[var(--echo-bg-surface)] text-[var(--echo-fg)]"
                }`}
              >
                {m.content || (
                  <span className="inline-flex items-center gap-1 text-[var(--echo-fg-muted)]">
                    <Loader2 className="h-3 w-3 animate-spin text-[var(--echo-accent)]" /> Thinking...
                  </span>
                )}
              </div>
            </div>
          ))
        )}

        {(voice.errorMessage || screen.error) && (
          <div className="rounded-md border border-[var(--echo-warning)]/30 bg-amber-500/10 px-3 py-2 text-[11px] text-[var(--echo-warning)]">
            {voice.errorMessage || screen.error}
          </div>
        )}
      </div>

      {/* Action Bar + Input */}
      <div className="border-t border-[var(--echo-border)] p-3 space-y-2">
        {(panelError || screen.error || voice.errorMessage) && (
          <p className="text-[11px] text-[var(--echo-danger)]">
            {panelError || screen.error || voice.errorMessage}
          </p>
        )}
        {attachedNames.length > 0 && (
          <div className="flex flex-wrap gap-1">
            {attachedNames.map((n, idx) => (
              <Badge key={`${n}-${idx}`} tone="default">
                {n}
              </Badge>
            ))}
          </div>
        )}

        <div className="flex items-center gap-1.5">
          <input ref={fileRef} type="file" className="hidden" onChange={handleFilePick} />
          <Button
            size="sm"
            variant="secondary"
            onClick={() => fileRef.current?.click()}
            title="Attach file"
          >
            <Paperclip className="h-3.5 w-3.5" />
            Attach
          </Button>
          <Button
            size="sm"
            variant="secondary"
            onClick={handleExplainScreen}
            disabled={screen.analyzing}
            title="Understand visible screen (requires Screen Permission)"
          >
            <Monitor className="h-3.5 w-3.5" />
            {screen.analyzing ? "Analyzing..." : "Explain Screen"}
          </Button>
          {voice.isSpeaking && (
            <Button
              size="sm"
              variant="danger"
              onClick={voice.interruptSpeech}
              title="Stop ECHO speaking"
            >
              <Square className="h-3 w-3" />
              Stop
            </Button>
          )}
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            sendPrompt(input);
          }}
          className="flex items-center gap-2"
        >
          <Button
            type="button"
            size="icon"
            variant={voice.isListening ? "danger" : "secondary"}
            onClick={() => (voice.isListening ? voice.stopListening() : voice.startListening())}
            title={voice.isListening ? "Stop microphone" : "Talk to ECHO"}
          >
            {voice.isListening ? <MicOff className="h-4 w-4" /> : <Mic className="h-4 w-4" />}
          </Button>
          <input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Ask ECHO anything..."
            className="h-9 flex-1 rounded-md border border-[var(--echo-border)] bg-[var(--echo-bg-elevated)] px-3 text-sm focus:outline-none focus:border-[var(--echo-accent)]"
          />
          <Button type="submit" variant="accent" size="icon" disabled={streaming || !input.trim()}>
            <Send className="h-4 w-4" />
          </Button>
        </form>
      </div>
    </div>
  );
}
