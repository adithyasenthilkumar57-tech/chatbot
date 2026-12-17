"use client";

import React, { useEffect, useState } from "react";
import {
  Mic,
  MicOff,
  Radio,
  ShieldAlert,
  Square,
  Volume2,
  VolumeX,
} from "lucide-react";
import { useEcho } from "@/hooks/EchoProvider";
import { useVoicePipeline } from "@/hooks/useVoicePipeline";
import { echoApi } from "@/services/api";
import { EchoLogo } from "@/components/brand/EchoLogo";
import { CharacterRenderer } from "@/components/character/CharacterRenderer";
import { Badge, Button, Card } from "@/components/ui/primitives";

export default function VoicePage() {
  const {
    settings,
    activeCharacter,
    activePreference,
    animationState,
    speakingAmplitude,
    setAnimationState,
    refreshAll,
  } = useEcho();

  const [voices, setVoices] = useState<Array<{ id: string; label: string; recommended_for: string }>>([]);
  const [transcriptLog, setTranscriptLog] = useState<Array<{ who: string; text: string }>>([]);
  const [controlError, setControlError] = useState<string | null>(null);
  const [speedDraft, setSpeedDraft] = useState<number | null>(null);

  const handleSpokenQuery = async (text: string) => {
    setControlError(null);
    setTranscriptLog((prev) => [...prev, { who: "You", text }]);
    try {
      const conv = await echoApi.createConversation({
        title: `Voice: ${text.slice(0, 50)}`,
        surface: "voice",
      });
      let reply = "";
      await echoApi.streamMessage(
        conv.id,
        { content: text, surface: "voice" },
        {
          onState: (st) => setAnimationState(st),
          onToken: (tok) => {
            reply += tok;
          },
          onDone: () => {
            if (reply) {
              setTranscriptLog((prev) => [...prev, { who: "ECHO", text: reply }]);
              voice.speakText(reply);
            }
          },
          onError: (err) => {
            setControlError(err.message || "AI provider unavailable for voice turn.");
            setTranscriptLog((prev) => [...prev, { who: "System", text: err.message }]);
          },
        }
      );
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Unable to process voice turn.";
      setControlError(msg);
      setTranscriptLog((prev) => [
        ...prev,
        { who: "System", text: msg },
      ]);
    }
  };

  const voice = useVoicePipeline({
    onUserTranscript: handleSpokenQuery,
    onAssistantTranscript: (text) =>
      setTranscriptLog((prev) => [...prev, { who: "ECHO (Live)", text }]),
  });

  useEffect(() => {
    echoApi.listVoices().then((r) => setVoices(r.voices)).catch(() => {});
  }, []);

  const toggleMicPermission = async () => {
    setControlError(null);
    try {
      const next = !settings?.mic_permission_granted;
      await echoApi.updatePermission("mic", next);
      await refreshAll();
    } catch (err) {
      setControlError(err instanceof Error ? err.message : "Could not update microphone permission.");
    }
  };

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <EchoLogo variant="mark" size={38} state={animationState} priority />
          <div>
            <h1 className="text-2xl font-semibold tracking-tight">Voice-First Studio</h1>
            <p className="text-sm text-[var(--echo-fg-muted)]">
              Speak naturally with real-time lip-synchronization, interruption handling, and Gemini Live / TTS pipelines.
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <Badge tone={settings?.mic_permission_granted ? "success" : "warning"}>
            Mic Permission: {settings?.mic_permission_granted ? "Granted" : "Off"}
          </Badge>
          <Badge tone={voice.liveConnected ? "accent" : "default"}>
            {voice.liveConnected ? "Gemini Live WS" : "Standard Speech Pipeline"}
          </Badge>
        </div>
      </div>

      {!settings?.mic_permission_granted && (
        <Card className="flex flex-wrap items-center justify-between gap-3 border-[var(--echo-warning)]/30 bg-amber-500/10 p-4">
          <div className="flex items-center gap-3 text-sm">
            <ShieldAlert className="h-5 w-5 text-[var(--echo-warning)]" />
            <span>
              ECHO never activates your microphone without explicit permission. Grant microphone access to talk.
            </span>
          </div>
          <Button size="sm" variant="accent" onClick={toggleMicPermission}>
            Grant Microphone Permission
          </Button>
        </Card>
      )}

      <div className="grid gap-6 lg:grid-cols-[1.1fr_0.9fr]">
        <div className="flex flex-col items-center justify-center rounded-lg border border-[var(--echo-border)] bg-[var(--echo-bg-surface)] p-6 sm:p-8 text-center space-y-6">
          <CharacterRenderer
            character={activeCharacter}
            preference={activePreference}
            state={animationState}
            speakingAmplitude={speakingAmplitude}
            size={210}
          />

          {/* Audio Amplitude Bars */}
          <div className="flex h-8 items-center justify-center gap-1.5">
            {Array.from({ length: 12 }).map((_, i) => {
              const height = voice.isSpeaking
                ? 8 + Math.round(speakingAmplitude * 24 * Math.abs(Math.sin(i + 1)))
                : voice.isListening
                ? 14
                : 6;
              return (
                <span
                  key={i}
                  className="w-1.5 rounded-sm bg-[var(--echo-accent)] transition-all duration-100"
                  style={{ height }}
                />
              );
            })}
          </div>

          <p className="text-xs text-[var(--echo-fg-muted)]">{voice.statusMessage}</p>

          <div className="flex flex-wrap items-center justify-center gap-2.5">
            <Button
              size="lg"
              variant={voice.isListening ? "danger" : "accent"}
              onClick={() => (voice.isListening ? voice.stopListening() : voice.startListening())}
            >
              {voice.isListening ? (
                <>
                  <MicOff className="h-4 w-4" /> Stop Listening
                </>
              ) : (
                <>
                  <Mic className="h-4 w-4" /> Start Talking
                </>
              )}
            </Button>

            {voice.isSpeaking && (
              <Button size="lg" variant="danger" onClick={voice.interruptSpeech}>
                <Square className="h-4 w-4" /> Interrupt ECHO
              </Button>
            )}

            <Button
              size="lg"
              variant="secondary"
              onClick={() => voice.setIsMuted(!voice.isMuted)}
            >
              {voice.isMuted ? (
                <>
                  <VolumeX className="h-4 w-4" /> Unmute
                </>
              ) : (
                <>
                  <Volume2 className="h-4 w-4" /> Mute Output
                </>
              )}
            </Button>

            <Button
              size="lg"
              variant="outline"
              onClick={() =>
                voice.liveConnected ? voice.disconnectLiveSession() : voice.connectLiveSession()
              }
            >
              <Radio className="h-4 w-4 text-[var(--echo-accent)]" />
              {voice.liveConnected ? "Disconnect Live" : "Connect Gemini Live"}
            </Button>
          </div>

          {(voice.errorMessage || controlError) && (
            <p className="text-xs text-[var(--echo-danger)]">{controlError || voice.errorMessage}</p>
          )}
        </div>

        <div className="space-y-6">
          <Card className="p-5 space-y-4">
            <h2 className="text-sm font-semibold">Voice Controls</h2>

            <div className="space-y-2">
              <label className="text-xs text-[var(--echo-fg-muted)]">Voice Profile</label>
              <select
                value={activePreference?.voice_name || "Fenrir"}
                onChange={async (e) => {
                  setControlError(null);
                  try {
                    await echoApi.updateCharacterPref({ voice_name: e.target.value });
                    await refreshAll();
                  } catch (err) {
                    setControlError(err instanceof Error ? err.message : "Could not change voice.");
                  }
                }}
                className="h-9 w-full rounded-md border border-[var(--echo-border)] bg-[var(--echo-bg-elevated)] px-3 text-sm"
              >
                {voices.map((v) => (
                  <option key={v.id} value={v.id}>
                    {v.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="space-y-1.5">
              <div className="flex justify-between text-xs">
                <span className="text-[var(--echo-fg-muted)]">Speaking Speed</span>
                <span className="font-mono">{speedDraft ?? activePreference?.speaking_speed ?? 1.0}x</span>
              </div>
              <input
                type="range"
                min={0.6}
                max={1.6}
                step={0.05}
                value={speedDraft ?? activePreference?.speaking_speed ?? 1.0}
                onChange={(e) => setSpeedDraft(parseFloat(e.target.value))}
                onMouseUp={async () => {
                  if (speedDraft === null) return;
                  const next = speedDraft;
                  setSpeedDraft(null);
                  try {
                    await echoApi.updateCharacterPref({ speaking_speed: next });
                    await refreshAll();
                  } catch (err) {
                    setControlError(err instanceof Error ? err.message : "Could not update speaking speed.");
                  }
                }}
                onTouchEnd={async () => {
                  if (speedDraft === null) return;
                  const next = speedDraft;
                  setSpeedDraft(null);
                  try {
                    await echoApi.updateCharacterPref({ speaking_speed: next });
                    await refreshAll();
                  } catch (err) {
                    setControlError(err instanceof Error ? err.message : "Could not update speaking speed.");
                  }
                }}
                className="w-full accent-[var(--echo-accent)] cursor-pointer"
              />
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div className="space-y-1.5">
                <label className="text-xs text-[var(--echo-fg-muted)]">Language</label>
                <select
                  value={activePreference?.language || "en-US"}
                  onChange={async (e) => {
                    setControlError(null);
                    try {
                      await echoApi.updateCharacterPref({ language: e.target.value });
                      await refreshAll();
                    } catch (err) {
                      setControlError(err instanceof Error ? err.message : "Could not update language.");
                    }
                  }}
                  className="h-9 w-full rounded-md border border-[var(--echo-border)] bg-[var(--echo-bg-elevated)] px-3 text-xs"
                >
                  <option value="en-US">English (US)</option>
                  <option value="en-GB">English (UK)</option>
                  <option value="ja-JP">Japanese</option>
                  <option value="es-ES">Spanish</option>
                  <option value="fr-FR">French</option>
                </select>
              </div>
              <div className="space-y-1.5">
                <label className="text-xs text-[var(--echo-fg-muted)]">Wake Word (Opt-In)</label>
                <Button
                  variant={settings?.voice_wake_word_enabled ? "primary" : "secondary"}
                  className="w-full"
                  onClick={async () => {
                    setControlError(null);
                    try {
                      await echoApi.updateSettings({
                        voice_wake_word_enabled: !settings?.voice_wake_word_enabled,
                      });
                      await refreshAll();
                    } catch (err) {
                      setControlError(err instanceof Error ? err.message : "Could not update wake word setting.");
                    }
                  }}
                >
                  {settings?.voice_wake_word_enabled ? "Enabled" : "Disabled (Default)"}
                </Button>
              </div>
            </div>
          </Card>

          <Card className="p-5 space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold">Live Transcript</h2>
              <Button
                size="sm"
                variant="ghost"
                onClick={() => voice.speakText("Hello! I am ECHO, ready whenever you want to collaborate.")}
              >
                Test Voice
              </Button>
            </div>
            <div className="max-h-56 space-y-2 overflow-y-auto text-xs">
              {transcriptLog.length === 0 ? (
                <p className="text-[var(--echo-fg-muted)]">
                  Press &quot;Start Talking&quot; or &quot;Test Voice&quot; to preview lip-sync and voice turns.
                </p>
              ) : (
                transcriptLog.map((t, i) => (
                  <div key={i} className="rounded-md border border-[var(--echo-border)] bg-[var(--echo-bg-subtle)] px-3 py-2">
                    <span className="font-semibold text-[var(--echo-accent)]">{t.who}: </span>
                    <span>{t.text}</span>
                  </div>
                ))
              )}
            </div>
          </Card>
        </div>
      </div>
    </div>
  );
}
