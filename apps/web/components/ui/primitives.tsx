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
        "rounded-2xl border border-[var(--echo-border)] bg-[var(--echo-bg-surface)] backdrop-blur-md transition-colors",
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
  variant?: "primary" | "secondary" | "ghost" | "danger" | "outline";
  size?: "sm" | "md" | "lg" | "icon";
}) {
  const variants = {
    primary:
      "bg-gradient-to-r from-violet-600 via-indigo-600 to-sky-500 text-white shadow-sm hover:brightness-110 active:scale-[0.99]",
    secondary:
      "bg-[var(--echo-bg-subtle)] text-[var(--echo-fg)] border border-[var(--echo-border)] hover:border-[var(--echo-border-strong)]",
    outline:
      "border border-[var(--echo-border)] bg-transparent text-[var(--echo-fg)] hover:bg-[var(--echo-bg-subtle)]",
    ghost:
      "bg-transparent text-[var(--echo-fg-muted)] hover:text-[var(--echo-fg)] hover:bg-[var(--echo-bg-subtle)]",
    danger:
      "bg-rose-500/15 text-rose-400 border border-rose-500/30 hover:bg-rose-500/25",
  };

  const sizes = {
    sm: "h-8 px-3 text-xs rounded-lg gap-1.5",
    md: "h-10 px-4 text-sm rounded-xl gap-2",
    lg: "h-11 px-5 text-sm rounded-xl gap-2",
    icon: "h-9 w-9 rounded-xl justify-center",
  };

  return (
    <button
      className={cn(
        "inline-flex items-center justify-center font-medium transition-all disabled:opacity-50 disabled:pointer-events-none cursor-pointer",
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

export function Badge({
  tone = "default",
  className,
  children,
}: {
  tone?: "default" | "violet" | "blue" | "pink" | "success" | "warning" | "danger";
  className?: string;
  children: React.ReactNode;
}) {
  const tones = {
    default: "bg-[var(--echo-bg-subtle)] text-[var(--echo-fg-muted)] border-[var(--echo-border)]",
    violet: "bg-violet-500/15 text-violet-300 border-violet-500/30",
    blue: "bg-sky-500/15 text-sky-300 border-sky-500/30",
    pink: "bg-pink-500/15 text-pink-300 border-pink-500/30",
    success: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
    warning: "bg-amber-500/15 text-amber-300 border-amber-500/30",
    danger: "bg-rose-500/15 text-rose-300 border-rose-500/30",
  };

  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-medium tracking-wide",
        tones[tone],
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
        "h-10 w-full rounded-xl border border-[var(--echo-border)] bg-[var(--echo-bg-elevated)] px-3.5 text-sm text-[var(--echo-fg)] placeholder:text-[var(--echo-fg-muted)] focus:outline-none focus:border-violet-500/60 focus:ring-2 focus:ring-violet-500/15 transition-all",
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
        "w-full rounded-xl border border-[var(--echo-border)] bg-[var(--echo-bg-elevated)] p-3.5 text-sm text-[var(--echo-fg)] placeholder:text-[var(--echo-fg-muted)] focus:outline-none focus:border-violet-500/60 focus:ring-2 focus:ring-violet-500/15 transition-all",
        className
      )}
      {...props}
    />
  );
}
