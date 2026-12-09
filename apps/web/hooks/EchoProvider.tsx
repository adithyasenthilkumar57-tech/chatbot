"use client";

import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import {
  AnimationState,
  CharacterModel,
  CharacterPreference,
  Conversation,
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
  animationState: AnimationState;
  speakingAmplitude: number;
  screenCaptureActive: boolean;
  miniOpen: boolean;
  theme: "dark" | "light";
  setAnimationState: (s: AnimationState) => void;
  setSpeakingAmplitude: (amp: number) => void;
  setScreenCaptureActive: (active: boolean) => void;
  setMiniOpen: (open: boolean) => void;
  toggleTheme: () => Promise<void>;
  refreshAll: () => Promise<void>;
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
        resolvedUser = await echoApi.me();
      } else {
        const sess = await echoApi.session().catch(() => ({
          authenticated: false,
          user: null,
        }));
        if (sess.authenticated && sess.user) {
          resolvedUser = sess.user;
        }
      }

      if (!resolvedUser) {
        setUser(null);
        setSettings(null);
        setPreferences([]);
        setConversations([]);
        setLoading(false);
        return;
      }

      const [prefs, convs] = await Promise.all([
        echoApi.listCharacterPrefs(),
        echoApi.listConversations(),
      ]);
      setUser(resolvedUser);
      setSettings(resolvedUser.settings || null);
      setPreferences(prefs);
      setConversations(convs);
      applyTheme(resolvedUser.settings?.theme);
      if (resolvedUser.settings?.pause_companion) {
        setAnimationState("SLEEPING");
      }
    } catch {
      setSessionToken(null);
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, [applyTheme]);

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

  const login = async (emailOrUsername: string, password: string) => {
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
    const res = await echoApi.register(payload);
    setSessionToken(res.access_token);
    await refreshAll();
  };

  const logout = async () => {
    await echoApi.logout().catch(() => {});
    setSessionToken(null);
    setUser(null);
    setSettings(null);
    setPreferences([]);
    setConversations([]);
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
        animationState,
        speakingAmplitude,
        screenCaptureActive,
        miniOpen,
        theme,
        setAnimationState,
        setSpeakingAmplitude,
        setScreenCaptureActive,
        setMiniOpen,
        toggleTheme,
        refreshAll,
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
