"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowRight } from "lucide-react";
import { useEcho } from "@/hooks/EchoProvider";
import { AnimationState, ApiError, echoApi } from "@/services/api";
import { VectorCharacterRig } from "@/components/character/VectorCharacterRig";
import { Button, Input } from "@/components/ui/primitives";

export default function LoginPage() {
  const router = useRouter();
  const { user, loading, login } = useEcho();
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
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
    : "IDLE";

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await login(identifier, password);
      router.push("/");
    } catch (err) {
      let msg = err instanceof Error ? err.message : "Failed to sign in.";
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
      {/* Architectural Left Brand Panel */}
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
              Personal AI Operating Assistant
            </p>
            <h2 className="text-2xl font-semibold tracking-tight leading-snug">
              Natural intelligence with live voice, memory, and authorized desktop execution.
            </h2>
            <p className="text-sm text-[#9ca3af] leading-relaxed">
              Multi-model routing across Gemini, Groq, and local Ollama backed by strict permission controls.
            </p>
          </div>
        </div>

        <div className="text-xs text-[#9ca3af]">
          Encrypted Key Vault · Least-Privilege Architecture
        </div>
      </div>

      {/* Main Auth Form */}
      <div className="flex items-center justify-center p-6 sm:p-10 bg-[var(--echo-bg)]">
        <div className="w-full max-w-sm space-y-7">
          <div className="space-y-2">
            <div className="lg:hidden flex items-center gap-2.5 mb-4">
              <div className="flex h-7 w-7 items-center justify-center rounded-md border border-sky-400/35 bg-[#121722]">
                <span className="h-2 w-2 rounded-full bg-sky-400" />
              </div>
              <span className="text-sm font-semibold">ECHO</span>
            </div>
            <h1 className="text-2xl font-semibold tracking-tight text-[var(--echo-fg)]">
              Sign in to ECHO
            </h1>
            <p className="text-sm text-[var(--echo-fg-muted)]">
              Enter your credentials to resume your workspace.
            </p>
          </div>

          {backendNotice && (
            <div className="rounded-md border border-[var(--echo-danger)]/30 bg-[var(--echo-danger)]/10 px-3 py-2 text-xs text-[var(--echo-danger)]">
              {backendNotice}
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="space-y-1.5">
              <label className="text-xs font-medium text-[var(--echo-fg)]">
                Email or Username
              </label>
              <Input
                value={identifier}
                onChange={(e) => setIdentifier(e.target.value)}
                placeholder="alex@example.com"
                required
              />
            </div>

            <div className="space-y-1.5">
              <label className="text-xs font-medium text-[var(--echo-fg)]">
                Password
              </label>
              <Input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                required
              />
            </div>

            {error && (
              <div className="rounded-md border border-[var(--echo-danger)]/30 bg-[var(--echo-danger)]/10 px-3 py-2 text-xs text-[var(--echo-danger)]">
                {error}
              </div>
            )}

            <Button type="submit" variant="accent" className="w-full" disabled={submitting}>
              {submitting ? "Signing in..." : "Sign In"}
              {!submitting && <ArrowRight className="h-4 w-4" />}
            </Button>
          </form>

          <p className="text-xs text-[var(--echo-fg-muted)]">
            New to ECHO?{" "}
            <Link href="/register" className="font-medium text-[var(--echo-accent)] hover:underline">
              Create an account
            </Link>
          </p>
        </div>
      </div>
    </div>
  );
}
