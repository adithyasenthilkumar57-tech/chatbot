"use client";

import React, { useEffect, useState } from "react";
import { Download, KeyRound, Moon, Save, ShieldAlert, Sun, Trash2 } from "lucide-react";
import { useEcho } from "@/hooks/EchoProvider";
import { echoApi, EchoUser, UserSettings } from "@/services/api";
import { Badge, Button, Card, Input, Textarea } from "@/components/ui/primitives";

export default function SettingsPage() {
  const { user, settings, theme, toggleTheme, refreshAll, logout } = useEcho();
  return (
    <SettingsInner
      key={`${user?.id || "anon"}-${settings?.preferred_model || "default"}`}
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
    return () => {
      active = false;
    };
  }, []);

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      await echoApi.updateProfile({ display_name: displayName, occupation, bio });
      await echoApi.updateSettings({ preferred_model: preferredModel || null });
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
              placeholder="Paste your Gemini API key (AIza...)"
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
              <option value="">System Default (gemini-4-hydrogen)</option>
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

          <Button type="submit" disabled={saving}>
            <Save className="h-4 w-4" /> {saving ? "Saving..." : "Save Profile"}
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
