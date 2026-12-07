"use client";

import React, { useEffect, useState } from "react";
import { motion } from "framer-motion";
import { AnimationState } from "@/services/api";

export interface VectorRigProps {
  slug: string;
  state: AnimationState;
  speakingAmplitude: number;
  intensity: "calm" | "balanced" | "expressive";
  appearanceConfig?: Record<string, unknown>;
  size?: number;
}

const INTENSITY_SCALE = {
  calm: 0.45,
  balanced: 1.0,
  expressive: 1.35,
};

export function VectorCharacterRig({
  slug,
  state,
  speakingAmplitude,
  intensity,
  appearanceConfig = {},
  size = 240,
}: VectorRigProps) {
  const [isBlinking, setIsBlinking] = useState(false);
  const [gaze, setGaze] = useState({ x: 0, y: 0 });
  const scale = INTENSITY_SCALE[intensity] ?? 1.0;

  // Natural involuntary blinking every 3.4 - 6.2s (paused when sleeping)
  useEffect(() => {
    if (state === "SLEEPING") return;
    let timeoutId: ReturnType<typeof setTimeout>;
    const scheduleBlink = () => {
      const delay = 3200 + Math.random() * 2800;
      timeoutId = setTimeout(() => {
        setIsBlinking(true);
        setTimeout(() => setIsBlinking(false), 140);
        scheduleBlink();
      }, delay);
    };
    scheduleBlink();
    return () => clearTimeout(timeoutId);
  }, [state]);

  // Subtle pointer gaze tracking across viewport
  useEffect(() => {
    const onMove = (e: MouseEvent) => {
      const nx = (e.clientX / window.innerWidth - 0.5) * 2;
      const ny = (e.clientY / window.innerHeight - 0.5) * 2;
      setGaze({
        x: Math.max(-1, Math.min(1, nx)),
        y: Math.max(-1, Math.min(1, ny)),
      });
    };
    window.addEventListener("mousemove", onMove, { passive: true });
    return () => window.removeEventListener("mousemove", onMove);
  }, []);

  if (slug === "atlas-pulse") {
    return (
      <AtlasSpiritRig
        state={state}
        speakingAmplitude={speakingAmplitude}
        scale={scale}
        isBlinking={isBlinking}
        gaze={gaze}
        appearanceConfig={appearanceConfig}
        size={size}
      />
    );
  }

  const isLumina = slug === "echo-lumina";
  const showOrnaments = appearanceConfig.hairOrnaments !== false;
  const outfitTheme = String(appearanceConfig.outfitTheme || "eden-classic");
  const auraGlow = String(appearanceConfig.auraGlow || (isLumina ? "electric-violet" : "pink-starlight"));

  // Palette per character (Anya Forger prototype vs Lumina Original)
  const hairMain = isLumina ? "#8B5CF6" : "#F48FB1";
  const hairShadow = isLumina ? "#6D28D9" : "#D86C94";
  const hairHighlight = isLumina ? "#C4B5FD" : "#FBCFE8";
  const eyeColor = isLumina ? "#38BDF8" : "#24B485";
  const eyeDeep = isLumina ? "#0369A1" : "#0F6B4E";
  const eyeHighlight = isLumina ? "#E0F2FE" : "#A7F3D0";
  const outfitColor =
    outfitTheme === "weekend-casual" || outfitTheme === "aurora-knit"
      ? "#2A2447"
      : outfitTheme === "starlight-navy" || outfitTheme === "minimal-studio"
      ? "#17203B"
      : "#161B33";
  const outfitTrim = isLumina ? "#38BDF8" : "#F59E0B";

  const auraColor =
    auraGlow === "none"
      ? "transparent"
      : auraGlow === "electric-violet"
      ? "rgba(139, 92, 246, 0.35)"
      : auraGlow === "cyan-nebula"
      ? "rgba(56, 189, 248, 0.35)"
      : "rgba(236, 72, 153, 0.35)";

  // State-driven posture & facial choreography
  const headRotate =
    state === "LISTENING"
      ? 4.5 * scale
      : state === "CONFUSED"
      ? -7 * scale
      : state === "HAPPY"
      ? 2.5 * scale
      : state === "THINKING"
      ? -3.5 * scale
      : 0;

  const headY =
    state === "HAPPY"
      ? [0, -6 * scale, 0]
      : state === "SLEEPING"
      ? [2, 5, 2]
      : state === "SPEAKING"
      ? [0, -2.2 * scale, 0]
      : [0, -3 * scale, 0];

  const eyeOffsetX =
    state === "THINKING"
      ? 3.8
      : state === "SLEEPING"
      ? 0
      : gaze.x * 2.8 * scale;
  const eyeOffsetY =
    state === "THINKING"
      ? -3.2
      : state === "SLEEPING"
      ? 0
      : gaze.y * 2.0 * scale;

  const mouthOpen =
    state === "SPEAKING"
      ? Math.max(0.15, Math.min(1, speakingAmplitude))
      : state === "SURPRISED"
      ? 0.58
      : 0;

  return (
    <div
      className="relative flex items-center justify-center select-none"
      style={{ width: size, height: size }}
      aria-label={`Animated character ${isLumina ? "Lumina" : "Anya"} in ${state} state`}
    >
      {/* Ambient Aura */}
      <motion.div
        className="absolute inset-4 rounded-full blur-2xl pointer-events-none"
        animate={{
          scale: state === "SPEAKING" ? [1, 1.08, 1] : state === "LISTENING" ? [1, 1.12, 1] : [0.96, 1.02, 0.96],
          opacity: auraGlow === "none" ? 0 : state === "SLEEPING" ? 0.28 : 0.75,
        }}
        transition={{ duration: state === "LISTENING" ? 1.4 : 3.2, repeat: Infinity, ease: "easeInOut" }}
        style={{ background: `radial-gradient(circle, ${auraColor}, transparent 72%)` }}
      />

      {/* Listening / Notification / Working Pulse Ring */}
      {(state === "LISTENING" || state === "NOTIFICATION" || state === "WORKING") && (
        <motion.div
          className="absolute inset-2 rounded-full border pointer-events-none"
          style={{
            borderColor:
              state === "LISTENING"
                ? "rgba(56, 189, 248, 0.55)"
                : state === "NOTIFICATION"
                ? "rgba(236, 72, 153, 0.65)"
                : "rgba(139, 92, 246, 0.55)",
          }}
          animate={{ scale: [0.94, 1.05, 0.94], opacity: [0.4, 0.9, 0.4] }}
          transition={{ duration: 1.6, repeat: Infinity, ease: "easeInOut" }}
        />
      )}

      <motion.svg
        viewBox="0 0 240 240"
        className="relative z-10 h-full w-full drop-shadow-[0_12px_28px_rgba(7,9,20,0.45)]"
        animate={{
          y: headY,
          rotate: headRotate,
        }}
        transition={{
          y: { duration: state === "HAPPY" ? 0.9 : 3.2, repeat: Infinity, ease: "easeInOut" },
          rotate: { type: "spring", stiffness: 140, damping: 16 },
        }}
      >
        <defs>
          <linearGradient id={`hair-${slug}`} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={hairHighlight} />
            <stop offset="45%" stopColor={hairMain} />
            <stop offset="100%" stopColor={hairShadow} />
          </linearGradient>
          <linearGradient id={`skin-${slug}`} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#FFF3EC" />
            <stop offset="100%" stopColor="#FCE0D2" />
          </linearGradient>
          <linearGradient id={`eye-${slug}`} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={eyeDeep} />
            <stop offset="60%" stopColor={eyeColor} />
            <stop offset="100%" stopColor={eyeHighlight} />
          </linearGradient>
        </defs>

        {/* Back Hair Silhouette */}
        <path
          d="M52 108 C44 148, 48 182, 68 192 C88 198, 152 198, 172 192 C192 182, 196 148, 188 108 C184 58, 158 34, 120 34 C82 34, 56 58, 52 108 Z"
          fill={hairShadow}
        />

        {/* Shoulders & Collar / Outfit */}
        <path
          d="M66 218 C69 184, 90 172, 120 172 C150 172, 171 184, 174 218 Z"
          fill={outfitColor}
        />
        {/* Crisp White Collar & Accent Ribbon */}
        <path d="M97 173 L120 194 L143 173 L134 168 L120 182 L106 168 Z" fill="#F8FAFC" />
        <path d="M114 188 L120 196 L126 188 L124 205 L120 201 L116 205 Z" fill={outfitTrim} />
        <path
          d="M78 186 Q120 175 162 186"
          fill="none"
          stroke={outfitTrim}
          strokeWidth="2.5"
          strokeLinecap="round"
        />

        {/* Neck */}
        <rect x="108" y="152" width="24" height="24" rx="10" fill="#F7D5C4" />

        {/* Ears */}
        <ellipse cx="64" cy="119" rx="8" ry="12" fill="#FCE0D2" />
        <ellipse cx="176" cy="119" rx="8" ry="12" fill="#FCE0D2" />

        {/* Anime Face Contour */}
        <path
          d="M67 98 C67 66, 90 48, 120 48 C150 48, 173 66, 173 98 C173 136, 150 163, 120 165 C90 163, 67 136, 67 98 Z"
          fill={`url(#skin-${slug})`}
        />

        {/* Soft Cheek Blush */}
        <ellipse
          cx="84"
          cy="128"
          rx="11"
          ry="5.5"
          fill="#FB7185"
          opacity={state === "HAPPY" || state === "SURPRISED" ? 0.42 : 0.22}
        />
        <ellipse
          cx="156"
          cy="128"
          rx="11"
          ry="5.5"
          fill="#FB7185"
          opacity={state === "HAPPY" || state === "SURPRISED" ? 0.42 : 0.22}
        />

        {/* Eyes */}
        {state === "HAPPY" ? (
          <g stroke="#1E1B4B" strokeWidth="3.8" strokeLinecap="round" fill="none">
            <path d="M80 112 Q93 99 106 112" />
            <path d="M134 112 Q147 99 160 112" />
          </g>
        ) : state === "SLEEPING" || isBlinking ? (
          <g stroke="#1E1B4B" strokeWidth="3.2" strokeLinecap="round" fill="none">
            <path d="M80 112 Q93 118 106 112" />
            <path d="M134 112 Q147 118 160 112" />
          </g>
        ) : (
          <g>
            {/* Left Eye */}
            <ellipse cx="93" cy="111" rx="14.5" ry="16.5" fill="#FFFFFF" />
            <g transform={`translate(${eyeOffsetX}, ${eyeOffsetY})`}>
              <ellipse cx="93" cy="112" rx="10.8" ry="13.5" fill={`url(#eye-${slug})`} />
              <ellipse cx="93" cy="112" rx="5.2" ry="6.8" fill="#0F172A" opacity="0.88" />
              <circle cx="88.5" cy="105.5" r="3.8" fill="#FFFFFF" />
              <circle cx="97.5" cy="117.5" r="1.9" fill="#FFFFFF" opacity="0.9" />
            </g>
            <path
              d="M77 104 Q93 91 108 103"
              fill="none"
              stroke="#1E1B4B"
              strokeWidth="4"
              strokeLinecap="round"
            />

            {/* Right Eye */}
            <ellipse cx="147" cy="111" rx="14.5" ry="16.5" fill="#FFFFFF" />
            <g transform={`translate(${eyeOffsetX}, ${eyeOffsetY})`}>
              <ellipse cx="147" cy="112" rx="10.8" ry="13.5" fill={`url(#eye-${slug})`} />
              <ellipse cx="147" cy="112" rx="5.2" ry="6.8" fill="#0F172A" opacity="0.88" />
              <circle cx="142.5" cy="105.5" r="3.8" fill="#FFFFFF" />
              <circle cx="151.5" cy="117.5" r="1.9" fill="#FFFFFF" opacity="0.9" />
            </g>
            <path
              d="M132 103 Q147 91 163 104"
              fill="none"
              stroke="#1E1B4B"
              strokeWidth="4"
              strokeLinecap="round"
            />
          </g>
        )}

        {/* Eyebrows reflecting mood */}
        <g stroke={hairShadow} strokeWidth="2.8" strokeLinecap="round" fill="none">
          {state === "SURPRISED" ? (
            <>
              <path d="M81 84 Q93 77 104 84" />
              <path d="M136 84 Q147 77 159 84" />
            </>
          ) : state === "CONFUSED" ? (
            <>
              <path d="M81 89 Q93 84 104 89" />
              <path d="M136 85 Q147 80 159 87" />
            </>
          ) : state === "ERROR" || state === "WORKING" ? (
            <>
              <path d="M81 86 L104 91" />
              <path d="M159 86 L136 91" />
            </>
          ) : (
            <>
              <path d="M81 88 Q93 83 104 87" />
              <path d="M136 87 Q147 83 159 88" />
            </>
          )}
        </g>

        {/* Delicate Nose Dot */}
        <path d="M119 125 L120.5 127.5" stroke="#D99B82" strokeWidth="2" strokeLinecap="round" />

        {/* Expressive Mouth & Audio Lip-Sync Viseme */}
        {state === "SPEAKING" || state === "SURPRISED" ? (
          <g>
            <ellipse
              cx="120"
              cy="141"
              rx={6.5 + mouthOpen * 3.5}
              ry={2.8 + mouthOpen * 6.5}
              fill="#9F1239"
              stroke="#881337"
              strokeWidth="1.4"
            />
            {mouthOpen > 0.28 && (
              <ellipse
                cx="120"
                cy={143 + mouthOpen * 2.2}
                rx={4.5}
                ry={2.2}
                fill="#FB7185"
              />
            )}
          </g>
        ) : state === "HAPPY" ? (
          <path
            d="M108 137 Q120 149 132 137 Z"
            fill="#9F1239"
            stroke="#881337"
            strokeWidth="1.5"
          />
        ) : state === "CONFUSED" ? (
          <path
            d="M111 141 Q116 138 120 141 T129 140"
            fill="none"
            stroke="#9D5C4E"
            strokeWidth="2.4"
            strokeLinecap="round"
          />
        ) : state === "ERROR" ? (
          <path
            d="M112 143 Q120 137 128 143"
            fill="none"
            stroke="#9D5C4E"
            strokeWidth="2.4"
            strokeLinecap="round"
          />
        ) : (
          <path
            d="M112 139 Q120 145 128 139"
            fill="none"
            stroke="#9D5C4E"
            strokeWidth="2.4"
            strokeLinecap="round"
          />
        )}

        {/* Front Hair Bangs & Side Locks */}
        <path
          d="M52 106 C50 62, 78 30, 120 30 C162 30, 190 62, 188 106 C185 88, 178 78, 170 96 C166 72, 152 60, 144 82 C138 64, 128 58, 120 84 C112 58, 102 64, 96 82 C88 60, 74 72, 70 96 C62 78, 55 88, 52 106 Z"
          fill={`url(#hair-${slug})`}
        />
        {/* Side Swept Locks Framing Cheeks */}
        <path
          d="M54 96 C46 132, 52 162, 69 178 C64 152, 65 126, 70 102 Z"
          fill={`url(#hair-${slug})`}
        />
        <path
          d="M186 96 C194 132, 188 162, 171 178 C176 152, 175 126, 170 102 Z"
          fill={`url(#hair-${slug})`}
        />
        {/* Hair Gloss Highlight */}
        <path
          d="M84 58 Q120 48 156 58"
          fill="none"
          stroke={hairHighlight}
          strokeWidth="3.5"
          strokeLinecap="round"
          opacity="0.6"
        />

        {/* Character Signature Accessories */}
        {showOrnaments && !isLumina && (
          <g>
            {/* Anya-inspired signature twin pointed cone ornaments */}
            <path d="M72 48 L56 24 L86 38 Z" fill="#18181B" stroke="#FBBF24" strokeWidth="1.8" />
            <path d="M168 48 L184 24 L154 38 Z" fill="#18181B" stroke="#FBBF24" strokeWidth="1.8" />
            <circle cx="71" cy="41" r="3" fill="#FBBF24" />
            <circle cx="169" cy="41" r="3" fill="#FBBF24" />
          </g>
        )}

        {showOrnaments && isLumina && (
          <g>
            {/* Lumina original starlight halo clip */}
            <path
              d="M148 56 L168 46 M158 41 L158 61"
              stroke="#38BDF8"
              strokeWidth="3"
              strokeLinecap="round"
            />
            <circle cx="158" cy="51" r="5" fill="#E0F2FE" />
          </g>
        )}

        {/* State Micro-Indicators (Thinking sparkles / Sleeping Zzz / Confused ?) */}
        {state === "THINKING" && (
          <motion.g
            animate={{ opacity: [0.4, 1, 0.4], y: [0, -3, 0] }}
            transition={{ duration: 1.4, repeat: Infinity }}
          >
            <circle cx="188" cy="64" r="4" fill="#8B5CF6" />
            <circle cx="199" cy="50" r="6" fill="#38BDF8" />
          </motion.g>
        )}
        {state === "SLEEPING" && (
          <motion.text
            x="176"
            y="64"
            fill="#94A3B8"
            fontSize="16"
            fontWeight="700"
            animate={{ y: [64, 52, 64], opacity: [0.3, 0.9, 0.3] }}
            transition={{ duration: 2.6, repeat: Infinity }}
          >
            zZz
          </motion.text>
        )}
        {state === "CONFUSED" && (
          <motion.text
            x="182"
            y="64"
            fill="#F59E0B"
            fontSize="22"
            fontWeight="800"
            animate={{ rotate: [-6, 8, -6] }}
            transition={{ duration: 1.4, repeat: Infinity }}
          >
            ?
          </motion.text>
        )}
        {state === "NOTIFICATION" && (
          <circle cx="184" cy="48" r="8" fill="#EC4899" stroke="#FFFFFF" strokeWidth="2" />
        )}
      </motion.svg>
    </div>
  );
}

function AtlasSpiritRig({
  state,
  speakingAmplitude,
  scale,
  isBlinking,
  gaze,
  appearanceConfig,
  size,
}: {
  state: AnimationState;
  speakingAmplitude: number;
  scale: number;
  isBlinking: boolean;
  gaze: { x: number; y: number };
  appearanceConfig: Record<string, unknown>;
  size: number;
}) {
  const showRing = appearanceConfig.hairOrnaments !== false;
  return (
    <div
      className="relative flex items-center justify-center select-none"
      style={{ width: size, height: size }}
      aria-label={`Animated character Atlas in ${state} state`}
    >
      <motion.svg
        viewBox="0 0 240 240"
        className="h-full w-full drop-shadow-[0_14px_30px_rgba(56,189,248,0.3)]"
        animate={{ y: [0, -5 * scale, 0] }}
        transition={{ duration: 3.4, repeat: Infinity, ease: "easeInOut" }}
      >
        <defs>
          <radialGradient id="atlas-core" cx="50%" cy="40%" r="60%">
            <stop offset="0%" stopColor="#1E293B" />
            <stop offset="100%" stopColor="#090D1A" />
          </radialGradient>
        </defs>
        {showRing && (
          <motion.ellipse
            cx="120"
            cy="120"
            rx="92"
            ry="32"
            fill="none"
            stroke="#38BDF8"
            strokeWidth="2.5"
            opacity="0.55"
            animate={{ rotate: state === "WORKING" ? [0, 360] : [-12, -8, -12] }}
            transition={{ duration: state === "WORKING" ? 6 : 4, repeat: Infinity, ease: "linear" }}
            style={{ transformOrigin: "120px 120px" }}
          />
        )}
        <circle cx="120" cy="120" r="66" fill="url(#atlas-core)" stroke="#38BDF8" strokeWidth="2.5" />
        {/* Optical Eyes */}
        {state === "SLEEPING" || isBlinking ? (
          <g stroke="#60A5FA" strokeWidth="3.5" strokeLinecap="round">
            <line x1="88" y1="112" x2="106" y2="112" />
            <line x1="134" y1="112" x2="152" y2="112" />
          </g>
        ) : (
          <g transform={`translate(${gaze.x * 3}, ${gaze.y * 2})`}>
            <circle cx="97" cy="112" r="9.5" fill="#60A5FA" />
            <circle cx="143" cy="112" r="9.5" fill="#60A5FA" />
            <circle cx="94" cy="109" r="3" fill="#FFFFFF" />
            <circle cx="140" cy="109" r="3" fill="#FFFFFF" />
          </g>
        )}
        {/* Voice Waveform Mouth */}
        <rect
          x="96"
          y={136 - speakingAmplitude * 4}
          width="48"
          height={4 + (state === "SPEAKING" ? speakingAmplitude * 14 : 0)}
          rx="4"
          fill="#38BDF8"
          opacity="0.9"
        />
      </motion.svg>
    </div>
  );
}
