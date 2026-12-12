"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { echoApi, getSessionToken, getWsBaseUrl } from "@/services/api";
import { useEcho } from "./EchoProvider";

export interface VoicePipelineOptions {
  onUserTranscript?: (text: string) => void;
  onAssistantTranscript?: (text: string) => void;
}

export function useVoicePipeline(options: VoicePipelineOptions = {}) {
  const {
    settings,
    activePreference,
    setAnimationState,
    setSpeakingAmplitude,
  } = useEcho();

  const [isListening, setIsListening] = useState(false);
  const [isSpeaking, setIsSpeaking] = useState(false);
  const [isMuted, setIsMuted] = useState(false);
  const [liveConnected, setLiveConnected] = useState(false);
  const [voiceMode, setVoiceMode] = useState<"standard" | "gemini_live">("standard");
  const [statusMessage, setStatusMessage] = useState<string>("Microphone ready");
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const audioRef = useRef<HTMLAudioElement | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const recognitionRef = useRef<{ stop: () => void } | null>(null);
  const mediaStreamRef = useRef<MediaStream | null>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const lipSyncTimerRef = useRef<number | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const blobUrlRef = useRef<string | null>(null);

  const revokeAudioUrl = useCallback(() => {
    if (blobUrlRef.current) {
      URL.revokeObjectURL(blobUrlRef.current);
      blobUrlRef.current = null;
    }
  }, []);

  const stopLipSync = useCallback(() => {
    if (lipSyncTimerRef.current !== null) {
      cancelAnimationFrame(lipSyncTimerRef.current);
      lipSyncTimerRef.current = null;
    }
    setSpeakingAmplitude(0);
  }, [setSpeakingAmplitude]);

  // Interrupt ECHO cleanly mid-speech (barge-in)
  const interruptSpeech = useCallback(() => {
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      window.speechSynthesis.cancel();
    }
    if (audioRef.current) {
      audioRef.current.pause();
      audioRef.current.currentTime = 0;
      audioRef.current = null;
    }
    revokeAudioUrl();
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: "interrupt" }));
    }
    stopLipSync();
    setIsSpeaking(false);
    setAnimationState(isListening ? "LISTENING" : "IDLE");
  }, [isListening, revokeAudioUrl, setAnimationState, stopLipSync]);

  const stopListening = useCallback(() => {
    try {
      recognitionRef.current?.stop();
    } catch {
      // ignore
    }
    recognitionRef.current = null;

    if (mediaRecorderRef.current && mediaRecorderRef.current.state !== "inactive") {
      mediaRecorderRef.current.stop();
    }
    mediaRecorderRef.current = null;

    if (mediaStreamRef.current) {
      mediaStreamRef.current.getTracks().forEach((t) => t.stop());
      mediaStreamRef.current = null;
    }
    setIsListening(false);
    setAnimationState(isSpeaking ? "SPEAKING" : "IDLE");
    setStatusMessage("Microphone idle");
  }, [isSpeaking, setAnimationState]);

  // Speak via Gemini TTS with seamless browser Web Speech fallback + synchronized lip-sync
  const speakText = useCallback(
    async (text: string) => {
      if (isMuted || !text.trim()) return;
      interruptSpeech();
      setIsSpeaking(true);
      setAnimationState("SPEAKING");

      const speed = activePreference?.speaking_speed || settings?.voice_speed || 1.0;
      const voiceName = activePreference?.voice_name || "Aoede";
      const language = activePreference?.language || settings?.voice_language || "en-US";

      try {
        const res = await echoApi.synthesizeSpeech({
          text,
          voice_name: voiceName,
          speed,
          language,
        });

        if (res.mode === "gemini_tts" && res.audio_base64) {
          const byteChars = atob(res.audio_base64);
          const bytes = new Uint8Array(byteChars.length);
          for (let i = 0; i < byteChars.length; i++) {
            bytes[i] = byteChars.charCodeAt(i);
          }
          const blob = new Blob([bytes], { type: res.mime_type || "audio/wav" });
          const url = URL.createObjectURL(blob);
          blobUrlRef.current = url;
          const audio = new Audio(url);
          audio.playbackRate = speed;
          audioRef.current = audio;

          // Attach Web Audio AnalyserNode for genuine waveform-driven lip-sync
          try {
            const Ctx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
            const ctx = audioCtxRef.current || new Ctx();
            audioCtxRef.current = ctx;
            if (ctx.state === "suspended") {
              await ctx.resume().catch(() => {});
            }
            const src = ctx.createMediaElementSource(audio);
            const analyser = ctx.createAnalyser();
            analyser.fftSize = 64;
            src.connect(analyser);
            analyser.connect(ctx.destination);
            const buf = new Uint8Array(analyser.frequencyBinCount);

            const tick = () => {
              if (!audioRef.current || audioRef.current.paused) return;
              analyser.getByteFrequencyData(buf);
              const avg = buf.reduce((a, b) => a + b, 0) / buf.length;
              setSpeakingAmplitude(Math.min(1, avg / 95));
              lipSyncTimerRef.current = requestAnimationFrame(tick);
            };
            lipSyncTimerRef.current = requestAnimationFrame(tick);
          } catch {
            let t = 0;
            const tick = () => {
              t += 0.18;
              setSpeakingAmplitude(0.35 + Math.abs(Math.sin(t)) * 0.55);
              lipSyncTimerRef.current = requestAnimationFrame(tick);
            };
            lipSyncTimerRef.current = requestAnimationFrame(tick);
          }

          audio.onended = () => {
            revokeAudioUrl();
            audioRef.current = null;
            stopLipSync();
            setIsSpeaking(false);
            setAnimationState("IDLE");
          };
          audio.onerror = () => {
            revokeAudioUrl();
            audioRef.current = null;
            stopLipSync();
            setIsSpeaking(false);
            setAnimationState("IDLE");
          };
          try {
            await audio.play();
            return;
          } catch {
            stopLipSync();
            revokeAudioUrl();
            audioRef.current = null;
          }
        }
      } catch {
        // gracefully fall through to Web Speech API
      }

      // Browser SpeechSynthesis fallback
      if (typeof window !== "undefined" && "speechSynthesis" in window) {
        const utter = new SpeechSynthesisUtterance(text);
        utter.rate = speed;
        utter.lang = language;
        let phase = 0;
        const pump = () => {
          phase += 0.24;
          setSpeakingAmplitude(0.25 + Math.abs(Math.sin(phase) * Math.cos(phase * 0.6)) * 0.72);
          lipSyncTimerRef.current = requestAnimationFrame(pump);
        };
        utter.onstart = () => {
          lipSyncTimerRef.current = requestAnimationFrame(pump);
        };
        utter.onend = () => {
          stopLipSync();
          setIsSpeaking(false);
          setAnimationState("IDLE");
        };
        utter.onerror = () => {
          stopLipSync();
          setIsSpeaking(false);
          setAnimationState("IDLE");
        };
        window.speechSynthesis.speak(utter);
      } else {
        setIsSpeaking(false);
        setAnimationState("IDLE");
      }
    },
    [
      activePreference,
      interruptSpeech,
      isMuted,
      revokeAudioUrl,
      setAnimationState,
      setSpeakingAmplitude,
      settings,
      stopLipSync,
    ]
  );

  // Start listening (requires explicit microphone permission!)
  const startListening = useCallback(async () => {
    setErrorMessage(null);
    if (!settings?.mic_permission_granted) {
      setErrorMessage(
        "Microphone permission is disabled in Settings -> Permissions. Enable microphone access to talk with ECHO."
      );
      setAnimationState("NOTIFICATION");
      return;
    }

    // Barge-in automatically if ECHO is currently speaking
    if (isSpeaking) {
      interruptSpeech();
    }

    const SpeechRecCtor =
      typeof window !== "undefined"
        ? (
            window as unknown as {
              SpeechRecognition?: new () => {
                lang: string;
                interimResults: boolean;
                continuous: boolean;
                onresult: ((ev: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null;
                onerror: ((ev: { error: string }) => void) | null;
                onend: (() => void) | null;
                start: () => void;
                stop: () => void;
              };
              webkitSpeechRecognition?: new () => {
                lang: string;
                interimResults: boolean;
                continuous: boolean;
                onresult: ((ev: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null;
                onerror: ((ev: { error: string }) => void) | null;
                onend: (() => void) | null;
                start: () => void;
                stop: () => void;
              };
            }
          ).SpeechRecognition ||
          (
            window as unknown as {
              webkitSpeechRecognition?: new () => {
                lang: string;
                interimResults: boolean;
                continuous: boolean;
                onresult: ((ev: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null;
                onerror: ((ev: { error: string }) => void) | null;
                onend: (() => void) | null;
                start: () => void;
                stop: () => void;
              };
            }
          ).webkitSpeechRecognition
        : undefined;

    if (SpeechRecCtor) {
      try {
        const rec = new SpeechRecCtor();
        rec.lang = activePreference?.language || settings?.voice_language || "en-US";
        rec.interimResults = false;
        rec.continuous = false;
        rec.onresult = (event) => {
          const last = event.results[event.results.length - 1];
          const transcript = last?.[0]?.transcript?.trim();
          if (transcript) {
            options.onUserTranscript?.(transcript);
          }
        };
        rec.onerror = (ev) => {
          setErrorMessage(`Speech recognition issue: ${ev.error}`);
          setIsListening(false);
          setAnimationState("IDLE");
        };
        rec.onend = () => {
          setIsListening(false);
          setAnimationState(isSpeaking ? "SPEAKING" : "IDLE");
          setStatusMessage("Microphone idle");
        };
        recognitionRef.current = rec;
        rec.start();
        setIsListening(true);
        setAnimationState("LISTENING");
        setStatusMessage("Listening for your voice...");
        return;
      } catch (err) {
        setErrorMessage(err instanceof Error ? err.message : "Could not start speech recognition");
      }
    }

    // Fallback: record audio clip via MediaRecorder and transcribe with Gemini STT
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      mediaStreamRef.current = stream;
      const chunks: BlobPart[] = [];
      const recorder = new MediaRecorder(stream);
      recorder.ondataavailable = (e) => {
        if (e.data.size > 0) chunks.push(e.data);
      };
      recorder.onstop = async () => {
        const blob = new Blob(chunks, { type: "audio/webm" });
        setAnimationState("THINKING");
        setStatusMessage("Transcribing speech...");
        try {
          const res = await echoApi.transcribeAudio(
            blob,
            activePreference?.language || "en-US"
          );
          if (res.text) {
            options.onUserTranscript?.(res.text);
          } else if (res.error) {
            setErrorMessage(res.error);
          }
          setStatusMessage("Microphone ready");
        } catch (err) {
          setErrorMessage(err instanceof Error ? err.message : "Speech transcription failed.");
          setStatusMessage("Transcription failed");
        } finally {
          mediaStreamRef.current?.getTracks().forEach((t) => t.stop());
          mediaStreamRef.current = null;
          setAnimationState("IDLE");
        }
      };
      mediaRecorderRef.current = recorder;
      recorder.start();
      setIsListening(true);
      setAnimationState("LISTENING");
      setStatusMessage("Recording audio (click Stop when finished)...");
    } catch {
      setErrorMessage("Microphone access was denied by the browser/OS.");
      setAnimationState("ERROR");
    }
  }, [
    activePreference,
    interruptSpeech,
    isSpeaking,
    options,
    setAnimationState,
    settings,
  ]);

  // Connect optional Gemini Live real-time WebSocket session
  const connectLiveSession = useCallback(() => {
    const token = getSessionToken();
    if (!token) {
      setErrorMessage("Sign in with an active token to open Gemini Live voice.");
      return;
    }
    if (!settings?.mic_permission_granted) {
      setErrorMessage("Enable Microphone Permission before starting Gemini Live voice.");
      return;
    }
    if (wsRef.current) {
      try {
        wsRef.current.close();
      } catch {
        // ignore
      }
      wsRef.current = null;
    }

    const ws = new WebSocket(`${getWsBaseUrl()}/api/v1/voice/ws/live?token=${encodeURIComponent(token)}`);
    wsRef.current = ws;

    ws.onmessage = (event) => {
      try {
        const msg = JSON.parse(event.data);
        if (msg.type === "status") {
          if (msg.status === "connected") {
            setLiveConnected(true);
            setVoiceMode("gemini_live");
            setStatusMessage(`Gemini Live connected (${msg.model})`);
          } else if (msg.status === "fallback_required") {
            setLiveConnected(false);
            setVoiceMode("standard");
            setStatusMessage(msg.reason || "Using standard speech pipeline");
          }
        } else if (msg.type === "transcript" && msg.text) {
          options.onAssistantTranscript?.(msg.text);
        } else if (msg.type === "state" && msg.animation_state) {
          setAnimationState(msg.animation_state);
        } else if (msg.type === "turn_complete") {
          setIsSpeaking(false);
          setAnimationState("IDLE");
        } else if (msg.type === "interrupted") {
          stopLipSync();
          setIsSpeaking(false);
        }
      } catch {
        // ignore malformed frame
      }
    };
    ws.onerror = () => {
      setLiveConnected(false);
      setVoiceMode("standard");
      setErrorMessage("Live WebSocket connection error. Switched back to standard speech pipeline.");
    };
    ws.onclose = () => {
      setLiveConnected(false);
    };
  }, [options, setAnimationState, settings, stopLipSync]);

  const disconnectLiveSession = useCallback(() => {
    if (wsRef.current) {
      try {
        if (wsRef.current.readyState === WebSocket.OPEN) {
          wsRef.current.send(JSON.stringify({ type: "close" }));
        }
        wsRef.current.close();
      } catch {
        // ignore
      }
      wsRef.current = null;
    }
    setLiveConnected(false);
    setVoiceMode("standard");
  }, []);

  useEffect(() => {
    return () => {
      try {
        recognitionRef.current?.stop();
      } catch {
        // ignore
      }
      if (mediaRecorderRef.current && mediaRecorderRef.current.state !== "inactive") {
        try {
          mediaRecorderRef.current.stop();
        } catch {
          // ignore
        }
      }
      mediaStreamRef.current?.getTracks().forEach((t) => t.stop());
      mediaStreamRef.current = null;
      if (typeof window !== "undefined" && "speechSynthesis" in window) {
        window.speechSynthesis.cancel();
      }
      if (audioRef.current) {
        audioRef.current.pause();
        audioRef.current = null;
      }
      revokeAudioUrl();
      if (audioCtxRef.current && audioCtxRef.current.state !== "closed") {
        audioCtxRef.current.close().catch(() => {});
      }
      stopLipSync();
      disconnectLiveSession();
    };
  }, [disconnectLiveSession, revokeAudioUrl, stopLipSync]);

  return {
    isListening,
    isSpeaking,
    isMuted,
    setIsMuted,
    liveConnected,
    voiceMode,
    statusMessage,
    errorMessage,
    startListening,
    stopListening,
    speakText,
    interruptSpeech,
    connectLiveSession,
    disconnectLiveSession,
  };
}
