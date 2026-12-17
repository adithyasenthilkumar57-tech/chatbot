"use client";

import React, { useEffect, useState, useSyncExternalStore } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowRight, Eye, EyeOff, Loader2 } from "lucide-react";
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

export default function LoginPage() {
  const router = useRouter();
  const { user, loading, supabaseEnabled, sessionError, login, loginWithGoogle } = useEcho();
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [backendNotice, setBackendNotice] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [googleLoading, setGoogleLoading] = useState(false);

  const urlError = useSyncExternalStore(
    () => () => {},
    () => {
      const params = new URLSearchParams(window.location.search);
      return params.get("error_description") || params.get("error");
    },
    () => null
  );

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

  const decodedUrlError = urlError ? decodeURIComponent(urlError.replace(/\+/g, " ")) : null;
  const displayError = error || sessionError || decodedUrlError;
  const charState: AnimationState =
    submitting || googleLoading ? "THINKING" : displayError ? "CONFUSED" : "IDLE";

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await login(identifier, password);
      router.replace("/");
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
      {/* Architectural Left Brand Panel */}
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
              <div className="font-semibold text-white">Secure Workspace Auth</div>
              <div>Google OAuth &amp; Password Sign-In Ready</div>
            </div>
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
          Supabase Auth · Encrypted Key Vault · Least-Privilege Architecture
        </div>
      </div>

      {/* Main Auth Form */}
      <div className="flex items-center justify-center p-5 sm:p-10 pb-[max(1.5rem,env(safe-area-inset-bottom))] bg-[var(--echo-bg)]">
        <div className="w-full max-w-sm space-y-6">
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
              Sign in to ECHO
            </h1>
            <p className="text-sm text-[var(--echo-fg-muted)]">
              Sign in with Google or your email to access your private assistant workspace.
            </p>
          </div>

          {backendNotice && (
            <div className="rounded-md border border-[var(--echo-danger)]/30 bg-[var(--echo-danger)]/10 px-3 py-2 text-xs text-[var(--echo-danger)]">
              {backendNotice}
            </div>
          )}

          {supabaseEnabled && (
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
                  or sign in with email
                </span>
                <div className="flex-grow border-t border-[var(--echo-border)]" />
              </div>
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="space-y-1.5">
              <label className="text-xs font-medium text-[var(--echo-fg)]">
                {supabaseEnabled ? "Email" : "Email or Username"}
              </label>
              <Input
                type={supabaseEnabled ? "email" : "text"}
                autoComplete="email"
                value={identifier}
                onChange={(e) => setIdentifier(e.target.value)}
                placeholder="you@example.com"
                className="min-h-[44px]"
                required
              />
            </div>

            <div className="space-y-1.5">
              <label className="text-xs font-medium text-[var(--echo-fg)]">
                Password
              </label>
              <div className="relative">
                <Input
                  type={showPassword ? "text" : "password"}
                  autoComplete="current-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••"
                  className="min-h-[44px] pr-10"
                  required
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((prev) => !prev)}
                  aria-label={showPassword ? "Hide password" : "Show password"}
                  className="absolute right-2.5 top-1/2 -translate-y-1/2 rounded p-1 text-[var(--echo-fg-muted)] hover:text-[var(--echo-fg)] cursor-pointer"
                >
                  {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
            </div>

            {displayError && (
              <div className="rounded-md border border-[var(--echo-danger)]/30 bg-[var(--echo-danger)]/10 px-3 py-2 text-xs text-[var(--echo-danger)]">
                {displayError}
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
                  <span>Signing in...</span>
                </>
              ) : (
                <>
                  <span>Sign In</span>
                  <ArrowRight className="h-4 w-4" />
                </>
              )}
            </Button>
          </form>

          <p className="text-xs text-[var(--echo-fg-muted)] text-center sm:text-left">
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
