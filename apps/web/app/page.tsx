"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  Activity,
  ArrowRight,
  CheckCircle2,
  FolderKanban,
  KeyRound,
  MessageSquare,
  Mic,
  MicOff,
  Monitor,
  Send,
  Square,
} from "lucide-react";
import { useEcho } from "@/hooks/EchoProvider";
import { useScreenCapture } from "@/hooks/useScreenCapture";
import { useVoicePipeline } from "@/hooks/useVoicePipeline";
import { echoApi, ProjectItem, TaskItem } from "@/services/api";
import { EchoLogo } from "@/components/brand/EchoLogo";
import { CharacterRenderer } from "@/components/character/CharacterRenderer";
import { MarkdownMessage } from "@/components/chat/MarkdownMessage";
import { Badge, Button, Input } from "@/components/ui/primitives";

export default function HomePage() {
  const router = useRouter();
  const {
    user,
    settings,
    desktopAgentStatus,
    activeCharacter,
    activePreference,
    animationState,
    speakingAmplitude,
    conversations,
    setActiveConversationId,
    setAnimationState,
    refreshAll,
  } = useEcho();

  const screen = useScreenCapture();
  const [tasks, setTasks] = useState<TaskItem[]>([]);
  const [projects, setProjects] = useState<ProjectItem[]>([]);
  const [audits, setAudits] = useState<Array<Record<string, unknown>>>([]);
  const [prompt, setPrompt] = useState("");
  const [liveReply, setLiveReply] = useState<string | null>(null);
  const [sending, setSending] = useState(false);
  const [greetingPart, setGreetingPart] = useState("Welcome back");

  useEffect(() => {
    const timer = setTimeout(() => {
      const hour = new Date().getHours();
      setGreetingPart(
        hour < 12 ? "Good morning" : hour < 18 ? "Good afternoon" : "Good evening"
      );
    }, 0);
    return () => clearTimeout(timer);
  }, []);

  const [overviewError, setOverviewError] = useState<string | null>(null);

  const sendDirectMessage = async (text: string) => {
    const trimmed = text.trim();
    if (!trimmed || sending) return;
    setOverviewError(null);
    setPrompt("");
    setSending(true);
    setLiveReply("");
    try {
      const conv = await echoApi.createConversation({
        title: trimmed.slice(0, 64),
        surface: "workspace",
      });
      setActiveConversationId(conv.id);
      let reply = "";
      await echoApi.streamMessage(
        conv.id,
        { content: trimmed, surface: "workspace" },
        {
          onState: (st) => setAnimationState(st),
          onToken: (tok) => {
            reply += tok;
            setLiveReply(reply);
          },
          onDone: async () => {
            await refreshAll();
            echoApi.listTasks().then(setTasks).catch(() => {});
          },
          onError: (err) => {
            setOverviewError(err.message || "AI provider unavailable.");
            if (!reply) setLiveReply(null);
          },
        }
      );
      if (reply) voice.speakText(reply);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Could not send message.";
      setOverviewError(msg);
      setLiveReply(null);
    } finally {
      setSending(false);
    }
  };

  const voice = useVoicePipeline({
    onUserTranscript: (transcript) => sendDirectMessage(transcript),
  });

  useEffect(() => {
    if (!user) return;
    echoApi.listTasks().then(setTasks).catch(() => {});
    echoApi.listProjects().then(setProjects).catch(() => {});
    echoApi.listAuditLogs().then((rows) => setAudits(rows.slice(0, 5))).catch(() => {});
  }, [user]);

  const openTasks = tasks.filter((t) => t.status === "todo" || t.status === "in_progress");
  const displayName = user?.profile?.display_name || user?.username || "Operator";
  const sharedAiReady = Boolean(
    settings?.shared_ai_available ||
      settings?.ai_access_ready ||
      settings?.gemini_key_configured ||
      settings?.groq_key_configured
  );

  return (
    <div className="mx-auto max-w-6xl space-y-8">
      {settings && !sharedAiReady && (
        <div className="flex flex-col gap-3 rounded-lg border border-amber-500/30 bg-amber-500/10 px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-start gap-3">
            <KeyRound className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
            <div>
              <p className="text-xs font-semibold text-[var(--echo-fg)]">
                ECHO AI service requires administrator configuration
              </p>
              <p className="text-xs text-[var(--echo-fg-muted)]">
                The central backend AI provider is not active yet. Please contact an administrator to configure server <code>GROQ_API_KEY</code> or fallback <code>GEMINI_API_KEY</code>.
              </p>
            </div>
          </div>
          {user?.is_admin && (
            <Button size="sm" variant="accent" onClick={() => router.push("/settings")}>
              Manage Provider
            </Button>
          )}
        </div>
      )}

      {/* Split Command Stage */}
      <section className="grid gap-6 border-b border-[var(--echo-border)] pb-8 lg:grid-cols-[1fr_270px] lg:items-center">
        <div className="space-y-5 min-w-0">
          <div className="space-y-2">
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <EchoLogo variant="mark" size={20} className="shrink-0" priority />
              <span className="font-semibold uppercase tracking-[0.14em] text-[var(--echo-accent)]">
                Operating Assistant
              </span>
              <Badge tone="default" className="capitalize">
                {activePreference?.personality_preset || "friendly"}
              </Badge>
              <Badge tone={desktopAgentStatus?.connected ? "success" : "warning"}>
                Agent {desktopAgentStatus?.connected ? "Connected" : "Offline"}
              </Badge>
              <Badge tone={sharedAiReady ? "success" : "warning"}>
                {settings?.shared_groq_configured
                  ? "Central Groq Active"
                  : settings?.shared_gemini_configured
                  ? "Central Gemini Active"
                  : sharedAiReady
                  ? "AI Service Ready"
                  : "AI Setup Needed"}
              </Badge>
            </div>

            <h1 className="text-2xl font-semibold tracking-tight sm:text-3xl text-[var(--echo-fg)]">
              {greetingPart}, {displayName}.
            </h1>
            <p className="max-w-2xl text-sm leading-relaxed text-[var(--echo-fg-muted)]">
              {openTasks.length > 0
                ? `${openTasks.length} open task${openTasks.length === 1 ? "" : "s"} across ${projects.length} project${projects.length === 1 ? "" : "s"}. Speak, type a direct instruction, or launch Chat.`
                : "Ready across conversation, voice, files, and local Windows automation."}
            </p>
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              void sendDirectMessage(prompt);
            }}
            className="flex flex-col gap-2 sm:flex-row sm:items-center rounded-xl border border-[var(--echo-border-strong)] bg-[var(--echo-bg-elevated)] p-2 focus-within:border-[var(--echo-accent)]"
          >
            <div className="flex items-center gap-2 flex-1 min-w-0">
              <Button
                type="button"
                size="sm"
                variant={voice.isListening ? "danger" : "secondary"}
                onClick={() => (voice.isListening ? voice.stopListening() : voice.startListening())}
              >
                {voice.isListening ? (
                  <>
                    <MicOff className="h-3.5 w-3.5" /> Stop
                  </>
                ) : (
                  <>
                    <Mic className="h-3.5 w-3.5 text-[var(--echo-accent)]" /> Voice
                  </>
                )}
              </Button>

              <Input
                value={prompt}
                onChange={(e) => setPrompt(e.target.value)}
                placeholder="Ask ECHO anything or describe a task..."
                className="flex-1 border-0 bg-transparent focus:ring-0 px-2"
              />
            </div>

            <div className="flex items-center justify-end gap-1.5 shrink-0">
              {voice.isSpeaking && (
                <Button type="button" size="sm" variant="danger" onClick={voice.interruptSpeech}>
                  <Square className="h-3 w-3" /> Stop Audio
                </Button>
              )}
              <Button type="submit" variant="accent" size="sm" disabled={sending || !prompt.trim()}>
                <Send className="h-3.5 w-3.5" />
                {sending ? "Thinking..." : "Send"}
              </Button>
            </div>
          </form>

          {(voice.errorMessage || screen.error || overviewError) && (
            <p className="text-xs text-[var(--echo-danger)]">
              {overviewError || voice.errorMessage || screen.error}
            </p>
          )}

          {liveReply !== null && (
            <div className="rounded-lg border-l-2 border-[var(--echo-accent)] border-y border-r border-y-[var(--echo-border)] border-r-[var(--echo-border)] bg-[var(--echo-bg-surface)] p-4">
              <div className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-[var(--echo-fg-muted)]">
                ECHO Output
              </div>
              {liveReply ? (
                <MarkdownMessage content={liveReply} />
              ) : (
                <span className="text-xs text-[var(--echo-fg-muted)]">Thinking...</span>
              )}
            </div>
          )}

          <div className="flex flex-wrap items-center gap-2">
            <Button
              size="sm"
              variant="outline"
              onClick={() => sendDirectMessage("What should I work on today?")}
            >
              Prioritize today&apos;s tasks
            </Button>
            <Button
              size="sm"
              variant="outline"
              onClick={async () => {
                const res = await screen.captureAndAnalyze();
                if (res) {
                  setLiveReply(res.explanation);
                  voice.speakText(res.explanation);
                }
              }}
            >
              <Monitor className="h-3.5 w-3.5" /> Understand Screen
            </Button>
            <Button size="sm" variant="outline" onClick={() => router.push("/chat")}>
              <MessageSquare className="h-3.5 w-3.5" /> Open Full Chat
            </Button>
            <Button size="sm" variant="outline" onClick={() => router.push("/computer")}>
              Computer Control
            </Button>
          </div>
        </div>

        {/* ECHO Neural Core Frame */}
        <div className="rounded-xl border border-[var(--echo-border)] bg-[var(--echo-bg-elevated)] p-5 flex flex-col items-center text-center space-y-3">
          <div className="w-full flex items-center justify-between text-[11px] text-[var(--echo-fg-muted)]">
            <span className="inline-flex items-center gap-1.5 uppercase tracking-[0.12em] font-semibold">
              <EchoLogo variant="mark" size={18} />
              <span>Core Entity</span>
            </span>
            <Link href="/studio" className="hover:text-[var(--echo-accent)]">
              Configure
            </Link>
          </div>

          <CharacterRenderer
            character={activeCharacter}
            preference={activePreference}
            state={animationState}
            speakingAmplitude={speakingAmplitude}
            size={172}
            onClick={() => setAnimationState(animationState === "IDLE" ? "CURIOUS" : "IDLE")}
          />

          <div className="w-full border-t border-[var(--echo-border)] pt-3 flex items-center justify-between text-[11px] text-[var(--echo-fg-muted)]">
            <span>Voice: {activePreference?.voice_name || "Fenrir"}</span>
            <Link href="/voice" className="text-[var(--echo-accent)] hover:underline">
              Voice Mode
            </Link>
          </div>
        </div>
      </section>

      {/* Structured Lists */}
      <section className="grid gap-8 lg:grid-cols-[1.25fr_0.9fr]">
        <div className="space-y-8 min-w-0">
          <div className="space-y-3">
            <div className="flex items-center justify-between border-b border-[var(--echo-border)] pb-2">
              <div className="flex items-center gap-2">
                <CheckCircle2 className="h-4 w-4 text-[var(--echo-accent)]" />
                <h2 className="text-sm font-semibold">Open Priorities</h2>
              </div>
              <Link
                href="/tasks"
                className="inline-flex items-center gap-1 text-xs font-medium text-[var(--echo-fg-muted)] hover:text-[var(--echo-fg)]"
              >
                Manage <ArrowRight className="h-3 w-3" />
              </Link>
            </div>

            {openTasks.length === 0 ? (
              <p className="py-3 text-xs text-[var(--echo-fg-muted)]">No open tasks queued.</p>
            ) : (
              <ul className="divide-y divide-[var(--echo-border)] rounded-lg border border-[var(--echo-border)] bg-[var(--echo-bg-surface)]">
                {openTasks.slice(0, 5).map((t) => (
                  <li
                    key={t.id}
                    className="flex items-center justify-between gap-3 px-4 py-2.5 text-xs"
                  >
                    <span className="font-medium truncate">{t.title}</span>
                    <Badge tone={t.priority === "urgent" || t.priority === "high" ? "danger" : "default"}>
                      {t.priority}
                    </Badge>
                  </li>
                ))}
              </ul>
            )}
          </div>

          <div className="space-y-3">
            <div className="flex items-center justify-between border-b border-[var(--echo-border)] pb-2">
              <div className="flex items-center gap-2">
                <MessageSquare className="h-4 w-4 text-[var(--echo-fg-muted)]" />
                <h2 className="text-sm font-semibold">Recent Conversations</h2>
              </div>
              <Link
                href="/chat"
                className="inline-flex items-center gap-1 text-xs font-medium text-[var(--echo-fg-muted)] hover:text-[var(--echo-fg)]"
              >
                Chat <ArrowRight className="h-3 w-3" />
              </Link>
            </div>

            {conversations.length === 0 ? (
              <p className="py-3 text-xs text-[var(--echo-fg-muted)]">No conversations saved yet.</p>
            ) : (
              <ul className="divide-y divide-[var(--echo-border)] rounded-lg border border-[var(--echo-border)] bg-[var(--echo-bg-surface)]">
                {conversations.slice(0, 5).map((c) => (
                  <li key={c.id}>
                    <button
                      type="button"
                      onClick={() => {
                        setActiveConversationId(c.id);
                        router.push("/chat");
                      }}
                      className="flex w-full items-center justify-between gap-3 px-4 py-2.5 text-left text-xs hover:bg-[var(--echo-bg-subtle)] transition-colors cursor-pointer"
                    >
                      <span className="truncate font-medium">{c.title}</span>
                      <Badge>{c.surface}</Badge>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>

        <div className="space-y-8 min-w-0">
          <div className="space-y-3">
            <div className="flex items-center justify-between border-b border-[var(--echo-border)] pb-2">
              <div className="flex items-center gap-2">
                <FolderKanban className="h-4 w-4 text-[var(--echo-fg-muted)]" />
                <h2 className="text-sm font-semibold">Active Projects</h2>
              </div>
              <Link
                href="/projects"
                className="inline-flex items-center gap-1 text-xs font-medium text-[var(--echo-fg-muted)] hover:text-[var(--echo-fg)]"
              >
                All <ArrowRight className="h-3 w-3" />
              </Link>
            </div>

            {projects.length === 0 ? (
              <p className="py-3 text-xs text-[var(--echo-fg-muted)]">
                Group files and context inside dedicated Projects.
              </p>
            ) : (
              <ul className="divide-y divide-[var(--echo-border)] rounded-lg border border-[var(--echo-border)] bg-[var(--echo-bg-surface)]">
                {projects.slice(0, 4).map((p) => (
                  <li
                    key={p.id}
                    className="flex items-center justify-between gap-3 px-4 py-2.5 text-xs"
                  >
                    <div className="flex items-center gap-2.5 truncate">
                      <span
                        className="h-2 w-2 rounded-full shrink-0"
                        style={{ backgroundColor: p.color }}
                      />
                      <span className="font-medium truncate">{p.name}</span>
                    </div>
                    <Badge>{p.status}</Badge>
                  </li>
                ))}
              </ul>
            )}
          </div>

          <div className="space-y-3">
            <div className="flex items-center justify-between border-b border-[var(--echo-border)] pb-2">
              <div className="flex items-center gap-2">
                <Activity className="h-4 w-4 text-[var(--echo-success)]" />
                <h2 className="text-sm font-semibold">Security Audit Trail</h2>
              </div>
              <Link
                href="/integrations"
                className="inline-flex items-center gap-1 text-xs font-medium text-[var(--echo-fg-muted)] hover:text-[var(--echo-fg)]"
              >
                Permissions <ArrowRight className="h-3 w-3" />
              </Link>
            </div>

            {audits.length === 0 ? (
              <p className="py-3 text-xs text-[var(--echo-fg-muted)]">No audit events recorded yet.</p>
            ) : (
              <ul className="divide-y divide-[var(--echo-border)] rounded-lg border border-[var(--echo-border)] bg-[var(--echo-bg-surface)]">
                {audits.map((a, idx) => (
                  <li
                    key={String(a.id || idx)}
                    className="flex items-center justify-between gap-3 px-4 py-2 text-xs"
                  >
                    <span className="font-mono text-[11px] truncate text-[var(--echo-fg-muted)]">
                      {String(a.event_type)}
                    </span>
                    <Badge tone={a.status === "blocked" ? "danger" : "success"}>
                      {String(a.status)}
                    </Badge>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      </section>
    </div>
  );
}
