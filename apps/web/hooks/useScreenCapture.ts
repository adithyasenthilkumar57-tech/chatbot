"use client";

import { useCallback, useState } from "react";
import { echoApi } from "@/services/api";
import { useEcho } from "./EchoProvider";

export function useScreenCapture() {
  const { settings, setScreenCaptureActive, setAnimationState } = useEcho();
  const [analyzing, setAnalyzing] = useState(false);
  const [lastExplanation, setLastExplanation] = useState<string | null>(null);
  const [lastPreviewUrl, setLastPreviewUrl] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const captureAndAnalyze = useCallback(
    async (
      prompt = "Explain what I am looking at, highlight key details, and suggest helpful next actions.",
      conversationId?: string | null,
      method: "browser" | "desktop" = "browser"
    ) => {
      setError(null);
      if (!settings?.screen_permission_granted) {
        setError(
          "Screen Understanding permission is currently OFF. Enable it explicitly in Permissions or Settings first."
        );
        setAnimationState("NOTIFICATION");
        return null;
      }

      setAnalyzing(true);
      setScreenCaptureActive(true);
      setAnimationState("WORKING");

      try {
        let imageBase64 = "";
        let source = "browser_display_media";

        if (method === "desktop") {
          const cap = await echoApi.captureLocalScreen();
          imageBase64 = cap.image_base64;
          source = "desktop_local_capture";
        } else {
          const stream = await navigator.mediaDevices.getDisplayMedia({
            video: { width: { ideal: 1600 }, height: { ideal: 900 } },
            audio: false,
          });
          const track = stream.getVideoTracks()[0];
          const video = document.createElement("video");
          video.muted = true;
          video.playsInline = true;
          video.srcObject = stream;
          try {
            await video.play();
            if (video.videoWidth === 0) {
              await new Promise<void>((resolve) => {
                const timer = setTimeout(resolve, 600);
                video.onloadeddata = () => {
                  clearTimeout(timer);
                  resolve();
                };
              });
            }

            const canvas = document.createElement("canvas");
            canvas.width = video.videoWidth || 1280;
            canvas.height = video.videoHeight || 720;
            const ctx = canvas.getContext("2d");
            ctx?.drawImage(video, 0, 0, canvas.width, canvas.height);

            const dataUrl = canvas.toDataURL("image/png");
            setLastPreviewUrl(dataUrl);
            imageBase64 = dataUrl.split(",")[1] || "";
          } finally {
            track?.stop();
            stream.getTracks().forEach((t) => t.stop());
            video.srcObject = null;
          }
        }

        if (method === "desktop" && imageBase64) {
          setLastPreviewUrl(`data:image/png;base64,${imageBase64}`);
        }

        const analysis = await echoApi.analyzeScreen({
          image_base64: imageBase64,
          mime_type: "image/png",
          prompt,
          conversation_id: conversationId,
          capture_source: source,
        });
        setLastExplanation(analysis.explanation);
        setAnimationState(analysis.animation_state || "SPEAKING");
        return analysis;
      } catch (err) {
        const msg = err instanceof Error ? err.message : "Screen capture canceled or failed.";
        setError(msg);
        setAnimationState("IDLE");
        return null;
      } finally {
        setAnalyzing(false);
        setScreenCaptureActive(false);
      }
    },
    [setAnimationState, setScreenCaptureActive, settings]
  );

  return {
    analyzing,
    lastExplanation,
    lastPreviewUrl,
    error,
    captureAndAnalyze,
  };
}
