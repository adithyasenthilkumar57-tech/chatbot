"use client";

import React, { useEffect, useState } from "react";
import { CameraOff, Cpu, Download, KeyRound, Moon, Save, ShieldAlert, Sun, Trash2 } from "lucide-react";
import { useEcho } from "@/hooks/EchoProvider";
import { echoApi, EchoUser, UserSettings } from "@/services/api";
import { Badge, Button, Card, Input, Textarea } from "@/components/ui/primitives";

export default function SettingsPage() {
  const { user, settings, theme, toggleTheme, refreshAll, logout } = useEcho();
  return (
    <SettingsInner
      key={`${user?.id || "anon"}-${settings?.preferred_model || "default"}-${settings?.ai_provider || "gemini"}-${settings?.echo_mode || "auto"}`}
      user={user}
      settings={settings}
      theme={theme}
      toggleTheme={toggleTheme}
      refreshAll={refreshAll}
      logout={logout}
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
}: {
  user: EchoUser | null;
  settings: UserSettings | null;
  theme: "dark" | "light";
  toggleTheme: () => Promise<void>;
  refreshAll: () => Promise<void>;
  logout: () => Promise<void>;
}) {
  const [displayName, setDisplayName] = useState(user?.profile?.display_name || "");
  const [occupation, setOccupation] = useState(user?.profile?.occupation || "");
  const [bio, setBio] = useState(user?.profile?.bio || "");
  const [preferredModel, setPreferredModel] = useState(settings?.preferred_model || "");
  const [aiProvider, setAiProvider] = useState<"gemini" | "local_llm" | "custom_finetuned">(
    settings?.ai_provider || "gemini"
  );
  const [localLlmBaseUrl, setLocalLlmBaseUrl] = useState(
    settings?.local_llm_base_url || "http://127.0.0.1:11434/v1"
  );
  const [localLlmModel, setLocalLlmModel] = useState(settings?.local_llm_model || "llama3.1");
  const [echoMode, setEchoMode] = useState<NonNullable<UserSettings["echo_mode"]>>(
    settings?.echo_mode || "auto"
  );
  const [cameraPrivacyLocked, setCameraPrivacyLocked] = useState(
    settings?.camera_privacy_locked ?? true
  );
  const [echoModesList, setEchoModesList] = useState<
    Array<{ id: string; label: string; description: string }>
  >([]);
  const [localTestStatus, setLocalTestStatus] = useState<string | null>(null);
  const [models, setModels] = useState<Array<{ id: string; label: string }>>([]);

  const [apiKeyInput, setApiKeyInput] = useState("");
  const [validateLive, setValidateLive] = useState(true);
  const [keyStatus, setKeyStatus] = useState<string | null>(null);
  const [keyError, setKeyError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    let active = true;
    echoApi
      .listModels()
      .then((res) => {
        if (active) {
          setModels(res.configured_models.filter((m) => m.capabilities.includes("text")));
        }
      })
      .catch(() => {});
    echoApi
      .listEchoModes()
      .then((res) => {
        if (active) {
          setEchoModesList(res.modes);
        }
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, []);

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      await echoApi.updateProfile({ display_name: displayName, occupation, bio });
      await echoApi.updateSettings({
        preferred_model: preferredModel || null,
        ai_provider: aiProvider,
        local_llm_base_url: localLlmBaseUrl.trim() || null,
        local_llm_model: localLlmModel.trim() || null,
        echo_mode: echoMode,
        camera_privacy_locked: cameraPrivacyLocked,
      });
      await refreshAll();
    } finally {
      setSaving(false);
    }
  };

  const handleSaveApiKey = async (e: React.FormEvent) => {
    e.preventDefault();
    setKeyStatus(null);
    setKeyError(null);
    try {
      const res = await echoApi.saveGeminiKey(apiKeyInput, validateLive);
      setApiKeyInput("");
      setKeyStatus(
        `Saved encrypted key (${res.hint})${
          res.validation?.connected ? " · Verified with Gemini API" : ""
        }`
      );
      await refreshAll();
    } catch (err) {
      setKeyError(err instanceof Error ? err.message : "Could not validate Gemini API key.");
    }
  };

  const handleExport = async () => {
    const data = await echoApi.exportData();
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `echo-account-export.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Settings & Security</h1>
        <p className="text-sm text-[var(--echo-fg-muted)]">
          Manage your profile, Gemini API key vault, appearance theme, and privacy controls.
        </p>
      </div>

      {/* Gemini API Key Vault */}
      <Card className="p-6 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-sm font-semibold">
            <KeyRound className="h-4 w-4 text-violet-400" />
            <span>Google Gemini API Key Vault</span>
          </div>
          <Badge tone={settings?.gemini_key_configured ? "success" : "warning"}>
            {settings?.gemini_key_configured
              ? `Connected (${settings.gemini_key_source}: ${settings.gemini_key_hint})`
              : "Not Configured"}
          </Badge>
        </div>

        <p className="text-xs text-[var(--echo-fg-muted)]">
          Your API key is encrypted at rest in the Python backend and never stored in browser storage or client JavaScript. You may also set{" "}
          <code>GEMINI_API_KEY</code> in the backend <code>.env</code> file.
        </p>

        <form onSubmit={handleSaveApiKey} className="space-y-3">
          <div className="flex flex-col gap-2 sm:flex-row">
            <Input
              type="password"
              value={apiKeyInput}
              onChange={(e) => setApiKeyInput(e.target.value)}
              placeholder="Paste your Gemini API key"
              className="flex-1"
              required
            />
            <Button type="submit">Save & Encrypt Key</Button>
            {settings?.gemini_key_source === "user" && (
              <Button
                type="button"
                variant="danger"
                onClick={async () => {
                  await echoApi.clearGeminiKey();
                  await refreshAll();
                }}
              >
                Remove Key
              </Button>
            )}
          </div>
          <label className="flex items-center gap-2 text-xs text-[var(--echo-fg-muted)] cursor-pointer">
            <input
              type="checkbox"
              checked={validateLive}
              onChange={(e) => setValidateLive(e.target.checked)}
            />
            Validate connectivity against Google Gemini API before saving
          </label>
          {keyStatus && <p className="text-xs text-emerald-400">{keyStatus}</p>}
          {keyError && <p className="text-xs text-rose-400">{keyError}</p>}
        </form>
      </Card>

      {/* Profile & Default Model */}
      <Card className="p-6 space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold">Profile & Workspace Preferences</h2>
          <Button size="sm" variant="secondary" onClick={toggleTheme}>
            {theme === "dark" ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
            {theme === "dark" ? "Switch to Light Theme" : "Switch to Dark Theme"}
          </Button>
        </div>

        <form onSubmit={handleSaveProfile} className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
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
          </div>

          <div className="space-y-1.5">
            <label className="text-xs text-[var(--echo-fg-muted)]">Default Gemini Model</label>
            <select
              value={preferredModel}
              onChange={(e) => setPreferredModel(e.target.value)}
              className="h-10 w-full rounded-xl border border-[var(--echo-border)] bg-[var(--echo-bg-elevated)] px-3 text-sm"
            >
              <option value="">System Default (from backend .env)</option>
              {models.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.label}
                </option>
              ))}
            </select>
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

          {/* Modular AI Provider & Operational Mode Controls */}
          <div className="space-y-4 border-t border-[var(--echo-border)] pt-4">
            <div className="flex items-center gap-2 text-xs font-semibold">
              <Cpu className="h-4 w-4 text-sky-400" />
              <span>Modular AI Brain & Operational Modes</span>
            </div>

            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-1.5">
                <label className="text-xs text-[var(--echo-fg-muted)]">Primary AI Provider</label>
                <select
                  value={aiProvider}
                  onChange={(e) =>
                    setAiProvider(e.target.value as "gemini" | "local_llm" | "custom_finetuned")
                  }
                  className="h-10 w-full rounded-xl border border-[var(--echo-border)] bg-[var(--echo-bg-elevated)] px-3 text-sm"
                >
                  <option value="gemini">Google Gemini API (Default Brain)</option>
                  <option value="local_llm">Local Open-Weight LLM (Ollama / LM Studio)</option>
                  <option value="custom_finetuned">Custom Fine-Tuned Model Endpoint</option>
                </select>
              </div>

              <div className="space-y-1.5">
                <label className="text-xs text-[var(--echo-fg-muted)]">ECHO Operational Mode</label>
                <select
                  value={echoMode}
                  onChange={(e) =>
                    setEchoMode(e.target.value as NonNullable<UserSettings["echo_mode"]>)
                  }
                  className="h-10 w-full rounded-xl border border-[var(--echo-border)] bg-[var(--echo-bg-elevated)] px-3 text-sm"
                >
                  <option value="auto">Auto-Detect Intent (Recommended)</option>
                  {echoModesList.map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.label}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {aiProvider !== "gemini" && (
              <div className="rounded-2xl border border-[var(--echo-border)] bg-[var(--echo-bg-subtle)]/50 p-4 space-y-3">
                <div className="grid gap-3 sm:grid-cols-2">
                  <div className="space-y-1">
                    <label className="text-xs text-[var(--echo-fg-muted)]">OpenAI-Compatible Base URL</label>
                    <Input
                      value={localLlmBaseUrl}
                      onChange={(e) => setLocalLlmBaseUrl(e.target.value)}
                      placeholder="http://127.0.0.1:11434/v1"
                    />
                  </div>
                  <div className="space-y-1">
                    <label className="text-xs text-[var(--echo-fg-muted)]">Local / Custom Model ID</label>
                    <Input
                      value={localLlmModel}
                      onChange={(e) => setLocalLlmModel(e.target.value)}
                      placeholder="llama3.1"
                    />
                  </div>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <Button
                    type="button"
                    size="sm"
                    variant="secondary"
                    onClick={async () => {
                      setLocalTestStatus("Checking local endpoint...");
                      const res = await echoApi.testLocalLlm(localLlmBaseUrl);
                      setLocalTestStatus(
                        res.connected
                          ? `Connected! Discovered ${res.models?.length ?? 0} model(s): ${(res.models || []).slice(0, 4).join(", ")}`
                          : `Offline / unreachable (${res.error || "check server"})`
                      );
                    }}
                  >
                    Test Endpoint
                  </Button>
                  {localTestStatus && (
                    <span className="text-xs text-[var(--echo-fg-muted)]">{localTestStatus}</span>
                  )}
                </div>
              </div>
            )}

            <label className="flex items-center justify-between rounded-xl border border-[var(--echo-border)] px-3.5 py-2.5 text-xs cursor-pointer">
              <span className="flex items-center gap-2">
                <CameraOff className="h-4 w-4 text-emerald-400" />
                <span>Camera Privacy Lock (blocks camera capture & prevents covert monitoring)</span>
              </span>
              <input
                type="checkbox"
                checked={cameraPrivacyLocked}
                onChange={(e) => setCameraPrivacyLocked(e.target.checked)}
                className="accent-violet-500"
              />
            </label>
          </div>

          <Button type="submit" disabled={saving}>
            <Save className="h-4 w-4" /> {saving ? "Saving..." : "Save Profile & AI Settings"}
          </Button>
        </form>
      </Card>

      {/* Data Privacy & Account Actions */}
      <Card className="p-6 space-y-4 border-rose-500/20">
        <div className="flex items-center gap-2 text-sm font-semibold">
          <ShieldAlert className="h-4 w-4 text-rose-400" />
          <span>Data Control & Account</span>
        </div>
        <div className="flex flex-wrap gap-3">
          <Button variant="secondary" onClick={handleExport}>
            <Download className="h-4 w-4" /> Export All My Data (JSON)
          </Button>
          <Button
            variant="danger"
            onClick={async () => {
              if (window.confirm("Permanently delete your ECHO account and all stored data?")) {
                await echoApi.deleteAccount();
                await logout();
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
