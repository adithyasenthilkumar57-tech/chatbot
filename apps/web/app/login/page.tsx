"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEcho } from "@/hooks/EchoProvider";
import { AnimationState } from "@/services/api";
import { VectorCharacterRig } from "@/components/character/VectorCharacterRig";
import { Button, Card, Input } from "@/components/ui/primitives";

export default function LoginPage() {
  const router = useRouter();
  const { user, loading, login } = useEcho();
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (!loading && user) {
      router.replace("/");
    }
  }, [loading, user, router]);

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
      setError(err instanceof Error ? err.message : "Failed to sign in.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center p-6">
      <Card className="w-full max-w-md p-8 space-y-5">
        <div className="flex flex-col items-center text-center space-y-2">
          <VectorCharacterRig state={charState} intensity="balanced" speakingAmplitude={0} size={126} />
          <h1 className="text-2xl font-semibold tracking-tight">Welcome back to ECHO</h1>
          <p className="text-sm text-[var(--echo-fg-muted)]">
            Your living AI companion is waiting.
          </p>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="space-y-1.5">
            <label className="text-xs font-medium text-[var(--echo-fg-muted)]">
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
            <label className="text-xs font-medium text-[var(--echo-fg-muted)]">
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
            <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 px-3.5 py-2 text-xs text-rose-300">
              {error}
            </div>
          )}

          <Button type="submit" className="w-full" disabled={submitting}>
            {submitting ? "Signing in..." : "Sign In"}
          </Button>
        </form>

        <p className="text-center text-xs text-[var(--echo-fg-muted)]">
          New to ECHO?{" "}
          <Link href="/register" className="font-medium text-sky-400 hover:underline">
            Create an account
          </Link>
        </p>
      </Card>
    </div>
  );
}
