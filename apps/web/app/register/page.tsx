"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowRight } from "lucide-react";
import { useEcho } from "@/hooks/EchoProvider";
import { AnimationState, ApiError, echoApi } from "@/services/api";
import { VectorCharacterRig } from "@/components/character/VectorCharacterRig";
import { Button, Input } from "@/components/ui/primitives";

export default function RegisterPage() {
  const router = useRouter();
  const { user, loading, register } = useEcho();
  const [email, setEmail] = useState("");
  const [username, setUsername] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [ephemeralNotice, setEphemeralNotice] = useState(false);
  const [backendNotice, setBackendNotice] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (!loading && user) {
      router.replace("/");
    }
  }, [loading, user, router]);

  useEffect(() => {
    let active = true;
    echoApi
      .health()
      .then((h) => {
        if (!active) return;
        if (h?.database_ready === false && h?.database_error) {
          setBackendNotice(h.database_error);
        } else if (h?.vercel_ephemeral_sqlite_warning) {
          setEphemeralNotice(true);
        }
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, []);

  const charState: AnimationState = submitting
    ? "THINKING"
    : error
    ? "CONFUSED"
    : "HAPPY";

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await register({
        email,
        username,
        password,
        display_name: displayName || username,
      });
      router.push("/");
    } catch (err) {
      let msg = err instanceof Error ? err.message : "Could not register account.";
      const status = (err as ApiError)?.status;
      if (status && status >= 500) {
        const health = await echoApi.health().catch(() => null);
        if (health?.database_ready === false && health?.database_error) {
          msg = health.database_error;
        }
      }
      setError(msg);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="grid min-h-screen lg:grid-cols-[440px_1fr]">
      <div className="hidden lg:flex flex-col justify-between bg-[#0d0e12] text-[#f3f4f6] p-10 border-r border-white/10">
        <div className="flex items-center gap-3">
          <div className="flex h-8 w-8 items-center justify-center rounded-md border border-sky-400/35 bg-[#121722] text-sky-400">
            <span className="h-2.5 w-2.5 rounded-full bg-sky-400" />
          </div>
          <span className="text-sm font-semibold tracking-tight">ECHO</span>
        </div>

        <div className="space-y-6">
          <div className="inline-block rounded-xl border border-white/10 bg-[#13161f] p-4">
            <VectorCharacterRig state={charState} intensity="balanced" speakingAmplitude={0} size={136} />
          </div>
          <div className="space-y-2">
            <p className="text-xs font-semibold uppercase tracking-[0.14em] text-[var(--echo-accent)]">
              Create Workspace
            </p>
            <h2 className="text-2xl font-semibold tracking-tight leading-snug">
              Configure your AI assistant, structured memory, and desktop tools.
            </h2>
            <p className="text-sm text-[#9ca3af] leading-relaxed">
              Your memories, tasks, projects, and encrypted provider keys stay strictly isolated to your workspace.
            </p>
          </div>
        </div>

        <div className="text-xs text-[#9ca3af]">ECHO Operating Assistant</div>
      </div>

      <div className="flex items-center justify-center p-6 sm:p-10 bg-[var(--echo-bg)]">
        <div className="w-full max-w-sm space-y-6">
          <div className="space-y-2">
            <div className="lg:hidden flex items-center gap-2.5 mb-4">
              <div className="flex h-7 w-7 items-center justify-center rounded-md border border-sky-400/35 bg-[#121722]">
                <span className="h-2 w-2 rounded-full bg-sky-400" />
              </div>
              <span className="text-sm font-semibold">ECHO</span>
            </div>
            <h1 className="text-2xl font-semibold tracking-tight text-[var(--echo-fg)]">
              Create your account
            </h1>
            <p className="text-sm text-[var(--echo-fg-muted)]">
              Set up your personal ECHO workspace.
            </p>
          </div>

          {backendNotice && (
            <div className="rounded-md border border-[var(--echo-danger)]/30 bg-[var(--echo-danger)]/10 px-3 py-2 text-xs text-[var(--echo-danger)]">
              {backendNotice}
            </div>
          )}

          {ephemeralNotice && !backendNotice && (
            <div className="rounded-md border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-xs text-[var(--echo-warning)]">
              Configure a persistent PostgreSQL <code>DATABASE_URL</code> for multi-instance deployment storage.
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="space-y-1.5">
              <label className="text-xs font-medium text-[var(--echo-fg)]">Email</label>
              <Input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@example.com"
                required
              />
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div className="space-y-1.5">
                <label className="text-xs font-medium text-[var(--echo-fg)]">Username</label>
                <Input
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  placeholder="alex_dev"
                  minLength={3}
                  required
                />
              </div>
              <div className="space-y-1.5">
                <label className="text-xs font-medium text-[var(--echo-fg)]">Display Name</label>
                <Input
                  value={displayName}
                  onChange={(e) => setDisplayName(e.target.value)}
                  placeholder="Alex"
                />
              </div>
            </div>

            <div className="space-y-1.5">
              <label className="text-xs font-medium text-[var(--echo-fg)]">
                Password (min 8 chars)
              </label>
              <Input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="At least 8 characters"
                minLength={8}
                required
              />
            </div>

            {error && (
              <div className="rounded-md border border-[var(--echo-danger)]/30 bg-[var(--echo-danger)]/10 px-3 py-2 text-xs text-[var(--echo-danger)]">
                {error}
              </div>
            )}

            <Button type="submit" variant="accent" className="w-full" disabled={submitting}>
              {submitting ? "Creating Workspace..." : "Create Account"}
              {!submitting && <ArrowRight className="h-4 w-4" />}
            </Button>
          </form>

          <p className="text-xs text-[var(--echo-fg-muted)]">
            Already have an account?{" "}
            <Link href="/login" className="font-medium text-[var(--echo-accent)] hover:underline">
              Sign in
            </Link>
          </p>
        </div>
      </div>
    </div>
  );
}
