"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Activity, Bell, Layers, Maximize2, Pause, Play, RefreshCw, ShieldCheck, Terminal } from "lucide-react";
import { useEcho } from "@/hooks/EchoProvider";
import { useDesktopBridge } from "@/hooks/useDesktopBridge";
import { echoApi } from "@/services/api";
import { EchoLogo } from "@/components/brand/EchoLogo";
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
  const [notice, setNotice] = useState<string | null>(null);
  const [agentHealth, setAgentHealth] = useState<Awaited<ReturnType<typeof echoApi.getDesktopAgentHealth>> | null>(null);
  const [startupState, setStartupState] = useState<Awaited<ReturnType<typeof echoApi.getDesktopAgentStartup>> | null>(null);
  const [busyAction, setBusyAction] = useState(false);

  const refreshLifecycle = useCallback(async () => {
    const [h, st] = await Promise.all([
      echoApi.getDesktopAgentHealth().catch(() => null),
      echoApi.getDesktopAgentStartup().catch(() => null),
    ]);
    if (h) setAgentHealth(h);
    if (st) setStartupState(st);
  }, []);

  useEffect(() => {
    let active = true;
    Promise.all([
      echoApi.getDesktopAgentHealth().catch(() => null),
      echoApi.getDesktopAgentStartup().catch(() => null),
    ]).then(([h, st]) => {
      if (!active) return;
      if (h) setAgentHealth(h);
      if (st) setStartupState(st);
    });
    return () => {
      active = false;
    };
  }, []);

  const effectiveSize = sizeDraft ?? settings?.companion_size ?? 1.0;
  const effectiveShortcut = shortcutDraft ?? settings?.global_shortcut ?? "Ctrl+Shift+E";

  const handleToggleStartup = async (val: boolean) => {
    setBusyAction(true);
    setError(null);
    setNotice(null);
    try {
      const res = await echoApi.setDesktopAgentStartup(val);
      setStartupState(res);
      if (res.ok) {
        await echoApi.updateSettings({ startup_launch: res.enabled }).catch(() => null);
        await refreshAll();
        setNotice(
          res.enabled
            ? "Windows sign-in startup enabled (HKCU Run)."
            : "Windows sign-in startup disabled."
        );
      } else {
        setError(res.error || "Could not update Windows startup entry.");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Connect the local Desktop Agent to change Windows sign-in startup.");
    } finally {
      setBusyAction(false);
    }
  };

  const handleTestNotification = async () => {
    setBusyAction(true);
    setError(null);
    setNotice(null);
    try {
      const res = await echoApi.sendDesktopNotification(
        "ECHO Desktop Assistant",
        "Native Windows toast notifications are connected and working."
      );
      if (res.ok) setNotice("Sent native Windows toast notification.");
      else setError(res.error || "Notification failed.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Local Desktop Agent is offline; cannot send notification.");
    } finally {
      setBusyAction(false);
    }
  };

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
        <div className="flex items-center gap-3">
          <EchoLogo variant="mark" size={38} state={animationState} priority />
          <div>
            <h1 className="text-2xl font-semibold tracking-tight">Floating Desktop Companion</h1>
            <p className="text-sm text-[var(--echo-fg-muted)]">
              Keep your AI companion floating effortlessly above desktop windows and apps.
            </p>
          </div>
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
      {notice && (
        <div className="rounded-md border border-[var(--echo-success)]/35 bg-[var(--echo-success)]/10 px-3 py-2 text-xs text-[var(--echo-success)]">
          {notice}
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-[320px_1fr]">
        <div className="flex flex-col items-center justify-center rounded-lg border border-[var(--echo-border)] bg-[var(--echo-bg-surface)] p-6 text-center space-y-4">
          <EchoLogo
            variant="mark"
            size={104}
            state={settings?.pause_companion ? "SLEEPING" : animationState}
            speakingAmplitude={speakingAmplitude}
            priority
          />
          <CharacterRenderer
            character={activeCharacter}
            preference={activePreference}
            state={settings?.pause_companion ? "SLEEPING" : animationState}
            speakingAmplitude={speakingAmplitude}
            size={Math.round(130 * effectiveSize)}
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
              title="Launch on Windows Sign-In"
              desc={
                startupState?.connected
                  ? startupState.supported
                    ? `Real HKCU\\Run status: ${startupState.enabled ? "Enabled" : "Disabled"}`
                    : "Not supported on this OS."
                  : "Connect local Desktop Agent to manage Windows sign-in startup."
              }
              checked={Boolean(startupState?.connected ? startupState.enabled : settings?.startup_launch)}
              disabled={saving || busyAction || !startupState?.connected || !startupState?.supported}
              onChange={(val) => void handleToggleStartup(val)}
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

          <div className="rounded-md border border-[var(--echo-border)] bg-[var(--echo-bg-subtle)] p-4 space-y-3 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2 font-semibold text-[var(--echo-fg)]">
                <Activity className="h-4 w-4 text-[var(--echo-accent)]" />
                <span>Background Agent Health &amp; Recovery</span>
              </div>
              <Badge tone={agentHealth?.connected ? "success" : "warning"}>
                {agentHealth?.connected ? "Online" : "Offline"}
              </Badge>
            </div>
            {agentHealth?.connected && agentHealth.metrics ? (
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-[11px]">
                <div className="rounded border border-[var(--echo-border)] bg-[var(--echo-bg-surface)] px-2.5 py-1.5">
                  <div className="text-[var(--echo-fg-muted)]">Agent RAM</div>
                  <div className="font-mono font-medium">{agentHealth.metrics.agent_ram_mb} MB</div>
                </div>
                <div className="rounded border border-[var(--echo-border)] bg-[var(--echo-bg-surface)] px-2.5 py-1.5">
                  <div className="text-[var(--echo-fg-muted)]">System CPU / RAM</div>
                  <div className="font-mono font-medium">
                    {agentHealth.metrics.system_cpu_percent}% / {agentHealth.metrics.system_ram_percent}%
                  </div>
                </div>
                <div className="rounded border border-[var(--echo-border)] bg-[var(--echo-bg-surface)] px-2.5 py-1.5">
                  <div className="text-[var(--echo-fg-muted)]">Uptime</div>
                  <div className="font-mono font-medium">{Math.round(agentHealth.metrics.uptime_seconds)}s</div>
                </div>
                <div className="rounded border border-[var(--echo-border)] bg-[var(--echo-bg-surface)] px-2.5 py-1.5">
                  <div className="text-[var(--echo-fg-muted)]">Watchdog Restarts</div>
                  <div className="font-mono font-medium">
                    {agentHealth.metrics.supervisor?.restart_count ?? 0}
                    {agentHealth.metrics.supervisor?.supervised ? " (active)" : " (manual)"}
                  </div>
                </div>
              </div>
            ) : (
              <p className="text-[var(--echo-fg-muted)]">
                Start <code>scripts\start-agent.ps1</code> or <code>npm run dev</code> locally to connect real background monitoring, toast notifications, and crash recovery.
              </p>
            )}
            <div className="flex flex-wrap gap-2">
              <Button size="sm" variant="secondary" disabled={busyAction} onClick={() => void refreshLifecycle()}>
                <RefreshCw className="h-3.5 w-3.5" /> Refresh Health
              </Button>
              <Button
                size="sm"
                variant="secondary"
                disabled={busyAction || !agentHealth?.connected}
                onClick={() => void handleTestNotification()}
              >
                <Bell className="h-3.5 w-3.5" /> Test Toast Notification
              </Button>
            </div>
          </div>

          <div className="rounded-md border border-[var(--echo-border)] bg-[var(--echo-bg-subtle)] p-4 space-y-2 text-xs">
            <div className="flex items-center gap-2 font-semibold text-[var(--echo-fg)]">
              <Terminal className="h-4 w-4 text-[var(--echo-accent)]" />
              <span>Run Native Windows Desktop Companion (Tauri 2)</span>
            </div>
            <p className="text-[var(--echo-fg-muted)]">
              Native floating transparency, system tray icon, minimize-to-tray, and global shortcut <code>Ctrl+Shift+E</code> live inside <code>apps/desktop</code> sharing this exact account and backend database.
            </p>
            <div className="flex items-center gap-2 pt-1 text-[11px] text-[var(--echo-success)]">
              <ShieldCheck className="h-3.5 w-3.5" />
              <span>Tray minimize, position persistence, route sanitization, and permission checks wired</span>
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
