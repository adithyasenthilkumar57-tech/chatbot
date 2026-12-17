"use client";

import React from "react";
import Image from "next/image";
import type { AnimationState } from "@/services/api";
import { cn } from "@/components/ui/primitives";

export interface EchoLogoProps {
  /**
   * "mark"     -> circular ECHO emblem only
   * "wordmark" -> circular emblem + adaptive ECHO wordmark + optional subtitle/wave
   * "lockup"   -> official full horizontal emblem + ECHO + "Your Intelligent AI Assistant" + voice wave artwork
   */
  variant?: "mark" | "wordmark" | "lockup";
  /** Circular mark diameter in px (default 32) or height scaling reference. */
  size?: number;
  /** Optional subtitle shown under ECHO wordmark. */
  subtitle?: string;
  /** Collapse wordmark text to icon-only cleanly (e.g. collapsed sidebar). */
  collapsed?: boolean;
  /** Show subtle 5-bar brand voice-wave motif alongside wordmark/mark. */
  showWave?: boolean;
  /** Color surface context for adaptive text contrast. */
  tone?: "default" | "sidebar" | "inverse";
  /** Optional live companion state for subtle orb halo / wave reactivity. */
  state?: AnimationState;
  /** Live audio amplitude (0..1) when speaking. */
  speakingAmplitude?: number;
  /** Eagerly load image on critical shells/splash screens. */
  priority?: boolean;
  className?: string;
}

function getStateHaloStyle(
  state?: AnimationState,
  speakingAmplitude = 0
): { ringStyle: React.CSSProperties; sleeping: boolean; waveActive: boolean } {
  if (!state) {
    return { ringStyle: {}, sleeping: false, waveActive: false };
  }
  const amp = Math.max(0, Math.min(1, speakingAmplitude));
  const isSleeping = state === "SLEEPING" || state === "SLEEP" || state === "SLEEPY";
  const isError = state === "ERROR";
  const isThinking = state === "THINKING" || state === "WORKING" || state === "EXECUTING";
  const isListening = state === "LISTENING";
  const isSpeaking = state === "SPEAKING";

  const glowColor = isError
    ? "rgba(244, 63, 94, 0.55)"
    : isThinking
    ? "rgba(139, 92, 246, 0.55)"
    : isListening || isSpeaking
    ? "rgba(56, 189, 248, 0.65)"
    : "rgba(99, 102, 241, 0.35)";

  const spread = isSpeaking ? Math.round(10 + amp * 16) : isListening || isThinking ? 14 : 8;
  return {
    ringStyle: {
      boxShadow: isSleeping
        ? "0 0 8px rgba(148, 163, 184, 0.18)"
        : `0 0 ${spread}px ${glowColor}, inset 0 0 8px rgba(56, 189, 248, 0.18)`,
      transform: isSpeaking
        ? `scale(${(1 + amp * 0.06).toFixed(3)})`
        : isListening
        ? "scale(0.98)"
        : "scale(1)",
    },
    sleeping: isSleeping,
    waveActive: isSpeaking || isListening || isThinking,
  };
}

export function EchoVoiceWave({
  active = false,
  amplitude = 0,
  compact = false,
  className,
}: {
  active?: boolean;
  amplitude?: number;
  compact?: boolean;
  className?: string;
}) {
  const heights = compact ? [6, 11, 14, 10, 6] : [8, 14, 18, 13, 8];
  const boost = active ? 1 + Math.min(0.6, Math.max(0.15, amplitude)) * 0.45 : 1;
  return (
    <span
      className={cn("inline-flex items-center gap-[2.5px]", className)}
      aria-hidden="true"
    >
      {heights.map((h, i) => (
        <span
          key={i}
          className="w-[2.5px] rounded-full transition-all duration-150"
          style={{
            height: `${Math.round(h * boost)}px`,
            background:
              i % 2 === 0
                ? "linear-gradient(180deg, #38bdf8 0%, #818cf8 100%)"
                : "linear-gradient(180deg, #818cf8 0%, #c084fc 100%)",
            opacity: active ? 1 : 0.82,
          }}
        />
      ))}
    </span>
  );
}

export function EchoLogo({
  variant = "mark",
  size = 32,
  subtitle,
  collapsed = false,
  showWave = false,
  tone = "default",
  state,
  speakingAmplitude = 0,
  priority = false,
  className,
}: EchoLogoProps) {
  const { ringStyle, sleeping, waveActive } = getStateHaloStyle(state, speakingAmplitude);

  if (variant === "lockup") {
    return (
      <div
        className={cn(
          "relative inline-flex items-center justify-center overflow-hidden rounded-xl border border-sky-400/20 bg-[#03050a] shadow-lg",
          className
        )}
        style={ringStyle}
      >
        <Image
          src="/brand/echo-logo-lockup.png"
          alt="ECHO — Your Intelligent AI Assistant"
          width={886}
          height={282}
          unoptimized
          priority={priority}
          className="h-auto w-full object-contain select-none"
        />
      </div>
    );
  }

  const markNode = (
    <span
      className={cn(
        "relative inline-flex shrink-0 items-center justify-center rounded-full overflow-hidden transition-transform duration-150 select-none",
        sleeping && "opacity-70 grayscale-[25%]",
        variant === "mark" && className
      )}
      style={{
        width: size,
        height: size,
        ...ringStyle,
      }}
    >
      <Image
        src={size >= 160 ? "/brand/echo-logo-mark.png" : "/brand/echo-logo-mark-192.png"}
        alt="ECHO"
        width={size}
        height={size}
        unoptimized
        priority={priority}
        className="h-full w-full rounded-full object-cover"
      />
    </span>
  );

  if (variant === "mark") {
    return markNode;
  }

  const titleClass =
    tone === "inverse"
      ? "text-white"
      : tone === "sidebar"
      ? "text-[var(--echo-sidebar-fg)]"
      : "text-[var(--echo-fg)]";

  const subClass =
    tone === "inverse"
      ? "text-slate-300"
      : tone === "sidebar"
      ? "text-[var(--echo-sidebar-muted)]"
      : "text-[var(--echo-fg-muted)]";

  return (
    <div className={cn("inline-flex items-center gap-2.5 min-w-0 select-none", className)}>
      {markNode}
      {!collapsed && (
        <div className="min-w-0">
          <div className="flex items-center gap-1.5">
            <span className={cn("text-sm font-semibold tracking-tight leading-tight", titleClass)}>
              ECHO
            </span>
            {showWave && (
              <EchoVoiceWave active={waveActive} amplitude={speakingAmplitude} compact />
            )}
          </div>
          {subtitle && (
            <div className={cn("truncate text-[11px] leading-tight", subClass)}>{subtitle}</div>
          )}
        </div>
      )}
    </div>
  );
}
