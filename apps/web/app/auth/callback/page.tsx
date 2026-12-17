"use client";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { AlertCircle, ArrowLeft, CheckCircle2, Loader2 } from "lucide-react";
import { useEcho } from "@/hooks/EchoProvider";
import { getSupabaseClient } from "@/lib/supabase";
import { EchoLogo } from "@/components/brand/EchoLogo";
import { VectorCharacterRig } from "@/components/character/VectorCharacterRig";

export default function AuthCallbackPage() {
  const router = useRouter();
  const { user, refreshAll } = useEcho();
  const handledRef = useRef(false);
  const [statusMessage, setStatusMessage] = useState("Completing Google sign-in with Supabase...");
  const [error, setError] = useState<string | null>(null);
  const [succeeded, setSucceeded] = useState(false);

  const isComplete = succeeded || Boolean(user && !error);
  const resolvedMessage = error
    ? "Please return to sign in and try again."
    : isComplete
    ? "Signed in! Opening your ECHO workspace..."
    : statusMessage;

  useEffect(() => {
    if (user && !error) {
      const t = window.setTimeout(() => router.replace("/"), 200);
      return () => window.clearTimeout(t);
    }
  }, [user, error, router]);

  useEffect(() => {
    if (handledRef.current) return;
    handledRef.current = true;

    let active = true;
    let subscription: { unsubscribe: () => void } | null = null;
    let timeoutId: number | null = null;

    const completeAuth = async () => {
      const searchParams = new URLSearchParams(window.location.search);
      const hashParams = new URLSearchParams(window.location.hash.replace(/^#/, ""));
      const oauthError =
        searchParams.get("error_description") ||
        hashParams.get("error_description") ||
        searchParams.get("error") ||
        hashParams.get("error");

      if (oauthError) {
        if (active) {
          setError(decodeURIComponent(oauthError.replace(/\+/g, " ")));
        }
        return;
      }

      const supabase = getSupabaseClient();
      if (!supabase) {
        if (active) {
          setError(
            "Supabase authentication is not configured. Check NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY."
          );
        }
        return;
      }

      const finishWithSession = async () => {
        if (!active) return;
        setStatusMessage("Syncing workspace profile & session...");
        await refreshAll();
        if (!active) return;
        setSucceeded(true);
        setStatusMessage("Signed in! Redirecting to workspace...");
        router.replace("/");
      };

      try {
        const {
          data: { session: initialSession },
          error: initialError,
        } = await supabase.auth.getSession();

        if (initialError) {
          if (active) setError(initialError.message);
          return;
        }

        if (initialSession?.access_token) {
          await finishWithSession();
          return;
        }

        const authCode = searchParams.get("code");
        if (authCode) {
          const { data: exchanged, error: exchangeError } =
            await supabase.auth.exchangeCodeForSession(authCode);
          if (exchangeError) {
            // Re-check session in case auto-detection already exchanged the single-use PKCE code
            const {
              data: { session: fallbackSession },
            } = await supabase.auth.getSession();
            if (fallbackSession?.access_token) {
              await finishWithSession();
              return;
            }
            if (active) setError(exchangeError.message);
            return;
          }
          if (exchanged.session?.access_token) {
            await finishWithSession();
            return;
          }
        }

        const { data } = supabase.auth.onAuthStateChange((event, nextSession) => {
          if (event === "SIGNED_IN" && nextSession?.access_token && active) {
            void finishWithSession();
          }
        });
        subscription = data.subscription;

        timeoutId = window.setTimeout(() => {
          if (active) {
            setError(
              "Authentication callback timed out or expired. Please try signing in again."
            );
          }
        }, 6000);
      } catch (err) {
        if (active) {
          setError(
            err instanceof Error
              ? err.message
              : "Could not complete authentication callback."
          );
        }
      }
    };

    void completeAuth();

    return () => {
      active = false;
      if (subscription) subscription.unsubscribe();
      if (timeoutId !== null) window.clearTimeout(timeoutId);
    };
  }, [refreshAll, router]);

  return (
    <div className="echo-workspace-bg flex min-h-dvh items-center justify-center p-6">
      <div className="w-full max-w-md rounded-xl border border-[var(--echo-border)] bg-[var(--echo-bg-surface)] p-6 sm:p-8 text-center space-y-5 shadow-lg">
        <div className="flex justify-center">
          <EchoLogo
            variant="wordmark"
            size={36}
            subtitle="Your Intelligent AI Assistant"
            showWave
            priority
          />
        </div>
        <div className="mx-auto flex justify-center">
          <div className="inline-flex items-center gap-3 rounded-xl border border-[var(--echo-border)] bg-[#13161f] p-3">
            <EchoLogo
              variant="mark"
              size={64}
              state={error ? "CONFUSED" : isComplete ? "HAPPY" : "THINKING"}
              priority
            />
            <VectorCharacterRig
              state={error ? "CONFUSED" : isComplete ? "HAPPY" : "THINKING"}
              intensity="balanced"
              speakingAmplitude={0}
              size={72}
            />
          </div>
        </div>

        <div className="space-y-2">
          <div className="inline-flex items-center gap-2 text-xs font-semibold uppercase tracking-[0.14em] text-[var(--echo-accent)]">
            {error ? (
              <AlertCircle className="h-4 w-4 text-[var(--echo-danger)]" />
            ) : isComplete ? (
              <CheckCircle2 className="h-4 w-4 text-[var(--echo-success)]" />
            ) : (
              <Loader2 className="h-4 w-4 animate-spin" />
            )}
            <span>ECHO Authentication</span>
          </div>
          <h1 className="text-xl font-semibold tracking-tight text-[var(--echo-fg)]">
            {error
              ? "Sign-In Could Not Complete"
              : isComplete
              ? "Welcome to ECHO"
              : "Verifying Session"}
          </h1>
          <p className="text-sm text-[var(--echo-fg-muted)]">{resolvedMessage}</p>
        </div>

        {error && (
          <div className="space-y-4">
            <div className="rounded-md border border-[var(--echo-danger)]/30 bg-[var(--echo-danger)]/10 px-3.5 py-2.5 text-xs text-[var(--echo-danger)] text-left break-words">
              {error}
            </div>
            <Link
              href="/login"
              className="inline-flex w-full min-h-[44px] items-center justify-center gap-2 rounded-lg bg-[var(--echo-accent)] px-4 py-2 text-sm font-medium text-white hover:opacity-95 transition-opacity"
            >
              <ArrowLeft className="h-4 w-4" />
              Back to Sign In
            </Link>
          </div>
        )}
      </div>
    </div>
  );
}
