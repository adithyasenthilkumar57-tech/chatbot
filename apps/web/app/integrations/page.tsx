"use client";

import React, { useEffect, useState } from "react";
import {
  Activity,
  BarChart3,
  Check,
  Plug,
  RefreshCw,
  Shield,
  ShieldAlert,
  X,
} from "lucide-react";
import { useEcho } from "@/hooks/EchoProvider";
import { ActionApprovalItem, echoApi, PermissionItem } from "@/services/api";
import { Badge, Button, Card } from "@/components/ui/primitives";

const MODES = [
  {
    id: "observe" as const,
    label: "OBSERVE",
    desc: "Read permitted context only. Cannot modify files, reminders, or apps.",
  },
  {
    id: "assist" as const,
    label: "ASSIST",
    desc: "Prepare tasks, reminders, and drafts; requires your explicit approval.",
  },
  {
    id: "execute" as const,
    label: "EXECUTE",
    desc: "Perform explicitly permitted actions inside allowlisted boundaries.",
  },
];

export default function IntegrationsAndPermissionsPage() {
  const { settings, refreshAll } = useEcho();
  const [permissions, setPermissions] = useState<PermissionItem[]>([]);
  const [approvals, setApprovals] = useState<ActionApprovalItem[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busyApprovalId, setBusyApprovalId] = useState<string | null>(null);
  const [integrations, setIntegrations] = useState<
    Array<{
      id: string;
      provider: string;
      display_name: string;
      status: string;
      capabilities: string[];
    }>
  >([]);
  const [usage, setUsage] = useState<{
    total_requests: number;
    total_tokens: number;
    error_count: number;
    avg_latency_ms: number;
    by_model: Record<string, { requests: number; tokens: number }>;
  } | null>(null);
  const [audits, setAudits] = useState<Array<Record<string, unknown>>>([]);

  const loadAll = async () => {
    const [perms, apps, ints, usg, aud] = await Promise.all([
      echoApi.listPermissions(),
      echoApi.listApprovals(),
      echoApi.listIntegrations(),
      echoApi.usageSummary(),
      echoApi.listAuditLogs(),
    ]);
    setPermissions(perms);
    setApprovals(apps);
    setIntegrations(ints.integrations);
    setUsage(usg);
    setAudits(aud.slice(0, 15));
  };

  useEffect(() => {
    let active = true;
    Promise.all([
      echoApi.listPermissions(),
      echoApi.listApprovals(),
      echoApi.listIntegrations(),
      echoApi.usageSummary(),
      echoApi.listAuditLogs(),
    ])
      .then(([perms, apps, ints, usg, aud]) => {
        if (!active) return;
        setPermissions(perms);
        setApprovals(apps);
        setIntegrations(ints.integrations);
        setUsage(usg);
        setAudits(aud.slice(0, 15));
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, []);

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">
          Integrations, Permissions & Usage
        </h1>
        <p className="text-sm text-[var(--echo-fg-muted)]">
          Control Observe / Assist / Execute autonomy, review pending action approvals, and monitor Gemini usage.
        </p>
      </div>

      {error && (
        <div className="rounded-md border border-[var(--echo-danger)]/35 bg-[var(--echo-danger)]/10 px-3 py-2 text-xs text-[var(--echo-danger)]">
          {error}
        </div>
      )}

      {/* Operation Mode Selector */}
      <Card className="p-5 space-y-4">
        <div className="flex items-center gap-2 text-sm font-semibold">
          <Shield className="h-4 w-4 text-[var(--echo-accent)]" />
          <span>Computer Assistance Operation Mode</span>
        </div>
        <div className="grid gap-3 md:grid-cols-3">
          {MODES.map((m) => {
            const active = settings?.operation_mode === m.id;
            return (
              <button
                key={m.id}
                onClick={async () => {
                  setError(null);
                  try {
                    await echoApi.updateSettings({ operation_mode: m.id });
                    await refreshAll();
                  } catch (err) {
                    setError(err instanceof Error ? err.message : "Could not update mode.");
                  }
                }}
                className={`rounded-lg border p-4 text-left transition-colors cursor-pointer ${
                  active
                    ? "border-[var(--echo-accent)] bg-[var(--echo-accent-soft)]"
                    : "border-[var(--echo-border)] hover:bg-[var(--echo-bg-subtle)]"
                }`}
              >
                <div className="flex items-center justify-between">
                  <span className="text-sm font-semibold">{m.label}</span>
                  {active && <Badge tone="accent">Active</Badge>}
                </div>
                <p className="mt-1.5 text-xs text-[var(--echo-fg-muted)]">{m.desc}</p>
              </button>
            );
          })}
        </div>
      </Card>

      {/* Usage Dashboard + Integrations */}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card className="p-5 space-y-4">
          <div className="flex items-center gap-2 text-sm font-semibold">
            <BarChart3 className="h-4 w-4 text-[var(--echo-accent)]" />
            <span>Usage Dashboard</span>
          </div>
          {usage && (
            <>
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                <StatBox label="Requests" value={String(usage.total_requests)} />
                <StatBox label="Total Tokens" value={usage.total_tokens.toLocaleString()} />
                <StatBox label="Avg Latency" value={`${usage.avg_latency_ms} ms`} />
                <StatBox label="Errors" value={String(usage.error_count)} />
              </div>
              <div className="space-y-1.5">
                {Object.entries(usage.by_model).map(([model, stats]) => (
                  <div
                    key={model}
                    className="flex items-center justify-between rounded-xl bg-[var(--echo-bg-elevated)]/65 px-3 py-2 text-xs"
                  >
                    <span className="font-mono">{model}</span>
                    <span className="text-[var(--echo-fg-muted)]">
                      {stats.requests} calls · {stats.tokens.toLocaleString()} tokens
                    </span>
                  </div>
                ))}
              </div>
            </>
          )}
        </Card>

        <Card className="p-5 space-y-4">
          <div className="flex items-center gap-2 text-sm font-semibold">
            <Plug className="h-4 w-4 text-emerald-400" />
            <span>Connected Integrations</span>
          </div>
          <div className="space-y-2.5">
            {integrations.map((integ) => (
              <div
                key={integ.id}
                className="flex items-center justify-between rounded-xl border border-[var(--echo-border)] bg-[var(--echo-bg-elevated)]/65 px-3.5 py-3"
              >
                <div>
                  <div className="text-xs font-semibold">{integ.display_name}</div>
                  <div className="text-[10px] text-[var(--echo-fg-muted)]">
                    {integ.capabilities.slice(0, 4).join(" · ")}
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <Badge
                    tone={
                      integ.status === "connected"
                        ? "success"
                        : integ.status === "requires_config"
                        ? "warning"
                        : "default"
                    }
                  >
                    {integ.status}
                  </Badge>
                  <Button
                    size="icon"
                    variant="ghost"
                    onClick={async () => {
                      setError(null);
                      try {
                        await echoApi.checkIntegration(integ.provider);
                        await loadAll();
                      } catch (err) {
                        setError(err instanceof Error ? err.message : "Integration health check failed.");
                      }
                    }}
                    title="Verify health"
                  >
                    <RefreshCw className="h-3.5 w-3.5" />
                  </Button>
                </div>
              </div>
            ))}
          </div>
        </Card>
      </div>

      {/* Granular Permissions + Pending Approvals */}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card className="p-5 space-y-4">
          <h2 className="text-sm font-semibold">Least-Privilege Permission Scopes</h2>
          <div className="space-y-2">
            {permissions.map((perm) => (
              <div
                key={perm.id}
                className="flex items-center justify-between rounded-xl border border-[var(--echo-border)] bg-[var(--echo-bg-elevated)]/65 px-3.5 py-2.5"
              >
                <div>
                  <span className="font-mono text-xs font-medium">{perm.scope}</span>
                  <span className="ml-2 text-[10px] text-[var(--echo-fg-muted)]">
                    min mode: {perm.mode_required}
                  </span>
                </div>
                <Button
                  size="sm"
                  variant={perm.granted ? "primary" : "secondary"}
                  onClick={async () => {
                    setError(null);
                    try {
                      await echoApi.updatePermission(perm.scope, !perm.granted);
                      await loadAll();
                      await refreshAll();
                    } catch (err) {
                      setError(err instanceof Error ? err.message : "Permission update failed.");
                    }
                  }}
                >
                  {perm.granted ? "Granted" : "Disabled"}
                </Button>
              </div>
            ))}
          </div>
        </Card>

        <Card className="p-5 space-y-4">
          <div className="flex items-center gap-2 text-sm font-semibold">
            <ShieldAlert className="h-4 w-4 text-amber-400" />
            <span>Action Approval Queue & Audit Trail</span>
          </div>

          <div className="space-y-2 max-h-60 overflow-y-auto">
            {approvals.length === 0 ? (
              <p className="text-xs text-[var(--echo-fg-muted)]">
                No action approvals awaiting confirmation.
              </p>
            ) : (
              approvals.map((app) => (
                <div
                  key={app.id}
                  className="flex items-center justify-between gap-2 rounded-xl border border-[var(--echo-border)] bg-[var(--echo-bg-elevated)]/65 p-3 text-xs"
                >
                  <div>
                    <div className="font-medium">{app.summary}</div>
                    <div className="text-[10px] text-[var(--echo-fg-muted)]">
                      {app.action_type} · {app.decision}
                    </div>
                  </div>
                  {app.decision === "pending" && (
                    <div className="flex gap-1">
                      <Button
                        size="icon"
                        disabled={busyApprovalId === app.id}
                        onClick={async () => {
                          setError(null);
                          setBusyApprovalId(app.id);
                          try {
                            await echoApi.decideApproval(app.id, "approved");
                            await loadAll();
                          } catch (err) {
                            setError(err instanceof Error ? err.message : "Approval failed.");
                          } finally {
                            setBusyApprovalId(null);
                          }
                        }}
                      >
                        <Check className="h-3.5 w-3.5" />
                      </Button>
                      <Button
                        size="icon"
                        variant="danger"
                        disabled={busyApprovalId === app.id}
                        onClick={async () => {
                          setError(null);
                          setBusyApprovalId(app.id);
                          try {
                            await echoApi.decideApproval(app.id, "rejected");
                            await loadAll();
                          } catch (err) {
                            setError(err instanceof Error ? err.message : "Rejection failed.");
                          } finally {
                            setBusyApprovalId(null);
                          }
                        }}
                      >
                        <X className="h-3.5 w-3.5" />
                      </Button>
                    </div>
                  )}
                </div>
              ))
            )}
          </div>

          <div className="border-t border-[var(--echo-border)] pt-3 space-y-1.5">
            <div className="flex items-center gap-1.5 text-xs font-semibold">
              <Activity className="h-3.5 w-3.5 text-emerald-400" /> Recent Security Audit Logs
            </div>
            <div className="max-h-40 overflow-y-auto space-y-1 text-[11px]">
              {audits.map((a, i) => (
                <div key={String(a.id || i)} className="flex justify-between text-[var(--echo-fg-muted)]">
                  <span className="font-mono">{String(a.event_type)}</span>
                  <span>{String(a.status)}</span>
                </div>
              ))}
            </div>
          </div>
        </Card>
      </div>
    </div>
  );
}

function StatBox({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-xl border border-[var(--echo-border)] bg-[var(--echo-bg-elevated)]/65 p-3">
      <div className="text-[10px] uppercase tracking-wider text-[var(--echo-fg-muted)]">
        {label}
      </div>
      <div className="mt-1 text-lg font-semibold">{value}</div>
    </div>
  );
}
