"use client";

import React from "react";
import { AnimationState } from "@/services/api";

/**
 * Extension boundary for future 3D character rendering using Three.js / React Three Fiber.
 * Implements the identical state + lip-sync contract as RiveCharacterAdapter and VectorCharacterRig
 * so 3D GLTF/VRM avatars can be dropped into assets/characters/manifest.json without modifying AI logic.
 */
export interface ThreeCharacterProps {
  modelUrl: string;
  state: AnimationState;
  speakingAmplitude: number;
  intensityScale: number;
  fallback: React.ReactNode;
}

export function ThreeCharacterStub({ fallback }: ThreeCharacterProps) {
  // Future implementation mounts @react-three/fiber <Canvas> and drives morphTargets from speakingAmplitude.
  return <>{fallback}</>;
}
