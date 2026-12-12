"use client";

import React from "react";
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
  IDLE: { label: "Idle · Ready", dotClass: "bg-emerald-400" },
  LISTENING: { label: "Listening", dotClass: "bg-sky-400 animate-pulse" },
  THINKING: { label: "Thinking", dotClass: "bg-indigo-400 animate-pulse" },
  SPEAKING: { label: "Speaking", dotClass: "bg-sky-400" },
  EXECUTING: { label: "Working", dotClass: "bg-indigo-400 animate-pulse" },
  WORKING: { label: "Working", dotClass: "bg-indigo-400 animate-pulse" },
  HAPPY: { label: "Ready", dotClass: "bg-emerald-400" },
  EXCITED: { label: "Active", dotClass: "bg-sky-400" },
  CURIOUS: { label: "Analyzing", dotClass: "bg-sky-400" },
  CONFUSED: { label: "Clarifying", dotClass: "bg-amber-400" },
  SURPRISED: { label: "Alert", dotClass: "bg-sky-400" },
  SERIOUS: { label: "Focused", dotClass: "bg-indigo-400" },
  FOCUSED: { label: "Focused", dotClass: "bg-indigo-400" },
  SAD: { label: "Idle", dotClass: "bg-slate-400" },
  LAUGHING: { label: "Ready", dotClass: "bg-emerald-400" },
  NOTIFICATION: { label: "Notice", dotClass: "bg-sky-400" },
  SLEEPING: { label: "Standby", dotClass: "bg-slate-500" },
  SLEEP: { label: "Standby", dotClass: "bg-slate-500" },
  SLEEPY: { label: "Standby", dotClass: "bg-slate-500" },
  ERROR: { label: "Error", dotClass: "bg-rose-500" },
};

export function CharacterRenderer({
  character,
  preference,
  state,
  speakingAmplitude = 0,
  size = 180,
  showStateBadge = true,
  onClick,
  className = "",
}: CharacterRendererProps) {
  const slug = character?.slug || "echo";
  const intensity = (preference?.animation_intensity || "balanced") as
    | "calm"
    | "balanced"
    | "expressive";
  const intensityScale = intensity === "calm" ? 0.5 : intensity === "expressive" ? 1.3 : 1.0;
  const stableAppearanceConfig = React.useMemo(
    () => preference?.appearance_config_json || {},
    [preference?.appearance_config_json]
  );

  const vectorRig = (
    <VectorCharacterRig
      slug={slug}
      state={state}
      speakingAmplitude={speakingAmplitude}
      intensity={intensity}
      appearanceConfig={stableAppearanceConfig}
      size={size}
    />
  );

  const renderMode = String(
    stableAppearanceConfig?.renderMode ||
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
        {renderMode === "minimal" || renderMode === "artwork" || renderMode === "2d" ? (
          <motion.div
            animate={{ scale: state === "SPEAKING" ? [1, 1.04, 1] : [1, 1.015, 1] }}
            transition={{ duration: state === "SPEAKING" ? 0.5 : 3.2, repeat: Infinity }}
            className="flex h-full w-full items-center justify-center"
          >
            {vectorRig}
          </motion.div>
        ) : renderMode === "3d" || character?.renderer_type === "three" ? (
          <ThreeCharacterStub
            slug={slug}
            modelUrl={character?.rive_asset_url || ""}
            state={state}
            speakingAmplitude={speakingAmplitude}
            intensityScale={intensityScale}
            palette={character?.appearance_schema_json?.palette}
            appearanceConfig={stableAppearanceConfig}
            size={size}
            fallback={vectorRig}
          />
        ) : character?.renderer_type === "rive" && character?.rive_asset_url ? (
          <RiveCharacterAdapter
            src={character.rive_asset_url}
            state={state}
            speakingAmplitude={speakingAmplitude}
            intensityScale={intensityScale}
            pointerX={0}
            pointerY={0}
            fallback={vectorRig}
          />
        ) : (
          vectorRig
        )}
      </div>

      {showStateBadge && (
        <div className="mt-1 inline-flex items-center gap-2 rounded-md border border-[var(--echo-border)] bg-[var(--echo-bg-elevated)] px-2.5 py-1 text-[11px] font-medium text-[var(--echo-fg)]">
          <span className={`h-1.5 w-1.5 rounded-full ${badge.dotClass}`} />
          <span>{displayName}</span>
          <span className="text-[var(--echo-fg-muted)]">· {badge.label}</span>
        </div>
      )}
    </div>
  );
}
