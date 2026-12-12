"use client";

import React, { useEffect, useState } from "react";
import { motion } from "framer-motion";
import { AnimationState } from "@/services/api";

export interface VectorRigProps {
  slug?: string;
  state: AnimationState;
  speakingAmplitude: number;
  intensity: "calm" | "balanced" | "expressive";
  appearanceConfig?: Record<string, unknown>;
  size?: number;
}

const INTENSITY_SCALE = {
  calm: 0.5,
  balanced: 1.0,
  expressive: 1.3,
};

/**
 * Lightweight 2D Acoustic Neural Core Fallback (SVG + Framer Motion).
 * Mirrors the 3D ECHO Core seamlessly on devices without WebGL or in minimal mode.
 */
export function VectorCharacterRig({
  state,
  speakingAmplitude,
  intensity,
  appearanceConfig = {},
  size = 180,
}: VectorRigProps) {
  const gradId = React.useId();
  const [gaze, setGaze] = useState({ x: 0, y: 0 });
  const scale = INTENSITY_SCALE[intensity] ?? 1.0;

  useEffect(() => {
    const onMove = (e: MouseEvent) => {
      if (window.innerWidth > 0 && window.innerHeight > 0) {
        setGaze({
          x: Math.max(-1, Math.min(1, (e.clientX / window.innerWidth - 0.5) * 2)),
          y: Math.max(-1, Math.min(1, (e.clientY / window.innerHeight - 0.5) * 2)),
        });
      }
    };
    window.addEventListener("mousemove", onMove, { passive: true });
    return () => window.removeEventListener("mousemove", onMove);
  }, []);

  const auraGlow = String(appearanceConfig.auraGlow || "ice-cyan");
  const isError = state === "ERROR";
  const isThinking = state === "THINKING" || state === "WORKING" || state === "EXECUTING";
  const isListening = state === "LISTENING";
  const isSpeaking = state === "SPEAKING";
  const isSleeping = state === "SLEEPING" || state === "SLEEP" || state === "SLEEPY";

  const accent = isError
    ? "#F43F5E"
    : auraGlow === "indigo-pulse" || isThinking
    ? "#6366F1"
    : auraGlow === "silver-slate"
    ? "#94A3B8"
    : "#38BDF8";

  const activeScale = isSpeaking
    ? 1 + Math.max(0.06, speakingAmplitude * 0.2) * scale
    : isListening
    ? 0.95
    : 1;

  return (
    <div
      style={{ width: size, height: size }}
      className="relative flex items-center justify-center select-none"
      aria-label={`ECHO visual entity (${state})`}
    >
      <motion.svg
        viewBox="0 0 200 200"
        className="h-full w-full"
        animate={{
          scale: isSleeping ? 0.92 : activeScale,
          x: gaze.x * 3 * scale,
          y: gaze.y * 3 * scale,
        }}
        transition={{ duration: 0.25, ease: "easeOut" }}
      >
        <defs>
          <radialGradient id={gradId} cx="45%" cy="40%" r="60%">
            <stop offset="0%" stopColor={accent} stopOpacity="0.45" />
            <stop offset="55%" stopColor="#161B26" stopOpacity="0.95" />
            <stop offset="100%" stopColor="#0A0C12" stopOpacity="1" />
          </radialGradient>
        </defs>

        {/* Outer concentric orbital ellipse */}
        <motion.ellipse
          cx="100"
          cy="100"
          rx="80"
          ry="44"
          fill="none"
          stroke={accent}
          strokeWidth="1.1"
          strokeOpacity="0.42"
          animate={{ rotate: isThinking ? [25, 385] : [25, 45, 25] }}
          transition={{
            duration: isThinking ? 8 : 6,
            repeat: Infinity,
            ease: isThinking ? "linear" : "easeInOut",
          }}
          style={{ originX: "100px", originY: "100px" }}
        />

        {/* Counter-tilted secondary orbital ring */}
        <motion.ellipse
          cx="100"
          cy="100"
          rx="68"
          ry="34"
          fill="none"
          stroke="#6366F1"
          strokeWidth="1"
          strokeOpacity="0.35"
          animate={{ rotate: isThinking ? [-35, -395] : [-35, -20, -35] }}
          transition={{
            duration: isThinking ? 10 : 7,
            repeat: Infinity,
            ease: isThinking ? "linear" : "easeInOut",
          }}
          style={{ originX: "100px", originY: "100px" }}
        />

        {/* Core Sphere */}
        <circle
          cx="100"
          cy="100"
          r="46"
          fill={`url(#${gradId})`}
          stroke={accent}
          strokeOpacity="0.5"
          strokeWidth="1.2"
        />

        {/* Internal crystalline octagon lattice */}
        <polygon
          points="100,62 127,73 138,100 127,127 100,138 73,127 62,100 73,73"
          fill="none"
          stroke={accent}
          strokeOpacity="0.35"
          strokeWidth="0.9"
        />

        {/* Responsive 5-bar precision acoustic wave inside core */}
        {[-16, -8, 0, 8, 16].map((offsetX, i) => {
          const factor = [0.55, 0.85, 1.0, 0.85, 0.55][i];
          const barH = isSpeaking
            ? 8 + Math.max(4, speakingAmplitude * 24) * factor
            : isListening
            ? 14 * factor
            : isThinking
            ? 10
            : 5;
          return (
            <motion.rect
              key={offsetX}
              x={100 + offsetX - 1.5}
              width="3"
              rx="1.5"
              fill={accent}
              animate={{
                height: barH,
                y: 100 - barH / 2,
                opacity: isSleeping ? 0.35 : 0.9,
              }}
              transition={{ duration: 0.14 }}
            />
          );
        })}
      </motion.svg>
    </div>
  );
}
