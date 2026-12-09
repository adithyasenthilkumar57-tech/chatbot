"use client";

import React, { useEffect, useState } from "react";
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

const STATE_LABELS: Record<AnimationState, { label: string; dotClass: string }> = {
  IDLE: { label: "Ready", dotClass: "bg-emerald-400" },
  LISTENING: { label: "Listening", dotClass: "bg-sky-400 animate-ping" },
  THINKING: { label: "Thinking", dotClass: "bg-violet-400 animate-pulse" },
  SPEAKING: { label: "Speaking", dotClass: "bg-pink-400 animate-pulse" },
  HAPPY: { label: "Happy", dotClass: "bg-emerald-400" },
  CONFUSED: { label: "Clarifying", dotClass: "bg-amber-400" },
  SURPRISED: { label: "Surprised", dotClass: "bg-pink-400" },
  WORKING: { label: "Working", dotClass: "bg-indigo-400 animate-pulse" },
  NOTIFICATION: { label: "Attention", dotClass: "bg-pink-500 animate-ping" },
  SLEEPING: { label: "Resting", dotClass: "bg-slate-400" },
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
  const slug = character?.slug || "anya-forger";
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

  const vectorFallback = (
    <VectorCharacterRig
      slug={slug}
      state={state}
      speakingAmplitude={speakingAmplitude}
      intensity={intensity}
      appearanceConfig={preference?.appearance_config_json || {}}
      size={size}
    />
  );

  const badge = STATE_LABELS[state] || STATE_LABELS.IDLE;
  const displayName =
    preference?.custom_name ||
    (character?.name ? character.name.replace(" (Prototype)", "") : "Echo");

  return (
    <div
      className={`relative inline-flex flex-col items-center ${onClick ? "cursor-pointer" : ""} ${className}`}
      onClick={onClick}
    >
      <div style={{ width: size, height: size }} className="relative flex items-center justify-center">
        {character?.renderer_type === "three" ? (
          <ThreeCharacterStub
            modelUrl={character.rive_asset_url || ""}
            state={state}
            speakingAmplitude={speakingAmplitude}
            intensityScale={intensityScale}
            fallback={vectorFallback}
          />
        ) : character?.renderer_type === "rive" && character?.rive_asset_url ? (
          <RiveCharacterAdapter
            src={character.rive_asset_url}
            state={state}
            speakingAmplitude={speakingAmplitude}
            intensityScale={intensityScale}
            pointerX={pointer.x}
            pointerY={pointer.y}
            fallback={vectorFallback}
          />
        ) : (
          vectorFallback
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
