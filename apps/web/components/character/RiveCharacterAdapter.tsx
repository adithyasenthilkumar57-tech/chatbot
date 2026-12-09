"use client";

import React, { useEffect, useState } from "react";
import { useRive } from "@rive-app/react-canvas";
import { AnimationState } from "@/services/api";

const STATE_INDEX_MAP: Record<string, number> = {
  IDLE: 0,
  LISTENING: 1,
  THINKING: 2,
  SPEAKING: 3,
  HAPPY: 4,
  EXCITED: 4,
  LAUGHING: 4,
  CONFUSED: 5,
  CURIOUS: 5,
  SURPRISED: 6,
  WORKING: 7,
  EXECUTING: 7,
  FOCUSED: 7,
  SERIOUS: 7,
  NOTIFICATION: 8,
  SLEEPING: 9,
  SLEEP: 9,
  SLEEPY: 9,
  SAD: 9,
  ERROR: 10,
};

export interface RiveAdapterProps {
  src: string;
  state: AnimationState;
  speakingAmplitude: number;
  intensityScale: number;
  pointerX: number;
  pointerY: number;
  fallback: React.ReactNode;
}

export function RiveCharacterAdapter({
  src,
  state,
  speakingAmplitude,
  intensityScale,
  pointerX,
  pointerY,
  fallback,
}: RiveAdapterProps) {
  const [hasError, setHasError] = useState(false);
  const [assetAvailable, setAssetAvailable] = useState<boolean | null>(null);

  useEffect(() => {
    let active = true;
    fetch(src, { method: "HEAD" })
      .then((res) => {
        if (active) setAssetAvailable(res.ok);
      })
      .catch(() => {
        if (active) setAssetAvailable(false);
      });
    return () => {
      active = false;
    };
  }, [src]);

  if (assetAvailable !== true || hasError) {
    return <>{fallback}</>;
  }

  return (
    <RiveCanvasRuntime
      src={src}
      state={state}
      speakingAmplitude={speakingAmplitude}
      intensityScale={intensityScale}
      pointerX={pointerX}
      pointerY={pointerY}
      onError={() => setHasError(true)}
    />
  );
}

function setInputVal(
  inputs: ReturnType<NonNullable<ReturnType<typeof useRive>["rive"]>["stateMachineInputs"]>,
  name: string,
  val: number
) {
  const item = inputs?.find((i) => i.name === name);
  if (item) {
    item.value = val;
  }
}

function RiveCanvasRuntime({
  src,
  state,
  speakingAmplitude,
  intensityScale,
  pointerX,
  pointerY,
  onError,
}: Omit<RiveAdapterProps, "fallback"> & { onError: () => void }) {
  const SM = "EchoCompanionSM";
  const { rive, RiveComponent } = useRive({
    src,
    stateMachines: SM,
    autoplay: true,
    onLoadError: onError,
  });

  useEffect(() => {
    if (!rive) return;
    const inputs = rive.stateMachineInputs(SM);
    setInputVal(inputs, "stateIndex", STATE_INDEX_MAP[state] ?? 0);
    setInputVal(inputs, "speakingAmplitude", speakingAmplitude);
    setInputVal(inputs, "intensity", intensityScale);
    setInputVal(inputs, "pointerX", pointerX);
    setInputVal(inputs, "pointerY", pointerY);
  }, [rive, state, speakingAmplitude, intensityScale, pointerX, pointerY]);

  return <RiveComponent className="h-full w-full" />;
}
