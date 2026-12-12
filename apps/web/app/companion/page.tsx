"use client";

import React, { useState } from "react";
import { Layers, Maximize2, Pause, Play, ShieldCheck, Terminal } from "lucide-react";
import { useEcho } from "@/hooks/EchoProvider";
import { useDesktopBridge } from "@/hooks/useDesktopBridge";
import { echoApi } from "@/services/api";
import { CharacterRenderer } from "@/components/character/CharacterRenderer";
import { Badge, Button, Card, Input } from "@/components/ui/primitives";

export default function CompanionPage() {
  const {
    settings,
    activeCharacter,
    activePreference,
    animationState,
    speakingAmplitude,
    setMiniOpen,
    setAnimationState,
    refreshAll,
  } = useEcho();
  const { isDesktop, toggleMiniWindow, setAlwaysOnTop } = useDesktopBridge();
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [shortcutDraft, setShortcutDraft] = useState<string | null>(null);
  const [sizeDraft, setSizeDraft] = useState<number | null>(null);

  const effectiveSize = sizeDraft ?? settings?.companion_size ?? 1.0;
  const effectiveShortcut = shortcutDraft ?? settings?.global_shortcut ?? "Ctrl+Shift+E";

  const patchSetting = async (patch: Record<string, unknown>) => {
    setSaving(true);
    setError(null);
    try {
      await echoApi.updateSettings(patch);
      if ("pause_companion" in patch) {
        setAnimationState(patch.pause_companion ? "SLEEPING" : "IDLE");
      }
      if ("companion_always_on_top" in patch && isDesktop) {
        await setAlwaysOnTop(Boolean(patch.companion_always_on_top));
      }
      await refreshAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update companion setting.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Floating Desktop Companion</h1>
          <p className="text-sm text-[var(--echo-fg-muted)]">
            Keep your AI companion floating effortlessly above desktop windows and apps.
          </p>
        </div>
        <Badge tone={isDesktop ? "success" : "default"}>
          {isDesktop ? "Tauri Desktop Runtime Active" : "Web Preview Mode"}
        </Badge>
      </div>

      {error && (
        <div className="rounded-md border border-[var(--echo-danger)]/35 bg-[var(--echo-danger)]/10 px-3 py-2 text-xs text-[var(--echo-danger)]">
          {error}
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-[320px_1fr]">
        <div className="flex flex-col items-center justify-center rounded-lg border border-[var(--echo-border)] bg-[var(--echo-bg-surface)] p-6 text-center space-y-4">
          <CharacterRenderer
            character={activeCharacter}
            preference={activePreference}
            state={settings?.pause_companion ? "SLEEPING" : animationState}
            speakingAmplitude={speakingAmplitude}
            size={Math.round(170 * effectiveSize)}
          />
          <p className="text-xs text-[var(--echo-fg-muted)]">
            Drag the floating core widget anywhere on screen, or click it to open the Mini Assistant.
          </p>
          <div className="flex flex-wrap justify-center gap-2">
            <Button
              size="sm"
              variant="accent"
              onClick={() => (isDesktop ? toggleMiniWindow() : setMiniOpen(true))}
            >
              <Maximize2 className="h-3.5 w-3.5" /> Open Mini Assistant
            </Button>
            <Button
              size="sm"
              variant="secondary"
              onClick={() => patchSetting({ pause_companion: !settings?.pause_companion })}
            >
              {settings?.pause_companion ? (
                <>
                  <Play className="h-3.5 w-3.5" /> Resume
                </>
              ) : (
                <>
                  <Pause className="h-3.5 w-3.5" /> Pause
                </>
              )}
            </Button>
          </div>
        </div>

        <Card className="p-6 space-y-5">
          <div className="flex items-center gap-2 text-sm font-semibold">
            <Layers className="h-4 w-4 text-[var(--echo-accent)]" />
            <span>Companion Behavior & Window Controls</span>
          </div>

          <div className="space-y-4">
            <ToggleRow
              title="Enable Floating Companion"
              desc="Show the draggable character overlay across your workspace and desktop."
              checked={Boolean(settings?.companion_enabled)}
              disabled={saving}
              onChange={(val) => patchSetting({ companion_enabled: val })}
            />
            <ToggleRow
              title="Always on Top"
              desc="Keep the floating character above other open desktop applications."
              checked={Boolean(settings?.companion_always_on_top)}
              disabled={saving}
              onChange={(val) => patchSetting({ companion_always_on_top: val })}
            />
            <ToggleRow
              title="Launch on Startup"
              desc="Automatically start ECHO Desktop Companion in the system tray at sign-in."
              checked={Boolean(settings?.startup_launch)}
              disabled={saving}
              onChange={(val) => patchSetting({ startup_launch: val })}
            />

            <div className="space-y-2 border-t border-[var(--echo-border)] pt-4">
              <div className="flex items-center justify-between text-sm">
                <span className="font-medium">Companion Size</span>
                <span className="font-mono text-xs text-[var(--echo-accent)]">
                  {Math.round(effectiveSize * 100)}%
                </span>
              </div>
              <input
                type="range"
                min={0.6}
                max={1.6}
                step={0.05}
                value={effectiveSize}
                onChange={(e) => setSizeDraft(parseFloat(e.target.value))}
                onMouseUp={() => {
                  if (sizeDraft !== null) {
                    const val = sizeDraft;
                    setSizeDraft(null);
                    void patchSetting({ companion_size: val });
                  }
                }}
                onTouchEnd={() => {
                  if (sizeDraft !== null) {
                    const val = sizeDraft;
                    setSizeDraft(null);
                    void patchSetting({ companion_size: val });
                  }
                }}
                onKeyUp={() => {
                  if (sizeDraft !== null) {
                    const val = sizeDraft;
                    setSizeDraft(null);
                    void patchSetting({ companion_size: val });
                  }
                }}
                className="w-full accent-[var(--echo-accent)] cursor-pointer"
              />
            </div>

            <div className="space-y-2 border-t border-[var(--echo-border)] pt-4">
              <label className="text-sm font-medium">Global Keyboard Shortcut</label>
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  const next = effectiveShortcut.trim();
                  if (next) {
                    setShortcutDraft(null);
                    void patchSetting({ global_shortcut: next });
                  }
                }}
                className="flex flex-wrap items-center gap-2"
              >
                <Input
                  value={effectiveShortcut}
                  onChange={(e) => setShortcutDraft(e.target.value)}
                  className="max-w-xs font-mono text-xs"
                />
                <Button size="sm" type="submit" variant="secondary" disabled={saving || !effectiveShortcut.trim()}>
                  Save Shortcut
                </Button>
                <Badge tone="default">Toggle Companion / Mini</Badge>
              </form>
            </div>
          </div>

          <div className="rounded-md border border-[var(--echo-border)] bg-[var(--echo-bg-subtle)] p-4 space-y-2 text-xs">
            <div className="flex items-center gap-2 font-semibold text-[var(--echo-fg)]">
              <Terminal className="h-4 w-4 text-[var(--echo-accent)]" />
              <span>Run Native Windows Desktop Companion (Tauri 2)</span>
            </div>
            <p className="text-[var(--echo-fg-muted)]">
              Native floating transparency, system tray icon, and global shortcut <code>Ctrl+Shift+E</code> run inside <code>apps/desktop</code> sharing this exact account and backend database.
            </p>
            <div className="flex items-center gap-2 pt-1 text-[11px] text-[var(--echo-success)]">
              <ShieldCheck className="h-3.5 w-3.5" />
              <span>Tray minimize, show/hide, and permission checks active</span>
            </div>
          </div>
        </Card>
      </div>
    </div>
  );
}

function ToggleRow({
  title,
  desc,
  checked,
  disabled,
  onChange,
}: {
  title: string;
  desc: string;
  checked: boolean;
  disabled?: boolean;
  onChange: (val: boolean) => void;
}) {
  return (
    <div className="flex items-center justify-between gap-4">
      <div>
        <div className="text-sm font-medium">{title}</div>
        <div className="text-xs text-[var(--echo-fg-muted)]">{desc}</div>
      </div>
      <button
        type="button"
        disabled={disabled}
        onClick={() => onChange(!checked)}
        className={`relative h-6 w-11 shrink-0 rounded-full transition-colors cursor-pointer ${
          checked ? "bg-[var(--echo-accent)]" : "bg-[var(--echo-border-strong)]"
        }`}
      >
        <span
          className={`block h-5 w-5 rounded-full bg-white shadow transition-transform ${
            checked ? "translate-x-5" : "translate-x-0.5"
          }`}
        />
      </button>
    </div>
  );
}
