"use client";

import { useCallback, useSyncExternalStore } from "react";

async function invokeTauri<T = unknown>(
  cmd: string,
  args?: Record<string, unknown>
): Promise<T | null> {
  if (typeof window === "undefined" || !("__TAURI_INTERNALS__" in window)) {
    return null;
  }
  const { invoke } = await import("@tauri-apps/api/core");
  return invoke<T>(cmd, args);
}

const emptySubscribe = () => () => {};

export function useDesktopBridge() {
  const isDesktop = useSyncExternalStore(
    emptySubscribe,
    () => typeof window !== "undefined" && "__TAURI_INTERNALS__" in window,
    () => false
  );

  const toggleMiniWindow = useCallback(async () => {
    return invokeTauri("toggle_mini_window");
  }, []);

  const openWorkspaceWindow = useCallback(async (route = "/") => {
    return invokeTauri("open_workspace_window", { route });
  }, []);

  const hideFloatingWindow = useCallback(async () => {
    return invokeTauri("hide_floating_window");
  }, []);

  const setAlwaysOnTop = useCallback(async (enabled: boolean) => {
    return invokeTauri("set_floating_always_on_top", { enabled });
  }, []);

  const launchAllowlistedApp = useCallback(async (appId: string) => {
    return invokeTauri("launch_allowlisted_app", { appId });
  }, []);

  const openApprovedUrl = useCallback(async (url: string) => {
    return invokeTauri("open_approved_url", { url });
  }, []);

  return {
    isDesktop,
    toggleMiniWindow,
    openWorkspaceWindow,
    hideFloatingWindow,
    setAlwaysOnTop,
    launchAllowlistedApp,
    openApprovedUrl,
  };
}
