"use client";

import React, { useEffect, useMemo, useState } from "react";
import Image from "next/image";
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
  History,
  Home,
  LogOut,
  Menu,
  MessageSquare,
  Moon,
  OctagonX,
  PanelLeftClose,
  PanelLeftOpen,
  Plug,
  Plus,
  Search,
  Settings,
  Sparkles,
  Sun,
  Trash2,
  UserRound,
  X,
} from "lucide-react";
import { useEcho } from "@/hooks/EchoProvider";
import { echoApi } from "@/services/api";
import { Badge, Button, cn } from "@/components/ui/primitives";
import { FloatingCompanionWidget } from "@/components/companion/FloatingCompanionWidget";
import { MiniAssistantPanel } from "@/components/companion/MiniAssistantPanel";

function UserAvatar({
  name,
  avatarUrl,
}: {
  name: string;
  avatarUrl?: string | null;
}) {
  const [imgFailed, setImgFailed] = useState(false);
  const initial = (name.trim().charAt(0) || "E").toUpperCase();

  if (avatarUrl && !imgFailed) {
    return (
      <Image
        key={avatarUrl}
        src={avatarUrl}
        alt={name}
        width={32}
        height={32}
        unoptimized
        referrerPolicy="no-referrer"
        onError={() => setImgFailed(true)}
        className="h-8 w-8 shrink-0 rounded-full object-cover border border-[var(--echo-sidebar-border)]"
      />
    );
  }

  return (
    <div
      className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full border border-[var(--echo-accent)]/40 bg-[var(--echo-sidebar-surface)] text-xs font-semibold text-[var(--echo-accent)]"
      aria-hidden="true"
    >
      {initial}
    </div>
  );
}

export const NAV_GROUPS = [
  {
    group: "Assistant",
    items: [
      { href: "/chat", label: "Chat", icon: MessageSquare },
      { href: "/voice", label: "Voice", icon: AudioLines },
      { href: "/", label: "Overview", icon: Home },
      { href: "/companion", label: "Companion", icon: Sparkles },
      { href: "/computer", label: "Computer Control", icon: Cpu },
    ],
  },
  {
    group: "Workspace",
    items: [
      { href: "/tasks", label: "Automation & Tasks", icon: CheckSquare },
      { href: "/projects", label: "Projects", icon: FolderKanban },
      { href: "/files", label: "Files", icon: HardDrive },
      { href: "/knowledge", label: "Knowledge Base", icon: BookOpen },
      { href: "/memory", label: "Memory", icon: Brain },
    ],
  },
  {
    group: "System",
    items: [
      { href: "/studio", label: "AI Identity", icon: UserRound },
      { href: "/integrations", label: "Models & Permissions", icon: Plug },
      { href: "/settings", label: "Settings", icon: Settings },
    ],
  },
];

export const NAV_ITEMS = NAV_GROUPS.flatMap((g) => g.items);

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [mobileDrawerOpen, setMobileDrawerOpen] = useState(false);
  const [drawerTab, setDrawerTab] = useState<"nav" | "history">("nav");
  const [historySearch, setHistorySearch] = useState("");
  const [keyboardOpen, setKeyboardOpen] = useState(false);

  const {
    user,
    loading,
    settings,
    conversations,
    activeConversationId,
    setActiveConversationId,
    desktopAgentStatus,
    animationState,
    theme,
    toggleTheme,
    logout,
    screenCaptureActive,
    setMiniOpen,
    refreshAll,
  } = useEcho();

  const isAuthRoute =
    pathname === "/login" || pathname === "/register" || pathname === "/auth/callback";
  const isOverlayRoute = pathname === "/floating" || pathname === "/mini";

  useEffect(() => {
    if (!loading && !user && !isAuthRoute && !isOverlayRoute) {
      router.replace("/login");
    }
  }, [loading, user, isAuthRoute, isOverlayRoute, router]);

  useEffect(() => {
    let focusOutTimer: ReturnType<typeof setTimeout> | null = null;
    const onFocusIn = (e: FocusEvent) => {
      const target = e.target as HTMLElement | null;
      if (
        target &&
        (target.tagName === "INPUT" || target.tagName === "TEXTAREA") &&
        window.innerWidth < 1024
      ) {
        setKeyboardOpen(true);
      }
    };
    const onFocusOut = () => {
      if (focusOutTimer) clearTimeout(focusOutTimer);
      focusOutTimer = setTimeout(() => {
        const active = document.activeElement as HTMLElement | null;
        if (!active || (active.tagName !== "INPUT" && active.tagName !== "TEXTAREA")) {
          setKeyboardOpen(false);
        }
      }, 120);
    };
    window.addEventListener("focusin", onFocusIn);
    window.addEventListener("focusout", onFocusOut);
    return () => {
      if (focusOutTimer) clearTimeout(focusOutTimer);
      window.removeEventListener("focusin", onFocusIn);
      window.removeEventListener("focusout", onFocusOut);
    };
  }, []);

  const filteredConversations = useMemo(() => {
    const q = historySearch.trim().toLowerCase();
    if (!q) return conversations;
    return conversations.filter((c) => c.title.toLowerCase().includes(q));
  }, [conversations, historySearch]);

  const [shellError, setShellError] = useState<string | null>(null);

  const handleNewConversation = async () => {
    setShellError(null);
    try {
      const conv = await echoApi.createConversation({
        title: "New Conversation",
        surface: "workspace",
      });
      setActiveConversationId(conv.id);
      await refreshAll();
      setMobileDrawerOpen(false);
      router.push("/chat");
    } catch (err) {
      setShellError(err instanceof Error ? err.message : "Could not create conversation.");
    }
  };

  if (isOverlayRoute) {
    return <>{children}</>;
  }

  if (isAuthRoute) {
    return <div className="echo-workspace-bg min-h-dvh text-[var(--echo-fg)]">{children}</div>;
  }

  if (loading) {
    return (
      <div className="echo-workspace-bg flex min-h-dvh items-center justify-center">
        <div className="flex flex-col items-center gap-3">
          <div className="h-9 w-9 rounded-md border border-sky-500/40 bg-[#111521] flex items-center justify-center">
            <span className="h-2.5 w-2.5 rounded-full bg-[var(--echo-accent)] animate-pulse" />
          </div>
          <p className="text-xs font-medium tracking-wider uppercase text-[var(--echo-fg-muted)]">
            Initializing ECHO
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
      <div className="echo-workspace-bg flex min-h-dvh items-center justify-center p-6">
        <div className="flex flex-col items-center gap-3 text-center">
          <div className="h-9 w-9 rounded-md border border-sky-500/40 bg-[#111521] flex items-center justify-center">
            <span className="h-2.5 w-2.5 rounded-full bg-[var(--echo-accent)] animate-pulse" />
          </div>
          <p className="text-xs font-medium tracking-wider uppercase text-[var(--echo-fg-muted)]">
            Redirecting to Sign In
          </p>
          <Link href="/login" className="text-xs text-[var(--echo-accent)] hover:underline">
            Continue to login
          </Link>
        </div>
        <div hidden aria-hidden="true">
          {children}
        </div>
      </div>
    );
  }

  const displayName = user.profile?.display_name || user.username;

  const renderSidebarBody = (isCollapsed: boolean, mobileMode = false) => (
    <div className="flex h-full flex-col">
      {/* Brand + Collapse Controls */}
      <div
        className={cn(
          "flex items-center border-b border-[var(--echo-sidebar-border)] py-3.5",
          isCollapsed ? "justify-center px-2" : "justify-between px-4"
        )}
      >
        <Link
          href="/chat"
          onClick={() => setMobileDrawerOpen(false)}
          className="flex items-center gap-2.5 min-w-0"
          title="ECHO Assistant"
        >
          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md border border-[var(--echo-accent)]/40 bg-[var(--echo-sidebar-surface)] text-[var(--echo-accent)]">
            <span className="h-2.5 w-2.5 rounded-full bg-[var(--echo-accent)]" />
          </div>
          {!isCollapsed && (
            <div className="min-w-0">
              <div className="text-sm font-semibold tracking-tight text-[var(--echo-sidebar-fg)]">
                ECHO
              </div>
              <div className="truncate text-[11px] text-[var(--echo-sidebar-muted)]">
                AI Operating Assistant
              </div>
            </div>
          )}
        </Link>

        {!isCollapsed && !mobileMode && (
          <button
            type="button"
            onClick={() => setSidebarCollapsed(true)}
            title="Collapse sidebar"
            className="rounded-md p-1.5 text-[var(--echo-sidebar-muted)] hover:bg-[var(--echo-sidebar-hover)] hover:text-[var(--echo-sidebar-fg)] cursor-pointer"
          >
            <PanelLeftClose className="h-4 w-4" />
          </button>
        )}

        {mobileMode && (
          <button
            type="button"
            onClick={() => setMobileDrawerOpen(false)}
            className="rounded-md p-1.5 text-[var(--echo-sidebar-muted)] hover:bg-[var(--echo-sidebar-hover)] hover:text-[var(--echo-sidebar-fg)] cursor-pointer"
            aria-label="Close drawer"
          >
            <X className="h-4 w-4" />
          </button>
        )}
      </div>

      {/* Expand Trigger + Primary New Conversation CTA */}
      <div className={cn("p-3 space-y-2 border-b border-[var(--echo-sidebar-border)]", isCollapsed && "px-2")}>
        {isCollapsed && !mobileMode && (
          <button
            type="button"
            onClick={() => setSidebarCollapsed(false)}
            title="Expand sidebar"
            className="flex h-9 w-full items-center justify-center rounded-md text-[var(--echo-sidebar-muted)] hover:bg-[var(--echo-sidebar-hover)] hover:text-[var(--echo-sidebar-fg)] cursor-pointer"
          >
            <PanelLeftOpen className="h-4 w-4" />
          </button>
        )}

        <Button
          variant="accent"
          size={isCollapsed ? "icon" : "md"}
          onClick={handleNewConversation}
          title="New conversation"
          className={cn(!isCollapsed && "w-full justify-start")}
        >
          <Plus className="h-4 w-4 shrink-0" />
          {!isCollapsed && <span>New Conversation</span>}
        </Button>

        {!isCollapsed && (!mobileMode || drawerTab === "history") && (
          <div className="relative">
            <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-[var(--echo-sidebar-muted)]" />
            <input
              value={historySearch}
              onChange={(e) => setHistorySearch(e.target.value)}
              placeholder="Search conversations..."
              className="h-8 w-full rounded-md border border-[var(--echo-sidebar-border)] bg-[var(--echo-sidebar-input)] pl-8 pr-2.5 text-xs text-[var(--echo-sidebar-fg)] placeholder:text-[var(--echo-sidebar-muted)] focus:outline-none focus:border-[var(--echo-accent)]"
            />
          </div>
        )}
      </div>

      {/* Scrollable Navigation + History */}
      <div className="flex-1 min-h-0 overflow-y-auto px-2.5 py-3 space-y-5">
        {/* Conversation History Section (when expanded) */}
        {!isCollapsed && (!mobileMode || drawerTab === "history") && (
          <div className="space-y-1">
            <div className="flex items-center justify-between px-2 text-[10px] font-semibold uppercase tracking-[0.12em] text-[var(--echo-sidebar-muted)]">
              <span>Recent Chats</span>
              <span>{filteredConversations.length}</span>
            </div>
            {filteredConversations.length === 0 ? (
              <p className="px-2 py-1.5 text-[11px] text-[var(--echo-sidebar-muted)]">
                No conversations match.
              </p>
            ) : (
              <div className="max-h-44 space-y-0.5 overflow-y-auto pr-0.5">
                {filteredConversations.slice(0, 14).map((c) => {
                  const selected = pathname === "/chat" && activeConversationId === c.id;
                  return (
                    <div
                      key={c.id}
                      onClick={() => {
                        setActiveConversationId(c.id);
                        setMobileDrawerOpen(false);
                        router.push("/chat");
                      }}
                      className={cn(
                        "group flex items-center justify-between gap-1.5 rounded-md px-2 py-1.5 text-xs cursor-pointer transition-colors",
                        selected
                          ? "bg-[var(--echo-sidebar-surface)] text-[var(--echo-sidebar-fg)] font-medium shadow-xs"
                          : "text-[var(--echo-sidebar-muted)] hover:bg-[var(--echo-sidebar-hover)] hover:text-[var(--echo-sidebar-fg)]"
                      )}
                    >
                      <span className="truncate">{c.title}</span>
                      <button
                        type="button"
                        onClick={async (e) => {
                          e.stopPropagation();
                          try {
                            await echoApi.deleteConversation(c.id);
                            if (activeConversationId === c.id) setActiveConversationId(null);
                            await refreshAll();
                          } catch (err) {
                            setShellError(err instanceof Error ? err.message : "Could not delete conversation.");
                          }
                        }}
                        title="Delete conversation"
                        className="opacity-100 lg:opacity-0 lg:group-hover:opacity-100 text-[var(--echo-sidebar-muted)] hover:text-[var(--echo-danger)] cursor-pointer shrink-0"
                      >
                        <Trash2 className="h-3 w-3" />
                      </button>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        )}

        {/* Feature Navigation Groups */}
        {(!mobileMode || drawerTab === "nav") &&
          NAV_GROUPS.map((section) => (
            <div key={section.group} className="space-y-1">
              {!isCollapsed && (
                <div className="px-2 pb-1 text-[10px] font-semibold uppercase tracking-[0.12em] text-[var(--echo-sidebar-muted)]">
                  {section.group}
                </div>
              )}
              {section.items.map((item) => {
                const Icon = item.icon;
                const active = pathname === item.href;
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    title={isCollapsed ? item.label : undefined}
                    onClick={() => setMobileDrawerOpen(false)}
                    className={cn(
                      "group relative flex items-center rounded-md py-2 text-[13px] font-medium transition-colors",
                      isCollapsed ? "justify-center px-2" : "gap-2.5 px-2.5",
                      active
                        ? "bg-[var(--echo-sidebar-surface)] text-[var(--echo-sidebar-fg)] shadow-xs"
                        : "text-[var(--echo-sidebar-muted)] hover:text-[var(--echo-sidebar-fg)] hover:bg-[var(--echo-sidebar-hover)]"
                    )}
                  >
                    {active && (
                      <span className="absolute left-0 top-1.5 bottom-1.5 w-[2px] rounded-r bg-[var(--echo-accent)]" />
                    )}
                    <Icon
                      className={cn(
                        "h-4 w-4 shrink-0",
                        active ? "text-[var(--echo-accent)]" : "text-[var(--echo-sidebar-muted)] group-hover:text-[var(--echo-sidebar-fg)]"
                      )}
                    />
                    {!isCollapsed && <span className="truncate">{item.label}</span>}
                  </Link>
                );
              })}
            </div>
          ))}
      </div>

      {/* Footer Status & Profile Controls */}
      <div className={cn("border-t border-[var(--echo-sidebar-border)] p-3 space-y-2 text-xs", isCollapsed && "px-2")}>
        {!isCollapsed && (
          <>
            <div className="flex items-center justify-between px-1">
              <span className="text-[var(--echo-sidebar-muted)]">Mode</span>
              <span className="font-mono text-[10px] uppercase text-[var(--echo-sidebar-fg)]">
                {settings?.operation_mode || "observe"}
              </span>
            </div>
            <Link
              href="/computer"
              onClick={() => setMobileDrawerOpen(false)}
              className="flex items-center justify-between px-1 hover:opacity-90"
            >
              <span className="text-[var(--echo-sidebar-muted)]">Desktop Agent</span>
            <span
              className={cn(
                "inline-flex items-center gap-1.5 text-[11px] font-medium",
                desktopAgentStatus?.connected ? "text-[var(--echo-success)]" : "text-[var(--echo-warning)]"
              )}
            >
              <span
                className={cn(
                  "h-1.5 w-1.5 rounded-full",
                  desktopAgentStatus?.connected ? "bg-[var(--echo-success)]" : "bg-[var(--echo-warning)]"
                )}
              />
              {desktopAgentStatus?.connected ? "Connected" : "Offline"}
            </span>
            </Link>
          </>
        )}

        <div
          className={cn(
            "flex items-center border-t border-[var(--echo-sidebar-border)] pt-2.5 gap-2",
            isCollapsed ? "flex-col" : "justify-between px-1"
          )}
        >
          {isCollapsed ? (
            <div title={`${displayName} (${user.email})`}>
              <UserAvatar name={displayName} avatarUrl={user.profile?.avatar_url} />
            </div>
          ) : (
            <Link
              href="/settings"
              onClick={() => setMobileDrawerOpen(false)}
              className="flex items-center gap-2.5 min-w-0 flex-1 rounded-md py-0.5 hover:opacity-90"
              title={`${displayName} (${user.email})`}
            >
              <UserAvatar name={displayName} avatarUrl={user.profile?.avatar_url} />
              <div className="min-w-0">
                <div className="truncate font-medium text-[var(--echo-sidebar-fg)] text-xs">
                  {displayName}
                </div>
                <div className="truncate text-[10px] text-[var(--echo-sidebar-muted)]">
                  {user.email}
                </div>
              </div>
            </Link>
          )}
          <div className="flex items-center gap-1 shrink-0">
            <button
              type="button"
              onClick={toggleTheme}
              title={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
              className="rounded p-1.5 text-[var(--echo-sidebar-muted)] hover:bg-[var(--echo-sidebar-hover)] hover:text-[var(--echo-sidebar-fg)] cursor-pointer"
            >
              {theme === "dark" ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
            </button>
            <button
              type="button"
              onClick={async () => {
                setMobileDrawerOpen(false);
                await logout();
                router.replace("/login");
              }}
              title="Sign out"
              className="rounded p-1.5 text-[var(--echo-sidebar-muted)] hover:bg-[var(--echo-sidebar-hover)] hover:text-[var(--echo-sidebar-fg)] cursor-pointer"
            >
              <LogOut className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      </div>
    </div>
  );

  return (
    <div className="echo-workspace-bg flex h-dvh w-full overflow-hidden text-[var(--echo-fg)]">
      {/* Collapsible Desktop Left Sidebar */}
      <aside
        className={cn(
          "hidden lg:flex shrink-0 flex-col bg-[var(--echo-sidebar-bg)] text-[var(--echo-sidebar-fg)] border-r border-[var(--echo-sidebar-border)] transition-[width] duration-200 ease-out",
          sidebarCollapsed ? "w-[64px]" : "w-64"
        )}
      >
        {renderSidebarBody(sidebarCollapsed, false)}
      </aside>

      {/* Mobile Navigation Drawer */}
      {mobileDrawerOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-black/60 backdrop-blur-[2px]"
            onClick={() => setMobileDrawerOpen(false)}
            aria-hidden="true"
          />
          <aside className="relative z-10 flex h-full w-72 max-w-[84vw] flex-col bg-[var(--echo-sidebar-bg)] text-[var(--echo-sidebar-fg)] border-r border-[var(--echo-sidebar-border)] pt-[env(safe-area-inset-top)] pb-[env(safe-area-inset-bottom)]">
            <div className="grid grid-cols-2 border-b border-[var(--echo-sidebar-border)] px-3 pt-2 text-xs">
              <button
                type="button"
                onClick={() => setDrawerTab("nav")}
                className={cn(
                  "py-2 font-medium border-b-2 transition-colors cursor-pointer",
                  drawerTab === "nav"
                    ? "border-[var(--echo-accent)] text-[var(--echo-sidebar-fg)]"
                    : "border-transparent text-[var(--echo-sidebar-muted)]"
                )}
              >
                Workspace
              </button>
              <button
                type="button"
                onClick={() => setDrawerTab("history")}
                className={cn(
                  "py-2 font-medium border-b-2 transition-colors cursor-pointer",
                  drawerTab === "history"
                    ? "border-[var(--echo-accent)] text-[var(--echo-sidebar-fg)]"
                    : "border-transparent text-[var(--echo-sidebar-muted)]"
                )}
              >
                History ({conversations.length})
              </button>
            </div>
            <div className="flex-1 min-h-0">{renderSidebarBody(false, true)}</div>
          </aside>
        </div>
      )}

      {/* Main Column */}
      <div className="flex flex-1 flex-col min-w-0 min-h-0">
        {/* Compact Responsive Top Bar */}
        <header className="flex shrink-0 items-center justify-between border-b border-[var(--echo-border)] bg-[var(--echo-bg-elevated)]/90 px-3.5 py-2.5 lg:px-6 pt-[max(0.625rem,env(safe-area-inset-top))]">
          <div className="flex items-center gap-2.5 min-w-0">
            <button
              type="button"
              onClick={() => {
                setDrawerTab("nav");
                setMobileDrawerOpen(true);
              }}
              className="lg:hidden flex h-9 w-9 items-center justify-center rounded-md border border-[var(--echo-border)] text-[var(--echo-fg)] hover:bg-[var(--echo-bg-subtle)] cursor-pointer"
              aria-label="Open navigation menu"
            >
              <Menu className="h-4 w-4" />
            </button>

            <div className="flex items-center gap-2 min-w-0 text-xs">
              <span className="lg:hidden font-semibold tracking-tight text-[var(--echo-fg)]">
                ECHO
              </span>
              <span className="hidden lg:inline font-medium text-[var(--echo-fg-muted)]">
                ECHO
              </span>
              <span className="text-[var(--echo-fg-muted)]">/</span>
              <span className="font-medium text-[var(--echo-fg)] truncate">
                {NAV_ITEMS.find((i) => i.href === pathname)?.label || "Workspace"}
              </span>
              <Badge tone="default" className="hidden sm:inline-flex font-mono text-[10px] uppercase">
                {animationState}
              </Badge>
            </div>
          </div>

          <div className="flex items-center gap-1.5 sm:gap-2 shrink-0">
            {screenCaptureActive && (
              <Badge tone="danger">Screen Active</Badge>
            )}
            <Button
              size="sm"
              variant="danger"
              title="Emergency Stop: Cancel autonomous runs & reset to OBSERVE mode"
              onClick={async () => {
                setShellError(null);
                try {
                  await echoApi.triggerEmergencyStop();
                  await refreshAll();
                } catch (err) {
                  setShellError(err instanceof Error ? err.message : "Emergency Stop request failed.");
                }
              }}
            >
              <OctagonX className="h-3.5 w-3.5" />
              <span className="hidden md:inline">Emergency Stop</span>
            </Button>
            <Button
              size="sm"
              variant="secondary"
              onClick={() => setMiniOpen(true)}
              title="Open Quick Assistant"
            >
              <AudioLines className="h-3.5 w-3.5 text-[var(--echo-accent)]" />
              <span className="hidden sm:inline">Assistant</span>
            </Button>
          </div>
        </header>

        {/* Scrollable Workspace Content */}
        {shellError && (
          <div className="shrink-0 border-b border-[var(--echo-danger)]/30 bg-[var(--echo-danger)]/10 px-4 py-1.5 text-xs text-[var(--echo-danger)] flex items-center justify-between gap-2">
            <span>{shellError}</span>
            <button type="button" onClick={() => setShellError(null)} className="underline cursor-pointer">
              Dismiss
            </button>
          </div>
        )}
        <main
          className={cn(
            "flex-1 min-h-0 overflow-y-auto overflow-x-hidden",
            pathname === "/chat" ? "p-0" : "px-4 py-5 sm:px-6 lg:px-8 lg:py-6"
          )}
        >
          {children}
        </main>

        {/* Dedicated Mobile Bottom Tab Bar (hidden cleanly while virtual keyboard is open) */}
        {!keyboardOpen && (
          <nav
            aria-label="Mobile quick navigation"
            className="lg:hidden shrink-0 grid grid-cols-5 border-t border-[var(--echo-sidebar-border)] bg-[var(--echo-sidebar-bg)] text-[var(--echo-sidebar-muted)] pb-[env(safe-area-inset-bottom)]"
          >
            <Link
              href="/chat"
              className={cn(
                "flex flex-col items-center justify-center gap-0.5 py-2 text-[10px] font-medium min-h-[52px]",
                pathname === "/chat" ? "text-[var(--echo-accent)]" : "hover:text-[var(--echo-sidebar-fg)]"
              )}
            >
              <MessageSquare className="h-4 w-4" />
              <span>Chat</span>
            </Link>
            <button
              type="button"
              onClick={() => {
                setDrawerTab("history");
                setMobileDrawerOpen(true);
              }}
              className="flex flex-col items-center justify-center gap-0.5 py-2 text-[10px] font-medium min-h-[52px] hover:text-[var(--echo-sidebar-fg)] cursor-pointer"
            >
              <History className="h-4 w-4" />
              <span>History</span>
            </button>
            <Link
              href="/voice"
              className={cn(
                "flex flex-col items-center justify-center gap-0.5 py-2 text-[10px] font-medium min-h-[52px]",
                pathname === "/voice" ? "text-[var(--echo-accent)]" : "hover:text-[var(--echo-sidebar-fg)]"
              )}
            >
              <AudioLines className="h-4 w-4" />
              <span>Voice</span>
            </Link>
            <Link
              href="/computer"
              className={cn(
                "flex flex-col items-center justify-center gap-0.5 py-2 text-[10px] font-medium min-h-[52px]",
                pathname === "/computer" ? "text-[var(--echo-accent)]" : "hover:text-[var(--echo-sidebar-fg)]"
              )}
            >
              <Cpu className="h-4 w-4" />
              <span>Tools</span>
            </Link>
            <Link
              href="/settings"
              className={cn(
                "flex flex-col items-center justify-center gap-0.5 py-2 text-[10px] font-medium min-h-[52px]",
                pathname === "/settings" ? "text-[var(--echo-accent)]" : "hover:text-[var(--echo-sidebar-fg)]"
              )}
            >
              <Settings className="h-4 w-4" />
              <span>Settings</span>
            </Link>
          </nav>
        )}
      </div>

      {/* Persistent Floating Companion & Mini Assistant Overlay */}
      <FloatingCompanionWidget />
      <MiniAssistantPanel />
    </div>
  );
}
