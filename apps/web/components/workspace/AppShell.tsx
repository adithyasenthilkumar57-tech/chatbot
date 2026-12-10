"use client";

import React from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  AudioLines,
  BookOpen,
  Brain,
  CheckSquare,
  Cpu,
  FolderKanban,
  HardDrive,
  Home,
  LogOut,
  MessageSquare,
  Moon,
  OctagonX,
  Plug,
  Settings,
  Sparkles,
  Sun,
  UserRound,
} from "lucide-react";
import { useEcho } from "@/hooks/EchoProvider";
import { echoApi } from "@/services/api";
import { CharacterRenderer } from "@/components/character/CharacterRenderer";
import { Badge, Button, cn } from "@/components/ui/primitives";
import { FloatingCompanionWidget } from "@/components/companion/FloatingCompanionWidget";
import { MiniAssistantPanel } from "@/components/companion/MiniAssistantPanel";

export const NAV_ITEMS = [
  { href: "/", label: "Home", icon: Home },
  { href: "/companion", label: "Companion", icon: Sparkles },
  { href: "/chat", label: "Chat", icon: MessageSquare },
  { href: "/voice", label: "Voice", icon: AudioLines },
  { href: "/computer", label: "Computer Control", icon: Cpu },
  { href: "/tasks", label: "Tasks", icon: CheckSquare },
  { href: "/projects", label: "Projects", icon: FolderKanban },
  { href: "/files", label: "Files", icon: HardDrive },
  { href: "/memory", label: "Memory", icon: Brain },
  { href: "/knowledge", label: "Knowledge Base", icon: BookOpen },
  { href: "/studio", label: "Character Studio", icon: UserRound },
  { href: "/integrations", label: "Integrations", icon: Plug },
  { href: "/settings", label: "Settings", icon: Settings },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const {
    user,
    loading,
    characters,
    settings,
    desktopAgentStatus,
    theme,
    toggleTheme,
    logout,
    screenCaptureActive,
    setMiniOpen,
    refreshAll,
  } = useEcho();

  if (pathname === "/floating" || pathname === "/mini") {
    return <>{children}</>;
  }

  if (pathname === "/login" || pathname === "/register") {
    return (
      <div className="echo-universe-bg min-h-screen text-[var(--echo-fg)]">
        {children}
      </div>
    );
  }

  if (loading) {
    return (
      <div className="echo-universe-bg flex min-h-screen items-center justify-center">
        <div className="flex flex-col items-center gap-3">
          <CharacterRenderer state="THINKING" size={130} showStateBadge={false} />
          <p className="text-sm text-[var(--echo-fg-muted)]">Waking ECHO companion workspace...</p>
        </div>
        <div hidden aria-hidden="true">
          {children}
        </div>
      </div>
    );
  }

  if (!user) {
    return (
      <div className="echo-universe-bg flex min-h-screen items-center justify-center p-6">
        <div className="echo-glass max-w-md rounded-3xl p-8 text-center space-y-5">
          <div className="mx-auto flex justify-center">
            <CharacterRenderer
              character={characters[0] || null}
              state="HAPPY"
              size={150}
              showStateBadge={false}
            />
          </div>
          <div className="space-y-1.5">
            <h1 className="text-2xl font-semibold tracking-tight">ECHO</h1>
            <p className="text-sm text-[var(--echo-fg-muted)]">
              Your AI Companion. Always Here. Sign in or create your companion space to continue.
            </p>
          </div>
          <div className="flex flex-col gap-2.5 sm:flex-row sm:justify-center">
            <Button onClick={() => router.push("/login")}>Sign In</Button>
            <Button variant="secondary" onClick={() => router.push("/register")}>
              Create Account
            </Button>
          </div>
        </div>
        <div hidden aria-hidden="true">
          {children}
        </div>
      </div>
    );
  }

  return (
    <div className="echo-universe-bg flex min-h-screen text-[var(--echo-fg)]">
      {/* Left Navigation Sidebar */}
      <aside className="hidden lg:flex w-64 shrink-0 flex-col border-r border-[var(--echo-border)] bg-[var(--echo-bg-elevated)]/70 backdrop-blur-xl">
        <div className="flex items-center justify-between px-5 py-5 border-b border-[var(--echo-border)]">
          <Link href="/" className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-violet-600 via-indigo-600 to-sky-500 text-white shadow">
              <Sparkles className="h-4 w-4" />
            </div>
            <div>
              <div className="text-sm font-semibold tracking-tight">ECHO</div>
              <div className="text-[11px] text-[var(--echo-fg-muted)]">Living AI Companion</div>
            </div>
          </Link>
        </div>

        <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-4">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = pathname === item.href;
            return (
              <Link
                key={item.href}
                href={item.href}
                className={cn(
                  "flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition-all",
                  active
                    ? "bg-gradient-to-r from-violet-600/20 via-indigo-600/15 to-sky-500/15 text-[var(--echo-fg)] border border-violet-500/30 shadow-sm"
                    : "text-[var(--echo-fg-muted)] hover:text-[var(--echo-fg)] hover:bg-[var(--echo-bg-subtle)]"
                )}
              >
                <Icon className={cn("h-4 w-4", active && "text-violet-400")} />
                <span>{item.label}</span>
              </Link>
            );
          })}
        </nav>

        <div className="border-t border-[var(--echo-border)] p-4 space-y-3">
          <div className="flex items-center justify-between text-xs">
            <span className="text-[var(--echo-fg-muted)]">Mode</span>
            <Badge
              tone={
                settings?.operation_mode === "execute"
                  ? "pink"
                  : settings?.operation_mode === "assist"
                  ? "blue"
                  : "default"
              }
            >
              {(settings?.operation_mode || "observe").toUpperCase()}
            </Badge>
          </div>
          <div className="flex items-center justify-between text-xs">
            <span className="text-[var(--echo-fg-muted)]">Gemini AI</span>
            <Badge tone={settings?.gemini_key_configured ? "success" : "warning"}>
              {settings?.gemini_key_configured ? "Connected" : "Needs Key"}
            </Badge>
          </div>
          <Link href="/computer" className="flex items-center justify-between text-xs hover:opacity-90">
            <span className="text-[var(--echo-fg-muted)]">Desktop Agent</span>
            <Badge tone={desktopAgentStatus?.connected ? "success" : "warning"}>
              {desktopAgentStatus?.connected ? "Connected" : "Offline"}
            </Badge>
          </Link>

          <div className="flex items-center justify-between pt-1">
            <span className="truncate text-xs font-medium">
              {user.profile?.display_name || user.username}
            </span>
            <div className="flex items-center gap-1">
              <Button size="icon" variant="ghost" onClick={toggleTheme} title="Toggle dark/light theme">
                {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
              </Button>
              <Button size="icon" variant="ghost" onClick={logout} title="Sign out">
                <LogOut className="h-4 w-4" />
              </Button>
            </div>
          </div>
        </div>
      </aside>

      {/* Main Content Area */}
      <div className="flex flex-1 flex-col min-w-0">
        {/* Top Utility & Mobile Navigation Bar */}
        <header className="flex items-center justify-between border-b border-[var(--echo-border)] bg-[var(--echo-bg-elevated)]/50 px-5 py-3 backdrop-blur-md">
          <div className="flex items-center gap-3 overflow-x-auto lg:hidden">
            {NAV_ITEMS.slice(0, 6).map((item) => (
              <Link
                key={item.href}
                href={item.href}
                className={cn(
                  "shrink-0 rounded-lg px-2.5 py-1.5 text-xs font-medium",
                  pathname === item.href
                    ? "bg-violet-600/20 text-[var(--echo-fg)]"
                    : "text-[var(--echo-fg-muted)]"
                )}
              >
                {item.label}
              </Link>
            ))}
          </div>

          <div className="hidden lg:flex items-center gap-2 text-xs text-[var(--echo-fg-muted)]">
            <span>Workspace</span>
            <span>/</span>
            <span className="font-medium text-[var(--echo-fg)]">
              {NAV_ITEMS.find((i) => i.href === pathname)?.label || "ECHO"}
            </span>
          </div>

          <div className="flex items-center gap-2">
            {screenCaptureActive && (
              <Badge tone="pink">
                <span className="h-1.5 w-1.5 rounded-full bg-pink-400 animate-ping" />
                Screen Sharing Active
              </Badge>
            )}
            <Badge tone="default" className="hidden sm:inline-flex uppercase">
              {settings?.echo_mode || "auto"} mode
            </Badge>
            <Button
              size="sm"
              variant="danger"
              title="Emergency Stop: Cancel autonomous runs & reset to OBSERVE mode"
              onClick={async () => {
                await echoApi.triggerEmergencyStop().catch(() => {});
                await refreshAll();
              }}
            >
              <OctagonX className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">Emergency Stop</span>
            </Button>
            <Button size="sm" variant="secondary" onClick={() => setMiniOpen(true)}>
              <Sparkles className="h-3.5 w-3.5 text-violet-400" />
              Mini Companion
            </Button>
            <Button size="icon" variant="ghost" className="lg:hidden" onClick={toggleTheme}>
              {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </Button>
          </div>
        </header>

        <main className="flex-1 overflow-y-auto p-5 lg:p-8">{children}</main>
      </div>

      {/* Persistent Floating Companion & Mini Assistant Overlay */}
      <FloatingCompanionWidget />
      <MiniAssistantPanel />
    </div>
  );
}
