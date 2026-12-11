"use client";

import React from "react";
import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function Card({
  className,
  children,
  ...props
}: React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      className={cn(
        "rounded-lg border border-[var(--echo-border)] bg-[var(--echo-bg-surface)] transition-colors",
        className
      )}
      {...props}
    >
      {children}
    </div>
  );
}

export function Button({
  variant = "primary",
  size = "md",
  className,
  children,
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "accent" | "secondary" | "ghost" | "danger" | "outline";
  size?: "sm" | "md" | "lg" | "icon";
}) {
  const variants = {
    primary:
      "bg-[var(--echo-ink-btn-bg)] text-[var(--echo-ink-btn-fg)] hover:opacity-90 active:translate-y-[0.5px]",
    accent:
      "bg-[var(--echo-accent)] text-[var(--echo-accent-fg)] font-semibold hover:bg-[var(--echo-accent-hover)] active:translate-y-[0.5px]",
    secondary:
      "bg-[var(--echo-bg-subtle)] text-[var(--echo-fg)] border border-[var(--echo-border)] hover:border-[var(--echo-border-strong)]",
    outline:
      "border border-[var(--echo-border)] bg-transparent text-[var(--echo-fg)] hover:bg-[var(--echo-bg-subtle)]",
    ghost:
      "bg-transparent text-[var(--echo-fg-muted)] hover:text-[var(--echo-fg)] hover:bg-[var(--echo-bg-subtle)]",
    danger:
      "bg-[var(--echo-danger)]/10 text-[var(--echo-danger)] border border-[var(--echo-danger)]/25 hover:bg-[var(--echo-danger)]/15",
  };

  const sizes = {
    sm: "min-h-8 px-2.5 text-xs rounded-md gap-1.5",
    md: "min-h-9 px-3.5 text-sm rounded-md gap-2",
    lg: "min-h-10 px-5 text-sm rounded-md gap-2",
    icon: "h-9 w-9 min-h-9 min-w-9 rounded-md justify-center shrink-0",
  };

  return (
    <button
      className={cn(
        "inline-flex items-center justify-center font-medium transition-colors duration-150 disabled:opacity-45 disabled:pointer-events-none focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--echo-accent)]/40 cursor-pointer",
        variants[variant],
        sizes[size],
        className
      )}
      {...props}
    >
      {children}
    </button>
  );
}

export type BadgeTone =
  | "default"
  | "accent"
  | "indigo"
  | "success"
  | "warning"
  | "danger"
  | "violet"
  | "blue"
  | "pink";

export function Badge({
  tone = "default",
  className,
  children,
}: {
  tone?: BadgeTone;
  className?: string;
  children: React.ReactNode;
}) {
  const normalizedTone: "default" | "accent" | "indigo" | "success" | "warning" | "danger" =
    tone === "blue"
      ? "accent"
      : tone === "violet"
      ? "indigo"
      : tone === "pink"
      ? "danger"
      : tone;

  const tones = {
    default: "bg-[var(--echo-bg-subtle)] text-[var(--echo-fg-muted)] border-[var(--echo-border)]",
    accent: "bg-sky-500/10 text-[var(--echo-accent)] border-sky-500/25",
    indigo: "bg-indigo-500/10 text-indigo-400 border-indigo-500/25",
    success: "bg-emerald-500/10 text-[var(--echo-success)] border-emerald-500/25",
    warning: "bg-amber-500/10 text-[var(--echo-warning)] border-amber-500/25",
    danger: "bg-rose-500/10 text-[var(--echo-danger)] border-rose-500/25",
  };

  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[11px] font-medium tracking-tight",
        tones[normalizedTone],
        className
      )}
    >
      {children}
    </span>
  );
}

export function Input({
  className,
  ...props
}: React.InputHTMLAttributes<HTMLInputElement>) {
  return (
    <input
      className={cn(
        "h-10 w-full rounded-md border border-[var(--echo-border)] bg-[var(--echo-bg-elevated)] px-3 text-sm text-[var(--echo-fg)] placeholder:text-[var(--echo-fg-muted)]/75 focus:outline-none focus:border-[var(--echo-accent)] focus:ring-2 focus:ring-[var(--echo-accent)]/15 transition-colors",
        className
      )}
      {...props}
    />
  );
}

export function Textarea({
  className,
  ...props
}: React.TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return (
    <textarea
      className={cn(
        "w-full rounded-md border border-[var(--echo-border)] bg-[var(--echo-bg-elevated)] p-3 text-sm text-[var(--echo-fg)] placeholder:text-[var(--echo-fg-muted)]/75 focus:outline-none focus:border-[var(--echo-accent)] focus:ring-2 focus:ring-[var(--echo-accent)]/15 transition-colors",
        className
      )}
      {...props}
    />
  );
}
