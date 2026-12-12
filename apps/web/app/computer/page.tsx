"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  Activity,
  AppWindow,
  Battery,
  CheckCircle2,
  Cpu,
  HardDrive,
  KeyRound,
  Monitor,
  OctagonX,
  Play,
  RefreshCw,
  ShieldCheck,
  Sun,
  Terminal,
  Volume2,
  VolumeX,
  Wifi,
  XCircle,
} from "lucide-react";
import { useEcho } from "@/hooks/EchoProvider";
import { echoApi } from "@/services/api";
import { Badge, Button, Card, Input } from "@/components/ui/primitives";

type TelemetryData = Awaited<ReturnType<typeof echoApi.getSystemTelemetry>>["telemetry"];
type AgentRunItem = Awaited<ReturnType<typeof echoApi.listAgentRuns>>["runs"][number];

export default function ComputerControlPage() {
  const { settings, desktopAgentStatus, refreshAll, refreshDesktopAgentStatus } = useEcho();
  const [telemetry, setTelemetry] = useState<TelemetryData | null>(null);
  const [allowlistedApps, setAllowlistedApps] = useState<string[]>([]);
  const [windows, setWindows] = useState<Array<{ title: string; handle: number; class_name: string }>>([]);
  const [runs, setRuns] = useState<AgentRunItem[]>([]);
  const [goal, setGoal] = useState("");
  const [planMode, setPlanMode] = useState("auto");
  const [brightness, setBrightness] = useState(75);
  const [statusNotice, setStatusNotice] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [busyPlan, setBusyPlan] = useState(false);
  const [pairCode, setPairCode] = useState<string | null>(null);
  const [terminalCmd, setTerminalCmd] = useState("git status --short");
  const [terminalOutput, setTerminalOutput] = useState<string | null>(null);
  const [screenshotSrc, setScreenshotSrc] = useState<string | null>(null);
  const [busyTerminal, setBusyTerminal] = useState(false);
  const [busyStepId, setBusyStepId] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    try {
      const [telRes, winRes, runRes] = await Promise.all([
        echoApi.getSystemTelemetry(),
        echoApi.listOpenWindows(),
        echoApi.listAgentRuns(),
      ]);
      setTelemetry(telRes.telemetry);
      setAllowlistedApps(telRes.allowlisted_apps);
      if (typeof telRes.telemetry.brightness_percent === "number") {
        setBrightness(telRes.telemetry.brightness_percent);
      }
      setWindows(winRes.windows);
      setRuns(runRes.runs);
    } catch (err) {
      setStatusNotice(err instanceof Error ? err.message : "Could not load computer telemetry.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    Promise.all([
      echoApi.getSystemTelemetry(),
      echoApi.listOpenWindows(),
      echoApi.listAgentRuns(),
    ])
      .then(([telRes, winRes, runRes]) => {
        if (!active) return;
        setTelemetry(telRes.telemetry);
        setAllowlistedApps(telRes.allowlisted_apps);
        if (typeof telRes.telemetry.brightness_percent === "number") {
          setBrightness(telRes.telemetry.brightness_percent);
        }
        setWindows(winRes.windows);
        setRuns(runRes.runs);
      })
      .catch((err) => {
        if (active) {
          setStatusNotice(err instanceof Error ? err.message : "Could not load computer telemetry.");
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const handlePlanAndRun = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!goal.trim()) return;
    setBusyPlan(true);
    setStatusNotice(null);
    try {
      await echoApi.createAgentRun(goal.trim(), planMode, true);
      setGoal("");
      await loadAll();
      setStatusNotice("Autonomous task plan generated and verified through ECHO permission engine.");
    } catch (err) {
      setStatusNotice(err instanceof Error ? err.message : "Failed to plan agent goal.");
    } finally {
      setBusyPlan(false);
    }
  };

  const handleAppLaunch = async (appId: string) => {
    setStatusNotice(null);
    try {
      const res = await echoApi.proposeTool("launch_approved_app", { app_id: appId });
      setStatusNotice(
        res.status === "awaiting_approval"
          ? `Action approval queued for '${appId}'. Approve it in Integrations/Approvals or switch to EXECUTE mode.`
          : res.status === "blocked"
          ? String(res.reason || "Blocked by current permission mode.")
          : res.status === "failed"
          ? String(res.error || `Failed to launch ${appId}.`)
          : `Launched ${appId} safely.`
      );
      await loadAll();
    } catch (err) {
      setStatusNotice(err instanceof Error ? err.message : `Could not propose launching ${appId}.`);
    }
  };

  const handleWindowControl = async (title: string, action: "focus" | "minimize" | "maximize") => {
    setStatusNotice(null);
    try {
      const res = await echoApi.proposeTool("control_window", { title_query: title, action });
      setStatusNotice(
        res.status === "blocked"
          ? String(res.reason)
          : res.status === "awaiting_approval"
          ? `Window ${action} queued for approval.`
          : res.status === "failed"
          ? String(res.error || `Window ${action} failed.`)
          : `Window '${title}' -> ${action}.`
      );
    } catch (err) {
      setStatusNotice(err instanceof Error ? err.message : "Window control request failed.");
    }
  };

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Computer Control & Autonomous Hands</h1>
          <p className="text-sm text-[var(--echo-fg-muted)]">
            Live Windows hardware telemetry, permission-gated app/window control, and verifiable multi-step AI orchestration.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Badge tone={settings?.operation_mode === "execute" ? "danger" : "default"}>
            Policy: {(settings?.operation_mode || "observe").toUpperCase()}
          </Badge>
          <Button size="sm" variant="secondary" onClick={loadAll}>
            <RefreshCw className="h-3.5 w-3.5" /> Refresh Telemetry
          </Button>
          <Button
            size="sm"
            variant="danger"
            onClick={async () => {
              setStatusNotice(null);
              try {
                const res = await echoApi.triggerEmergencyStop();
                await Promise.all([loadAll(), refreshAll()]);
                setStatusNotice(
                  `Emergency Stop activated: cancelled ${res.cancelled_runs} runs and reset policy to OBSERVE.`
                );
              } catch (err) {
                setStatusNotice(err instanceof Error ? err.message : "Emergency Stop request failed.");
              }
            }}
          >
            <OctagonX className="h-3.5 w-3.5" /> Emergency Stop
          </Button>
        </div>
      </div>

      {statusNotice && (
        <Card className="border-[var(--echo-accent)]/30 bg-[var(--echo-accent-soft)] p-3.5 text-xs text-[var(--echo-fg)]">
          {statusNotice}
        </Card>
      )}

      {/* Local Desktop Agent Connection & Safe Terminal Runner */}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card className="p-5 space-y-4">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Monitor className="h-4 w-4 text-[var(--echo-accent)]" />
              <h2 className="text-sm font-semibold">Local Windows Desktop Agent</h2>
            </div>
            <Badge tone={desktopAgentStatus?.connected ? "success" : "warning"}>
              {desktopAgentStatus?.connected
                ? `Connected (${desktopAgentStatus.agents[0]?.hostname || "Host"})`
                : "Offline"}
            </Badge>
          </div>
          <p className="text-xs text-[var(--echo-fg-muted)]">
            {desktopAgentStatus?.connected
              ? `Relay active on port ${desktopAgentStatus.agents[0]?.agent_port ?? 8765} (${desktopAgentStatus.agents[0]?.os || "Windows"}). ECHO can inspect files, launch apps, search Google, and capture screenshots with permission.`
              : "Start desktop-agent/main.py (or run 'npm run dev' locally) to connect real Windows laptop control."}
          </p>
          <div className="flex flex-wrap gap-2">
            <Button
              size="sm"
              variant="secondary"
              onClick={async () => {
                await refreshDesktopAgentStatus();
                setStatusNotice("Refreshed Local Desktop Agent relay status.");
              }}
            >
              <RefreshCw className="h-3.5 w-3.5" /> Check Agent
            </Button>
            <Button
              size="sm"
              variant="secondary"
              onClick={async () => {
                setStatusNotice(null);
                try {
                  const res = await echoApi.createDesktopAgentPairCode();
                  if (res?.pair_code) setPairCode(res.pair_code);
                } catch (err) {
                  setStatusNotice(err instanceof Error ? err.message : "Could not generate pairing code.");
                }
              }}
            >
              <KeyRound className="h-3.5 w-3.5" /> Generate Pair Code
            </Button>
            <Button
              size="sm"
              variant="secondary"
              onClick={async () => {
                setStatusNotice(null);
                try {
                  const res = await echoApi.executeDesktopAgentAction("capture_screenshot", {}, true);
                  if (res.ok && typeof res.image_base64 === "string") {
                    setScreenshotSrc(`data:image/png;base64,${res.image_base64}`);
                    setStatusNotice(`Captured desktop screen (${String(res.width)}x${String(res.height)}).`);
                  } else {
                    setStatusNotice(String(res.error || "Screenshot requires active Desktop Agent."));
                  }
                } catch (err) {
                  setStatusNotice(err instanceof Error ? err.message : "Desktop Agent offline.");
                }
              }}
            >
              <Monitor className="h-3.5 w-3.5" /> Capture Screen
            </Button>
          </div>
          {pairCode && (
            <div className="rounded-md border border-[var(--echo-border)] bg-[var(--echo-bg-subtle)] px-3 py-2 text-xs">
              Pairing code: <span className="font-mono font-semibold text-[var(--echo-accent)]">{pairCode}</span> (expires in 10 min)
            </div>
          )}
          {screenshotSrc && (
            <div className="overflow-hidden rounded-md border border-[var(--echo-border)]">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={screenshotSrc} alt="Live Desktop Agent Screen Capture" className="w-full h-auto" />
            </div>
          )}
        </Card>

        <Card className="p-5 space-y-4">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Terminal className="h-4 w-4 text-[var(--echo-accent)]" />
              <h2 className="text-sm font-semibold">Allowlisted Terminal Console</h2>
            </div>
            <Badge tone="default">Single Safe Commands</Badge>
          </div>
          <p className="text-xs text-[var(--echo-fg-muted)]">
            Proposes allowlisted developer commands (`git`, `python`, `pytest`, `npm`, `pnpm`, `ruff`, `dir`) through ECHO&apos;s approval gate.
          </p>
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              if (!terminalCmd.trim()) return;
              setBusyTerminal(true);
              setTerminalOutput(null);
              try {
                const res = await echoApi.proposeTool("run_approved_terminal", {
                  command: terminalCmd.trim(),
                  shell: "powershell",
                });
                if (res.status === "awaiting_approval") {
                  setStatusNotice(`Queued terminal command '${terminalCmd.trim()}' for explicit confirmation in Chat/Approvals.`);
                } else if (res.status === "blocked") {
                  setStatusNotice(String(res.reason || "Blocked: switch to Execute mode & grant terminal_commands scope."));
                } else {
                  setTerminalOutput(JSON.stringify(res.result ?? res, null, 2));
                }
              } catch (err) {
                setStatusNotice(err instanceof Error ? err.message : "Failed to run terminal command.");
              } finally {
                setBusyTerminal(false);
              }
            }}
            className="flex gap-2"
          >
            <Input
              value={terminalCmd}
              onChange={(e) => setTerminalCmd(e.target.value)}
              placeholder="e.g. git status --short"
              className="flex-1 font-mono text-xs"
            />
            <Button type="submit" size="sm" disabled={busyTerminal || !terminalCmd.trim()}>
              <Play className="h-3.5 w-3.5" /> {busyTerminal ? "Running…" : "Queue"}
            </Button>
          </form>
          {terminalOutput && (
            <pre className="max-h-40 overflow-auto rounded-xl border border-[var(--echo-border)] bg-[#0b0f17] p-3 font-mono text-[11px] text-emerald-300">
              {terminalOutput}
            </pre>
          )}
        </Card>
      </div>

      {/* System Telemetry Grid */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card className="p-4 space-y-2">
          <div className="flex items-center justify-between text-xs text-[var(--echo-fg-muted)]">
            <span className="flex items-center gap-1.5">
              <Cpu className="h-3.5 w-3.5 text-[var(--echo-fg)]" /> CPU Load
            </span>
            <span>{telemetry?.cpu.logical_cores ?? "—"} cores</span>
          </div>
          <div className="text-2xl font-semibold tabular-nums">
            {loading ? "…" : `${telemetry?.cpu.percent ?? 0}%`}
          </div>
          <div className="h-1.5 w-full rounded-sm bg-[var(--echo-bg-subtle)] overflow-hidden">
            <div
              className="h-full bg-[var(--echo-accent)] transition-all"
              style={{ width: `${Math.min(100, telemetry?.cpu.percent ?? 0)}%` }}
            />
          </div>
        </Card>

        <Card className="p-4 space-y-2">
          <div className="flex items-center justify-between text-xs text-[var(--echo-fg-muted)]">
            <span className="flex items-center gap-1.5">
              <Activity className="h-3.5 w-3.5 text-[var(--echo-fg)]" /> Memory (RAM)
            </span>
            <span>
              {telemetry?.memory.used_gb ?? 0} / {telemetry?.memory.total_gb ?? 0} GB
            </span>
          </div>
          <div className="text-2xl font-semibold tabular-nums">
            {loading ? "…" : `${telemetry?.memory.percent ?? 0}%`}
          </div>
          <div className="h-1.5 w-full rounded-sm bg-[var(--echo-bg-subtle)] overflow-hidden">
            <div
              className="h-full bg-[var(--echo-ink-btn-bg)] transition-all"
              style={{ width: `${Math.min(100, telemetry?.memory.percent ?? 0)}%` }}
            />
          </div>
        </Card>

        <Card className="p-4 space-y-2">
          <div className="flex items-center justify-between text-xs text-[var(--echo-fg-muted)]">
            <span className="flex items-center gap-1.5">
              <HardDrive className="h-3.5 w-3.5 text-emerald-400" /> Storage ({telemetry?.storage.drive || "C:"})
            </span>
            <span>{telemetry?.storage.free_gb ?? 0} GB free</span>
          </div>
          <div className="text-2xl font-semibold">
            {loading ? "…" : `${telemetry?.storage.percent ?? 0}%`}
          </div>
          <div className="h-1.5 w-full rounded-full bg-[var(--echo-bg-subtle)] overflow-hidden">
            <div
              className="h-full bg-emerald-500 transition-all"
              style={{ width: `${Math.min(100, telemetry?.storage.percent ?? 0)}%` }}
            />
          </div>
        </Card>

        <Card className="p-4 space-y-2">
          <div className="flex items-center justify-between text-xs text-[var(--echo-fg-muted)]">
            <span className="flex items-center gap-1.5">
              <Battery className="h-3.5 w-3.5 text-amber-400" /> Power & Network
            </span>
            <span className="flex items-center gap-1">
              <Wifi className="h-3 w-3 text-emerald-400" />
              {telemetry?.network.connected ? "Online" : "Offline"}
            </span>
          </div>
          <div className="text-2xl font-semibold">
            {telemetry?.battery ? `${telemetry.battery.percent}%` : "AC Power"}
          </div>
          <p className="text-[11px] text-[var(--echo-fg-muted)] truncate">
            {telemetry?.battery?.power_plugged ? "Charging / Plugged in" : telemetry?.hostname || "Windows Host"}
          </p>
        </Card>
      </div>

      {/* Autonomous Multi-Step Planner */}
      <Card className="p-5 space-y-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <ShieldCheck className="h-4 w-4 text-[var(--echo-accent)]" />
            <h2 className="text-sm font-semibold">Autonomous Multi-Step Task Planner</h2>
          </div>
          <span className="text-xs text-[var(--echo-fg-muted)]">
            Plans with allowlisted tools & enforces approval for Moderate/High risk actions
          </span>
        </div>

        <form onSubmit={handlePlanAndRun} className="flex flex-wrap gap-2">
          <Input
            value={goal}
            onChange={(e) => setGoal(e.target.value)}
            placeholder="e.g. Inspect CPU & open windows, search project README, and launch Antigravity"
            className="flex-1 min-w-0"
          />
          <select
            value={planMode}
            onChange={(e) => setPlanMode(e.target.value)}
            className="h-10 rounded-xl border border-[var(--echo-border)] bg-[var(--echo-bg-elevated)] px-3 text-xs"
          >
            <option value="auto">Auto Mode</option>
            <option value="developer">Developer Mode</option>
            <option value="system">System Mode</option>
            <option value="productivity">Productivity Mode</option>
            <option value="research">Research Mode</option>
          </select>
          <Button type="submit" disabled={busyPlan || !goal.trim()}>
            <Play className="h-3.5 w-3.5" />
            {busyPlan ? "Planning…" : "Plan & Execute"}
          </Button>
        </form>

        {runs.length > 0 && (
          <div className="space-y-3 pt-2">
            {runs.slice(0, 4).map((run) => (
              <div
                key={run.id}
                className="rounded-2xl border border-[var(--echo-border)] bg-[var(--echo-bg-subtle)]/50 p-4 space-y-3"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <div className="text-sm font-medium">{run.goal}</div>
                    {run.summary && (
                      <p className="text-xs text-[var(--echo-fg-muted)]">{run.summary}</p>
                    )}
                  </div>
                  <div className="flex items-center gap-1.5">
                    <Badge tone="accent">{run.mode}</Badge>
                    <Badge
                      tone={
                        run.status === "completed"
                          ? "success"
                          : run.status === "awaiting_approval"
                          ? "warning"
                          : run.status === "cancelled"
                          ? "danger"
                          : "default"
                      }
                    >
                      {run.status}
                    </Badge>
                  </div>
                </div>

                <div className="space-y-1.5">
                  {run.steps.map((st) => (
                    <div
                      key={st.id}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-[var(--echo-border)]/70 bg-[var(--echo-bg-elevated)] px-3 py-2 text-xs"
                    >
                      <div className="flex items-center gap-2 min-w-0">
                        <span className="font-mono text-[var(--echo-fg-muted)]">#{st.step_number}</span>
                        <span className="font-semibold text-[var(--echo-accent)]">{st.tool_name}</span>
                        <span className="truncate text-[var(--echo-fg-muted)]">{st.rationale}</span>
                      </div>
                      <div className="flex items-center gap-2">
                        <Badge tone={st.risk_level === "low" ? "default" : st.risk_level === "moderate" ? "warning" : "danger"}>
                          {st.risk_level}
                        </Badge>
                        {st.status === "awaiting_approval" ? (
                          <div className="flex gap-1">
                            <Button
                              size="sm"
                              disabled={busyStepId === st.id}
                              onClick={async () => {
                                setStatusNotice(null);
                                setBusyStepId(st.id);
                                try {
                                  await echoApi.decideAgentStep(run.id, st.id, "approved");
                                  await loadAll();
                                } catch (err) {
                                  setStatusNotice(err instanceof Error ? err.message : "Step approval failed.");
                                } finally {
                                  setBusyStepId(null);
                                }
                              }}
                            >
                              <CheckCircle2 className="h-3 w-3" /> Approve
                            </Button>
                            <Button
                              size="sm"
                              variant="ghost"
                              disabled={busyStepId === st.id}
                              onClick={async () => {
                                setStatusNotice(null);
                                setBusyStepId(st.id);
                                try {
                                  await echoApi.decideAgentStep(run.id, st.id, "rejected");
                                  await loadAll();
                                } catch (err) {
                                  setStatusNotice(err instanceof Error ? err.message : "Step rejection failed.");
                                } finally {
                                  setBusyStepId(null);
                                }
                              }}
                            >
                              <XCircle className="h-3 w-3" /> Reject
                            </Button>
                          </div>
                        ) : (
                          <Badge tone={st.status === "verified" ? "success" : "default"}>
                            {st.status}
                          </Badge>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        )}
      </Card>

      {/* Allowlisted Apps, Volume/Brightness & Open Windows */}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card className="p-5 space-y-4">
          <h2 className="flex items-center gap-2 text-sm font-semibold">
            <Terminal className="h-4 w-4 text-[var(--echo-accent)]" /> Allowlisted Applications & Audio/Display
          </h2>
          <div className="flex flex-wrap gap-2">
            {allowlistedApps.map((app) => (
              <Button key={app} size="sm" variant="secondary" onClick={() => handleAppLaunch(app)}>
                Launch {app}
              </Button>
            ))}
          </div>

          <div className="space-y-3 border-t border-[var(--echo-border)] pt-4">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-xs font-medium text-[var(--echo-fg-muted)]">System Volume:</span>
              <Button
                size="sm"
                variant="secondary"
                onClick={async () => {
                  try {
                    const res = await echoApi.adjustVolume("down");
                    setStatusNotice(
                      `Volume: ${String(res.reason || res.error || res.status || "updated")}`
                    );
                  } catch (err) {
                    setStatusNotice(err instanceof Error ? err.message : "Volume command failed.");
                  }
                }}
              >
                <Volume2 className="h-3.5 w-3.5" /> Vol -
              </Button>
              <Button
                size="sm"
                variant="secondary"
                onClick={async () => {
                  try {
                    const res = await echoApi.adjustVolume("up");
                    setStatusNotice(
                      `Volume: ${String(res.reason || res.error || res.status || "updated")}`
                    );
                  } catch (err) {
                    setStatusNotice(err instanceof Error ? err.message : "Volume command failed.");
                  }
                }}
              >
                <Volume2 className="h-3.5 w-3.5" /> Vol +
              </Button>
              <Button
                size="sm"
                variant="secondary"
                onClick={async () => {
                  try {
                    const res = await echoApi.adjustVolume("mute");
                    setStatusNotice(
                      `Volume: ${String(res.reason || res.error || res.status || "updated")}`
                    );
                  } catch (err) {
                    setStatusNotice(err instanceof Error ? err.message : "Volume command failed.");
                  }
                }}
              >
                <VolumeX className="h-3.5 w-3.5" /> Mute
              </Button>
            </div>

            <div className="flex items-center gap-3">
              <Sun className="h-4 w-4 text-amber-400 shrink-0" />
              <input
                type="range"
                min={10}
                max={100}
                value={brightness}
                onChange={(e) => setBrightness(Number(e.target.value))}
                className="flex-1 accent-[var(--echo-accent)]"
              />
              <Button
                size="sm"
                variant="secondary"
                onClick={async () => {
                  try {
                    const res = await echoApi.adjustBrightness(brightness);
                    setStatusNotice(
                      `Brightness (${brightness}%): ${String(res.reason || res.error || res.status || "updated")}`
                    );
                  } catch (err) {
                    setStatusNotice(err instanceof Error ? err.message : "Brightness command failed.");
                  }
                }}
              >
                Set {brightness}%
              </Button>
            </div>
          </div>
        </Card>

        <Card className="p-5 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="flex items-center gap-2 text-sm font-semibold">
              <AppWindow className="h-4 w-4 text-[var(--echo-accent)]" /> Open Windows ({windows.length})
            </h2>
            <Button size="sm" variant="ghost" onClick={loadAll}>
              Scan
            </Button>
          </div>
          <div className="max-h-64 space-y-1.5 overflow-y-auto pr-1">
            {windows.length === 0 ? (
              <p className="text-xs text-[var(--echo-fg-muted)]">
                No visible top-level windows reported (or running in headless/Linux server container).
              </p>
            ) : (
              windows.map((w) => (
                <div
                  key={w.handle}
                  className="flex items-center justify-between gap-2 rounded-xl border border-[var(--echo-border)]/70 px-3 py-2 text-xs"
                >
                  <span className="truncate font-medium" title={w.title}>
                    {w.title}
                  </span>
                  <div className="flex shrink-0 gap-1">
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => handleWindowControl(w.title, "focus")}
                    >
                      Focus
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => handleWindowControl(w.title, "minimize")}
                    >
                      Min
                    </Button>
                  </div>
                </div>
              ))
            )}
          </div>
        </Card>
      </div>
    </div>
  );
}
