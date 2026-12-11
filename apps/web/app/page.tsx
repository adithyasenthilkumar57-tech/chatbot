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

  const sendDirectMessage = async (text: string) => {
    const trimmed = text.trim();
    if (!trimmed || sending) return;
    setPrompt("");
    setSending(true);
    setLiveReply("");
    try {
      const conv = await echoApi.createConversation({
        title: trimmed.slice(0, 64),
        surface: "workspace",
      });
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
        }
      );
      if (reply) voice.speakText(reply);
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

  const companionName =
    activePreference?.custom_name ||
    activeCharacter?.name.replace(" (Prototype)", "") ||
    "ECHO";

  const openTasks = tasks.filter((t) => t.status === "todo" || t.status === "in_progress");
  const displayName = user?.profile?.display_name || user?.username || "Operator";

  return (
    <div className="mx-auto max-w-6xl space-y-8">
      {/* Provider Setup Strip when neither Gemini nor Groq is configured */}
      {settings && !settings.gemini_key_configured && !settings.groq_key_configured && (
        <div className="flex flex-col gap-3 rounded-lg border border-[var(--echo-warning)]/30 bg-amber-500/10 px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-start gap-3">
            <KeyRound className="mt-0.5 h-4 w-4 shrink-0 text-[var(--echo-warning)]" />
            <div>
              <p className="text-xs font-semibold text-[var(--echo-fg)]">
                Connect an AI Provider Key to enable live reasoning
              </p>
              <p className="text-xs text-[var(--echo-fg-muted)]">
                Keys are encrypted at rest on your backend and never exposed to client code.
              </p>
            </div>
          </div>
          <Button size="sm" variant="accent" onClick={() => router.push("/settings")}>
            Configure Provider Key
          </Button>
        </div>
      )}

      {/* Asymmetrical Editorial Command Stage */}
      <section className="grid gap-6 border-b border-[var(--echo-border)] pb-8 lg:grid-cols-[1fr_290px] lg:items-start">
        <div className="space-y-5">
          <div className="space-y-2">
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <span className="font-semibold uppercase tracking-[0.14em] text-[var(--echo-accent)]">
                Workspace Overview
              </span>
              <span className="text-[var(--echo-fg-muted)]">·</span>
              <Badge tone="default" className="capitalize">
                {activePreference?.personality_preset || "friendly"} personality
              </Badge>
              <Badge tone={desktopAgentStatus?.connected ? "success" : "warning"}>
                Agent {desktopAgentStatus?.connected ? "Online" : "Offline"}
              </Badge>
            </div>

            <h1 className="text-2xl font-semibold tracking-tight sm:text-3xl text-[var(--echo-fg)]">
              {greetingPart}, {displayName}.
            </h1>
            <p className="max-w-2xl text-sm leading-relaxed text-[var(--echo-fg-muted)]">
              {openTasks.length > 0
                ? `${openTasks.length} open task${openTasks.length === 1 ? "" : "s"} across ${projects.length} project${projects.length === 1 ? "" : "s"}. Ask a question directly, start a voice session, or switch into full chat.`
                : "Your workspace is clear. Start a direct prompt below, open full Chat, or run permitted desktop tasks."}
            </p>
          </div>

          {/* Integrated Command Composer */}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              void sendDirectMessage(prompt);
            }}
            className="flex flex-col gap-2 sm:flex-row sm:items-center rounded-lg border border-[var(--echo-border)] bg-[var(--echo-bg-surface)] p-2"
          >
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
              placeholder={`Ask ${companionName} anything or assign a workspace task...`}
              className="flex-1 border-0 bg-transparent focus:ring-0 px-2"
            />

            <div className="flex items-center gap-1.5">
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

          {(voice.errorMessage || screen.error) && (
            <p className="text-xs text-[var(--echo-warning)]">{voice.errorMessage || screen.error}</p>
          )}

          {/* Direct Response Output */}
          {liveReply !== null && (
            <div className="rounded-lg border-l-2 border-[var(--echo-accent)] border-y border-r border-y-[var(--echo-border)] border-r-[var(--echo-border)] bg-[var(--echo-bg-surface)] p-4">
              <div className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-[var(--echo-fg-muted)]">
                {companionName} Response
              </div>
              {liveReply ? (
                <MarkdownMessage content={liveReply} />
              ) : (
                <span className="text-xs text-[var(--echo-fg-muted)]">Thinking...</span>
              )}
            </div>
          )}

          {/* Functional Quick Actions */}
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
              <Monitor className="h-3.5 w-3.5" /> Explain visible screen
            </Button>
            <Button size="sm" variant="outline" onClick={() => router.push("/chat")}>
              <MessageSquare className="h-3.5 w-3.5" /> Open Full Chat
            </Button>
            <Button size="sm" variant="outline" onClick={() => router.push("/computer")}>
              Desktop Agent & Terminal
            </Button>
          </div>
        </div>

        {/* Framed Companion Stage (Intentional Matte Studio Showcase) */}
        <div className="rounded-lg border border-[var(--echo-border)] bg-[#141517] text-[#F4F1EA] p-5 flex flex-col items-center text-center space-y-3">
          <div className="w-full flex items-center justify-between text-[11px] text-[#939088]">
            <span className="uppercase tracking-[0.12em] font-semibold">Companion</span>
            <Link href="/studio" className="hover:text-white underline underline-offset-2">
              Studio
            </Link>
          </div>

          <CharacterRenderer
            character={activeCharacter}
            preference={activePreference}
            state={animationState}
            speakingAmplitude={speakingAmplitude}
            size={188}
            onClick={() => setAnimationState(animationState === "IDLE" ? "HAPPY" : "IDLE")}
          />

          <div className="w-full border-t border-white/10 pt-3 flex items-center justify-between text-[11px] text-[#939088]">
            <span>Voice: {activePreference?.voice_name || "Fenrir"}</span>
            <Link href="/companion" className="text-[var(--echo-accent)] hover:underline">
              Desktop mode
            </Link>
          </div>
        </div>
      </section>

      {/* Editorial Structured Workbench (Hairline Divided Lists — Zero Repetitive Card Grid) */}
      <section className="grid gap-8 lg:grid-cols-[1.25fr_0.9fr]">
        {/* Left Column: Open Priorities + Recent Threads */}
        <div className="space-y-8">
          <div className="space-y-3">
            <div className="flex items-center justify-between border-b border-[var(--echo-border)] pb-2">
              <div className="flex items-center gap-2">
                <CheckCircle2 className="h-4 w-4 text-[var(--echo-accent)]" />
                <h2 className="text-sm font-semibold">Today&apos;s Priorities</h2>
              </div>
              <Link
                href="/tasks"
                className="inline-flex items-center gap-1 text-xs font-medium text-[var(--echo-fg-muted)] hover:text-[var(--echo-fg)]"
              >
                All tasks <ArrowRight className="h-3 w-3" />
              </Link>
            </div>

            {openTasks.length === 0 ? (
              <p className="py-3 text-xs text-[var(--echo-fg-muted)]">
                No open tasks queued right now.
              </p>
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
                Open chat <ArrowRight className="h-3 w-3" />
              </Link>
            </div>

            {conversations.length === 0 ? (
              <p className="py-3 text-xs text-[var(--echo-fg-muted)]">
                No saved threads yet. Start a prompt above or open Chat.
              </p>
            ) : (
              <ul className="divide-y divide-[var(--echo-border)] rounded-lg border border-[var(--echo-border)] bg-[var(--echo-bg-surface)]">
                {conversations.slice(0, 5).map((c) => (
                  <li key={c.id}>
                    <Link
                      href={`/chat?id=${c.id}`}
                      className="flex items-center justify-between gap-3 px-4 py-2.5 text-xs hover:bg-[var(--echo-bg-subtle)]/70 transition-colors"
                    >
                      <span className="truncate font-medium">{c.title}</span>
                      <Badge>{c.surface}</Badge>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>

        {/* Right Column: Active Projects + System Audit */}
        <div className="space-y-8">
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
                Manage <ArrowRight className="h-3 w-3" />
              </Link>
            </div>

            {projects.length === 0 ? (
              <p className="py-3 text-xs text-[var(--echo-fg-muted)]">
                Create a project to group tasks, conversations, and files.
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
                <h2 className="text-sm font-semibold">Security & Activity Log</h2>
              </div>
              <Link
                href="/integrations"
                className="inline-flex items-center gap-1 text-xs font-medium text-[var(--echo-fg-muted)] hover:text-[var(--echo-fg)]"
              >
                Permissions <ArrowRight className="h-3 w-3" />
              </Link>
            </div>

            {audits.length === 0 ? (
              <p className="py-3 text-xs text-[var(--echo-fg-muted)]">
                Audit records will appear as actions run.
              </p>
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
