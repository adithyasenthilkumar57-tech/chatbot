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
  Sparkles,
  Square,
} from "lucide-react";
import { useEcho } from "@/hooks/EchoProvider";
import { useScreenCapture } from "@/hooks/useScreenCapture";
import { useVoicePipeline } from "@/hooks/useVoicePipeline";
import { echoApi, ProjectItem, TaskItem } from "@/services/api";
import { CharacterRenderer } from "@/components/character/CharacterRenderer";
import { Badge, Button, Card, Input } from "@/components/ui/primitives";

export default function HomePage() {
  const router = useRouter();
  const {
    user,
    settings,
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
    "Echo";

  const openTasks = tasks.filter((t) => t.status === "todo" || t.status === "in_progress");

  const getGreeting = () => {
    const name = user?.profile?.display_name || user?.username || "there";
    return `${greetingPart}, ${name}.`;
  };

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      {/* API Key Alert Banner when not configured */}
      {settings && !settings.gemini_key_configured && (
        <Card className="flex flex-col gap-3 border-amber-500/30 bg-amber-500/10 p-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-start gap-3">
            <KeyRound className="mt-0.5 h-5 w-5 shrink-0 text-amber-400" />
            <div>
              <p className="text-sm font-medium text-[var(--echo-fg)]">
                Connect your Google Gemini API key to activate live AI responses
              </p>
              <p className="text-xs text-[var(--echo-fg-muted)]">
                Your key is encrypted at rest on the backend and never exposed to client code.
              </p>
            </div>
          </div>
          <Button size="sm" onClick={() => router.push("/settings")}>
            Configure Key
          </Button>
        </Card>
      )}

      {/* Living Companion Stage (Centerpiece) */}
      <Card className="relative overflow-hidden p-6 lg:p-8">
        <div className="grid gap-8 lg:grid-cols-[280px_1fr] lg:items-center">
          <div className="flex flex-col items-center justify-center">
            <CharacterRenderer
              character={activeCharacter}
              preference={activePreference}
              state={animationState}
              speakingAmplitude={speakingAmplitude}
              size={220}
              onClick={() => setAnimationState(animationState === "IDLE" ? "HAPPY" : "IDLE")}
            />
            {activeCharacter?.is_prototype_ip && (
              <span className="mt-2 text-[10px] text-[var(--echo-fg-muted)]">
                Private Prototype Character · Switch anytime in Studio
              </span>
            )}
          </div>

          <div className="space-y-5">
            <div className="space-y-1.5">
              <div className="flex flex-wrap items-center gap-2">
                <Badge tone="violet">
                  <Sparkles className="h-3 w-3" /> {companionName}
                </Badge>
                <Badge tone="blue">{activePreference?.personality_preset || "friendly"}</Badge>
              </div>
              <h1 className="text-2xl font-semibold tracking-tight lg:text-3xl">
                {getGreeting()}
              </h1>
              <p className="text-sm text-[var(--echo-fg-muted)]">
                {openTasks.length > 0
                  ? `You have ${openTasks.length} open task${openTasks.length === 1 ? "" : "s"} and ${projects.length} active project${projects.length === 1 ? "" : "s"}. Speak naturally or type below.`
                  : "Everything is clear right now. Ask a question, talk by voice, or start a new task."}
              </p>
            </div>

            {/* Live Reply Bubble */}
            {liveReply !== null && (
              <div className="rounded-2xl border border-[var(--echo-border-strong)] bg-[var(--echo-bg-elevated)]/90 p-4 text-sm leading-relaxed">
                {liveReply || "Thinking..."}
              </div>
            )}

            {/* Direct Voice + Text Companion Interaction */}
            <form
              onSubmit={(e) => {
                e.preventDefault();
                sendDirectMessage(prompt);
              }}
              className="flex flex-col gap-2.5 sm:flex-row sm:items-center"
            >
              <Button
                type="button"
                variant={voice.isListening ? "danger" : "secondary"}
                onClick={() => (voice.isListening ? voice.stopListening() : voice.startListening())}
              >
                {voice.isListening ? (
                  <>
                    <MicOff className="h-4 w-4" /> Stop Mic
                  </>
                ) : (
                  <>
                    <Mic className="h-4 w-4 text-sky-400" /> Talk
                  </>
                )}
              </Button>

              <Input
                value={prompt}
                onChange={(e) => setPrompt(e.target.value)}
                placeholder={`Ask ${companionName} anything...`}
                className="flex-1"
              />

              <Button type="submit" disabled={sending || !prompt.trim()}>
                <Send className="h-4 w-4" />
                {sending ? "Thinking" : "Ask"}
              </Button>

              {voice.isSpeaking && (
                <Button type="button" variant="danger" onClick={voice.interruptSpeech}>
                  <Square className="h-3.5 w-3.5" /> Interrupt
                </Button>
              )}
            </form>

            {(voice.errorMessage || screen.error) && (
              <p className="text-xs text-amber-400">{voice.errorMessage || screen.error}</p>
            )}

            {/* Quick Actions */}
            <div className="flex flex-wrap gap-2 pt-1">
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
                <Monitor className="h-3.5 w-3.5" /> Explain my screen
              </Button>
              <Button size="sm" variant="outline" onClick={() => router.push("/studio")}>
                Customize character
              </Button>
              <Button size="sm" variant="outline" onClick={() => router.push("/companion")}>
                Desktop companion
              </Button>
            </div>
          </div>
        </div>
      </Card>

      {/* Dashboard Grid: Today's Tasks, Recent Conversations, Active Projects, Recent Activity */}
      <div className="grid gap-5 md:grid-cols-2">
        <Card className="p-5 space-y-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <CheckCircle2 className="h-4 w-4 text-sky-400" />
              <h2 className="text-sm font-semibold">Today&apos;s Tasks</h2>
            </div>
            <Link
              href="/tasks"
              className="inline-flex items-center gap-1 text-xs text-violet-400 hover:underline"
            >
              Manage <ArrowRight className="h-3 w-3" />
            </Link>
          </div>

          {openTasks.length === 0 ? (
            <p className="py-4 text-xs text-[var(--echo-fg-muted)]">
              No pending tasks yet. Ask ECHO to add one or create one in Tasks.
            </p>
          ) : (
            <ul className="space-y-2">
              {openTasks.slice(0, 4).map((t) => (
                <li
                  key={t.id}
                  className="flex items-center justify-between rounded-xl border border-[var(--echo-border)] bg-[var(--echo-bg-elevated)]/60 px-3.5 py-2.5 text-xs"
                >
                  <span className="font-medium truncate">{t.title}</span>
                  <Badge tone={t.priority === "urgent" || t.priority === "high" ? "pink" : "default"}>
                    {t.priority}
                  </Badge>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card className="p-5 space-y-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <MessageSquare className="h-4 w-4 text-violet-400" />
              <h2 className="text-sm font-semibold">Recent Conversations</h2>
            </div>
            <Link
              href="/chat"
              className="inline-flex items-center gap-1 text-xs text-violet-400 hover:underline"
            >
              Open Chat <ArrowRight className="h-3 w-3" />
            </Link>
          </div>

          {conversations.length === 0 ? (
            <p className="py-4 text-xs text-[var(--echo-fg-muted)]">
              No saved conversations yet. Start talking with {companionName} above.
            </p>
          ) : (
            <ul className="space-y-2">
              {conversations.slice(0, 4).map((c) => (
                <li key={c.id}>
                  <Link
                    href={`/chat?id=${c.id}`}
                    className="flex items-center justify-between rounded-xl border border-[var(--echo-border)] bg-[var(--echo-bg-elevated)]/60 px-3.5 py-2.5 text-xs hover:border-violet-500/40 transition-colors"
                  >
                    <span className="truncate font-medium">{c.title}</span>
                    <Badge>{c.surface}</Badge>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card className="p-5 space-y-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <FolderKanban className="h-4 w-4 text-pink-400" />
              <h2 className="text-sm font-semibold">Active Projects</h2>
            </div>
            <Link
              href="/projects"
              className="inline-flex items-center gap-1 text-xs text-violet-400 hover:underline"
            >
              View All <ArrowRight className="h-3 w-3" />
            </Link>
          </div>

          {projects.length === 0 ? (
            <p className="py-4 text-xs text-[var(--echo-fg-muted)]">
              Organize context, tasks, and files into dedicated Projects.
            </p>
          ) : (
            <ul className="space-y-2">
              {projects.slice(0, 4).map((p) => (
                <li
                  key={p.id}
                  className="flex items-center justify-between rounded-xl border border-[var(--echo-border)] bg-[var(--echo-bg-elevated)]/60 px-3.5 py-2.5 text-xs"
                >
                  <div className="flex items-center gap-2.5 truncate">
                    <span
                      className="h-2.5 w-2.5 rounded-full shrink-0"
                      style={{ backgroundColor: p.color }}
                    />
                    <span className="font-medium truncate">{p.name}</span>
                  </div>
                  <Badge tone="blue">{p.status}</Badge>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card className="p-5 space-y-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Activity className="h-4 w-4 text-emerald-400" />
              <h2 className="text-sm font-semibold">Recent Activity & Audit</h2>
            </div>
            <Link
              href="/integrations"
              className="inline-flex items-center gap-1 text-xs text-violet-400 hover:underline"
            >
              Permissions <ArrowRight className="h-3 w-3" />
            </Link>
          </div>

          {audits.length === 0 ? (
            <p className="py-4 text-xs text-[var(--echo-fg-muted)]">
              Security and action logs will appear here.
            </p>
          ) : (
            <ul className="space-y-2">
              {audits.map((a, idx) => (
                <li
                  key={String(a.id || idx)}
                  className="flex items-center justify-between rounded-xl border border-[var(--echo-border)] bg-[var(--echo-bg-elevated)]/60 px-3.5 py-2 text-xs"
                >
                  <span className="font-mono text-[11px]">{String(a.event_type)}</span>
                  <Badge tone={a.status === "blocked" ? "danger" : "success"}>
                    {String(a.status)}
                  </Badge>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </div>
  );
}
