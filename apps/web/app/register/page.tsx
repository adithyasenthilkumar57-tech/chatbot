"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowRight, CheckCircle2, Eye, EyeOff, Loader2 } from "lucide-react";
import { useEcho } from "@/hooks/EchoProvider";
import { AnimationState, ApiError, echoApi } from "@/services/api";
import { EchoLogo } from "@/components/brand/EchoLogo";
import { VectorCharacterRig } from "@/components/character/VectorCharacterRig";
import { Button, Input } from "@/components/ui/primitives";

function GoogleIcon() {
  return (
    <svg viewBox="0 0 24 24" className="h-4 w-4 shrink-0" aria-hidden="true">
      <path
        fill="#4285F4"
        d="M23.745 12.27c0-.7-.06-1.4-.19-2.07H12v4.51h6.6c-.29 1.52-1.14 2.82-2.4 3.68v3.05h3.88c2.27-2.09 3.665-5.17 3.665-9.17Z"
      />
      <path
        fill="#34A853"
        d="M12 24c3.24 0 5.95-1.08 7.93-2.91l-3.88-3.05c-1.08.72-2.45 1.16-4.05 1.16-3.12 0-5.77-2.11-6.72-4.96H1.29v3.14C3.26 21.3 7.31 24 12 24Z"
      />
      <path
        fill="#FBBC05"
        d="M5.28 14.24c-.24-.72-.38-1.49-.38-2.24s.14-1.52.38-2.24V6.62H1.29C.47 8.24 0 10.06 0 12s.47 3.76 1.29 5.38l3.99-3.14Z"
      />
      <path
        fill="#EA4335"
        d="M12 4.75c1.77 0 3.35.61 4.6 1.8l3.42-3.42C17.95 1.19 15.24 0 12 0 7.31 0 3.26 2.7 1.29 6.62l3.99 3.14c.95-2.85 3.6-4.96 6.72-4.96Z"
      />
    </svg>
  );
}

export default function RegisterPage() {
  const router = useRouter();
  const { user, loading, supabaseEnabled, register, loginWithGoogle } = useEcho();
  const [email, setEmail] = useState("");
  const [username, setUsername] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [confirmationMsg, setConfirmationMsg] = useState<string | null>(null);
  const [ephemeralNotice, setEphemeralNotice] = useState(false);
  const [backendNotice, setBackendNotice] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [googleLoading, setGoogleLoading] = useState(false);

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

  const charState: AnimationState =
    submitting || googleLoading ? "THINKING" : error ? "CONFUSED" : "HAPPY";

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setConfirmationMsg(null);
    setSubmitting(true);
    try {
      const result = await register({
        email,
        username: username || email.split("@")[0] || "echo_user",
        password,
        display_name: displayName || username || email.split("@")[0],
      });
      if (result.requiresEmailConfirmation) {
        setConfirmationMsg(
          result.message ||
            "Account created! Check your email inbox to confirm your address before signing in."
        );
      } else {
        router.replace("/");
      }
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

  const handleGoogleSignIn = async () => {
    setError(null);
    setGoogleLoading(true);
    try {
      await loginWithGoogle();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start Google sign-in.");
      setGoogleLoading(false);
    }
  };

  return (
    <div className="grid min-h-dvh lg:grid-cols-[440px_1fr]">
      <div className="hidden lg:flex flex-col justify-between bg-[#0d0e12] text-[#f3f4f6] p-10 border-r border-white/10">
        <EchoLogo
          variant="wordmark"
          tone="inverse"
          size={36}
          subtitle="Your Intelligent AI Assistant"
          showWave
          priority
        />

        <div className="space-y-5">
          <EchoLogo variant="lockup" className="w-full max-w-[330px]" priority />
          <div className="flex items-center gap-4 rounded-xl border border-white/10 bg-[#13161f] p-3.5">
            <EchoLogo variant="mark" size={56} state={charState} priority />
            <div className="hidden xl:block">
              <VectorCharacterRig state={charState} intensity="balanced" speakingAmplitude={0} size={64} />
            </div>
            <div className="text-xs text-[#9ca3af]">
              <div className="font-semibold text-white">Private Assistant Identity</div>
              <div>Google OAuth &amp; Email Sign-Up</div>
            </div>
          </div>
          <div className="space-y-2">
            <p className="text-xs font-semibold uppercase tracking-[0.14em] text-[var(--echo-accent)]">
              Create Workspace
            </p>
            <h2 className="text-2xl font-semibold tracking-tight leading-snug">
              Configure your AI assistant, structured memory, and desktop tools.
            </h2>
            <p className="text-sm text-[#9ca3af] leading-relaxed">
              Your memories, tasks, projects, and conversations stay strictly isolated to your workspace with instant AI access.
            </p>
          </div>
        </div>

        <div className="text-xs text-[#9ca3af]">ECHO Operating Assistant</div>
      </div>

      <div className="flex items-center justify-center p-5 sm:p-10 pb-[max(1.5rem,env(safe-area-inset-bottom))] bg-[var(--echo-bg)]">
        <div className="w-full max-w-sm space-y-5">
          <div className="space-y-2">
            <div className="lg:hidden flex items-center justify-between gap-3 mb-3">
              <EchoLogo
                variant="wordmark"
                size={32}
                subtitle="Intelligent AI Assistant"
                showWave
                priority
              />
              <div className="rounded-lg border border-[var(--echo-border)] bg-[#13161f] p-1">
                <VectorCharacterRig
                  state={charState}
                  intensity="balanced"
                  speakingAmplitude={0}
                  size={44}
                />
              </div>
            </div>
            <h1 className="text-2xl font-semibold tracking-tight text-[var(--echo-fg)]">
              Create your account
            </h1>
            <p className="text-sm text-[var(--echo-fg-muted)]">
              Set up your personal ECHO workspace with Google or email.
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

          {supabaseEnabled && !confirmationMsg && (
            <div className="space-y-4">
              <Button
                type="button"
                variant="secondary"
                className="w-full min-h-[44px] justify-center gap-2.5 font-medium"
                onClick={handleGoogleSignIn}
                disabled={submitting || googleLoading}
              >
                {googleLoading ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <GoogleIcon />
                )}
                <span>{googleLoading ? "Connecting to Google..." : "Continue with Google"}</span>
              </Button>

              <div className="relative flex items-center py-0.5">
                <div className="flex-grow border-t border-[var(--echo-border)]" />
                <span className="mx-3 shrink text-[11px] uppercase tracking-wider text-[var(--echo-fg-muted)]">
                  or create with email
                </span>
                <div className="flex-grow border-t border-[var(--echo-border)]" />
              </div>
            </div>
          )}

          {confirmationMsg ? (
            <div className="space-y-4 rounded-xl border border-[var(--echo-success)]/30 bg-[var(--echo-success)]/10 p-4">
              <div className="flex items-start gap-2.5 text-sm text-[var(--echo-fg)]">
                <CheckCircle2 className="h-4 w-4 shrink-0 text-[var(--echo-success)] mt-0.5" />
                <div className="space-y-1">
                  <div className="font-medium">Verify your email address</div>
                  <p className="text-xs text-[var(--echo-fg-muted)] leading-relaxed">
                    {confirmationMsg}
                  </p>
                </div>
              </div>
              <Link
                href="/login"
                className="inline-flex w-full min-h-[44px] items-center justify-center rounded-lg bg-[var(--echo-accent)] px-4 py-2 text-sm font-medium text-white hover:opacity-95 transition-opacity"
              >
                Go to Sign In
              </Link>
            </div>
          ) : (
            <form onSubmit={handleSubmit} className="space-y-4">
              <div className="space-y-1.5">
                <label className="text-xs font-medium text-[var(--echo-fg)]">Email</label>
                <Input
                  type="email"
                  autoComplete="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="you@example.com"
                  className="min-h-[44px]"
                  required
                />
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div className="space-y-1.5">
                  <label className="text-xs font-medium text-[var(--echo-fg)]">
                    Display Name
                  </label>
                  <Input
                    autoComplete="name"
                    value={displayName}
                    onChange={(e) => setDisplayName(e.target.value)}
                    placeholder="Alex"
                    className="min-h-[44px]"
                    required={supabaseEnabled}
                  />
                </div>
                <div className="space-y-1.5">
                  <label className="text-xs font-medium text-[var(--echo-fg)]">
                    Username {supabaseEnabled ? "(optional)" : ""}
                  </label>
                  <Input
                    autoComplete="username"
                    value={username}
                    onChange={(e) => setUsername(e.target.value)}
                    placeholder="alex_dev"
                    minLength={supabaseEnabled ? undefined : 3}
                    required={!supabaseEnabled}
                    className="min-h-[44px]"
                  />
                </div>
              </div>

              <div className="space-y-1.5">
                <label className="text-xs font-medium text-[var(--echo-fg)]">
                  Password (min 8 chars)
                </label>
                <div className="relative">
                  <Input
                    type={showPassword ? "text" : "password"}
                    autoComplete="new-password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="At least 8 characters"
                    minLength={8}
                    className="min-h-[44px] pr-10"
                    required
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword((prev) => !prev)}
                    aria-label={showPassword ? "Hide password" : "Show password"}
                    className="absolute right-2.5 top-1/2 -translate-y-1/2 rounded p-1 text-[var(--echo-fg-muted)] hover:text-[var(--echo-fg)] cursor-pointer"
                  >
                    {showPassword ? (
                      <EyeOff className="h-4 w-4" />
                    ) : (
                      <Eye className="h-4 w-4" />
                    )}
                  </button>
                </div>
              </div>

              {error && (
                <div className="rounded-md border border-[var(--echo-danger)]/30 bg-[var(--echo-danger)]/10 px-3 py-2 text-xs text-[var(--echo-danger)]">
                  {error}
                </div>
              )}

              <Button
                type="submit"
                variant="accent"
                className="w-full min-h-[44px]"
                disabled={submitting || googleLoading}
              >
                {submitting ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    <span>Creating Workspace...</span>
                  </>
                ) : (
                  <>
                    <span>Create Account</span>
                    <ArrowRight className="h-4 w-4" />
                  </>
                )}
              </Button>
            </form>
          )}

          <p className="text-xs text-[var(--echo-fg-muted)] text-center sm:text-left">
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
