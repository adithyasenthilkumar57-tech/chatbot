"use client";

import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { getSupabaseClient, isSupabaseConfigured } from "@/lib/supabase";
import {
  AnimationState,
  CharacterModel,
  CharacterPreference,
  Conversation,
  DesktopAgentStatus,
  echoApi,
  EchoUser,
  getSessionToken,
  setSessionToken,
  UserSettings,
} from "@/services/api";

interface RegisterResult {
  requiresEmailConfirmation: boolean;
  message?: string;
}

interface EchoContextValue {
  user: EchoUser | null;
  loading: boolean;
  supabaseEnabled: boolean;
  sessionError: string | null;
  settings: UserSettings | null;
  characters: CharacterModel[];
  preferences: CharacterPreference[];
  activeCharacter: CharacterModel | null;
  activePreference: CharacterPreference | null;
  conversations: Conversation[];
  activeConversationId: string | null;
  desktopAgentStatus: DesktopAgentStatus | null;
  animationState: AnimationState;
  speakingAmplitude: number;
  screenCaptureActive: boolean;
  miniOpen: boolean;
  theme: "dark" | "light";
  setActiveConversationId: (id: string | null) => void;
  setAnimationState: (s: AnimationState) => void;
  setSpeakingAmplitude: (amp: number) => void;
  setScreenCaptureActive: (active: boolean) => void;
  setMiniOpen: (open: boolean) => void;
  toggleTheme: () => Promise<void>;
  refreshAll: () => Promise<void>;
  refreshDesktopAgentStatus: () => Promise<void>;
  login: (emailOrUsername: string, password: string) => Promise<void>;
  loginWithGoogle: () => Promise<void>;
  register: (payload: {
    email: string;
    username: string;
    password: string;
    display_name?: string;
  }) => Promise<RegisterResult>;
  logout: () => Promise<void>;
}

const EchoContext = createContext<EchoContextValue | null>(null);

let inFlightSupaToken: string | null = null;
let inFlightExchangePromise: Promise<EchoUser> | null = null;

async function dedupedSupabaseExchange(supaAccessToken: string): Promise<EchoUser> {
  if (inFlightExchangePromise && inFlightSupaToken === supaAccessToken) {
    return inFlightExchangePromise;
  }
  inFlightSupaToken = supaAccessToken;
  inFlightExchangePromise = (async () => {
    try {
      const exchanged = await echoApi.supabaseExchange(supaAccessToken);
      setSessionToken(exchanged.access_token);
      return exchanged.user;
    } finally {
      if (inFlightSupaToken === supaAccessToken) {
        inFlightSupaToken = null;
        inFlightExchangePromise = null;
      }
    }
  })();
  return inFlightExchangePromise;
}

export function EchoProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<EchoUser | null>(null);
  const [loading, setLoading] = useState(true);
  const [sessionError, setSessionError] = useState<string | null>(null);
  const authBusyRef = useRef(false);
  const [settings, setSettings] = useState<UserSettings | null>(null);
  const [characters, setCharacters] = useState<CharacterModel[]>([]);
  const [preferences, setPreferences] = useState<CharacterPreference[]>([]);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [activeConversationId, setActiveConversationId] = useState<string | null>(null);
  const [desktopAgentStatus, setDesktopAgentStatus] = useState<DesktopAgentStatus | null>(null);
  const [animationState, setAnimationState] = useState<AnimationState>("IDLE");
  const [speakingAmplitude, setSpeakingAmplitude] = useState(0);
  const [screenCaptureActive, setScreenCaptureActive] = useState(false);
  const [miniOpen, setMiniOpen] = useState(false);
  const [theme, setTheme] = useState<"dark" | "light">("dark");

  const applyTheme = useCallback((nextTheme: string | undefined) => {
    const resolved = nextTheme === "light" ? "light" : "dark";
    setTheme(resolved);
    if (typeof document !== "undefined") {
      document.documentElement.setAttribute("data-theme", resolved);
    }
  }, []);

  const refreshAll = useCallback(async () => {
    try {
      const charList = await echoApi.listCharacters().catch(() => []);
      setCharacters(charList);
      setSessionError(null);

      let resolvedUser: EchoUser | null = null;
      const supabase = getSupabaseClient();

      if (supabase) {
        const {
          data: { session },
          error: supaSessionErr,
        } = await supabase.auth.getSession();

        if (supaSessionErr) {
          setSessionError(supaSessionErr.message);
        }

        if (session?.access_token) {
          const existingToken = getSessionToken();
          if (existingToken) {
            const currentMe = await echoApi.me().catch(() => null);
            const meta = (session.user?.user_metadata || {}) as Record<string, unknown>;
            const supaMetaAvatar =
              (typeof meta.avatar_url === "string" && meta.avatar_url) ||
              (typeof meta.picture === "string" && meta.picture) ||
              "";
            const avatarNeedsSync =
              Boolean(supaMetaAvatar) && currentMe?.profile?.avatar_url !== supaMetaAvatar;

            if (
              currentMe &&
              currentMe.supabase_user_id === session.user.id &&
              !avatarNeedsSync
            ) {
              resolvedUser = currentMe;
            }
          }

          if (!resolvedUser) {
            try {
              resolvedUser = await dedupedSupabaseExchange(session.access_token);
            } catch (err) {
              setSessionToken(null);
              setSessionError(
                err instanceof Error
                  ? err.message
                  : "Failed to verify Supabase session with ECHO backend."
              );
            }
          }
        } else {
          if (getSessionToken()) {
            setSessionToken(null);
          }
          await echoApi.logout().catch(() => {});
        }
      } else if (!isSupabaseConfigured) {
        const token = getSessionToken();
        if (token) {
          resolvedUser = await echoApi.me().catch(() => null);
          if (!resolvedUser) {
            setSessionToken(null);
          }
        }
        if (!resolvedUser) {
          const sess = await echoApi.session().catch(() => ({
            authenticated: false,
            user: null,
          }));
          if (sess.authenticated && sess.user) {
            resolvedUser = sess.user;
          }
        }

        if (!resolvedUser) {
          const signedOut =
            typeof window !== "undefined" &&
            window.sessionStorage.getItem("echo_signed_out") === "1";
          const isLocalHost =
            typeof window !== "undefined" &&
            (window.location.hostname === "localhost" ||
              window.location.hostname === "127.0.0.1" ||
              "__TAURI_INTERNALS__" in window);

          if (!signedOut && isLocalHost) {
            const localAuth = await echoApi.localWorkspaceSession().catch(() => null);
            if (localAuth?.access_token && localAuth?.user) {
              setSessionToken(localAuth.access_token);
              resolvedUser = localAuth.user;
            }
          }
        }
      }

      if (!resolvedUser) {
        setUser(null);
        setSettings(null);
        setPreferences([]);
        setConversations([]);
        setDesktopAgentStatus(null);
        setLoading(false);
        return;
      }

      const [prefs, convs, agentStat] = await Promise.all([
        echoApi.listCharacterPrefs().catch(() => [] as CharacterPreference[]),
        echoApi.listConversations().catch(() => [] as Conversation[]),
        echoApi.getDesktopAgentStatus().catch(() => null),
      ]);
      setDesktopAgentStatus(agentStat);
      setUser(resolvedUser);
      setSettings(resolvedUser.settings || null);
      setPreferences(prefs);
      setConversations(convs);
      applyTheme(resolvedUser.settings?.theme);
      setAnimationState((prev) =>
        resolvedUser.settings?.pause_companion
          ? "SLEEPING"
          : prev === "SLEEPING"
          ? "IDLE"
          : prev
      );
    } catch {
      setSessionToken(null);
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, [applyTheme]);

  const refreshDesktopAgentStatus = useCallback(async () => {
    const stat = await echoApi.getDesktopAgentStatus().catch(() => null);
    setDesktopAgentStatus(stat);
  }, []);

  useEffect(() => {
    let mounted = true;
    (async () => {
      if (mounted) {
        await refreshAll();
      }
    })();
    return () => {
      mounted = false;
    };
  }, [refreshAll]);

  useEffect(() => {
    const supabase = getSupabaseClient();
    if (!supabase) return;
    const {
      data: { subscription },
    } = supabase.auth.onAuthStateChange((event, session) => {
      if (event === "INITIAL_SESSION") {
        return;
      }
      if (event === "SIGNED_OUT") {
        setSessionToken(null);
        setUser(null);
        setSettings(null);
        setPreferences([]);
        setConversations([]);
        setDesktopAgentStatus(null);
        setLoading(false);
        return;
      }
      if (
        (event === "SIGNED_IN" ||
          event === "TOKEN_REFRESHED" ||
          event === "USER_UPDATED") &&
        session?.access_token &&
        !authBusyRef.current
      ) {
        void (async () => {
          try {
            await dedupedSupabaseExchange(session.access_token);
            await refreshAll();
          } catch (err) {
            setSessionError(
              err instanceof Error ? err.message : "Authentication session refresh failed."
            );
          }
        })();
      }
    });
    return () => {
      subscription.unsubscribe();
    };
  }, [refreshAll]);

  useEffect(() => {
    if (!user) return;
    const timer = window.setInterval(() => {
      void refreshDesktopAgentStatus();
    }, 12000);
    return () => window.clearInterval(timer);
  }, [user, refreshDesktopAgentStatus]);

  const login = async (emailOrUsername: string, password: string) => {
    if (typeof window !== "undefined") {
      window.sessionStorage.removeItem("echo_signed_out");
    }
    setSessionError(null);
    const supabase = getSupabaseClient();
    if (supabase) {
      authBusyRef.current = true;
      try {
        const { data, error } = await supabase.auth.signInWithPassword({
          email: emailOrUsername.trim(),
          password,
        });
        if (error) {
          throw new Error(error.message);
        }
        if (!data.session?.access_token) {
          throw new Error(
            "Sign in succeeded, but no active session was created. Verify your email first."
          );
        }
        await dedupedSupabaseExchange(data.session.access_token);
        await refreshAll();
      } finally {
        authBusyRef.current = false;
      }
      return;
    }

    if (isSupabaseConfigured) {
      throw new Error("Supabase browser client failed to initialize.");
    }

    const res = await echoApi.login({ email_or_username: emailOrUsername, password });
    setSessionToken(res.access_token);
    await refreshAll();
  };

  const loginWithGoogle = async () => {
    if (typeof window !== "undefined") {
      window.sessionStorage.removeItem("echo_signed_out");
    }
    setSessionError(null);
    const supabase = getSupabaseClient();
    if (!supabase) {
      throw new Error(
        "Supabase authentication is not configured. Check NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY."
      );
    }
    const redirectTo = `${window.location.origin}/auth/callback`;
    const { error } = await supabase.auth.signInWithOAuth({
      provider: "google",
      options: {
        redirectTo,
        queryParams: {
          prompt: "select_account",
        },
      },
    });
    if (error) {
      throw new Error(error.message);
    }
  };

  const register = async (payload: {
    email: string;
    username: string;
    password: string;
    display_name?: string;
  }): Promise<RegisterResult> => {
    if (typeof window !== "undefined") {
      window.sessionStorage.removeItem("echo_signed_out");
    }
    setSessionError(null);
    const supabase = getSupabaseClient();
    if (supabase) {
      authBusyRef.current = true;
      try {
        const cleanEmail = payload.email.trim();
        const fallbackName = cleanEmail.split("@", 1)[0] || "ECHO User";
        const displayName = (payload.display_name || payload.username || fallbackName).trim();
        const preferredUsername = payload.username?.trim() || undefined;
        const { data, error } = await supabase.auth.signUp({
          email: cleanEmail,
          password: payload.password,
          options: {
            emailRedirectTo: `${window.location.origin}/auth/callback`,
            data: {
              full_name: displayName,
              preferred_username: preferredUsername,
            },
          },
        });
        if (error) {
          throw new Error(error.message);
        }
        if (data.session?.access_token) {
          await dedupedSupabaseExchange(data.session.access_token);
          await refreshAll();
          return { requiresEmailConfirmation: false };
        }
        if (
          data.user &&
          Array.isArray(data.user.identities) &&
          data.user.identities.length === 0
        ) {
          throw new Error(
            "An account with this email already exists. Try signing in or continuing with Google."
          );
        }
        return {
          requiresEmailConfirmation: true,
          message:
            "Account created! Check your email inbox to confirm your address, then sign in.",
        };
      } finally {
        authBusyRef.current = false;
      }
    }

    if (isSupabaseConfigured) {
      throw new Error("Supabase browser client failed to initialize.");
    }

    const res = await echoApi.register(payload);
    setSessionToken(res.access_token);
    await refreshAll();
    return { requiresEmailConfirmation: false };
  };

  const logout = async () => {
    if (typeof window !== "undefined") {
      window.sessionStorage.setItem("echo_signed_out", "1");
    }
    authBusyRef.current = true;
    try {
      const supabase = getSupabaseClient();
      if (supabase) {
        await supabase.auth.signOut().catch(() => {});
      }
      await echoApi.logout().catch(() => {});
      setSessionToken(null);
      setSessionError(null);
      setUser(null);
      setSettings(null);
      setPreferences([]);
      setConversations([]);
      setDesktopAgentStatus(null);
    } finally {
      authBusyRef.current = false;
    }
  };

  const toggleTheme = async () => {
    const next = theme === "dark" ? "light" : "dark";
    applyTheme(next);
    if (user) {
      const updated = await echoApi.updateSettings({ theme: next }).catch(() => null);
      if (updated) setSettings(updated);
    }
  };

  const activePreference =
    preferences.find((p) => p.is_active) || preferences[0] || null;
  const activeCharacter =
    characters.find((c) => c.id === activePreference?.character_id) ||
    characters[0] ||
    null;

  return (
    <EchoContext.Provider
      value={{
        user,
        loading,
        supabaseEnabled: isSupabaseConfigured,
        sessionError,
        settings,
        characters,
        preferences,
        activeCharacter,
        activePreference,
        conversations,
        activeConversationId,
        desktopAgentStatus,
        animationState,
        speakingAmplitude,
        screenCaptureActive,
        miniOpen,
        theme,
        setActiveConversationId,
        setAnimationState,
        setSpeakingAmplitude,
        setScreenCaptureActive,
        setMiniOpen,
        toggleTheme,
        refreshAll,
        refreshDesktopAgentStatus,
        login,
        loginWithGoogle,
        register,
        logout,
      }}
    >
      {children}
    </EchoContext.Provider>
  );
}

export function useEcho() {
  const ctx = useContext(EchoContext);
  if (!ctx) throw new Error("useEcho must be used inside EchoProvider");
  return ctx;
}
