"use client";

import React, { useEffect, useState } from "react";
import Image from "next/image";
import {
  CameraOff,
  Cpu,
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
import { Badge, Button, Card, Input, Textarea } from "@/components/ui/primitives";

export default function SettingsPage() {
  const { user, settings, theme, toggleTheme, refreshAll, logout } = useEcho();
  const [saveFeedback, setSaveFeedback] = useState<string | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);
  return (
    <SettingsInner
      key={`${user?.id || "anon"}-${settings?.preferred_model || ""}-${settings?.preferred_groq_model || ""}-${settings?.ai_provider || "gemini"}-${settings?.provider_mode || "auto"}`}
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
  const [freeTierNotice, setFreeTierNotice] = useState<string>(
    "Free API tiers are subject to provider rate limits and quotas. ECHO never enables paid billing or auto-upgrades to paid models."
  );
  const [providerMode, setProviderMode] = useState<"auto" | "manual">(
    settings?.provider_mode || "auto"
  );
  const [aiProvider, setAiProvider] = useState<NonNullable<UserSettings["ai_provider"]>>(
    settings?.ai_provider || "gemini"
  );
  const [fallbackProvider, setFallbackProvider] = useState<NonNullable<UserSettings["fallback_provider"]>>(
    settings?.fallback_provider || "groq"
  );
  const [autoFallbackEnabled, setAutoFallbackEnabled] = useState<boolean>(
    settings?.auto_fallback_enabled ?? true
  );
  const [preferredModel, setPreferredModel] = useState(settings?.preferred_model || "");
  const [preferredGroqModel, setPreferredGroqModel] = useState(
    settings?.preferred_groq_model || "llama-3.3-70b-versatile"
  );
  const [ollamaBaseUrl, setOllamaBaseUrl] = useState(
    settings?.ollama_base_url || "http://localhost:11434"
  );
  const [ollamaModel, setOllamaModel] = useState(settings?.ollama_model || "");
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

  const [ollamaTestMsg, setOllamaTestMsg] = useState<string | null>(null);
  const [validateLive, setValidateLive] = useState(true);
  const [saving, setSaving] = useState(false);
  const [avatarFailed, setAvatarFailed] = useState(false);

  const loadProviders = () => {
    echoApi
      .listAiProviders()
      .then((res) => {
        setProviders(res.providers);
        setFreeTierNotice(res.free_tier_notice);
      })
      .catch(() => {});
  };

  useEffect(() => {
    let active = true;
    Promise.all([echoApi.listAiProviders(), echoApi.listEchoModes()])
      .then(([provRes, modesRes]) => {
        if (!active) return;
        setProviders(provRes.providers);
        setFreeTierNotice(provRes.free_tier_notice);
        setEchoModesList(modesRes.modes);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, []);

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
        provider_mode: providerMode,
        fallback_provider: fallbackProvider,
        provider_priority_json: [aiProvider, fallbackProvider, "ollama"].filter(
          (v, idx, arr) => v !== "none" && arr.indexOf(v) === idx
        ),
        preferred_groq_model: preferredGroqModel || null,
        ollama_base_url: ollamaBaseUrl.trim() || "http://localhost:11434",
        ollama_model: ollamaModel || null,
        auto_fallback_enabled: autoFallbackEnabled,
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
  const ollamaInfo = providers.ollama;

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">AI Settings Dashboard &amp; Security Vault</h1>
          <p className="text-sm text-[var(--echo-fg-muted)]">
            Configure Google Gemini, Groq Cloud, Local Ollama fallback, backend-encrypted keys, and privacy.
          </p>
        </div>
        <Button size="sm" variant="secondary" onClick={loadProviders}>
          <RefreshCw className="h-3.5 w-3.5" /> Refresh Provider Status
        </Button>
      </div>

      {/* Strict Free-Tier Budget Banner */}
      <Card className="border-[var(--echo-border-strong)] bg-[var(--echo-bg-subtle)] p-4 text-xs text-[var(--echo-fg)] flex items-start gap-2.5">
        <Sparkles className="h-4 w-4 text-[var(--echo-accent)] shrink-0 mt-0.5" />
        <div>
          <span className="font-semibold">Zero Unexpected Paid Upgrades: </span>
          {freeTierNotice}
        </div>
      </Card>

      {/* Live Multi-Provider Status Cards */}
      <div className="grid gap-4 md:grid-cols-3">
        {/* Gemini Status & Key Vault */}
        <Card className="p-5 space-y-3">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-sm font-semibold">
              <KeyRound className="h-4 w-4 text-[var(--echo-accent)]" />
              <span>Google Gemini API</span>
            </div>
            <Badge tone={settings?.gemini_key_configured ? "success" : "warning"}>
              {settings?.gemini_key_configured
                ? `Configured (${settings.gemini_key_source})`
                : "Not Configured"}
            </Badge>
          </div>
          <p className="text-[11px] text-[var(--echo-fg-muted)]">
            Hint: <code>{settings?.gemini_key_hint || "None"}</code> (env <code>GEMINI_API_KEY</code> or Vault)
          </p>
          <form onSubmit={handleSaveGeminiKey} className="space-y-2">
            <Input
              type="password"
              value={geminiKeyInput}
              onChange={(e) => setGeminiKeyInput(e.target.value)}
              placeholder="Paste GEMINI_API_KEY..."
              required
            />
            <div className="flex flex-wrap gap-1.5">
              <Button size="sm" type="submit">Save Key</Button>
              <Button
                size="sm"
                type="button"
                variant="secondary"
                onClick={async () => {
                  setGeminiTestMsg("Testing Gemini API...");
                  setGeminiErrMsg(null);
                  try {
                    const r = await echoApi.testAiConnection("gemini");
                    if (r.connected) setGeminiTestMsg(`Connected! ${r.models?.length ?? 0} models reachable.`);
                    else {
                      setGeminiTestMsg(null);
                      setGeminiErrMsg(r.error || "Gemini connection failed.");
                    }
                  } catch (err) {
                    setGeminiTestMsg(null);
                    setGeminiErrMsg(err instanceof Error ? err.message : "Gemini test failed.");
                  }
                }}
              >
                Test Connection
              </Button>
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
                      setGeminiErrMsg(err instanceof Error ? err.message : "Could not remove Gemini key.");
                    }
                  }}
                >
                  Remove
                </Button>
              )}
            </div>
          </form>
          {geminiTestMsg && <p className="text-[11px] text-[var(--echo-success)]">{geminiTestMsg}</p>}
          {geminiErrMsg && <p className="text-[11px] text-[var(--echo-danger)]">{geminiErrMsg}</p>}
        </Card>

        {/* Groq Status & Key Vault */}
        <Card className="p-5 space-y-3">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-sm font-semibold">
              <KeyRound className="h-4 w-4 text-[var(--echo-accent)]" />
              <span>Groq Cloud API</span>
            </div>
            <Badge tone={settings?.groq_key_configured ? "success" : "warning"}>
              {settings?.groq_key_configured
                ? `Configured (${settings.groq_key_source})`
                : "Needs GROQ_API_KEY"}
            </Badge>
          </div>
          <p className="text-[11px] text-[var(--echo-fg-muted)]">
            Hint: <code>{settings?.groq_key_hint || "None"}</code> (env <code>GROQ_API_KEY</code> or Vault)
          </p>
          <form onSubmit={handleSaveGroqKey} className="space-y-2">
            <Input
              type="password"
              value={groqKeyInput}
              onChange={(e) => setGroqKeyInput(e.target.value)}
              placeholder="Paste GROQ_API_KEY (never paste into chat)..."
              required
            />
            <div className="flex flex-wrap gap-1.5">
              <Button size="sm" type="submit">Save Key</Button>
              <Button
                size="sm"
                type="button"
                variant="secondary"
                onClick={async () => {
                  setGroqTestMsg("Testing Groq API...");
                  setGroqErrMsg(null);
                  try {
                    const r = await echoApi.testAiConnection("groq");
                    if (r.connected) setGroqTestMsg(`Connected! Live catalogue: ${r.models?.length ?? 0} models.`);
                    else {
                      setGroqTestMsg(null);
                      setGroqErrMsg(r.error || "Groq connection failed.");
                    }
                  } catch (err) {
                    setGroqTestMsg(null);
                    setGroqErrMsg(err instanceof Error ? err.message : "Groq connection test failed.");
                  }
                }}
              >
                Test Connection
              </Button>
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
                      setGroqErrMsg(err instanceof Error ? err.message : "Could not remove Groq key.");
                    }
                  }}
                >
                  Remove
                </Button>
              )}
            </div>
          </form>
          {groqTestMsg && <p className="text-[11px] text-[var(--echo-success)]">{groqTestMsg}</p>}
          {groqErrMsg && <p className="text-[11px] text-[var(--echo-danger)]">{groqErrMsg}</p>}
        </Card>

        {/* Local Ollama Card */}
        <Card className="p-5 space-y-3">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-sm font-semibold">
              <Cpu className="h-4 w-4 text-emerald-400" />
              <span>Local Ollama</span>
            </div>
            <Badge tone={ollamaInfo?.connected ? "success" : "default"}>
              {ollamaInfo?.connected ? `${ollamaInfo.models?.length ?? 0} Models Ready` : "Offline / Not Running"}
            </Badge>
          </div>
          <p className="text-[11px] text-[var(--echo-fg-muted)]">
            Zero-cost offline fallback via <code>OLLAMA_BASE_URL</code>. Only activates when running locally.
          </p>
          <Input
            value={ollamaBaseUrl}
            onChange={(e) => setOllamaBaseUrl(e.target.value)}
            placeholder="http://localhost:11434"
          />
          <Button
            size="sm"
            type="button"
            variant="secondary"
            onClick={async () => {
              setOllamaTestMsg("Detecting Ollama...");
              try {
                const r = await echoApi.testAiConnection("ollama", ollamaBaseUrl);
                setOllamaTestMsg(
                  r.connected
                    ? `Running! Found: ${(r.models || []).slice(0, 4).join(", ") || "no models pulled yet"}`
                    : r.error || "Ollama not reachable locally."
                );
                loadProviders();
              } catch (err) {
                setOllamaTestMsg(err instanceof Error ? err.message : "Could not probe Ollama.");
              }
            }}
          >
            Test Local Ollama
          </Button>
          {(ollamaTestMsg || ollamaInfo?.last_error) && (
            <p className={`text-[11px] ${ollamaInfo?.connected ? "text-[var(--echo-success)]" : "text-[var(--echo-fg-muted)]"}`}>
              {ollamaTestMsg || ollamaInfo?.last_error}
            </p>
          )}
        </Card>
      </div>

      <label className="flex items-center gap-2 text-xs text-[var(--echo-fg-muted)] cursor-pointer">
        <input
          type="checkbox"
          checked={validateLive}
          onChange={(e) => setValidateLive(e.target.checked)}
        />
        Validate new API keys against live Gemini / Groq APIs before saving
      </label>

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
              <label className="text-xs text-[var(--echo-fg-muted)]">Provider Switching Mode</label>
              <select
                value={providerMode}
                onChange={(e) => setProviderMode(e.target.value as "auto" | "manual")}
                className="h-10 w-full rounded-xl border border-[var(--echo-border)] bg-[var(--echo-bg-elevated)] px-3 text-sm"
              >
                <option value="auto">Automatic Failover (Recommended)</option>
                <option value="manual">Manual Provider Only</option>
              </select>
            </div>

            <div className="space-y-1.5">
              <label className="text-xs text-[var(--echo-fg-muted)]">Primary AI Provider</label>
              <select
                value={aiProvider}
                onChange={(e) =>
                  setAiProvider(e.target.value as NonNullable<UserSettings["ai_provider"]>)
                }
                className="h-10 w-full rounded-xl border border-[var(--echo-border)] bg-[var(--echo-bg-elevated)] px-3 text-sm"
              >
                <option value="gemini">Google Gemini API</option>
                <option value="groq">Groq Cloud API</option>
                <option value="ollama">Local Ollama</option>
              </select>
            </div>

            <div className="space-y-1.5">
              <label className="text-xs text-[var(--echo-fg-muted)]">Backup Provider</label>
              <select
                value={fallbackProvider}
                onChange={(e) =>
                  setFallbackProvider(
                    e.target.value as NonNullable<UserSettings["fallback_provider"]>
                  )
                }
                className="h-10 w-full rounded-xl border border-[var(--echo-border)] bg-[var(--echo-bg-elevated)] px-3 text-sm"
              >
                <option value="groq">Groq Cloud API</option>
                <option value="gemini">Google Gemini API</option>
                <option value="ollama">Local Ollama</option>
                <option value="none">None</option>
              </select>
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-3">
            <div className="space-y-1.5">
              <label className="text-xs text-[var(--echo-fg-muted)]">Default Gemini Model</label>
              <select
                value={preferredModel}
                onChange={(e) => setPreferredModel(e.target.value)}
                className="h-10 w-full rounded-xl border border-[var(--echo-border)] bg-[var(--echo-bg-elevated)] px-3 text-xs"
              >
                <option value="">System Default (.env)</option>
                {(geminiInfo?.models || []).map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="space-y-1.5">
              <label className="text-xs text-[var(--echo-fg-muted)]">Default Groq Model</label>
              <select
                value={preferredGroqModel}
                onChange={(e) => setPreferredGroqModel(e.target.value)}
                className="h-10 w-full rounded-xl border border-[var(--echo-border)] bg-[var(--echo-bg-elevated)] px-3 text-xs"
              >
                {(groqInfo?.models && groqInfo.models.length > 0
                  ? groqInfo.models
                  : [{ id: preferredGroqModel || "llama-3.3-70b-versatile", label: preferredGroqModel || "Llama 3.3 70B Versatile" }]
                ).map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="space-y-1.5">
              <label className="text-xs text-[var(--echo-fg-muted)]">Default Ollama Model</label>
              <select
                value={ollamaModel}
                onChange={(e) => setOllamaModel(e.target.value)}
                className="h-10 w-full rounded-xl border border-[var(--echo-border)] bg-[var(--echo-bg-elevated)] px-3 text-xs"
              >
                <option value="">First Installed Model</option>
                {(ollamaInfo?.models || []).map((m) => (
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
            <label className="flex items-center justify-between rounded-xl border border-[var(--echo-border)] px-3.5 py-2.5 text-xs cursor-pointer">
              <span>Automatic Fallback on Quota / Rate Limit / Temporary Server Failure</span>
              <input
                type="checkbox"
                checked={autoFallbackEnabled}
                onChange={(e) => setAutoFallbackEnabled(e.target.checked)}
                className="accent-[var(--echo-accent)]"
              />
            </label>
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
