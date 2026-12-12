"use client";

import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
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

interface EchoContextValue {
  user: EchoUser | null;
  loading: boolean;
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
  register: (payload: {
    email: string;
    username: string;
    password: string;
    display_name?: string;
  }) => Promise<void>;
  logout: () => Promise<void>;
}

const EchoContext = createContext<EchoContextValue | null>(null);

export function EchoProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<EchoUser | null>(null);
  const [loading, setLoading] = useState(true);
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

      const token = getSessionToken();
      let resolvedUser: EchoUser | null = null;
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
    const res = await echoApi.login({ email_or_username: emailOrUsername, password });
    setSessionToken(res.access_token);
    await refreshAll();
  };

  const register = async (payload: {
    email: string;
    username: string;
    password: string;
    display_name?: string;
  }) => {
    if (typeof window !== "undefined") {
      window.sessionStorage.removeItem("echo_signed_out");
    }
    const res = await echoApi.register(payload);
    setSessionToken(res.access_token);
    await refreshAll();
  };

  const logout = async () => {
    if (typeof window !== "undefined") {
      window.sessionStorage.setItem("echo_signed_out", "1");
    }
    await echoApi.logout().catch(() => {});
    setSessionToken(null);
    setUser(null);
    setSettings(null);
    setPreferences([]);
    setConversations([]);
    setDesktopAgentStatus(null);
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
