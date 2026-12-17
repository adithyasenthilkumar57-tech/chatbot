"use client";

import React, { useEffect, useState } from "react";
import { motion } from "framer-motion";
import {
  EyeOff,
  Maximize2,
  Mic,
  MicOff,
  Pause,
  Play,
  Settings,
} from "lucide-react";
import { useRouter } from "next/navigation";
import { useEcho } from "@/hooks/EchoProvider";
import { useDesktopBridge } from "@/hooks/useDesktopBridge";
import { useVoicePipeline } from "@/hooks/useVoicePipeline";
import { echoApi } from "@/services/api";
import { EchoLogo, EchoVoiceWave } from "@/components/brand/EchoLogo";
import { CharacterRenderer } from "@/components/character/CharacterRenderer";

export function FloatingCompanionWidget({
  standaloneWindow = false,
}: {
  standaloneWindow?: boolean;
}) {
  const router = useRouter();
  const {
    user,
    settings,
    activeCharacter,
    activePreference,
    animationState,
    speakingAmplitude,
    setMiniOpen,
    setAnimationState,
    refreshAll,
  } = useEcho();
  const { isDesktop, toggleMiniWindow, openWorkspaceWindow, hideFloatingWindow } =
    useDesktopBridge();

  const [quickReply, setQuickReply] = useState<string | null>(null);
  const [hidden, setHidden] = useState(false);

  const voice = useVoicePipeline({
    onUserTranscript: async (transcript) => {
      setQuickReply(`Hearing: "${transcript}"`);
      try {
        const conv = await echoApi.createConversation({
          title: transcript.slice(0, 60),
          surface: "floating",
        });
        let reply = "";
        await echoApi.streamMessage(
          conv.id,
          { content: transcript, surface: "floating" },
          {
            onState: (st) => setAnimationState(st),
            onToken: (t) => {
              reply += t;
              setQuickReply(reply);
            },
            onDone: () => {
              if (reply) voice.speakText(reply);
            },
            onError: (err) => {
              setQuickReply(err.message || "AI provider unavailable.");
              setAnimationState("ERROR");
            },
          }
        );
      } catch {
        setQuickReply("Could not reach backend right now.");
        setAnimationState("ERROR");
      }
    },
  });

  useEffect(() => {
    if (standaloneWindow) {
      document.documentElement.classList.add("echo-transparent-window");
      return () => {
        document.documentElement.classList.remove("echo-transparent-window");
      };
    }
  }, [standaloneWindow]);

  if (!user || hidden || (settings && !settings.companion_enabled && !standaloneWindow)) {
    return null;
  }

  const paused = Boolean(settings?.pause_companion);
  const scale = settings?.companion_size ?? 1.0;

  const handlePrimaryClick = () => {
    if (isDesktop && standaloneWindow) {
      toggleMiniWindow();
    } else {
      setMiniOpen(true);
    }
  };

  const handleTogglePause = async (e: React.MouseEvent) => {
    e.stopPropagation();
    const nextPaused = !paused;
    await echoApi.updateSettings({ pause_companion: nextPaused }).catch(() => null);
    setAnimationState(nextPaused ? "SLEEPING" : "IDLE");
    await refreshAll();
  };

  const handleOpenSettings = (e: React.MouseEvent) => {
    e.stopPropagation();
    if (isDesktop && standaloneWindow) {
      openWorkspaceWindow("/settings");
    } else {
      router.push("/settings");
    }
  };

  const handleHide = (e: React.MouseEvent) => {
    e.stopPropagation();
    if (isDesktop && standaloneWindow) {
      hideFloatingWindow();
    } else {
      setHidden(true);
    }
  };

  const content = (
    <div
      role="region"
      aria-label="ECHO Floating Desktop Assistant"
      onKeyDown={(e) => {
        if (e.key === "Escape" && quickReply) {
          e.stopPropagation();
          setQuickReply(null);
        }
      }}
      className="group relative flex flex-col items-center select-none"
      style={{ transform: `scale(${scale})`, transformOrigin: standaloneWindow ? "center" : "bottom right" }}
      data-tauri-drag-region={standaloneWindow ? "" : undefined}
    >
      {/* Contextual Bubble */}
      {quickReply && (
        <div className="mb-2 max-w-[240px] rounded-lg border border-[var(--echo-border-strong)] bg-[var(--echo-bg-elevated)] px-3 py-2 text-xs text-[var(--echo-fg)] shadow-lg">
          <div className="mb-0.5 flex items-center justify-between gap-2 text-[10px] font-semibold uppercase tracking-wider text-[var(--echo-accent)]">
            <span className="inline-flex items-center gap-1.5">
              <EchoLogo variant="mark" size={14} /> ECHO
            </span>
            <button
              type="button"
              aria-label="Dismiss quick reply"
              onClick={(e) => {
                e.stopPropagation();
                setQuickReply(null);
              }}
              className="text-[var(--echo-fg-muted)] hover:text-[var(--echo-fg)] cursor-pointer"
            >
              ×
            </button>
          </div>
          <p className="line-clamp-4 leading-relaxed">{quickReply}</p>
        </div>
      )}

      {/* Floating Official ECHO Assistant Orb Trigger */}
      <div
        role="button"
        tabIndex={0}
        aria-label="Open ECHO Mini Assistant"
        onClick={handlePrimaryClick}
        onKeyDown={(e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            handlePrimaryClick();
          }
        }}
        title="Click to open Mini Assistant · Drag to move"
        className="relative flex flex-col items-center justify-center rounded-full p-1 transition-transform hover:scale-[1.03] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--echo-accent)]/60 cursor-pointer"
      >
        {!activeCharacter || activeCharacter.slug === "echo" ? (
          <div className="relative flex items-center justify-center rounded-full p-1.5 bg-[radial-gradient(circle,rgba(56,189,248,0.16)_0%,rgba(139,92,246,0.08)_55%,transparent_75%)]">
            <EchoLogo
              variant="mark"
              size={84}
              state={paused ? "SLEEPING" : animationState}
              speakingAmplitude={speakingAmplitude}
              priority
            />
            {(voice.isListening || voice.isSpeaking || animationState === "THINKING" || animationState === "WORKING") && (
              <span className="absolute -bottom-1 rounded-full border border-sky-400/35 bg-[#06080f]/90 px-2 py-0.5 shadow">
                <EchoVoiceWave
                  active
                  amplitude={voice.isSpeaking ? speakingAmplitude : 0.45}
                  compact
                />
              </span>
            )}
          </div>
        ) : (
          <CharacterRenderer
            character={activeCharacter}
            preference={activePreference}
            state={paused ? "SLEEPING" : animationState}
            speakingAmplitude={speakingAmplitude}
            size={112}
            showStateBadge={false}
          />
        )}

        {/* Quick Floating Action Bar (appears gently on hover, keyboard focus, or when listening) */}
        <div
          className={`mt-1 flex items-center justify-center gap-1 rounded-lg border border-[var(--echo-border)] bg-[var(--echo-bg-elevated)] px-2 py-1 shadow-md transition-opacity ${
            voice.isListening ? "opacity-100" : "opacity-0 group-hover:opacity-100 group-focus-within:opacity-100"
          }`}
        >
          <button
            type="button"
            aria-label={voice.isListening ? "Stop listening" : "Speak to ECHO"}
            onClick={(e) => {
              e.stopPropagation();
              if (voice.isListening) voice.stopListening();
              else voice.startListening();
            }}
            title={voice.isListening ? "Stop listening" : "Speak to ECHO"}
            className={`flex h-7 w-7 items-center justify-center rounded-md transition-colors cursor-pointer ${
              voice.isListening
                ? "bg-[var(--echo-accent)] text-[var(--echo-accent-fg)]"
                : "text-[var(--echo-fg)] hover:bg-[var(--echo-bg-subtle)]"
            }`}
          >
            {voice.isListening ? <MicOff className="h-3.5 w-3.5" /> : <Mic className="h-3.5 w-3.5" />}
          </button>

          <button
            type="button"
            aria-label="Open Mini Assistant"
            onClick={(e) => {
              e.stopPropagation();
              handlePrimaryClick();
            }}
            title="Open Mini Assistant"
            className="flex h-7 w-7 items-center justify-center rounded-full text-[var(--echo-fg)] hover:bg-[var(--echo-bg-subtle)] cursor-pointer"
          >
            <Maximize2 className="h-3.5 w-3.5" />
          </button>

          <button
            type="button"
            aria-label={paused ? "Resume companion" : "Pause companion"}
            onClick={handleTogglePause}
            title={paused ? "Resume companion" : "Pause companion"}
            className="flex h-7 w-7 items-center justify-center rounded-full text-[var(--echo-fg)] hover:bg-[var(--echo-bg-subtle)] cursor-pointer"
          >
            {paused ? <Play className="h-3.5 w-3.5" /> : <Pause className="h-3.5 w-3.5" />}
          </button>

          <button
            type="button"
            aria-label="Companion settings"
            onClick={handleOpenSettings}
            title="Companion settings"
            className="flex h-7 w-7 items-center justify-center rounded-full text-[var(--echo-fg)] hover:bg-[var(--echo-bg-subtle)] cursor-pointer"
          >
            <Settings className="h-3.5 w-3.5" />
          </button>

          <button
            type="button"
            aria-label="Hide companion"
            onClick={handleHide}
            title="Hide companion"
            className="flex h-7 w-7 items-center justify-center rounded-full text-[var(--echo-fg-muted)] hover:text-rose-400 cursor-pointer"
          >
            <EyeOff className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>
    </div>
  );

  if (standaloneWindow) {
    return (
      <div className="flex h-screen w-screen items-center justify-center bg-transparent">
        {content}
      </div>
    );
  }

  return (
    <motion.div
      drag
      dragMomentum={false}
      className="fixed bottom-20 lg:bottom-6 right-4 lg:right-6 z-40 cursor-grab active:cursor-grabbing"
    >
      {content}
    </motion.div>
  );
}
