"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEcho } from "@/hooks/EchoProvider";
import { AnimationState, echoApi } from "@/services/api";
import { VectorCharacterRig } from "@/components/character/VectorCharacterRig";
import { Button, Card, Input } from "@/components/ui/primitives";

export default function RegisterPage() {
  const router = useRouter();
  const { user, loading, register } = useEcho();
  const [email, setEmail] = useState("");
  const [username, setUsername] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [ephemeralNotice, setEphemeralNotice] = useState(false);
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
        if (active && h?.vercel_ephemeral_sqlite_warning) {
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
      setError(err instanceof Error ? err.message : "Could not register account.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center p-6">
      <Card className="w-full max-w-md p-8 space-y-5">
        <div className="flex flex-col items-center text-center space-y-2">
          <VectorCharacterRig state={charState} intensity="balanced" speakingAmplitude={0} size={126} />
          <h1 className="text-2xl font-semibold tracking-tight">Create your ECHO space</h1>
          <p className="text-sm text-[var(--echo-fg-muted)]">
            Your AI companion, memory vault, and desktop workspace.
          </p>
        </div>

        {ephemeralNotice && (
          <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 px-3.5 py-2 text-[11px] text-amber-200">
            Heads up: Connect a PostgreSQL <code>DATABASE_URL</code> in Vercel Project Settings for persistent multi-instance accounts.
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="space-y-1.5">
            <label className="text-xs font-medium text-[var(--echo-fg-muted)]">Email</label>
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
              <label className="text-xs font-medium text-[var(--echo-fg-muted)]">Username</label>
              <Input
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder="alex_dev"
                minLength={3}
                required
              />
            </div>
            <div className="space-y-1.5">
              <label className="text-xs font-medium text-[var(--echo-fg-muted)]">Display Name</label>
              <Input
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
                placeholder="Alex"
              />
            </div>
          </div>

          <div className="space-y-1.5">
            <label className="text-xs font-medium text-[var(--echo-fg-muted)]">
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
            <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 px-3.5 py-2 text-xs text-rose-300">
              {error}
            </div>
          )}

          <Button type="submit" className="w-full" disabled={submitting}>
            {submitting ? "Creating Space..." : "Create Account"}
          </Button>
        </form>

        <p className="text-center text-xs text-[var(--echo-fg-muted)]">
          Already have an account?{" "}
          <Link href="/login" className="font-medium text-sky-400 hover:underline">
            Sign in
          </Link>
        </p>
      </Card>
    </div>
  );
}
