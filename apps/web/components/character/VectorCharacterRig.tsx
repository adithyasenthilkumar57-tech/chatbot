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
  calm: 0.45,
  balanced: 1.0,
  expressive: 1.35,
};

/**
 * Interactive 2D Animated Male ECHO Companion Rig:
 * Faithfully reflects ECHO's official character sheet:
 * - Layered black/midnight-navy tousled hair with violet-blue sheen
 * - Expressive violet-blue eyes with animated brows across all 17+ expressions
 * - Black futuristic hoodie with electric-blue stripes & illuminated 'E' mark
 * - Neck headphones with 'E' earcups, silver chain with 'E' pendant & Mini-Orb bot
 */
export function VectorCharacterRig({
  state,
  speakingAmplitude,
  intensity,
  appearanceConfig = {},
  size = 240,
}: VectorRigProps) {
  const [isBlinking, setIsBlinking] = useState(false);
  const [gaze, setGaze] = useState({ x: 0, y: 0 });
  const scale = INTENSITY_SCALE[intensity] ?? 1.0;

  const isSleeping = state === "SLEEPING" || state === "SLEEP" || state === "SLEEPY";
  const isHappy = state === "HAPPY" || state === "EXCITED" || state === "LAUGHING";
  const isWorking = state === "WORKING" || state === "EXECUTING" || state === "FOCUSED";
  const isSerious = state === "SERIOUS" || state === "FOCUSED" || state === "ERROR";

  useEffect(() => {
    if (isSleeping) return;
    let timeoutId: ReturnType<typeof setTimeout>;
    const scheduleBlink = () => {
      const delay = 3000 + Math.random() * 2800;
      timeoutId = setTimeout(() => {
        setIsBlinking(true);
        setTimeout(() => setIsBlinking(false), 135);
        scheduleBlink();
      }, delay);
    };
    scheduleBlink();
    return () => clearTimeout(timeoutId);
  }, [isSleeping]);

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

  const showGear = appearanceConfig.hairOrnaments !== false;
  const outfitTheme = String(appearanceConfig.outfitTheme || "cyber-hoodie");
  const auraGlow = String(appearanceConfig.auraGlow || "electric-blue");

  const hoodieMain =
    outfitTheme === "midnight-stealth"
      ? "#070910"
      : outfitTheme === "violet-overdrive"
      ? "#14112B"
      : "#0B0E17";
  const electricBlue = auraGlow === "violet-pulse" ? "#818CF8" : "#38BDF8";
  const cyberAccent = auraGlow === "violet-pulse" ? "#A855F7" : "#2563EB";
  const auraColor =
    auraGlow === "none"
      ? "transparent"
      : auraGlow === "violet-pulse"
      ? "rgba(139, 92, 246, 0.34)"
      : "rgba(56, 189, 248, 0.32)";

  const headRotate =
    state === "LISTENING"
      ? 3.8 * scale
      : state === "CONFUSED" || state === "CURIOUS"
      ? -6.5 * scale
      : state === "THINKING"
      ? 4.2 * scale
      : isHappy
      ? 2.2 * scale
      : 0;

  const headY = isHappy
    ? [0, -5.5 * scale, 0]
    : isSleeping
    ? [2, 4.5, 2]
    : state === "SPEAKING"
    ? [0, -2.0 * scale, 0]
    : [0, -2.8 * scale, 0];

  const eyeOffsetX =
    state === "THINKING" ? 3.2 : isSleeping ? 0 : gaze.x * 2.5 * scale;
  const eyeOffsetY =
    state === "THINKING" ? -2.4 : isSleeping ? 0 : gaze.y * 1.8 * scale;

  const mouthOpen =
    state === "SPEAKING"
      ? Math.max(0.18, Math.min(1, speakingAmplitude))
      : state === "LAUGHING"
      ? 0.68
      : state === "SURPRISED"
      ? 0.56
      : 0;

  return (
    <div
      className="relative flex items-center justify-center select-none"
      style={{ width: size, height: size }}
      aria-label={`Animated male ECHO character in ${state} state`}
    >
      {/* Electric-blue Ambient Aura */}
      <motion.div
        className="absolute inset-4 rounded-full blur-2xl pointer-events-none"
        animate={{
          scale:
            state === "SPEAKING"
              ? [1, 1.08, 1]
              : state === "LISTENING"
              ? [1, 1.12, 1]
              : [0.96, 1.02, 0.96],
          opacity: auraGlow === "none" ? 0 : isSleeping ? 0.25 : 0.78,
        }}
        transition={{ duration: state === "LISTENING" ? 1.4 : 3.2, repeat: Infinity, ease: "easeInOut" }}
        style={{ background: `radial-gradient(circle, ${auraColor}, transparent 72%)` }}
      />

      {/* State Telemetry Ring */}
      {(state === "LISTENING" || state === "NOTIFICATION" || isWorking) && (
        <motion.div
          className="absolute inset-2 rounded-full border pointer-events-none"
          style={{
            borderColor:
              state === "LISTENING"
                ? "rgba(56, 189, 248, 0.6)"
                : state === "NOTIFICATION"
                ? "rgba(139, 92, 246, 0.65)"
                : "rgba(37, 99, 235, 0.6)",
          }}
          animate={{ scale: [0.94, 1.05, 0.94], opacity: [0.4, 0.92, 0.4] }}
          transition={{ duration: 1.6, repeat: Infinity, ease: "easeInOut" }}
        />
      )}

      <motion.svg
        viewBox="0 0 240 240"
        className="relative z-10 h-full w-full drop-shadow-[0_14px_30px_rgba(6,10,24,0.6)]"
        animate={{ y: headY, rotate: headRotate }}
        transition={{
          y: { duration: isHappy ? 0.9 : 3.2, repeat: Infinity, ease: "easeInOut" },
          rotate: { type: "spring", stiffness: 140, damping: 16 },
        }}
      >
        <defs>
          <linearGradient id="echo-hair-grad" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stopColor="#1E2547" />
            <stop offset="48%" stopColor="#0F1426" />
            <stop offset="100%" stopColor="#070912" />
          </linearGradient>
          <linearGradient id="echo-skin-grad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#FFF1E8" />
            <stop offset="100%" stopColor="#F8D8C6" />
          </linearGradient>
          <linearGradient id="echo-eye-grad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#1E1B4B" />
            <stop offset="45%" stopColor="#4F46E5" />
            <stop offset="85%" stopColor="#6366F1" />
            <stop offset="100%" stopColor="#38BDF8" />
          </linearGradient>
          <filter id="echo-glow" x="-20%" y="-20%" width="140%" height="140%">
            <feGaussianBlur stdDeviation="2.2" result="blur" />
            <feMerge>
              <feMergeNode in="blur" />
              <feMergeNode in="SourceGraphic" />
            </feMerge>
          </filter>
        </defs>

        {/* Floating Cat-Eared Cyber Companion Mini-Orb */}
        {showGear && (isWorking || state === "THINKING" || state === "CURIOUS" || state === "NOTIFICATION" || isHappy) && (
          <motion.g
            animate={{ y: [0, -5, 0] }}
            transition={{ duration: 2.2, repeat: Infinity, ease: "easeInOut" }}
          >
            <path d="M180 42 L185 31 L191 40 Z" fill="#1E293B" stroke={electricBlue} strokeWidth="1.2" />
            <path d="M198 40 L204 31 L209 42 Z" fill="#1E293B" stroke={electricBlue} strokeWidth="1.2" />
            <circle cx="195" cy="49" r="13" fill="#0F172A" stroke={electricBlue} strokeWidth="1.5" />
            <rect x="186" y="43" width="18" height="11" rx="5" fill="#020617" />
            <circle cx="191" cy="48" r="1.7" fill={electricBlue} />
            <circle cx="199" cy="48" r="1.7" fill={electricBlue} />
            <path d="M192 52 Q195 54 198 52" stroke={electricBlue} strokeWidth="1.2" fill="none" strokeLinecap="round" />
          </motion.g>
        )}

        {/* Back & Side Spiky Hair Crown */}
        <path
          d="M60 112 C52 90, 56 54, 82 36 C104 22, 138 22, 160 36 C185 52, 188 88, 179 112 L170 132 L70 132 Z"
          fill="#070912"
        />

        {/* Oversized Black Futuristic Hoodie & Straps */}
        <path
          d="M48 228 C52 178, 80 162, 120 162 C160 162, 188 178, 192 228 Z"
          fill={hoodieMain}
        />
        {/* Hoodie Collar Wing Folds */}
        <path
          d="M78 168 L94 148 L120 176 L146 148 L162 168 L145 190 L95 190 Z"
          fill="#111626"
          stroke="#1E293B"
          strokeWidth="1.2"
        />
        {/* Electric-Blue Neon Hoodie Trim Stripes */}
        <path
          d="M66 196 L84 172 M174 196 L156 172 M72 212 L88 190 M168 212 L152 190"
          stroke={electricBlue}
          strokeWidth="2.8"
          strokeLinecap="round"
          filter="url(#echo-glow)"
        />
        {/* Glowing Blue E Emblem on Chest */}
        <text
          x="148"
          y="214"
          fill={electricBlue}
          fontSize="16"
          fontWeight="800"
          filter="url(#echo-glow)"
          fontFamily="monospace"
        >
          E
        </text>

        {/* Neck */}
        <path d="M107 142 L107 169 Q120 176 133 169 L133 142 Z" fill="#F2CAB4" />

        {/* Headphones Resting Around Neck + Silver E Pendant */}
        {showGear && (
          <g>
            {/* Silver Chain + Illuminated 'E' Pendant */}
            <path
              d="M104 166 Q120 198 136 166"
              fill="none"
              stroke="#94A3B8"
              strokeWidth="1.5"
            />
            <rect
              x="114"
              y="186"
              width="12"
              height="16"
              rx="3"
              fill="#090D18"
              stroke={electricBlue}
              strokeWidth="1.4"
              filter="url(#echo-glow)"
            />
            <text x="116.8" y="198" fill={electricBlue} fontSize="10" fontWeight="800">
              E
            </text>

            {/* Futuristic Earcups on Collar */}
            <rect x="78" y="158" width="18" height="26" rx="8" fill="#111827" stroke="#334155" strokeWidth="1.5" />
            <circle cx="87" cy="171" r="6" fill="none" stroke={electricBlue} strokeWidth="1.8" filter="url(#echo-glow)" />
            <rect x="144" y="158" width="18" height="26" rx="8" fill="#111827" stroke="#334155" strokeWidth="1.5" />
            <circle cx="153" cy="171" r="6" fill="none" stroke={electricBlue} strokeWidth="1.8" filter="url(#echo-glow)" />
          </g>
        )}

        {/* Ears */}
        <path d="M68 106 Q62 114 67 125 L73 122 Z" fill="#F6D1BC" />
        <path d="M172 106 Q178 114 173 125 L167 122 Z" fill="#F6D1BC" />

        {/* Male Anime Face & Defined Jawline */}
        <path
          d="M71 92 C71 63, 92 48, 120 48 C148 48, 169 63, 169 92 C169 124, 154 146, 120 154 C86 146, 71 124, 71 92 Z"
          fill="url(#echo-skin-grad)"
        />
        {/* Clean Anime Nose Bridge Shading */}
        <path d="M120 112 L118 122 L122 123" stroke="#DDA88E" strokeWidth="1.5" strokeLinecap="round" fill="none" />

        {/* Expressive Violet-Blue Anime Eyes */}
        {isHappy ? (
          <g stroke="#1E1B4B" strokeWidth="3.4" strokeLinecap="round" fill="none">
            <path d="M84 108 Q96 97 107 108" />
            <path d="M133 108 Q144 97 156 108" />
          </g>
        ) : isSleeping || isBlinking ? (
          <g stroke="#0F172A" strokeWidth="3" strokeLinecap="round" fill="none">
            <path d="M84 109 Q95 114 107 109" />
            <path d="M133 109 Q145 114 156 109" />
          </g>
        ) : (
          <g>
            {[84, 134].map((xBase, idx) => (
              <g key={xBase}>
                {/* Sharp Male Eye Contour */}
                <path
                  d={`M${xBase} 105 Q${xBase + 11} ${state === "SURPRISED" ? 93 : 97} ${xBase + 22} 105 Q${xBase + 11} 116 ${xBase} 105 Z`}
                  fill="#FFFFFF"
                />
                {/* Iris */}
                <ellipse
                  cx={xBase + 11 + eyeOffsetX * 0.55}
                  cy={106 + eyeOffsetY * 0.45}
                  rx={state === "SURPRISED" ? 5.6 : 7.0}
                  ry={state === "SURPRISED" ? 6.2 : 7.6}
                  fill="url(#echo-eye-grad)"
                />
                {/* Pupil */}
                <circle
                  cx={xBase + 11 + eyeOffsetX * 0.72}
                  cy={106 + eyeOffsetY * 0.62}
                  r="3.2"
                  fill="#090D1D"
                />
                {/* Crisp Anime Catchlights */}
                <circle
                  cx={xBase + 8.5 + eyeOffsetX * 0.4}
                  cy={102.5 + eyeOffsetY * 0.4}
                  r="2.0"
                  fill="#FFFFFF"
                />
                <circle
                  cx={xBase + 14 + eyeOffsetX * 0.4}
                  cy={109.5 + eyeOffsetY * 0.4}
                  r="1.1"
                  fill={electricBlue}
                />
                {/* Upper Dark Eyelash Line */}
                <path
                  d={`M${xBase - 2} 103 Q${xBase + 11} ${state === "SURPRISED" ? 91 : 95} ${xBase + 24} 103`}
                  stroke="#090D1A"
                  strokeWidth="3.2"
                  strokeLinecap="round"
                  fill="none"
                />
                {/* Brows responding to Serene / Serious / Sad / Curious */}
                <path
                  d={
                    idx === 0
                      ? isSerious
                        ? "M81 91 L107 96"
                        : state === "SAD" || state === "CONFUSED"
                        ? "M81 96 L106 89"
                        : "M81 92 Q95 88 107 92"
                      : isSerious
                      ? "M133 96 L159 91"
                      : state === "SAD" || state === "CONFUSED"
                      ? "M134 89 L159 96"
                      : "M133 92 Q145 88 159 92"
                  }
                  stroke="#0F172A"
                  strokeWidth="2.4"
                  strokeLinecap="round"
                  fill="none"
                />
              </g>
            ))}
          </g>
        )}

        {/* Mouth & Lip Sync */}
        {mouthOpen > 0.05 ? (
          <ellipse
            cx="120"
            cy="135"
            rx={6.5 + mouthOpen * 3.5}
            ry={2.2 + mouthOpen * 6.5}
            fill="#881337"
            stroke="#4C0519"
            strokeWidth="1.2"
          />
        ) : isHappy ? (
          <path d="M110 132 Q120 140 130 132" fill="none" stroke="#9F3B4D" strokeWidth="2.2" strokeLinecap="round" />
        ) : state === "SAD" ? (
          <path d="M112 137 Q120 132 128 137" fill="none" stroke="#884B55" strokeWidth="2" strokeLinecap="round" />
        ) : isSerious || state === "CONFUSED" ? (
          <line x1="112" y1="135" x2="127" y2="134" stroke="#884B55" strokeWidth="2" strokeLinecap="round" />
        ) : (
          <path d="M111 134 Q120 138 129 133" fill="none" stroke="#9F4E5B" strokeWidth="2" strokeLinecap="round" />
        )}

        {/* Iconic Tousled Dark Navy Layered Anime Hair Fringe & Spikes */}
        <path
          d="M57 96 C54 62, 76 32, 120 30 C164 32, 186 62, 183 96 C177 78, 168 65, 158 58 L151 89 L142 63 L127 98 L120 69 L106 100 L97 65 L82 91 L76 62 C69 72, 62 84, 57 96 Z"
          fill="url(#echo-hair-grad)"
        />
        {/* Sweeping Side Hair Locks Framing Face */}
        <path d="M62 82 C57 104, 62 128, 72 142 C69 124, 71 102, 75 88 Z" fill="#0B0F1D" />
        <path d="M178 82 C183 104, 178 128, 168 142 C171 124, 169 102, 165 88 Z" fill="#0B0F1D" />
        {/* Messy Top Ahoge / Crown Tuft with Blue-Violet Rim Sheen */}
        <path
          d="M95 36 Q104 20 118 28 Q132 16 144 33"
          fill="none"
          stroke={cyberAccent}
          strokeWidth="2.4"
          strokeLinecap="round"
          opacity="0.7"
        />

        {/* Expression Annotations */}
        {state === "CURIOUS" || state === "CONFUSED" ? (
          <motion.text
            x="176"
            y="62"
            fill={electricBlue}
            fontSize="20"
            fontWeight="800"
            animate={{ rotate: [-6, 8, -6] }}
            transition={{ duration: 1.6, repeat: Infinity }}
          >
            ?
          </motion.text>
        ) : null}
        {state === "SURPRISED" && (
          <text x="178" y="64" fill={electricBlue} fontSize="22" fontWeight="800">
            !
          </text>
        )}
        {isSleeping && (
          <motion.text
            x="174"
            y="62"
            fill="#94A3B8"
            fontSize="15"
            fontWeight="700"
            animate={{ y: [62, 50, 62], opacity: [0.35, 0.9, 0.35] }}
            transition={{ duration: 2.5, repeat: Infinity }}
          >
            zZz
          </motion.text>
        )}
        {state === "ERROR" && (
          <circle cx="176" cy="56" r="7" fill="#F43F5E" />
        )}
      </motion.svg>
    </div>
  );
}
