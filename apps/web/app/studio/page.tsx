"use client";

import React, { useEffect, useState } from "react";
import { Check, Info, Mic, Save, Sparkles, Volume2 } from "lucide-react";
import { useEcho } from "@/hooks/EchoProvider";
import { useVoicePipeline } from "@/hooks/useVoicePipeline";
import {
  AnimationState,
  CharacterModel,
  CharacterPreference,
  echoApi,
} from "@/services/api";
import { CharacterRenderer } from "@/components/character/CharacterRenderer";
import { Badge, Button, Card, Input, Textarea } from "@/components/ui/primitives";

const ALL_STATES: AnimationState[] = [
  "IDLE",
  "LISTENING",
  "THINKING",
  "SPEAKING",
  "EXECUTING",
  "HAPPY",
  "EXCITED",
  "CURIOUS",
  "CONFUSED",
  "SURPRISED",
  "SERIOUS",
  "FOCUSED",
  "SAD",
  "LAUGHING",
  "NOTIFICATION",
  "SLEEPING",
  "ERROR",
];

export default function CharacterStudioPage() {
  const {
    characters,
    activeCharacter,
    activePreference,
    animationState,
    speakingAmplitude,
    setAnimationState,
    refreshAll,
  } = useEcho();

  return (
    <StudioInner
      key={activePreference?.id || activeCharacter?.id || "default"}
      characters={characters}
      activeCharacter={activeCharacter}
      activePreference={activePreference}
      animationState={animationState}
      speakingAmplitude={speakingAmplitude}
      setAnimationState={setAnimationState}
      refreshAll={refreshAll}
    />
  );
}

function StudioInner({
  characters,
  activeCharacter,
  activePreference,
  animationState,
  speakingAmplitude,
  setAnimationState,
  refreshAll,
}: {
  characters: CharacterModel[];
  activeCharacter: CharacterModel | null;
  activePreference: CharacterPreference | null;
  animationState: AnimationState;
  speakingAmplitude: number;
  setAnimationState: (s: AnimationState) => void;
  refreshAll: () => Promise<void>;
}) {
  const voice = useVoicePipeline();
  const [personalities, setPersonalities] = useState<
    Array<{ id: string; label: string; description: string }>
  >([]);
  const [voices, setVoices] = useState<Array<{ id: string; label: string }>>([]);

  const [customName, setCustomName] = useState(activePreference?.custom_name || "ECHO");
  const [voiceName, setVoiceName] = useState(activePreference?.voice_name || "Fenrir");
  const [speakingSpeed, setSpeakingSpeed] = useState(
    activePreference?.speaking_speed ?? 1.0
  );
  const [language, setLanguage] = useState(activePreference?.language || "en-US");
  const [personality, setPersonality] = useState<CharacterPreference["personality_preset"]>(
    activePreference?.personality_preset || "friendly"
  );
  const [customPrompt, setCustomPrompt] = useState(
    activePreference?.custom_personality_prompt || ""
  );
  const [intensity, setIntensity] = useState<CharacterPreference["animation_intensity"]>(
    activePreference?.animation_intensity || "balanced"
  );
  const [interactionStyle, setInteractionStyle] =
    useState<CharacterPreference["interaction_style"]>(
      activePreference?.interaction_style || "conversational"
    );
  const [notificationBehavior, setNotificationBehavior] =
    useState<CharacterPreference["notification_behavior"]>(
      activePreference?.notification_behavior || "gentle"
    );
  const [appearance, setAppearance] = useState<Record<string, unknown>>(
    activePreference?.appearance_config_json || {}
  );
  const [saving, setSaving] = useState(false);
  const [savedNotice, setSavedNotice] = useState(false);
  const [studioError, setStudioError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    echoApi
      .listPersonalities()
      .then((r) => {
        if (active) setPersonalities(r.presets);
      })
      .catch(() => {});
    echoApi
      .listVoices()
      .then((r) => {
        if (active) setVoices(r.voices);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, []);

  const handleSelectCharacter = async (charId: string) => {
    setStudioError(null);
    try {
      await echoApi.activateCharacter(charId);
      await refreshAll();
    } catch (err) {
      setStudioError(err instanceof Error ? err.message : "Could not activate character.");
    }
  };

  const handleSave = async () => {
    setSaving(true);
    setStudioError(null);
    try {
      await echoApi.updateCharacterPref({
        character_id: activeCharacter?.id,
        custom_name: customName,
        voice_name: voiceName,
        speaking_speed: speakingSpeed,
        language,
        personality_preset: personality,
        custom_personality_prompt: customPrompt,
        animation_intensity: intensity,
        interaction_style: interactionStyle,
        notification_behavior: notificationBehavior,
        appearance_config_json: appearance,
      });
      await refreshAll();
      setSavedNotice(true);
      setTimeout(() => setSavedNotice(false), 2500);
    } catch (err) {
      setStudioError(err instanceof Error ? err.message : "Could not save character preferences.");
    } finally {
      setSaving(false);
    }
  };

  const isDefault3D = activeCharacter?.renderer_type === "three";
  const effectiveRenderMode = String(
    appearance.renderMode || (isDefault3D ? "3d" : "2d")
  );
  const schemaFields = activeCharacter?.appearance_schema_json?.fields || {};

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">AI Identity &amp; Voice Studio</h1>
          <p className="text-sm text-[var(--echo-fg-muted)]">
            Configure ECHO&apos;s 3D/2D core visualization, state animations, voice synthesis, and personality presets.
          </p>
        </div>
        <Button variant="accent" onClick={handleSave} disabled={saving}>
          {savedNotice ? <Check className="h-4 w-4" /> : <Save className="h-4 w-4" />}
          {savedNotice ? "Configuration Saved" : saving ? "Saving..." : "Save Configuration"}
        </Button>
      </div>

      {/* Character Card Grid */}
      <div className="grid gap-4 sm:grid-cols-2">
        {characters.map((c) => {
          const isActive = c.id === activeCharacter?.id;
          return (
            <Card
              key={c.id}
              onClick={() => handleSelectCharacter(c.id)}
              className={`cursor-pointer p-4 transition-colors ${
                isActive
                  ? "border-[var(--echo-accent)] bg-[var(--echo-accent-soft)]"
                  : "hover:border-[var(--echo-border-strong)]"
              }`}
            >
              <div className="flex items-start justify-between gap-2">
                <div>
                  <h2 className="text-sm font-semibold">{c.name}</h2>
                  <p className="text-xs text-[var(--echo-fg-muted)] mt-0.5">{c.tagline}</p>
                </div>
                {isActive && <Badge tone="accent">Active</Badge>}
              </div>
              <p className="mt-2 text-xs text-[var(--echo-fg-muted)]">{c.description}</p>
              <div className="mt-3 flex flex-wrap gap-1.5">
                <Badge tone="success">Precision Core Entity</Badge>
                <Badge>{c.renderer_type}</Badge>
              </div>
            </Card>
          );
        })}

        <Card className="p-4 flex items-center gap-4">
          <div className="flex h-20 w-24 shrink-0 items-center justify-center rounded-md border border-[var(--echo-border)] bg-[var(--echo-bg)]">
            <span className="h-8 w-8 rounded-full border-2 border-[var(--echo-accent)]/70 bg-sky-500/15" />
          </div>
          <div className="space-y-1">
            <div className="text-xs font-semibold text-[var(--echo-accent)]">Acoustic Core Architecture</div>
            <p className="text-[11px] text-[var(--echo-fg-muted)] leading-relaxed">
              Faceted Three.js neural resonance sphere with orbital state telemetry and lightweight 2D SVG acoustic wave fallback.
            </p>
          </div>
        </Card>
      </div>

      {activeCharacter?.is_prototype_ip && activeCharacter.licensing_notice && (
        <Card className="flex items-start gap-3 border-[var(--echo-warning)]/30 bg-amber-500/10 p-4 text-xs">
          <Info className="mt-0.5 h-4 w-4 shrink-0 text-[var(--echo-warning)]" />
          <div className="space-y-1">
            <span className="font-semibold text-[var(--echo-fg)]">Identity Notice</span>
            <p className="text-[var(--echo-fg-muted)]">{activeCharacter.licensing_notice}</p>
          </div>
        </Card>
      )}

      <div className="grid gap-6 lg:grid-cols-[340px_1fr]">
        {/* Live Core Preview & State Tester */}
        <Card className="p-6 flex flex-col items-center space-y-5">
          <div className="flex w-full items-center justify-between gap-2 text-xs">
            <span className="font-medium text-[var(--echo-fg-muted)]">Visual Engine</span>
            <div className="inline-flex rounded-md border border-[var(--echo-border)] bg-[var(--echo-bg-subtle)] p-0.5">
              <button
                type="button"
                onClick={() => setAppearance((prev) => ({ ...prev, renderMode: "3d" }))}
                className={`rounded px-2.5 py-1 text-[11px] font-medium cursor-pointer transition-colors ${
                  effectiveRenderMode === "3d"
                    ? "bg-[var(--echo-accent)] text-[var(--echo-accent-fg)]"
                    : "text-[var(--echo-fg-muted)] hover:text-[var(--echo-fg)]"
                }`}
              >
                3D Core
              </button>
              <button
                type="button"
                onClick={() => setAppearance((prev) => ({ ...prev, renderMode: "2d" }))}
                className={`rounded px-2.5 py-1 text-[11px] font-medium cursor-pointer transition-colors ${
                  effectiveRenderMode === "2d"
                    ? "bg-[var(--echo-accent)] text-[var(--echo-accent-fg)]"
                    : "text-[var(--echo-fg-muted)] hover:text-[var(--echo-fg)]"
                }`}
              >
                2D Wave
              </button>
              <button
                type="button"
                onClick={() => setAppearance((prev) => ({ ...prev, renderMode: "minimal" }))}
                className={`rounded px-2.5 py-1 text-[11px] font-medium cursor-pointer transition-colors ${
                  effectiveRenderMode === "minimal" || effectiveRenderMode === "artwork"
                    ? "bg-[var(--echo-accent)] text-[var(--echo-accent-fg)]"
                    : "text-[var(--echo-fg-muted)] hover:text-[var(--echo-fg)]"
                }`}
              >
                Minimal
              </button>
            </div>
          </div>

          <div className="w-full rounded-lg bg-[var(--echo-bg)] py-4 flex justify-center border border-[var(--echo-border)]">
            <CharacterRenderer
              character={activeCharacter}
              preference={{
                ...(activePreference as CharacterPreference),
                custom_name: customName,
                animation_intensity: intensity,
                appearance_config_json: appearance,
              }}
              state={animationState}
              speakingAmplitude={speakingAmplitude}
              size={220}
            />
          </div>

          <div className="flex w-full gap-2">
            <Button
              size="sm"
              className="flex-1"
              onClick={() =>
                voice.speakText(
                  `Hi! I am ${customName || "Echo"}. Let's build something extraordinary today!`
                )
              }
            >
              <Volume2 className="h-3.5 w-3.5" /> Preview Speaking
            </Button>
            <Button
              size="sm"
              variant="secondary"
              className="flex-1"
              onClick={() =>
                setAnimationState(animationState === "LISTENING" ? "IDLE" : "LISTENING")
              }
            >
              <Mic className="h-3.5 w-3.5" /> Preview Listening
            </Button>
          </div>

          <div className="w-full space-y-2 border-t border-[var(--echo-border)] pt-4">
            <div className="text-xs font-semibold text-[var(--echo-fg-muted)]">
              Expression &amp; Animation State Machine ({ALL_STATES.length} States)
            </div>
            <div className="flex flex-wrap gap-1.5">
              {ALL_STATES.map((st) => (
                <button
                  key={st}
                  onClick={() => setAnimationState(st)}
                  className={`rounded px-2.5 py-1 text-[11px] font-medium transition-colors cursor-pointer ${
                    animationState === st
                      ? "bg-[var(--echo-accent)] text-[var(--echo-accent-fg)]"
                      : "bg-[var(--echo-bg-subtle)] text-[var(--echo-fg-muted)] hover:text-[var(--echo-fg)]"
                  }`}
                >
                  {st}
                </button>
              ))}
            </div>
          </div>
        </Card>

        {/* Customization Controls */}
        <Card className="p-6 space-y-5">
          <div className="grid gap-4 sm:grid-cols-2">
            {studioError && (
              <p className="sm:col-span-2 text-xs text-[var(--echo-danger)]">{studioError}</p>
            )}
            <div className="space-y-1.5">
              <label className="text-xs font-medium text-[var(--echo-fg-muted)]">Character Name</label>
              <Input
                value={customName}
                onChange={(e) => setCustomName(e.target.value)}
                placeholder="ECHO"
              />
            </div>

            <div className="space-y-1.5">
              <label className="text-xs font-medium text-[var(--echo-fg-muted)]">Voice</label>
              <select
                value={voiceName}
                onChange={(e) => setVoiceName(e.target.value)}
                className="h-10 w-full rounded-xl border border-[var(--echo-border)] bg-[var(--echo-bg-elevated)] px-3 text-sm"
              >
                {voices.map((v) => (
                  <option key={v.id} value={v.id}>
                    {v.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="space-y-1.5">
              <div className="flex justify-between text-xs font-medium text-[var(--echo-fg-muted)]">
                <span>Speaking Speed</span>
                <span className="font-mono text-[var(--echo-accent)]">{speakingSpeed}x</span>
              </div>
              <input
                type="range"
                min={0.6}
                max={1.6}
                step={0.05}
                value={speakingSpeed}
                onChange={(e) => setSpeakingSpeed(parseFloat(e.target.value))}
                className="w-full accent-[var(--echo-accent)] cursor-pointer"
              />
            </div>

            <div className="space-y-1.5">
              <label className="text-xs font-medium text-[var(--echo-fg-muted)]">Language</label>
              <select
                value={language}
                onChange={(e) => setLanguage(e.target.value)}
                className="h-10 w-full rounded-xl border border-[var(--echo-border)] bg-[var(--echo-bg-elevated)] px-3 text-sm"
              >
                <option value="en-US">English (US)</option>
                <option value="en-GB">English (UK)</option>
                <option value="ja-JP">Japanese</option>
                <option value="es-ES">Spanish</option>
                <option value="fr-FR">French</option>
              </select>
            </div>

            <div className="space-y-1.5">
              <label className="text-xs font-medium text-[var(--echo-fg-muted)]">Animation Intensity</label>
              <select
                value={intensity}
                onChange={(e) =>
                  setIntensity(e.target.value as CharacterPreference["animation_intensity"])
                }
                className="h-10 w-full rounded-xl border border-[var(--echo-border)] bg-[var(--echo-bg-elevated)] px-3 text-sm"
              >
                <option value="calm">Calm (Minimal Distraction)</option>
                <option value="balanced">Balanced</option>
                <option value="expressive">Expressive</option>
              </select>
            </div>

            <div className="space-y-1.5">
              <label className="text-xs font-medium text-[var(--echo-fg-muted)]">Interaction & Notifications</label>
              <div className="grid grid-cols-2 gap-2">
                <select
                  value={interactionStyle}
                  onChange={(e) =>
                    setInteractionStyle(e.target.value as CharacterPreference["interaction_style"])
                  }
                  className="h-10 rounded-xl border border-[var(--echo-border)] bg-[var(--echo-bg-elevated)] px-2 text-xs"
                >
                  <option value="conversational">Conversational</option>
                  <option value="concise">Concise</option>
                  <option value="proactive">Proactive</option>
                </select>
                <select
                  value={notificationBehavior}
                  onChange={(e) =>
                    setNotificationBehavior(
                      e.target.value as CharacterPreference["notification_behavior"]
                    )
                  }
                  className="h-10 rounded-xl border border-[var(--echo-border)] bg-[var(--echo-bg-elevated)] px-2 text-xs"
                >
                  <option value="gentle">Gentle Alerts</option>
                  <option value="standard">Standard</option>
                  <option value="quiet">Quiet</option>
                </select>
              </div>
            </div>
          </div>

          {/* Dynamic Appearance Controls from Manifest */}
          {Object.keys(schemaFields).length > 0 && (
            <div className="space-y-3 border-t border-[var(--echo-border)] pt-4">
              <div className="flex items-center gap-2 text-xs font-semibold">
                <Sparkles className="h-3.5 w-3.5 text-[var(--echo-accent)]" />
                <span>Appearance Customizer</span>
              </div>
              <div className="grid gap-3 sm:grid-cols-3">
                {Object.entries(schemaFields).map(([key, meta]) => (
                  <div key={key} className="space-y-1">
                    <label className="text-xs text-[var(--echo-fg-muted)]">{meta.label}</label>
                    {meta.type === "boolean" ? (
                      <Button
                        size="sm"
                        variant={appearance[key] !== false ? "primary" : "secondary"}
                        className="w-full"
                        onClick={() =>
                          setAppearance((prev) => ({ ...prev, [key]: prev[key] === false }))
                        }
                      >
                        {appearance[key] !== false ? "Shown" : "Hidden"}
                      </Button>
                    ) : (
                      <select
                        value={String(appearance[key] || meta.default || "")}
                        onChange={(e) =>
                          setAppearance((prev) => ({ ...prev, [key]: e.target.value }))
                        }
                        className="h-9 w-full rounded-xl border border-[var(--echo-border)] bg-[var(--echo-bg-elevated)] px-2.5 text-xs"
                      >
                        {(meta.options || []).map((opt) => (
                          <option key={opt} value={opt}>
                            {opt}
                          </option>
                        ))}
                      </select>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Personality Engine */}
          <div className="space-y-3 border-t border-[var(--echo-border)] pt-4">
            <label className="text-xs font-semibold">Personality Engine Preset</label>
            <div className="grid gap-2 sm:grid-cols-3">
              {personalities.map((p) => (
                <button
                  key={p.id}
                  onClick={() =>
                    setPersonality(p.id as CharacterPreference["personality_preset"])
                  }
                  className={`rounded-md border p-2.5 text-left transition-colors cursor-pointer ${
                    personality === p.id
                      ? "border-[var(--echo-accent)] bg-[var(--echo-accent-soft)]"
                      : "border-[var(--echo-border)] hover:bg-[var(--echo-bg-subtle)]"
                  }`}
                >
                  <div className="text-xs font-semibold">{p.label}</div>
                  <div className="line-clamp-2 text-[10px] text-[var(--echo-fg-muted)] mt-0.5">
                    {p.description}
                  </div>
                </button>
              ))}
            </div>

            <div className="space-y-1.5">
              <label className="text-xs text-[var(--echo-fg-muted)]">
                Custom Personality Instructions (cannot bypass security policies)
              </label>
              <Textarea
                rows={3}
                value={customPrompt}
                onChange={(e) => setCustomPrompt(e.target.value)}
                placeholder="Optional style guidance, e.g. 'Keep morning briefings energetic and concise.'"
              />
            </div>
          </div>
        </Card>
      </div>
    </div>
  );
}
