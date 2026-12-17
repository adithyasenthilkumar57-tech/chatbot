"use client";

import React, { useEffect, useState } from "react";
import Image from "next/image";
import {
  CameraOff,
  Download,
  KeyRound,
  Moon,
  RefreshCw,
  Save,
  ShieldAlert,
  Sparkles,
  Sun,
  Trash2,
} from "lucide-react";
import { useEcho } from "@/hooks/EchoProvider";
import { AiProviderStatus, echoApi, EchoUser, UserSettings } from "@/services/api";
import { EchoLogo } from "@/components/brand/EchoLogo";
import { Badge, Button, Card, Input, Textarea } from "@/components/ui/primitives";

export default function SettingsPage() {
  const { user, settings, theme, toggleTheme, refreshAll, logout } = useEcho();
  const [saveFeedback, setSaveFeedback] = useState<string | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);
  return (
    <SettingsInner
      key={`${user?.id || "anon"}-${settings?.preferred_model || ""}-${settings?.preferred_groq_model || ""}-${settings?.ai_provider || "groq"}-${settings?.provider_mode || "manual"}`}
      user={user}
      settings={settings}
      theme={theme}
      toggleTheme={toggleTheme}
      refreshAll={refreshAll}
      logout={logout}
      saveFeedback={saveFeedback}
      setSaveFeedback={setSaveFeedback}
      saveError={saveError}
      setSaveError={setSaveError}
    />
  );
}

function SettingsInner({
  user,
  settings,
  theme,
  toggleTheme,
  refreshAll,
  logout,
  saveFeedback,
  setSaveFeedback,
  saveError,
  setSaveError,
}: {
  user: EchoUser | null;
  settings: UserSettings | null;
  theme: "dark" | "light";
  toggleTheme: () => Promise<void>;
  refreshAll: () => Promise<void>;
  logout: () => Promise<void>;
  saveFeedback: string | null;
  setSaveFeedback: (msg: string | null) => void;
  saveError: string | null;
  setSaveError: (msg: string | null) => void;
}) {
  const [displayName, setDisplayName] = useState(user?.profile?.display_name || "");
  const [occupation, setOccupation] = useState(user?.profile?.occupation || "");
  const [bio, setBio] = useState(user?.profile?.bio || "");

  // Provider Dashboard State
  const [providers, setProviders] = useState<Record<string, AiProviderStatus>>({});
  const [providerNotice, setProviderNotice] = useState<string>(
    "Requests use your backend-configured Groq and Google Gemini API keys. Usage charges, quotas, and rate limits follow each provider's current pricing and plan terms."
  );
  const [aiProvider, setAiProvider] = useState<NonNullable<UserSettings["ai_provider"]>>(
    settings?.ai_provider === "gemini" ? "gemini" : "groq"
  );
  const [preferredModel, setPreferredModel] = useState(settings?.preferred_model || "");
  const [preferredGroqModel, setPreferredGroqModel] = useState(
    settings?.preferred_groq_model || "openai/gpt-oss-120b"
  );
  const [echoMode, setEchoMode] = useState<NonNullable<UserSettings["echo_mode"]>>(
    settings?.echo_mode || "auto"
  );
  const [cameraPrivacyLocked, setCameraPrivacyLocked] = useState(
    settings?.camera_privacy_locked ?? true
  );
  const [echoModesList, setEchoModesList] = useState<
    Array<{ id: string; label: string; description: string }>
  >([]);

  // Vault inputs (never persisted client-side)
  const [geminiKeyInput, setGeminiKeyInput] = useState("");
  const [geminiTestMsg, setGeminiTestMsg] = useState<string | null>(null);
  const [geminiErrMsg, setGeminiErrMsg] = useState<string | null>(null);

  const [groqKeyInput, setGroqKeyInput] = useState("");
  const [groqTestMsg, setGroqTestMsg] = useState<string | null>(null);
  const [groqErrMsg, setGroqErrMsg] = useState<string | null>(null);

  const [validateLive, setValidateLive] = useState(true);
  const [saving, setSaving] = useState(false);
  const [avatarFailed, setAvatarFailed] = useState(false);
  const [adminOverview, setAdminOverview] = useState<{
    shared_ai_available: boolean;
    shared_gemini_configured: boolean;
    shared_groq_configured: boolean;
    default_gemini_model: string;
    default_groq_model: string;
    ai_provider_mode: string;
    ai_primary_provider: string;
    ai_fallback_provider: string;
    ai_rate_limit_per_minute: number;
    admin_emails_configured: number;
  } | null>(null);

  const isAdmin = Boolean(user?.is_admin);

  const loadProviders = () => {
    echoApi
      .listAiProviders()
      .then((res) => {
        setProviders(res.providers);
        setProviderNotice(res.pricing_notice || res.free_tier_notice);
      })
      .catch(() => {});
    if (isAdmin) {
      echoApi
        .getAdminProviderOverview()
        .then(setAdminOverview)
        .catch(() => setAdminOverview(null));
    }
  };

  useEffect(() => {
    let active = true;
    Promise.all([echoApi.listAiProviders(), echoApi.listEchoModes()])
      .then(([provRes, modesRes]) => {
        if (!active) return;
        setProviders(provRes.providers);
        setProviderNotice(provRes.pricing_notice || provRes.free_tier_notice);
        setEchoModesList(modesRes.modes);
      })
      .catch(() => {});
    if (isAdmin) {
      echoApi
        .getAdminProviderOverview()
        .then((ov) => {
          if (active) setAdminOverview(ov);
        })
        .catch(() => {});
    }
    return () => {
      active = false;
    };
  }, [isAdmin]);

  const handleSaveProfileAndAi = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setSaveFeedback(null);
    setSaveError(null);
    try {
      await echoApi.updateProfile({ display_name: displayName, occupation, bio });
      await echoApi.updateSettings({
        preferred_model: preferredModel || null,
        ai_provider: aiProvider,
        provider_mode: "manual",
        fallback_provider: "none",
        provider_priority_json: ["groq", "gemini"],
        preferred_groq_model: preferredGroqModel || null,
        auto_fallback_enabled: false,
        echo_mode: echoMode,
        camera_privacy_locked: cameraPrivacyLocked,
      });
      await refreshAll();
      loadProviders();
      setSaveFeedback("All AI provider priorities & settings saved.");
    } catch (err) {
      setSaveError(err instanceof Error ? err.message : "Could not save settings.");
    } finally {
      setSaving(false);
    }
  };

  const handleSaveGeminiKey = async (e: React.FormEvent) => {
    e.preventDefault();
    setGeminiTestMsg(null);
    setGeminiErrMsg(null);
    try {
      const res = await echoApi.saveGeminiKey(geminiKeyInput, validateLive);
      setGeminiKeyInput("");
      setGeminiTestMsg(
        `Saved encrypted Gemini key (${res.hint})${
          res.validation?.connected ? " · Verified with Gemini API" : ""
        }`
      );
      await refreshAll();
      loadProviders();
    } catch (err) {
      setGeminiErrMsg(err instanceof Error ? err.message : "Could not validate Gemini API key.");
    }
  };

  const handleSaveGroqKey = async (e: React.FormEvent) => {
    e.preventDefault();
    setGroqTestMsg(null);
    setGroqErrMsg(null);
    try {
      const res = await echoApi.saveGroqKey(groqKeyInput, validateLive);
      setGroqKeyInput("");
      setGroqTestMsg(
        `Saved encrypted Groq key (${res.hint})${
          res.validation?.connected ? " · Verified with Groq Cloud API" : ""
        }`
      );
      await refreshAll();
      loadProviders();
    } catch (err) {
      setGroqErrMsg(err instanceof Error ? err.message : "Could not validate Groq API key.");
    }
  };

  const handleExport = async () => {
    const data = await echoApi.exportData();
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "echo-account-export.json";
    a.click();
    URL.revokeObjectURL(url);
  };

  const geminiInfo = providers.gemini;
  const groqInfo = providers.groq;
  const sharedGeminiActive = Boolean(
    settings?.shared_gemini_configured || geminiInfo?.key_source === "environment"
  );
  const sharedGroqActive = Boolean(
    settings?.shared_groq_configured || groqInfo?.key_source === "environment"
  );
  const geminiReady = Boolean(settings?.gemini_key_configured || sharedGeminiActive);
  const groqReady = Boolean(settings?.groq_key_configured || sharedGroqActive);

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-3">
          <EchoLogo variant="mark" size={38} priority />
          <div>
            <h1 className="text-2xl font-semibold tracking-tight">AI Settings &amp; Workspace Preferences</h1>
            <p className="text-sm text-[var(--echo-fg-muted)]">
              Centralized Groq &amp; Google Gemini provider status, personal model preferences, and workspace privacy.
            </p>
          </div>
        </div>
        <Button size="sm" variant="secondary" onClick={loadProviders}>
          <RefreshCw className="h-3.5 w-3.5" /> Refresh Provider Status
        </Button>
      </div>

      {/* Centralized Provider Pricing & Access Banner */}
      <Card className="border-[var(--echo-border-strong)] bg-[var(--echo-bg-subtle)] p-4 text-xs text-[var(--echo-fg)] flex items-start gap-2.5">
        <Sparkles className="h-4 w-4 text-[var(--echo-accent)] shrink-0 mt-0.5" />
        <div>
          <span className="font-semibold">Provider Access &amp; Pricing: </span>
          {providerNotice}
        </div>
      </Card>

      {/* Live Multi-Provider Status Cards (Groq & Google Gemini) */}
      <div className="grid gap-4 md:grid-cols-2">
        {/* Groq Primary Shared Provider Status */}
        <Card className="p-5 space-y-3">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-sm font-semibold">
              <KeyRound className="h-4 w-4 text-[var(--echo-accent)]" />
              <span>Groq Cloud AI</span>
            </div>
            <Badge tone={groqReady ? "success" : "warning"}>
              {sharedGroqActive
                ? "Active · Primary (Shared)"
                : groqReady
                ? "Active · Primary"
                : "Admin Setup Needed"}
            </Badge>
          </div>
          <p className="text-xs text-[var(--echo-fg-muted)] leading-relaxed">
            {sharedGroqActive
              ? "ECHO's centralized Groq Cloud provider (default openai/gpt-oss-120b) is active. Every signed-in user can select Groq models in Chat without personal API keys."
              : groqReady
              ? "Connected via backend-encrypted vault override."
              : "Central backend GROQ_API_KEY is not configured yet. Please contact an administrator to activate ECHO."}
          </p>
          {isAdmin && (
            <div className="space-y-2 border-t border-[var(--echo-border)] pt-3">
              <div className="text-[11px] font-medium text-[var(--echo-fg)]">
                Administrator Management
              </div>
              <div className="flex flex-wrap gap-1.5">
                <Button
                  size="sm"
                  type="button"
                  variant="secondary"
                  onClick={async () => {
                    setGroqTestMsg("Testing central Groq provider...");
                    setGroqErrMsg(null);
                    try {
                      const r = await echoApi.adminTestConnection("groq");
                      if (r.connected) {
                        setGroqTestMsg(`Central Groq connected (${r.models?.length ?? 0} models reachable).`);
                      } else {
                        setGroqTestMsg(null);
                        setGroqErrMsg(r.error || "Central Groq connection failed.");
                      }
                    } catch (err) {
                      setGroqTestMsg(null);
                      setGroqErrMsg(err instanceof Error ? err.message : "Groq connection test failed.");
                    }
                  }}
                >
                  Test Server Connection
                </Button>
              </div>
              <form onSubmit={handleSaveGroqKey} className="space-y-2 pt-1">
                <Input
                  type="password"
                  value={groqKeyInput}
                  onChange={(e) => setGroqKeyInput(e.target.value)}
                  placeholder="Optional admin override Groq key..."
                  required
                />
                <div className="flex flex-wrap gap-1.5">
                  <Button size="sm" type="submit">Save Override Key</Button>
                  {settings?.groq_key_source === "user" && (
                    <Button
                      size="sm"
                      type="button"
                      variant="danger"
                      onClick={async () => {
                        setGroqErrMsg(null);
                        try {
                          await echoApi.clearGroqKey();
                          await refreshAll();
                          loadProviders();
                        } catch (err) {
                          setGroqErrMsg(err instanceof Error ? err.message : "Could not remove Groq override key.");
                        }
                      }}
                    >
                      Remove Override
                    </Button>
                  )}
                </div>
              </form>
            </div>
          )}
          {groqTestMsg && <p className="text-[11px] text-[var(--echo-success)]">{groqTestMsg}</p>}
          {groqErrMsg && <p className="text-[11px] text-[var(--echo-danger)]">{groqErrMsg}</p>}
        </Card>

        {/* Gemini Optional Shared Fallback Status */}
        <Card className="p-5 space-y-3">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-sm font-semibold">
              <KeyRound className="h-4 w-4 text-[var(--echo-accent)]" />
              <span>Google Gemini AI</span>
            </div>
            <Badge tone={geminiReady ? "success" : "warning"}>
              {sharedGeminiActive
                ? "Active (Shared)"
                : geminiReady
                ? "Active"
                : "Admin Setup Needed"}
            </Badge>
          </div>
          <p className="text-xs text-[var(--echo-fg-muted)] leading-relaxed">
            {sharedGeminiActive
              ? "ECHO's centralized Google Gemini provider is active. Users can select Gemini models directly in Chat without personal API keys."
              : geminiReady
              ? "Connected via backend-encrypted vault override."
              : "Central backend GEMINI_API_KEY is not configured yet. Please contact an administrator."}
          </p>
          {isAdmin && (
            <div className="space-y-2 border-t border-[var(--echo-border)] pt-3">
              <div className="text-[11px] font-medium text-[var(--echo-fg)]">
                Administrator Management
              </div>
              <div className="flex flex-wrap gap-1.5">
                <Button
                  size="sm"
                  type="button"
                  variant="secondary"
                  onClick={async () => {
                    setGeminiTestMsg("Testing central Gemini provider...");
                    setGeminiErrMsg(null);
                    try {
                      const r = await echoApi.adminTestConnection("gemini");
                      if (r.connected) {
                        setGeminiTestMsg(
                          `Central Gemini connected (${r.available_models_sample?.length ?? 0} models reachable).`
                        );
                      } else {
                        setGeminiTestMsg(null);
                        setGeminiErrMsg(r.error || "Central Gemini connection failed.");
                      }
                    } catch (err) {
                      setGeminiTestMsg(null);
                      setGeminiErrMsg(err instanceof Error ? err.message : "Gemini test failed.");
                    }
                  }}
                >
                  Test Server Connection
                </Button>
              </div>
              <form onSubmit={handleSaveGeminiKey} className="space-y-2 pt-1">
                <Input
                  type="password"
                  value={geminiKeyInput}
                  onChange={(e) => setGeminiKeyInput(e.target.value)}
                  placeholder="Optional admin override Gemini key..."
                  required
                />
                <div className="flex flex-wrap gap-1.5">
                  <Button size="sm" type="submit">Save Override Key</Button>
                  {settings?.gemini_key_source === "user" && (
                    <Button
                      size="sm"
                      type="button"
                      variant="danger"
                      onClick={async () => {
                        setGeminiErrMsg(null);
                        try {
                          await echoApi.clearGeminiKey();
                          await refreshAll();
                          loadProviders();
                        } catch (err) {
                          setGeminiErrMsg(err instanceof Error ? err.message : "Could not remove override key.");
                        }
                      }}
                    >
                      Remove Override
                    </Button>
                  )}
                </div>
              </form>
            </div>
          )}
          {geminiTestMsg && <p className="text-[11px] text-[var(--echo-success)]">{geminiTestMsg}</p>}
          {geminiErrMsg && <p className="text-[11px] text-[var(--echo-danger)]">{geminiErrMsg}</p>}
        </Card>
      </div>

      {isAdmin && (
        <div className="space-y-2 rounded-lg border border-[var(--echo-border)] bg-[var(--echo-bg-subtle)] p-3.5 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <label className="flex items-center gap-2 text-[var(--echo-fg-muted)] cursor-pointer">
              <input
                type="checkbox"
                checked={validateLive}
                onChange={(e) => setValidateLive(e.target.checked)}
              />
              Validate administrator override keys against live Gemini / Groq APIs before saving
            </label>
            {adminOverview && (
              <span className="text-[11px] text-[var(--echo-fg-muted)]">
                Server Rate Limit: {adminOverview.ai_rate_limit_per_minute} AI req/min/user · Default Model:{" "}
                <code>{adminOverview.default_gemini_model}</code>
              </span>
            )}
          </div>
        </div>
      )}

      {/* AI Provider Routing, Models, Modes & Profile */}
      <Card className="p-6 space-y-5">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold">AI Provider Priority, Models &amp; Workspace Profile</h2>
          <Button size="sm" variant="secondary" onClick={toggleTheme}>
            {theme === "dark" ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
            {theme === "dark" ? "Light Theme" : "Dark Theme"}
          </Button>
        </div>

        <form onSubmit={handleSaveProfileAndAi} className="space-y-4">
          {user && (
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[var(--echo-border)] bg-[var(--echo-bg-elevated)] p-3.5">
              <div className="flex items-center gap-3 min-w-0">
                {user.profile?.avatar_url && !avatarFailed ? (
                  <Image
                    src={user.profile.avatar_url}
                    alt={user.profile?.display_name || user.username}
                    width={40}
                    height={40}
                    unoptimized
                    referrerPolicy="no-referrer"
                    onError={() => setAvatarFailed(true)}
                    className="h-10 w-10 shrink-0 rounded-full object-cover border border-[var(--echo-border)]"
                  />
                ) : (
                  <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full border border-[var(--echo-accent)]/35 bg-[var(--echo-bg-surface)] text-sm font-semibold text-[var(--echo-accent)]">
                    {(user.profile?.display_name || user.username || "E").charAt(0).toUpperCase()}
                  </div>
                )}
                <div className="min-w-0">
                  <div className="truncate text-sm font-medium text-[var(--echo-fg)]">
                    {user.profile?.display_name || user.username}
                  </div>
                  <div className="truncate text-xs text-[var(--echo-fg-muted)]">{user.email}</div>
                </div>
              </div>
              <Badge tone={user.supabase_user_id ? "success" : "default"}>
                {user.supabase_user_id ? "Supabase Linked" : "Local Account"}
              </Badge>
            </div>
          )}

          <div className="grid gap-4 sm:grid-cols-3">
            <div className="space-y-1.5">
              <label className="text-xs text-[var(--echo-fg-muted)]">Selected AI Provider</label>
              <select
                value={aiProvider}
                onChange={(e) =>
                  setAiProvider(e.target.value as NonNullable<UserSettings["ai_provider"]>)
                }
                className="h-10 w-full rounded-xl border border-[var(--echo-border)] bg-[var(--echo-bg-elevated)] px-3 text-sm"
              >
                <option value="groq">Groq Cloud API</option>
                <option value="gemini">Google Gemini API</option>
              </select>
            </div>

            <div className="space-y-1.5">
              <label className="text-xs text-[var(--echo-fg-muted)]">Preferred Groq Model</label>
              <select
                value={preferredGroqModel}
                onChange={(e) => setPreferredGroqModel(e.target.value)}
                className="h-10 w-full rounded-xl border border-[var(--echo-border)] bg-[var(--echo-bg-elevated)] px-3 text-xs"
              >
                {(groqInfo?.models && groqInfo.models.length > 0
                  ? groqInfo.models
                  : [{ id: preferredGroqModel || "openai/gpt-oss-120b", label: preferredGroqModel || "GPT-OSS 120B" }]
                ).map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="space-y-1.5">
              <label className="text-xs text-[var(--echo-fg-muted)]">Preferred Gemini Model</label>
              <select
                value={preferredModel}
                onChange={(e) => setPreferredModel(e.target.value)}
                className="h-10 w-full rounded-xl border border-[var(--echo-border)] bg-[var(--echo-bg-elevated)] px-3 text-xs"
              >
                <option value="">Provider Default</option>
                {(geminiInfo?.models || []).map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.label}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-3">
            <div className="space-y-1.5">
              <label className="text-xs text-[var(--echo-fg-muted)]">Display Name</label>
              <Input
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
                required
              />
            </div>
            <div className="space-y-1.5">
              <label className="text-xs text-[var(--echo-fg-muted)]">Occupation / Focus</label>
              <Input
                value={occupation}
                onChange={(e) => setOccupation(e.target.value)}
                placeholder="Software Architect"
              />
            </div>
            <div className="space-y-1.5">
              <label className="text-xs text-[var(--echo-fg-muted)]">ECHO Operational Mode</label>
              <select
                value={echoMode}
                onChange={(e) =>
                  setEchoMode(e.target.value as NonNullable<UserSettings["echo_mode"]>)
                }
                className="h-10 w-full rounded-xl border border-[var(--echo-border)] bg-[var(--echo-bg-elevated)] px-3 text-xs"
              >
                <option value="auto">Auto-Detect Intent</option>
                {echoModesList.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.label}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="space-y-1.5">
            <label className="text-xs text-[var(--echo-fg-muted)]">Bio / Context Note</label>
            <Textarea
              rows={2}
              value={bio}
              onChange={(e) => setBio(e.target.value)}
              placeholder="Optional personal context..."
            />
          </div>

          <div className="space-y-2">
            <label className="flex items-center justify-between rounded-md border border-[var(--echo-border)] px-3.5 py-2.5 text-xs cursor-pointer">
              <span className="flex items-center gap-2">
                <CameraOff className="h-4 w-4 text-[var(--echo-success)]" />
                <span>Camera Privacy Lock (blocks camera capture &amp; covert monitoring)</span>
              </span>
              <input
                type="checkbox"
                checked={cameraPrivacyLocked}
                onChange={(e) => setCameraPrivacyLocked(e.target.checked)}
                className="accent-[var(--echo-accent)]"
              />
            </label>
          </div>

          {saveFeedback && <p className="text-xs text-[var(--echo-success)]">{saveFeedback}</p>}
          {saveError && <p className="text-xs text-[var(--echo-danger)]">{saveError}</p>}

          <Button type="submit" disabled={saving}>
            <Save className="h-4 w-4" /> {saving ? "Saving..." : "Save AI Provider & Profile Settings"}
          </Button>
        </form>
      </Card>

      {/* Data Privacy & Account Actions */}
      <Card className="p-6 space-y-4 border-rose-500/20">
        <div className="flex items-center gap-2 text-sm font-semibold">
          <ShieldAlert className="h-4 w-4 text-rose-400" />
          <span>Data Control &amp; Account</span>
        </div>
        <div className="flex flex-wrap gap-3">
          <Button variant="secondary" onClick={handleExport}>
            <Download className="h-4 w-4" /> Export All My Data (JSON)
          </Button>
          <Button
            variant="danger"
            onClick={async () => {
              if (window.confirm("Permanently delete your ECHO account and all stored data?")) {
                try {
                  await echoApi.deleteAccount();
                  await logout();
                } catch (err) {
                  setSaveError(err instanceof Error ? err.message : "Could not delete account.");
                }
              }
            }}
          >
            <Trash2 className="h-4 w-4" /> Delete Account
          </Button>
        </div>
      </Card>
    </div>
  );
}
