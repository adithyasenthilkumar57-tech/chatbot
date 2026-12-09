"use client";

import React from "react";
import { AnimationState } from "@/services/api";
import { ThreeCharacterRig } from "./ThreeCharacterRig";

export interface ThreeCharacterProps {
  slug?: string;
  modelUrl: string;
  state: AnimationState;
  speakingAmplitude: number;
  intensityScale: number;
  palette?: Record<string, string>;
  appearanceConfig?: Record<string, unknown>;
  size?: number;
  fallback: React.ReactNode;
}

export function ThreeCharacterStub(props: ThreeCharacterProps) {
  return (
    <ThreeCharacterRig
      slug={props.slug || "echo"}
      modelUrl={props.modelUrl}
      state={props.state}
      speakingAmplitude={props.speakingAmplitude}
      intensityScale={props.intensityScale}
      palette={props.palette}
      appearanceConfig={props.appearanceConfig}
      size={props.size}
      fallback={props.fallback}
    />
  );
}
