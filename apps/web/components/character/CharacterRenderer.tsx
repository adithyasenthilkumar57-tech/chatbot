"use client";

import React, { useEffect, useState } from "react";
import { motion } from "framer-motion";
import { AnimationState, CharacterModel, CharacterPreference } from "@/services/api";
import { RiveCharacterAdapter } from "./RiveCharacterAdapter";
import { ThreeCharacterStub } from "./ThreeCharacterStub";
import { VectorCharacterRig } from "./VectorCharacterRig";

export interface CharacterRendererProps {
  character?: CharacterModel | null;
  preference?: CharacterPreference | null;
  state: AnimationState;
  speakingAmplitude?: number;
  size?: number;
  showStateBadge?: boolean;
  onClick?: () => void;
  className?: string;
}

const STATE_LABELS: Record<string, { label: string; dotClass: string }> = {
  IDLE: { label: "Online · Ready", dotClass: "bg-sky-400" },
  LISTENING: { label: "Listening", dotClass: "bg-sky-400 animate-ping" },
  THINKING: { label: "Thinking", dotClass: "bg-indigo-400 animate-pulse" },
  SPEAKING: { label: "Speaking", dotClass: "bg-blue-400 animate-pulse" },
  EXECUTING: { label: "Executing Task", dotClass: "bg-cyan-400 animate-pulse" },
  WORKING: { label: "Working", dotClass: "bg-indigo-400 animate-pulse" },
  HAPPY: { label: "Happy", dotClass: "bg-emerald-400" },
  EXCITED: { label: "Excited", dotClass: "bg-sky-400" },
  CURIOUS: { label: "Curious", dotClass: "bg-violet-400" },
  CONFUSED: { label: "Clarifying", dotClass: "bg-amber-400" },
  SURPRISED: { label: "Surprised", dotClass: "bg-sky-400" },
  SERIOUS: { label: "Serious", dotClass: "bg-indigo-400" },
  FOCUSED: { label: "Focused", dotClass: "bg-blue-500" },
  SAD: { label: "Sympathetic", dotClass: "bg-slate-400" },
  LAUGHING: { label: "Laughing", dotClass: "bg-emerald-400" },
  NOTIFICATION: { label: "Attention", dotClass: "bg-violet-400 animate-ping" },
  SLEEPING: { label: "Resting", dotClass: "bg-slate-400" },
  SLEEP: { label: "Resting", dotClass: "bg-slate-400" },
  SLEEPY: { label: "Sleepy", dotClass: "bg-slate-400" },
  ERROR: { label: "Issue", dotClass: "bg-rose-500" },
};

export function CharacterRenderer({
  character,
  preference,
  state,
  speakingAmplitude = 0,
  size = 240,
  showStateBadge = true,
  onClick,
  className = "",
}: CharacterRendererProps) {
  const [pointer, setPointer] = useState({ x: 0, y: 0 });
  const slug = character?.slug || "echo";
  const intensity = (preference?.animation_intensity || "balanced") as
    | "calm"
    | "balanced"
    | "expressive";
  const intensityScale = intensity === "calm" ? 0.45 : intensity === "expressive" ? 1.35 : 1.0;

  useEffect(() => {
    const onMove = (e: MouseEvent) => {
      setPointer({
        x: (e.clientX / window.innerWidth - 0.5) * 2,
        y: (e.clientY / window.innerHeight - 0.5) * 2,
      });
    };
    window.addEventListener("mousemove", onMove, { passive: true });
    return () => window.removeEventListener("mousemove", onMove);
  }, []);

  const vectorRig = (
    <VectorCharacterRig
      slug={slug}
      state={state}
      speakingAmplitude={speakingAmplitude}
      intensity={intensity}
      appearanceConfig={preference?.appearance_config_json || {}}
      size={size}
    />
  );

  const renderMode = String(
    preference?.appearance_config_json?.renderMode ||
      (character?.renderer_type === "vector-rig" ? "2d" : "3d")
  );

  const badge = STATE_LABELS[state] || STATE_LABELS.IDLE;
  const displayName = preference?.custom_name || character?.name || "ECHO";

  return (
    <div
      className={`relative inline-flex flex-col items-center ${onClick ? "cursor-pointer" : ""} ${className}`}
      onClick={onClick}
    >
      <div style={{ width: size, height: size }} className="relative flex items-center justify-center">
        {renderMode === "artwork" ? (
          <motion.div
            animate={{ y: [0, -3 * intensityScale, 0] }}
            transition={{ duration: 3.2, repeat: Infinity, ease: "easeInOut" }}
            className="relative h-full w-full overflow-hidden rounded-full border-2 border-sky-400/50 bg-[#080B14] shadow-[0_0_28px_rgba(56,189,248,0.28)]"
          >
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src="/characters/echo-reference.jpg"
              alt="ECHO Official Reference Portrait"
              className="h-full w-full object-cover object-left-top scale-125"
            />
          </motion.div>
        ) : renderMode === "3d" || character?.renderer_type === "three" ? (
          <ThreeCharacterStub
            slug={slug}
            modelUrl={character?.rive_asset_url || ""}
            state={state}
            speakingAmplitude={speakingAmplitude}
            intensityScale={intensityScale}
            palette={character?.appearance_schema_json?.palette}
            appearanceConfig={preference?.appearance_config_json || {}}
            size={size}
            fallback={vectorRig}
          />
        ) : character?.renderer_type === "rive" && character?.rive_asset_url ? (
          <RiveCharacterAdapter
            src={character.rive_asset_url}
            state={state}
            speakingAmplitude={speakingAmplitude}
            intensityScale={intensityScale}
            pointerX={pointer.x}
            pointerY={pointer.y}
            fallback={vectorRig}
          />
        ) : (
          vectorRig
        )}
      </div>

      {showStateBadge && (
        <div className="mt-1 inline-flex items-center gap-2 rounded-full border border-[var(--echo-border)] bg-[var(--echo-bg-elevated)]/90 px-3 py-1 text-xs font-medium text-[var(--echo-fg)] shadow-sm">
          <span className={`h-2 w-2 rounded-full ${badge.dotClass}`} />
          <span>{displayName}</span>
          <span className="text-[var(--echo-fg-muted)]">· {badge.label}</span>
        </div>
      )}
    </div>
  );
}
