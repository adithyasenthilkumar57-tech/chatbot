"use client";

import React, { useState } from "react";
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
  Menu,
  MessageSquare,
  Moon,
  OctagonX,
  Plug,
  Settings,
  Sparkles,
  Sun,
  UserRound,
  X,
} from "lucide-react";
import { useEcho } from "@/hooks/EchoProvider";
import { echoApi } from "@/services/api";
import { CharacterRenderer } from "@/components/character/CharacterRenderer";
import { Badge, Button, cn } from "@/components/ui/primitives";
import { FloatingCompanionWidget } from "@/components/companion/FloatingCompanionWidget";
import { MiniAssistantPanel } from "@/components/companion/MiniAssistantPanel";

export const NAV_GROUPS = [
  {
    group: "Core",
    items: [
      { href: "/", label: "Overview", icon: Home },
      { href: "/chat", label: "Chat", icon: MessageSquare },
      { href: "/voice", label: "Voice", icon: AudioLines },
      { href: "/companion", label: "Companion", icon: Sparkles },
    ],
  },
  {
    group: "Workspace",
    items: [
      { href: "/tasks", label: "Tasks", icon: CheckSquare },
      { href: "/projects", label: "Projects", icon: FolderKanban },
      { href: "/files", label: "Files", icon: HardDrive },
      { href: "/memory", label: "Memory", icon: Brain },
      { href: "/knowledge", label: "Knowledge Base", icon: BookOpen },
    ],
  },
  {
    group: "System",
    items: [
      { href: "/computer", label: "Computer Control", icon: Cpu },
      { href: "/studio", label: "Character Studio", icon: UserRound },
      { href: "/integrations", label: "Integrations", icon: Plug },
      { href: "/settings", label: "Settings", icon: Settings },
    ],
  },
];

export const NAV_ITEMS = NAV_GROUPS.flatMap((g) => g.items);

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [mobileNavOpen, setMobileNavOpen] = useState(false);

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
    return <div className="echo-workspace-bg min-h-screen text-[var(--echo-fg)]">{children}</div>;
  }

  if (loading) {
    return (
      <div className="echo-workspace-bg flex min-h-screen items-center justify-center">
        <div className="flex flex-col items-center gap-3">
          <div className="h-9 w-9 animate-pulse rounded-md bg-[var(--echo-accent)] flex items-center justify-center text-white font-semibold text-sm">
            E
          </div>
          <p className="text-xs font-medium tracking-wide uppercase text-[var(--echo-fg-muted)]">
            Initializing ECHO Workspace
          </p>
        </div>
        <div hidden aria-hidden="true">
          {children}
        </div>
      </div>
    );
  }

  if (!user) {
    return (
      <div className="echo-workspace-bg flex min-h-screen items-center justify-center p-6">
        <div className="w-full max-w-md rounded-xl border border-[var(--echo-border)] bg-[var(--echo-bg-surface)] p-8 text-center space-y-6">
          <div className="mx-auto flex justify-center">
            <div className="rounded-xl bg-[#141517] p-4 border border-black/15">
              <CharacterRenderer
                character={characters[0] || null}
                state="IDLE"
                size={132}
                showStateBadge={false}
              />
            </div>
          </div>
          <div className="space-y-1.5">
            <div className="text-[11px] font-semibold uppercase tracking-[0.16em] text-[var(--echo-accent)]">
              Personal AI Companion
            </div>
            <h1 className="text-2xl font-semibold tracking-tight text-[var(--echo-fg)]">ECHO</h1>
            <p className="text-sm text-[var(--echo-fg-muted)]">
              Sign in or create an account to access your private companion workspace.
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

  const sidebarContent = (
    <>
      <div className="flex items-center justify-between px-5 py-4 border-b border-[var(--echo-sidebar-border)]">
        <Link href="/" onClick={() => setMobileNavOpen(false)} className="flex items-center gap-3">
          <div className="flex h-8 w-8 items-center justify-center rounded-md bg-[var(--echo-accent)] text-white font-semibold text-sm tracking-tight">
            E
          </div>
          <div>
            <div className="text-sm font-semibold tracking-tight text-[var(--echo-sidebar-fg)]">
              ECHO
            </div>
            <div className="text-[11px] text-[var(--echo-sidebar-muted)]">AI Workstation</div>
          </div>
        </Link>
        <button
          type="button"
          onClick={() => setMobileNavOpen(false)}
          className="lg:hidden rounded p-1 text-[var(--echo-sidebar-muted)] hover:text-white cursor-pointer"
          aria-label="Close navigation"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      <nav className="flex-1 space-y-5 overflow-y-auto px-3 py-4">
        {NAV_GROUPS.map((section) => (
          <div key={section.group} className="space-y-1">
            <div className="px-2.5 pb-1 text-[10px] font-semibold uppercase tracking-[0.12em] text-[var(--echo-sidebar-muted)]">
              {section.group}
            </div>
            {section.items.map((item) => {
              const Icon = item.icon;
              const active = pathname === item.href;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  onClick={() => setMobileNavOpen(false)}
                  className={cn(
                    "relative flex items-center gap-2.5 rounded-md px-2.5 py-2 text-[13px] font-medium transition-colors",
                    active
                      ? "bg-[var(--echo-sidebar-surface)] text-[var(--echo-sidebar-fg)]"
                      : "text-[var(--echo-sidebar-muted)] hover:text-[var(--echo-sidebar-fg)] hover:bg-white/[0.04]"
                  )}
                >
                  {active && (
                    <span className="absolute left-0 top-1.5 bottom-1.5 w-[2px] rounded-r bg-[var(--echo-accent)]" />
                  )}
                  <Icon
                    className={cn(
                      "h-4 w-4 shrink-0",
                      active ? "text-[var(--echo-accent)]" : "text-[var(--echo-sidebar-muted)]"
                    )}
                  />
                  <span>{item.label}</span>
                </Link>
              );
            })}
          </div>
        ))}
      </nav>

      <div className="border-t border-[var(--echo-sidebar-border)] p-4 space-y-2.5 text-xs">
        <div className="flex items-center justify-between">
          <span className="text-[var(--echo-sidebar-muted)]">Policy</span>
          <span className="font-mono text-[11px] font-medium uppercase text-[var(--echo-sidebar-fg)]">
            {settings?.operation_mode || "observe"}
          </span>
        </div>
        <div className="flex items-center justify-between">
          <span className="text-[var(--echo-sidebar-muted)]">AI Brain</span>
          <span
            className={cn(
              "inline-flex items-center gap-1.5 text-[11px] font-medium",
              settings?.gemini_key_configured || settings?.groq_key_configured
                ? "text-emerald-400"
                : "text-amber-400"
            )}
          >
            <span
              className={cn(
                "h-1.5 w-1.5 rounded-full",
                settings?.gemini_key_configured || settings?.groq_key_configured
                  ? "bg-emerald-400"
                  : "bg-amber-400"
              )}
            />
            {settings?.gemini_key_configured || settings?.groq_key_configured ? "Ready" : "Needs Key"}
          </span>
        </div>
        <Link
          href="/computer"
          onClick={() => setMobileNavOpen(false)}
          className="flex items-center justify-between hover:opacity-90"
        >
          <span className="text-[var(--echo-sidebar-muted)]">Desktop Agent</span>
          <span
            className={cn(
              "inline-flex items-center gap-1.5 text-[11px] font-medium",
              desktopAgentStatus?.connected ? "text-emerald-400" : "text-amber-400"
            )}
          >
            <span
              className={cn(
                "h-1.5 w-1.5 rounded-full",
                desktopAgentStatus?.connected ? "bg-emerald-400" : "bg-amber-400"
              )}
            />
            {desktopAgentStatus?.connected ? "Connected" : "Offline"}
          </span>
        </Link>

        <div className="flex items-center justify-between border-t border-[var(--echo-sidebar-border)] pt-3">
          <span className="truncate font-medium text-[var(--echo-sidebar-fg)]">
            {user.profile?.display_name || user.username}
          </span>
          <div className="flex items-center gap-1">
            <button
              type="button"
              onClick={toggleTheme}
              title={theme === "dark" ? "Switch to Hybrid Stone theme" : "Switch to Obsidian Dark theme"}
              className="rounded p-1.5 text-[var(--echo-sidebar-muted)] hover:bg-white/[0.06] hover:text-white cursor-pointer"
            >
              {theme === "dark" ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
            </button>
            <button
              type="button"
              onClick={logout}
              title="Sign out"
              className="rounded p-1.5 text-[var(--echo-sidebar-muted)] hover:bg-white/[0.06] hover:text-white cursor-pointer"
            >
              <LogOut className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      </div>
    </>
  );

  return (
    <div className="echo-workspace-bg flex min-h-screen text-[var(--echo-fg)] overflow-x-hidden">
      {/* Desktop Dark Studio Sidebar */}
      <aside className="hidden lg:flex w-60 shrink-0 flex-col bg-[var(--echo-sidebar-bg)] text-[var(--echo-sidebar-fg)] border-r border-[var(--echo-sidebar-border)]">
        {sidebarContent}
      </aside>

      {/* Mobile Drawer Sidebar */}
      {mobileNavOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-black/50"
            onClick={() => setMobileNavOpen(false)}
            aria-hidden="true"
          />
          <aside className="relative z-10 flex w-64 max-w-[80vw] flex-col bg-[var(--echo-sidebar-bg)] text-[var(--echo-sidebar-fg)] border-r border-[var(--echo-sidebar-border)]">
            {sidebarContent}
          </aside>
        </div>
      )}

      {/* Main Content Area */}
      <div className="flex flex-1 flex-col min-w-0">
        <header className="flex items-center justify-between border-b border-[var(--echo-border)] bg-[var(--echo-bg-surface)] px-4 py-2.5 lg:px-6">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setMobileNavOpen(true)}
              className="lg:hidden rounded-md border border-[var(--echo-border)] p-1.5 text-[var(--echo-fg)] hover:bg-[var(--echo-bg-subtle)] cursor-pointer"
              aria-label="Open menu"
            >
              <Menu className="h-4 w-4" />
            </button>
            <div className="flex items-center gap-2 text-xs text-[var(--echo-fg-muted)] truncate">
              <span className="hidden sm:inline font-medium text-[var(--echo-fg)]">ECHO</span>
              <span className="hidden sm:inline">/</span>
              <span className="font-medium text-[var(--echo-fg)] truncate">
                {NAV_ITEMS.find((i) => i.href === pathname)?.label || "Workspace"}
              </span>
            </div>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            {screenCaptureActive && (
              <Badge tone="danger">Screen Sharing Active</Badge>
            )}
            <Badge tone="default" className="hidden md:inline-flex uppercase">
              {settings?.echo_mode || "auto"}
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
              <Sparkles className="h-3.5 w-3.5 text-[var(--echo-accent)]" />
              <span className="hidden sm:inline">Companion</span>
            </Button>
          </div>
        </header>

        <main className="flex-1 overflow-y-auto px-4 py-5 sm:px-6 lg:px-8 lg:py-7">{children}</main>
      </div>

      {/* Persistent Floating Companion & Mini Assistant Overlay */}
      <FloatingCompanionWidget />
      <MiniAssistantPanel />
    </div>
  );
}
